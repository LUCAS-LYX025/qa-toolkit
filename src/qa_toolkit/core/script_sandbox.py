"""接口自动化：受限变量池 + 前后置脚本（ast 白名单，绝不 eval/exec）。

设计取舍（对标 hoppscotch 的前后置脚本，做减法）：
- 用户写的是**受限 DSL**，每行一条指令：``set NAME = EXPR`` / ``expect EXPR`` / ``expect EXPR op EXPR``；
  不是完整 JavaScript，也不是完整 Python，避免引入 QuickJS 级别的依赖与攻击面。
- 表达式求值走 ``ast.parse(..., mode="eval")`` + 节点白名单，函数只能调用白名单里的少数几个，
  禁止属性访问、导入、lambda、推导式、双下划线标识符。
- 同一份运行时源码（``RUNTIME_SOURCE``）既注入生成的测试脚本，也可在 Python 侧加载做静态校验，
  两边规则不会漂移。
- 变量替换用 ``{{name}}`` 占位符，作用于 path / headers / query / body 的字符串值。

指令示例::

    # 前置：生成时间戳并放进变量池
    set ts = now()
    set nonce = random_str(12)

    # 后置：从响应取 token，并断言状态码
    set token = json_path(response_body, "data.token")
    expect status == 200
    expect json_path(response_body, "code") == 0
"""
from __future__ import annotations

import ast
import re
from typing import Any, Dict, List, Optional, Tuple

from qa_toolkit.core.sandbox_runtime_source import RUNTIME_SOURCE

# ---------------------------------------------------------------------------
# 运行时源码（注入生成脚本；必须自包含，只依赖标准库）
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Python 侧：静态校验 + 运行时加载（供核心与单测使用）
# ---------------------------------------------------------------------------
_MAX_SCRIPT_CHARS = 4000
_MAX_SCRIPT_LINES = 50
_VAR_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,199}$")
# 指令解析用字符串扫描，不用带 \\s* / .+? 的正则：那类表达式在连续空格下会
# 出现多项式回溯（CodeQL py/polynomial-redos 报的就是这里）。长的运算符排前面。
_EXPECT_OPERATORS = (
    ("==", "=="), ("!=", "!="), (">=", ">="), ("<=", "<="),
    (" not in ", "not in"), (" in ", "in"), (">", ">"), ("<", "<"),
)


def _parse_script_line(raw: str):
    """把一行 DSL 拆成 (kind, first, second, operator)，不做正则回溯。"""
    text = str(raw or "").strip()
    if not text or text.startswith("#"):
        return None
    if len(text) > 1000:
        raise ScriptValidationError("脚本单行过长（上限 1000 字符）")
    if text.startswith("set ") or text.startswith("set\t"):
        rest = text[3:].strip()
        if "=" not in rest:
            raise ScriptValidationError("set 语句缺少 =")
        name, expression = rest.split("=", 1)
        name = name.strip()
        if not _VAR_PATTERN.match(name):
            raise ScriptValidationError(f"非法变量名 {name[:40]}")
        if "__" in name:
            raise ScriptValidationError(f"变量名不允许含双下划线 {name[:40]}")
        return ("set", name, expression.strip(), None)
    if text.startswith("expect ") or text.startswith("expect\t"):
        body = text[6:].strip()
        for marker, operator in _EXPECT_OPERATORS:
            index = body.rfind(marker)
            if index > 0:
                left = body[:index].strip()
                right = body[index + len(marker):].strip()
                if left and right:
                    return ("expect", left, right, operator)
        return ("expect", body, None, None)
    return ("invalid", text, None, None)


class ScriptValidationError(ValueError):
    """脚本未通过静态校验。"""


