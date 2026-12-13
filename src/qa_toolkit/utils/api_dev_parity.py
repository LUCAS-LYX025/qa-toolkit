"""API 协作语义层：把 Swagger UI / Scalar / MSW / Karate 的好用之处落在本地可审计的纯函数里。

能力来源与取舍（只取表达层，不引入运行时或网络依赖）：
- Swagger UI / Scalar 的 OpenAPI 版本兼容矩阵 -> inspect_spec_dialect
  （识别 Swagger 2.0 / OpenAPI 3.0.x / 3.1.x / 3.2.0 与 JSON Schema 方言，给出「能被谁渲染」的本地提示；
   不是官方校验器，只做版本与结构线索体检）
- Scalar 的多语言代码示例视角 -> plan_code_example_matrix
  （按接口生成 curl / requests / fetch / Go / Karate 五种示例的覆盖计划与缺失提示；只生成计划清单，
   真实代码片段仍由已有的 InterfaceDevTools 生成）

- MSW 的 request handler / 场景视角 -> plan_mock_scenarios
  （把接口清单编成「method + 路径 + 场景」的 mock 计划，场景含成功/空数据/错误/延迟；
   检查路径参数、重复路由与场景覆盖，不启动服务、不拦截真实请求）
- Karate 的 Gherkin + match 断言视角 -> build_karate_outline
  （为单个接口生成 Given/When/Then 骨架与 match 断言清单，Examples 列只做本地数据驱动提示；
   不执行 DSL，不依赖 Java 运行时）

共同护栏：
- 纯本地确定性计算，不新增依赖、不发网络请求、不解释执行用户文本；
- 所有输入都有长度、条数与数值上限，避免粘贴大段文档卡住页面；
- 文本解析用手写字符/子串扫描，不编译用户正则、不用 eval，避免 ReDoS 与代码注入；
- 只输出「可判定」的计划/体检结论，明确标注不是官方文档校验、不是真实 mock、不执行测试。
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

MAX_DOC_CHARS = 200_000
MAX_INTERFACES = 500
MAX_PATH_CHARS = 500
MAX_METHOD_CHARS = 16
MAX_DETAIL_CHARS = 2_000
MAX_EXAMPLES = 50
MAX_SCENARIOS = 12

# Swagger UI 官方兼容矩阵（README Compatibility 表）：能渲染的规范版本。
_SUPPORTED_DIALECTS: Tuple[Tuple[str, str, str], ...] = (
    ("swagger 2.0", "Swagger 2.0", "swagger"),
    ("openapi 3.0", "OpenAPI 3.0.x", "openapi"),
    ("openapi 3.1", "OpenAPI 3.1.x", "openapi"),
    ("openapi 3.2", "OpenAPI 3.2.x", "openapi"),
)

# 代码语言矩阵（Scalar「generates code examples for many languages」的本地覆盖视角）。
_LANGUAGES: Tuple[Tuple[str, str], ...] = (
    ("curl", "cURL"),
    ("requests", "Python requests"),
    ("fetch", "JavaScript fetch"),
    ("go", "Go net/http"),
    ("karate", "Karate given().when()"),
)

# MSW 风格的 mock 场景：成功 / 空数据 / 错误 / 延迟。
_SCENARIOS: Tuple[Tuple[str, str, str], ...] = (
    ("success", "成功", "200 + 契约示例响应"),
    ("empty", "空数据", "200 + 空数组/空对象"),
    ("error", "错误", "500 + 错误结构"),
    ("delay", "延迟", "成功响应 + 人为延迟"),
)

# Karate match 断言关注点。
_ASSERTIONS: Tuple[Tuple[str, str], ...] = (
    ("status", "响应状态码"),
    ("body", "响应体字段"),
    ("header", "响应头"),
)

_HTTP_METHODS: Tuple[str, ...] = (
    "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS",
)


def _clip_text(value: Any, limit: int) -> str:
    return str(value if value is not None else "")[:limit]


def _as_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def normalize_interfaces(interfaces: Any) -> List[Dict[str, str]]:
    """把接口清单归一成 {method, path, name}，全链路有上限，不修改入参。"""
    if not isinstance(interfaces, (list, tuple)):
        return []
    rows: List[Dict[str, str]] = []
    seen: set = set()
    for item in interfaces[:MAX_INTERFACES]:
        if not isinstance(item, Mapping):
            continue
        method = _clip_text(item.get("method", "GET"), MAX_METHOD_CHARS).strip().upper() or "GET"
        path = _clip_text(item.get("path", "/"), MAX_PATH_CHARS).strip() or "/"
        if not path.startswith("/"):
            path = "/" + path
        name = _clip_text(item.get("name", ""), MAX_PATH_CHARS).strip()
        key = (method, path)
        if key in seen:
            continue
        seen.add(key)
        rows.append({"method": method, "path": path, "name": name})
    return rows


def _parse_version(text: str) -> str:
    """从版本串里取 numeric 片段，如 '3.0.3' / '3.1' / '2.0'，手写扫描不进正则。"""
    token = _clip_text(text, 64).strip()
    digits: List[str] = []
    dots = 0
    for char in token:
        if "0" <= char <= "9":
            if len(digits) >= 12:
                break
            digits.append(char)
        elif char == "." and digits and dots < 3:
            digits.append(char)
            dots += 1
        elif digits:
            break
    return "".join(digits).strip(".") if digits else ""


def inspect_spec_dialect(document: Any) -> Dict[str, Any]:
    """只读体检：识别规范方言与版本，返回「Swagger UI 能不能渲染」的本地提示。"""
    text = _clip_text(document, MAX_DOC_CHARS)

    def _field_value(field: str) -> str:
        """从 JSON/YAML 文本里取字段值；只做子串定位，不解析结构、不用正则。"""
        tokens = (f'"{field}"', f"'{field}'", field)
        for line in text.splitlines()[:5000]:
            compact = line.strip()
            for token in tokens:
                index = compact.find(token)
                if index < 0:
                    continue
                tail = compact[index + len(token):].lstrip()
                if tail.startswith(":"):
                    return tail[1:].strip().strip("\"'").strip(" ,}")
        return ""

    swagger = _field_value("swagger")
    openapi = _field_value("openapi")
    schema = _field_value("$schema")
    has_async = "asyncapi" in text[:20_000].lower()
    has_arazzo = "arazzo" in text[:20_000].lower()

    if openapi:
        version = _parse_version(openapi)
        major_minor = ".".join(version.split(".")[:2])
        dialect = f"openapi {major_minor}" if major_minor else "openapi"
    elif swagger:
        version = _parse_version(swagger)
        dialect = "swagger 2.0" if version.startswith("2") else f"swagger {version or 'unknown'}"
    elif has_async:
        version = ""
        dialect = "asyncapi"
    elif has_arazzo:
        version = ""
        dialect = "arazzo"
    elif schema:
        version = ""
        dialect = "json-schema"
    else:
        version = ""
        dialect = "unknown"

    matched = next((row for row in _SUPPORTED_DIALECTS if row[0] == dialect), None)
    supported = matched is not None
    if matched:
        label = matched[1]
        reason = f"识别为 {label}，在 Swagger UI 兼容矩阵内；渲染仍取决于文档结构完整性。"
    elif dialect == "json-schema":
        label = "JSON Schema 文档"
        reason = "Swagger UI 只在 root $schema 指向受支持方言时渲染独立 JSON Schema；跨方言引用不支持。"
    elif dialect in ("asyncapi", "arazzo"):
        label = f"{dialect.upper()} 文档"
        reason = "Swagger UI 不把该方言当作 OpenAPI 渲染；请用对应生态的工具。"
    else:
        label = "未识别的规范"
        reason = "找不到 openapi / swagger / $schema 顶层字段；可能是空文档、片段或非契约文本。"

    return {
        "dialect": dialect,
        "version": version,
        "label": label,
        "supported": supported,
        "renderer": "Swagger UI / Scalar（兼容矩阵）" if supported else "不在 Swagger UI 兼容矩阵",
        "reason": reason,
        "explanation": (
            "本地只读体检：只识别顶部版本字段与方言线索，不解析 $ref、不校验 Schema、不发请求；"
            "「可渲染」不等于文档合法或接口可执行。"
        ),
    }


def plan_code_example_matrix(interfaces: Any, languages: Any = None) -> Dict[str, Any]:
    """按接口生成代码语言覆盖计划：每个接口 × 每种语言一行，并给缺失提示。"""
    rows = normalize_interfaces(interfaces)
    if not rows:
        raise ValueError("接口清单不能为空")

    requested = _clip_text(languages, MAX_DETAIL_CHARS) if languages is not None else ""
    if requested:
        wanted = {part.strip().lower() for part in requested.replace("，", ",").split(",")}
    else:
        wanted = {code for code, _ in _LANGUAGES}

    plan: List[Dict[str, str]] = []
    for row in rows:
        for code, label in _LANGUAGES:
            if code not in wanted:
                continue
            plan.append({
                "方法": row["method"],
                "路径": row["path"],
                "语言": label,
                "产出": f"生成 {label} 请求示例",
            })

    selected = [label for code, label in _LANGUAGES if code in wanted]
    missing = [] if selected else ["未选择任何语言，无法生成示例计划"]
    if len(plan) > 200:
        missing.append("接口 × 语言组合超过 200，计划已截断，请缩小范围")

    return {
        "rows": plan[:200],
        "count": min(len(plan), 200),
        "languages": selected,
        "missing": missing,
        "explanation": (
            "Scalar 视角的语言覆盖计划：列出「哪些接口要出哪些语言的示例」与缺失项；"
            "真正代码片段由接口开发助手的请求代码片段能力生成，本函数不拼接可执行脚本。"
        ),
    }


def plan_mock_scenarios(
    interfaces: Any,
    scenarios: Any = None,
    base_url: Any = "",
) -> Dict[str, Any]:
    """MSW 风格 handler 编排：接口 × 场景计划，含参数/重复路由体检。不启动服务。"""
    rows = normalize_interfaces(interfaces)
    if not rows:
        raise ValueError("接口清单不能为空")

    host = _clip_text(base_url, MAX_PATH_CHARS).strip().rstrip("/")
    if host:
        lowered = host.lower()
        if not (lowered.startswith("http://") or lowered.startswith("https://")):
            raise ValueError("Base URL 仅支持 http:// 或 https://")
        authority = lowered.split("//", 1)[-1].split("/", 1)[0]
        if "@" in authority:
            raise ValueError("Base URL 不接受 userinfo（user:pass@host）")

    wanted_raw = _clip_text(scenarios, MAX_DETAIL_CHARS) if scenarios is not None else ""
    if wanted_raw:
        wanted = {part.strip().lower() for part in wanted_raw.replace("，", ",").split(",")}
    else:
        wanted = {code for code, _, _ in _SCENARIOS}

    unknown = sorted(wanted - {code for code, _, _ in _SCENARIOS})
    if unknown:
        raise ValueError(f"未知场景 {unknown[0]!r}，仅支持 success/empty/error/delay")

    plan: List[Dict[str, str]] = []
    notes: List[str] = []
    seen_routes: set = set()
    params_count = 0
    # 用原始清单数重复路由，normalize_interfaces 已按 method+path 去重
    raw_routes: List[Tuple[str, str]] = []
    if isinstance(interfaces, (list, tuple)):
        for raw_item in interfaces[:MAX_INTERFACES]:
            if isinstance(raw_item, Mapping):
                raw_method = _clip_text(raw_item.get("method", "GET"), MAX_METHOD_CHARS).strip().upper() or "GET"
                raw_path = _clip_text(raw_item.get("path", "/"), MAX_PATH_CHARS).strip() or "/"
                raw_routes.append((raw_method, raw_path))
    duplicate_count = len(raw_routes) - len(set(raw_routes))
    for row in rows:
        placeholders: List[str] = []
        segment = ""
        for char in row["path"] + "/":
            if char in "/?":
                if segment.startswith("{") and segment.endswith("}"):
                    placeholders.append(segment[1:-1])
                segment = ""
            else:
                segment += char
        if placeholders:
            params_count += 1
        route = f"{row['method']} {row['path']}"
        if route in seen_routes:
            notes.append(f"重复路由 {route}，MSW 会按注册顺序命中，请确认是否刻意覆盖")
        seen_routes.add(route)
        for code, label, detail in _SCENARIOS:
            if code not in wanted:
                continue
            plan.append({
                "方法": row["method"],
                "路径": row["path"],
                "场景": label,
                "响应线索": detail if not placeholders else f"{detail}；路径参数 {', '.join(placeholders)} 需提供示例值",
                "目标": host + row["path"] if host else row["path"],
            })

    if not wanted:
        notes.append("未选择任何场景，无法生成 mock 计划")
    if duplicate_count:
        notes.append(f"原始清单有 {duplicate_count} 条重复路由(method+path)，已按唯一路由编排")
    notes.append(f"共 {len(rows)} 个接口，其中 {params_count} 个含路径参数，mock 时需补示例值")

    return {
        "rows": plan[:MAX_SCENARIOS * 20],
        "count": min(len(plan), MAX_SCENARIOS * 20),
        "params_interfaces": params_count,
        "notes": notes,
        "explanation": (
            "MSW 视角的 handler 编排：把接口编成 method + 路径 + 场景计划，并提示路径参数与重复路由；"
            "不启动 mock 服务、不拦截任何请求、不执行用户脚本。"
        ),
    }


def build_karate_outline(interface: Any, example_rows: Any = None) -> Dict[str, Any]:
    """Karate 视角：为单接口生成 Gherkin 骨架 + match 断言清单 + Examples 提示。"""
    if not isinstance(interface, Mapping):
        raise ValueError("接口必须是对象")
    row = normalize_interfaces([interface])
    if not row:
        raise ValueError("接口缺少可用字段")
    item = row[0]

    feature = [
        f"Feature: {item['name'] or item['path']} 接口契约回归",
        "",
        f"  Scenario: {item['method']} {item['path']} 返回预期结构",
        f"    Given url baseUrl",
        f"    And path '{item['path'].strip('/')}'",
        f"    When method {item['method']}",
        "    Then status 200",
        "    And match response == '#object'",
    ]

    assertions = [{"检查点": label, "线索": hint} for code, label in _ASSERTIONS for hint in [
        {"status": "断言 HTTP 状态码，如 200/201/400", "body": "match response 包含契约字段", "header": "检查 Content-Type 等关键响应头"}[code]
    ]]

    examples_raw = _clip_text(example_rows, MAX_DETAIL_CHARS) if example_rows is not None else ""
    examples: List[str] = []
    if examples_raw:
        for line in examples_raw.splitlines()[:MAX_EXAMPLES]:
            compact = line.strip()
            if compact and not compact.startswith("#"):
                examples.append(compact[:MAX_DETAIL_CHARS])

    notes = [
        "Examples 只做本地数据驱动提示，Karate 的 Scenario Outline 需在真实运行时执行",
        "match 断言是线索清单，实际断言要按契约字段补全；不要用 #{...} 执行用户表达式",
    ]
    if not examples:
        notes.append("未提供 Examples 数据行，当前骨架只有单个 Scenario")

    return {
        "feature": "\n".join(feature),
        "assertions": assertions,
        "examples": examples,
        "notes": notes,
        "explanation": (
            "Karate 视角的测试骨架：Gherkin Given/When/Then + match 断言清单 + Examples 提示；"
            "不解释执行 DSL、不依赖 Java 运行时、不发起任何请求。"
        ),
    }


def audit_example_values(document: Any) -> Dict[str, Any]:
    """Scalar 视角的示例值体检：统计 example/examples 字段与缺失提示。本地只读子串扫描。"""
    text = _clip_text(document, MAX_DOC_CHARS)
    lower = text[:MAX_DOC_CHARS].lower()
    example_hits = lower.count("example")
    schema_hits = lower.count("schema")
    # 路径计数：YAML 的 `/users/{id}:` 无引号，JSON 的 `"/users"` 有引号，两者都数
    path_hits = 0
    for line in text[:MAX_DOC_CHARS].splitlines()[:5000]:
        compact = line.strip()
        if compact.startswith("/") or compact.startswith('"/') or compact.startswith("'/"):
            path_hits += 1

    findings: List[str] = []
    if example_hits == 0:
        findings.append("未发现 example/examples 字段：文档缺少示例值，试调用体验会打折")
    if schema_hits == 0:
        findings.append("未发现 schema 字段：缺少响应/参数结构，代码生成与断言都难落地")
    if path_hits == 0:
        findings.append("未发现明显路径条目：可能不是接口契约文档")

    return {
        "example_hits": example_hits,
        "schema_hits": schema_hits,
        "path_hits": path_hits,
        "findings": findings,
        "passed": not findings,
        "explanation": (
            "只读子串计数，不解析 JSON/YAML 结构；计数是线索不是结论，"
            "最终以 Swagger UI / Scalar 的真实渲染与人工复核为准。"
        ),
    }
