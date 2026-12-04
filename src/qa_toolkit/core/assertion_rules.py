"""结构化断言规则 / 提取参数 → 受限 DSL 编译器。

对标 MeterSphere 的「六类断言 + 三种提取方式」，但不引入脚本引擎：
把 UI 上的结构化配置编译成 script_sandbox 已有的 ``set`` / ``expect`` 行，
运行时与静态校验完全复用同一套 ast 白名单，不扩大安全面。

设计取舍：
- 断言来源为 status / header / body / time / variable / jq / schema / snapshot 八种 + script 直写，
  表达式拼装成白名单函数（``header()`` / ``json_path()`` / ``jq_query()``），不接受用户直接写 Python 代码；
  需要更灵活的场景仍可用「脚本」来源（直接写 DSL，走同一套校验）。
- 提取支持 json_path / jq / regex 三种，均调用白名单函数，结果写进 ``{{name}}`` 变量池。
- 所有编译产物都过 ``validate_script`` 才交给生成器，非法配置在生成阶段即失败。
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from qa_toolkit.core import script_sandbox

# 断言来源 → 编译模板。expression 会被放进白名单函数的字符串参数里（JSON 转义防注入）。
_SOURCE_TEMPLATES = {
    "status": ("status", ""),
    "header": ("header({expr})", "响应头名，如 Content-Type"),
    "body": ("json_path(response_body, {expr})", "JSONPath，如 data.code"),
    "jq": ("jq_query(response_body, {expr})", "jq 子集，如 .data.items | length"),
    "time": ("response_time", ""),
    "variable": ("{var}", "变量名"),
}

# 与 script_sandbox._EXPECT_OPERATORS 保持一致；contains / exists 是语法糖。
_OPERATORS = ("==", "!=", ">=", "<=", ">", "<", "in", "not in", "contains", "exists")
# 可对同一响应重复读取的断言来源（对标 Cypress retry-ability 的 query/断言整链）。
# script / variable 会读写变量池，重跑会放大副作用，因此不允许声明 retry。
_RETRYABLE_SOURCES = frozenset({"status", "header", "body", "jq", "time", "schema", "snapshot"})
_MAX_RULES = 50
_MAX_EXTRACTORS = 50
_MAX_EXPRESSION = 500
_MAX_SCHEMA_CHARS = 20000
_VAR_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,199}$")

# jq 子集：编译期做与运行时同规则的静态校验，杜绝 __import__ 之类的管道函数。
_JQ_PATH_TOKEN = re.compile(r'\.[A-Za-z_][A-Za-z0-9_]*|\["[^"]{1,80}"\]|\[\d+\]')
_JQ_FUNCTIONS = frozenset({
    "length", "keys", "values", "type", "first", "last",
    "tostring", "tonumber", "sum", "min", "max",
})


def _validate_jq_expression(text: str, label: str) -> None:
    expression = str(text or "").strip()
    if not expression or len(expression) > _MAX_EXPRESSION:
        raise script_sandbox.ScriptValidationError(f"{label}：jq 表达式为空或过长")
    parts = expression.split("|")
    if len(parts) > 6:
        raise script_sandbox.ScriptValidationError(f"{label}：jq 管道段过多")
    for name in parts[1:]:
        if name.strip() not in _JQ_FUNCTIONS:
            raise script_sandbox.ScriptValidationError(f"{label}：未授权的 jq 函数 {name.strip()[:40]}")
    path = parts[0].strip()
    pos = 0
    steps = 0
    while pos < len(path):
        if path[pos].isspace():
            pos += 1
            continue
        match = _JQ_PATH_TOKEN.match(path, pos)
        if not match:
            raise script_sandbox.ScriptValidationError(f"{label}：jq 路径非法")
        steps += 1
        if steps > 30:
            raise script_sandbox.ScriptValidationError(f"{label}：jq 路径段过多")
        pos = match.end()


def _literal(value: Any) -> str:
    """把期望值安全地转成 DSL 字符串字面量（json.dumps 防引号/换行注入）。"""
    text = "" if value is None else str(value)
    return json.dumps(text[:1000], ensure_ascii=False)


def _safe_arg(value: Any) -> str:
    """字符串参数：JSON 转义后作为表达式中的字面量。"""
    text = "" if value is None else str(value)
    return json.dumps(text[:_MAX_EXPRESSION], ensure_ascii=False)


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def _normalize_retry(raw: Any, source: str, label: str) -> Dict[str, int]:
    """声明式断言重试：仅幂等读取型断言可用，间隔/次数硬钳制。"""
    if raw in (None, "", False):
        return {}
    if source not in _RETRYABLE_SOURCES:
        raise script_sandbox.ScriptValidationError(f"{label}：{source} 来源不可声明 retry（仅幂等读取型断言支持）")
    if not isinstance(raw, dict):
        raise script_sandbox.ScriptValidationError(f"{label}：retry 必须是对象")
    return {
        "max_attempts": _clamp_int(raw.get("max_attempts", 3), 3, 2, 10),
        "interval_ms": _clamp_int(raw.get("interval_ms", 200), 200, 50, 2000),
    }


def _normalize_rules(raw: Any) -> List[Dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise script_sandbox.ScriptValidationError("断言规则必须是数组")
    if len(raw) > _MAX_RULES:
        raise script_sandbox.ScriptValidationError(f"断言规则超过 {_MAX_RULES} 条")
    rules: List[Dict[str, Any]] = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise script_sandbox.ScriptValidationError(f"第 {index} 条断言规则必须是对象")
        rule = dict(item)
        source = str(rule.get("source") or "").strip()
        retry_config = _normalize_retry(rule.get("retry"), source, f"第 {index} 条断言")
        if source not in set(_SOURCE_TEMPLATES) | {"script", "schema", "snapshot"}:
            raise script_sandbox.ScriptValidationError(
                f"第 {index} 条断言来源非法: {source[:40]}"
            )
        expression = str(rule.get("expression") or "").strip()
        operator = str(rule.get("operator") or "==").strip()
        if source == "schema":
            # 契约断言（对标 Bruno jsonSchema）：Schema 放独立字段或 expression 里的 JSON 文本，
            # 编译期校验合法性，运行期由白名单函数 json_schema_errors 按 key 取 Schema 校验。
            operator = "=="
            raw_schema = rule.get("schema")
            if raw_schema is None:
                raw_schema = expression
            if isinstance(raw_schema, str):
                try:
                    raw_schema = json.loads(raw_schema)
                except json.JSONDecodeError as exc:
                    raise script_sandbox.ScriptValidationError(
                        f"第 {index} 条 Schema 断言不是合法 JSON: {str(exc)[:80]}"
                    ) from exc
            if not isinstance(raw_schema, dict) or not raw_schema:
                raise script_sandbox.ScriptValidationError(
                    f"第 {index} 条 Schema 断言必须是非空 JSON 对象"
                )
            serialized = json.dumps(raw_schema, ensure_ascii=False)
            if len(serialized) > _MAX_SCHEMA_CHARS:
                raise script_sandbox.ScriptValidationError(
                    f"第 {index} 条 Schema 超过 {_MAX_SCHEMA_CHARS} 字符上限"
                )
            rules.append({
                "source": "schema",
                "expression": "",
                "operator": "==",
                "expected": "",
                "schema": raw_schema,
                "retry": retry_config,
                "description": str(rule.get("description") or "").strip()[:200],
            })
            continue
        if source == "snapshot":
            # 响应快照断言（对标 Cometa 视觉回归）：基线放独立字段，运行期做结构化 diff。
            operator = "=="
            raw_snapshot = rule.get("snapshot")
            if raw_snapshot is None:
                raw_snapshot = expression
            if isinstance(raw_snapshot, str):
                try:
                    raw_snapshot = json.loads(raw_snapshot)
                except json.JSONDecodeError as exc:
                    raise script_sandbox.ScriptValidationError(
                        f"第 {index} 条快照断言不是合法 JSON: {str(exc)[:80]}"
                    ) from exc
            if not isinstance(raw_snapshot, (dict, list)) or not raw_snapshot:
                raise script_sandbox.ScriptValidationError(
                    f"第 {index} 条快照断言必须是非空 JSON 对象或数组"
                )
            serialized = json.dumps(raw_snapshot, ensure_ascii=False)
            if len(serialized) > _MAX_SCHEMA_CHARS:
                raise script_sandbox.ScriptValidationError(
                    f"第 {index} 条快照超过 {_MAX_SCHEMA_CHARS} 字符上限"
                )
            ignore = str(rule.get("ignore") or "")
            if len(ignore) > 500:
                raise script_sandbox.ScriptValidationError(f"第 {index} 条快照忽略字段过长")
            rules.append({
                "source": "snapshot",
                "expression": "",
                "operator": "==",
                "expected": "",
                "snapshot": raw_snapshot,
                "ignore": ignore,
                "retry": retry_config,
                "description": str(rule.get("description") or "").strip()[:200],
            })
            continue
        if operator not in _OPERATORS:
            raise script_sandbox.ScriptValidationError(
                f"第 {index} 条断言运算符非法: {operator[:40]}"
            )
        if source == "variable":
            if not _VAR_PATTERN.match(expression) or "__" in expression:
                raise script_sandbox.ScriptValidationError(
                    f"第 {index} 条断言变量名非法: {expression[:40]}"
                )
        elif source == "script":
            if not expression:
                raise script_sandbox.ScriptValidationError(f"第 {index} 条脚本断言表达式为空")
        elif source == "jq":
            _validate_jq_expression(expression, f"第 {index} 条断言")
        elif source not in ("status", "time") and not expression:
            raise script_sandbox.ScriptValidationError(f"第 {index} 条断言表达式为空")
        rules.append({
            "source": source,
            "expression": expression[:_MAX_EXPRESSION],
            "operator": operator,
            "expected": rule.get("expected"),
            "retry": retry_config,
            "description": str(rule.get("description") or "").strip()[:200],
        })
    return rules


def _normalize_extractors(raw: Any) -> List[Dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise script_sandbox.ScriptValidationError("提取参数必须是数组")
    if len(raw) > _MAX_EXTRACTORS:
        raise script_sandbox.ScriptValidationError(f"提取参数超过 {_MAX_EXTRACTORS} 条")
    result: List[Dict[str, Any]] = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise script_sandbox.ScriptValidationError(f"第 {index} 条提取参数必须是对象")
        name = str(item.get("name") or "").strip()
        if not _VAR_PATTERN.match(name) or "__" in name:
            raise script_sandbox.ScriptValidationError(
                f"第 {index} 条提取变量名非法: {name[:40]}"
            )
        source = str(item.get("source") or "json_path").strip()
        if source not in ("json_path", "jq", "regex"):
            raise script_sandbox.ScriptValidationError(
                f"第 {index} 条提取方式非法: {source[:40]}"
            )
        expression = str(item.get("expression") or "").strip()
        if not expression:
            raise script_sandbox.ScriptValidationError(f"第 {index} 条提取表达式为空")
        if source == "jq":
            _validate_jq_expression(expression, f"第 {index} 条提取")
        result.append({
            "name": name,
            "source": source,
            "expression": expression[:_MAX_EXPRESSION],
            "default": item.get("default"),
        })
    return result


def compile_assertion_rules(
    rules: Optional[List[Dict[str, Any]]],
    extractors: Optional[List[Dict[str, Any]]],
    schema_store: Optional[Dict[str, Any]] = None,
    snapshot_store: Optional[Dict[str, Any]] = None,
) -> Tuple[List[str], List[str]]:
    """把结构化规则与提取参数编译为 DSL 行。

    返回 ``(提取行, 断言行)``；调用方把提取行拼到用户前置脚本之后、
    断言行拼到用户后置脚本之前（这样后置脚本也能读到提取出的变量）。
    schema_store / snapshot_store 非空时，按 ``schema_{序号}`` / ``snapshot_{序号}``
    写入基线数据，由调用方放进 config 供运行时按 key 取用。
    """
    normalized_rules = _normalize_rules(rules)
    normalized_extractors = _normalize_extractors(extractors)

    set_lines: List[str] = []
    for item in normalized_extractors:
        name = item["name"]
        expression = _safe_arg(item["expression"])
        if item["source"] == "json_path":
            call = f"json_path(response_body, {expression})"
        elif item["source"] == "jq":
            call = f"jq_query(response_body, {expression})"
        else:
            call = f"regex_extract(response_text, {expression})"
        default = item.get("default")
        if default not in (None, ""):
            call = f"coalesce(str({call}), {_literal(default)})"
        set_lines.append(f"set {name} = {call}")

    expect_lines: List[str] = []
    for rule_index, item in enumerate(normalized_rules, start=1):
        source = item["source"]
        operator = item["operator"]
        expression = item["expression"]
        expected = item.get("expected")

        if source == "script":
            # 脚本来源直接是用户写的 DSL 行，不二次拼装。
            expect_lines.append(expression)
            continue

        if source == "schema":
            key = f"schema_{rule_index}"
            if schema_store is not None:
                schema_store[key] = item.get("schema") or {}
            line = f'expect json_schema_errors(response_body, {_safe_arg(key)}) == ""'
            description = item.get("description")
            if description:
                line = f"# {description}\n" + line
            expect_lines.append(line)
            continue

        if source == "snapshot":
            key = f"snapshot_{rule_index}"
            if snapshot_store is not None:
                snapshot_store[key] = item.get("snapshot") or {}
            line = (
                'expect snapshot_errors(response_body, '
                + _safe_arg(key) + ', ' + _safe_arg(item.get("ignore") or "")
                + ') == ""'
            )
            description = item.get("description")
            if description:
                line = f"# {description}\n" + line
            expect_lines.append(line)
            continue

        elif source == "variable":
            left = expression
        elif source == "status":
            left = "status"
        elif source == "time":
            left = "response_time"
        elif source == "header":
            left = f"header({_safe_arg(expression)})"
        elif source == "jq":
            left = f"jq_query(response_body, {_safe_arg(expression)})"
        else:
            left = f"json_path(response_body, {_safe_arg(expression)})"

        if operator == "exists":
            line = f"expect bool({left})"
        elif operator == "contains":
            line = f"expect {_literal(expected)} in str({left})"
        elif operator in ("in", "not in"):
            # 用 str() 包一层，避免期望值字符串与数字/None 比较时的类型陷阱。
            line = f"expect str({left}) {operator} {_literal(expected)}"
        elif source == "time":
            # 响应时间在运行时是秒，UI 上按毫秒配置，这里换算成秒（不能用除法，
            # 白名单的 BinOp 只允许 Add）。
            try:
                number = float(str(expected).strip())
            except (TypeError, ValueError):
                raise script_sandbox.ScriptValidationError(
                    f"响应时间断言的期望值必须是毫秒数值，实际: {str(expected)[:40]}"
                ) from None
            line = f"expect response_time {operator} {round(number / 1000.0, 6)}"
        elif operator in ("==", "!=") and source in ("header", "variable", "status"):
            # 字符串来源按字符串字面量比较；status 的用户偶尔会填 "200"，统一转数值。
            if source == "status":
                try:
                    number = int(str(expected).strip())
                except (TypeError, ValueError):
                    raise script_sandbox.ScriptValidationError(
                        f"状态码断言的期望值必须是整数，实际: {str(expected)[:40]}"
                    ) from None
                line = f"expect status {operator} {number}"
            else:
                line = f"expect str({left}) {operator} {_literal(expected)}"
        elif operator in ("==", "!="):
            # 相等断言：期望值能解析为数值就用数值字面量（json_path 取到的是数字），
            # 否则用字符串字面量（取到的是字符串）。
            raw = str(expected).strip() if expected is not None else ""
            try:
                number = int(raw)
                right = str(number)
            except ValueError:
                right = _literal(expected)
            line = f"expect {left} {operator} {right}"
        else:
            # 大小比较只接受数值期望值。
            try:
                number = float(str(expected).strip())
            except (TypeError, ValueError):
                raise script_sandbox.ScriptValidationError(
                    f"断言 {source} {operator} 的期望值必须是数值，实际: {str(expected)[:40]}"
                ) from None
            line = f"expect {left} {operator} {number}"

        description = item.get("description")
        if description:
            line = f"# {description}\n" + line
        retry_config = item.get("retry") or {}
        if retry_config:
            # 运行时把这条标记连同下一行断言拆成独立重试单元；注释不影响 DSL 校验。
            line = "# @retry:%d,%d\n" % (
                retry_config["max_attempts"], retry_config["interval_ms"],
            ) + line
        expect_lines.append(line)

    combined = "\n".join(set_lines + expect_lines)
    if combined:
        # 复用同一套静态校验：编译产物非法则生成阶段立即失败。
        script_sandbox.validate_script(combined, field="结构化断言/提取规则")
    return set_lines, expect_lines


def normalize_rules_for_config(raw: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """规范化断言规则，写进 config / manifest 便于审计与回填 UI。"""
    return _normalize_rules(raw)


def normalize_retry_rules_for_config(raw: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """只保留声明了 retry 的规则，供生成的运行时脚本核对重试预算。"""
    return [rule for rule in _normalize_rules(raw) if rule.get("retry")]


def collect_schema_store(raw: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """收集 Schema 断言的 ``schema_{序号}`` → Schema 映射（与 compile 的 key 约定一致）。"""
    store: Dict[str, Any] = {}
    for rule_index, item in enumerate(_normalize_rules(raw), start=1):
        if item.get("source") == "schema":
            store[f"schema_{rule_index}"] = item.get("schema") or {}
    return store


def collect_snapshot_store(raw: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """收集快照断言的 ``snapshot_{序号}`` → 基线映射（与 compile 的 key 约定一致）。"""
    store: Dict[str, Any] = {}
    for rule_index, item in enumerate(_normalize_rules(raw), start=1):
        if item.get("source") == "snapshot":
            store[f"snapshot_{rule_index}"] = item.get("snapshot") or {}
    return store


def normalize_extractors_for_config(raw: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """规范化提取参数，写进 config / manifest 便于审计与回填 UI。"""
    return _normalize_extractors(raw)


def build_script_segments(
    rules: Optional[List[Dict[str, Any]]],
    extractors: Optional[List[Dict[str, Any]]],
) -> Dict[str, str]:
    """返回 ``{"extract_script", "assert_script"}``，供生成器拼接到前后置脚本。"""
    set_lines, expect_lines = compile_assertion_rules(rules, extractors)
    return {
        "extract_script": "\n".join(set_lines),
        "assert_script": "\n".join(expect_lines),
    }