def _check_expression(text: str, label: str) -> None:
    source = str(text or "").strip()
    if not source:
        raise ScriptValidationError(f"{label}：表达式不能为空")
    if len(source) > 1000:
        raise ScriptValidationError(f"{label}：表达式过长（上限 1000 字符）")
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as exc:
        raise ScriptValidationError(f"{label}：表达式语法错误（{exc.msg}）") from exc

    for node in ast.walk(tree):
        # 显式拒绝高风险节点；其余只允许下面白名单内的节点类型。
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.Lambda, ast.ListComp,
                             ast.DictComp, ast.SetComp, ast.GeneratorExp,
                             ast.Attribute, ast.Await, ast.Yield, ast.NamedExpr)):
            raise ScriptValidationError(f"{label}：不支持的语法（{type(node).__name__}）")
        if isinstance(node, ast.Name):
            name = str(node.id)
            if "__" in name or not _VAR_PATTERN.match(name):
                raise ScriptValidationError(f"{label}：非法标识符 {name[:40]}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise ScriptValidationError(f"{label}：只允许调用白名单函数")
            name = str(node.func.id)
            if name not in _allowed_functions():
                raise ScriptValidationError(f"{label}：未授权的函数 {name[:40]}")
            if node.keywords:
                raise ScriptValidationError(f"{label}：函数调用不支持关键字参数")
        if isinstance(node, ast.Constant) and isinstance(node.value, (dict, list, set, bytes)):
            raise ScriptValidationError(f"{label}：不支持容器字面量")
        if isinstance(node, ast.BinOp) and not isinstance(node.op, ast.Add):
            raise ScriptValidationError(f"{label}：只支持 + 运算")
        if isinstance(node, ast.UnaryOp) and not isinstance(node.op, (ast.USub, ast.UAdd)):
            raise ScriptValidationError(f"{label}：不支持的一元运算")
        if isinstance(node, ast.Compare):
            allowed_ops = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn)
            if any(not isinstance(op, allowed_ops) for op in node.ops):
                raise ScriptValidationError(f"{label}：不支持的比较运算")
        if not isinstance(node, _ALLOWED_NODES):
            raise ScriptValidationError(f"{label}：不支持的语法（{type(node).__name__}）")


_ALLOWED_NODES = (
    ast.Expression, ast.Constant, ast.Name, ast.Load, ast.Subscript, ast.Call,
    ast.BinOp, ast.Add, ast.UnaryOp, ast.USub, ast.UAdd, ast.Compare,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn,
)


def _allowed_functions() -> set:
    return {
        "json_path", "header", "env", "now", "uuid",
        "random_str", "len", "str", "int", "bool",
        "regex_extract", "coalesce", "json_schema_errors",
        "jq_query", "fake", "fake_regex", "totp", "decrypt_secret", "snapshot_errors",
    }


def validate_script(script: Optional[str], *, field: str = "脚本") -> List[str]:
    """静态校验脚本，返回规范化后的行列表；不通过直接抛 ScriptValidationError。"""
    if script is None or not str(script).strip():
        return []
    text = str(script)
    if len(text) > _MAX_SCRIPT_CHARS:
        raise ScriptValidationError(f"{field}过长（上限 {_MAX_SCRIPT_CHARS} 字符）")
    lines = text.splitlines()
    if len(lines) > _MAX_SCRIPT_LINES:
        raise ScriptValidationError(f"{field}行数超过上限 {_MAX_SCRIPT_LINES}")

    normalized: List[str] = []
    for index, line in enumerate(lines, start=1):
        raw = str(line or "").strip()
        if not raw or raw.startswith("#"):
            continue
        if len(raw) > 1000:
            raise ScriptValidationError(f"{field}第 {index} 行过长（上限 1000 字符）")
        parsed = _parse_script_line(raw)
        if parsed is None:
            continue
        kind, first, second, operator = parsed
        if kind == "invalid":
            raise ScriptValidationError(f"{field}第 {index} 行无法识别: {first[:80]}")
        if kind == "set":
            _check_expression(second, f"{field}第 {index} 行")
            normalized.append(f"set {first} = {second}")
            continue
        # expect：有运算符时两边分别校验；裸 expect 校验整个表达式。
        if second is None:
            _check_expression(first, f"{field}第 {index} 行")
        else:
            _check_expression(first, f"{field}第 {index} 行")
            _check_expression(second, f"{field}第 {index} 行")
        normalized.append(raw)
    return normalized


def normalize_variables(values: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[str]]:
    """校验并清洗变量字典，返回（变量名→字符串值, 告警列表）。"""
    cleaned: Dict[str, Any] = {}
    warnings: List[str] = []
    raw = values if isinstance(values, dict) else {}
    for key, value in list(raw.items())[:100]:
        name = str(key or "").strip()
        if not _VAR_PATTERN.match(name):
            warnings.append(f"已跳过非法变量名: {name[:40]}")
            continue
        if "__" in name:
            warnings.append(f"已跳过含双下划线的变量名: {name[:40]}")
            continue
        text = "" if value is None else str(value)
        if len(text) > 2000:
            warnings.append(f"变量 {name} 的值超过 2000 字符，已截断")
            text = text[:2000]
        cleaned[name] = text
    if len(raw) > 100:
        warnings.append("变量数量超过 100，已截断")
    return cleaned, warnings


