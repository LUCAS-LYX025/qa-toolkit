"""安全语义层：把 Strix / Astra / VulnAPI 的好用之处落在本地可审计的纯函数里。

能力来源与取舍：
- VulnAPI 的 ``discover`` 侦察视角  -> discover_attack_surface（只生成待核实清单，不发请求）
- VulnAPI 的 CVSS / OWASP 风险分级   -> classify_finding_risk / grade_findings_risks
                                        （受 CVSS 4.0 启发的启发式基础分，不是官方评分）
- VulnAPI 的密钥安全引用             -> audit_secret_references（env/file/command/oauth2 占位）
- Astra 的认证流自动检测             -> plan_auth_flow_coverage（login/logout/refresh/mfa 覆盖检查）
- Astra 的 CI/CD 门禁视角            -> evaluate_security_gate（严重级别上限 Pass/Fail）
- Strix 的多智能体分阶段 + 真实 PoC  -> plan_penetration_stages / audit_poc_evidence
                                        （阶段计划 + 证据充分性体检，降误报）

共同护栏：
- 只做确定性的本地计算与文本解析，不新增依赖、不发网络请求、不执行任何攻击动作；
- 所有输入都有长度、条数与数值上限，避免粘贴大段配置/清单时卡住页面；
- 文本解析用手写字符/子串扫描，不编译用户正则、不用 eval，避免 ReDoS 与代码注入；
- 结果只做「可判定」的解读：能不能给出清单/分级/门禁，不替代真实扫描与人工安全测试。
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

MAX_FINDINGS = 500
MAX_INTERFACES = 500
MAX_PATH_CHARS = 500
MAX_TEXT_CHARS = 20_000
MAX_EVIDENCE_CHARS = 2_000
MAX_CONFIG_CHARS = 20_000
MAX_GATE_RULES = 16
MAX_DISCOVERY_ITEMS = 40

# 严重级别基础分（受 CVSS 0-10 区间启发的启发式值，非官方 CVSS 评分）
_SEVERITY_BASE: Dict[str, float] = {
    "critical": 9.5,
    "high": 7.5,
    "medium": 5.0,
    "low": 3.0,
    "info": 0.5,
}
_SEVERITY_RANK: Dict[str, int] = {
    "critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4, "none": 5,
}
_SEVERITY_ZH: Dict[str, str] = {
    "critical": "严重", "high": "高危", "medium": "中危", "low": "低危", "info": "提示", "none": "无",
}

# 认证流关键词（手写子串匹配，不用正则）
_AUTH_FLOW_HINTS: Dict[str, Tuple[str, ...]] = {
    "登录": ("login", "signin", "sign-in", "登录", "认证", "auth/token", "oauth"),
    "登出": ("logout", "signout", "sign-out", "登出", "退出"),
    "令牌刷新": ("refresh", "renew", "刷新", "token/refresh"),
    "密码找回": ("forgot", "reset", "找回", "重置密码", "password"),
    "注册开通": ("register", "signup", "注册", "开通"),
    "多因素校验": ("mfa", "otp", "2fa", "verify", "验证码", "多因素"),
}

# 侦察候选路径 -> (类型, 判定理由)。全部为「待人工核实」的只读线索。
_DISCOVERY_CANDIDATES: Tuple[Tuple[str, str, str], ...] = (
    ("/openapi.json", "接口契约", "OpenAPI 契约文档可能暴露完整接口清单"),
    ("/swagger.json", "接口契约", "Swagger 契约文档可能暴露完整接口清单"),
    ("/api-docs", "接口契约", "API 文档入口可能暴露接口结构"),
    ("/graphql", "接口入口", "GraphQL 端点需核实内省(introspection)是否关闭"),
    ("/.well-known/security.txt", "Well-Known", "安全联络信息，属公开预期文件"),
    ("/.well-known/jwks.json", "Well-Known", "JWT 公钥集若可写或可枚举需复核"),
    ("/actuator/env", "运维端点", "Spring Actuator 环境端点泄露配置是常见误配"),
    ("/actuator/health", "运维端点", "健康检查端点可能泄露内部组件信息"),
    ("/.env", "暴露文件", "环境变量文件一旦可访问通常是高危泄露"),
    ("/.git/config", "暴露文件", "版本库元数据泄露可能暴露仓库地址与分支"),
    ("/robots.txt", "爬虫线索", " robots 可能列出未纳入清单的后台路径"),
)

# 技术指纹线索 -> 标签
_FINGERPRINT_HINTS: Tuple[Tuple[str, str], ...] = (
    ("swagger", "Swagger / OpenAPI"),
    ("openapi", "OpenAPI"),
    ("graphql", "GraphQL"),
    ("actuator", "Spring Actuator"),
    ("wordpress", "WordPress"),
    ("wp-content", "WordPress"),
    ("django", "Django"),
    ("spring", "Spring"),
    (".php", "PHP"),
    ("jsp", "JSP"),
)

# 密钥配置的安全引用前缀（VulnAPI 的 env / file / command / oauth2）
_SECRET_REF_PREFIXES: Tuple[str, ...] = ("env:", "file:", "command:", "oauth2:")
_SECRET_KEY_HINTS: Tuple[str, ...] = (
    "token", "secret", "password", "passwd", "api_key", "api-key", "apikey",
    "credential", "authorization", "cookie",
)


def _severity_rank(value: Any) -> int:
    return _SEVERITY_RANK.get(str(value or "none").strip().lower(), 9)


def _severity_label(value: Any) -> str:
    key = str(value or "none").strip().lower()
    return key if key in _SEVERITY_BASE or key == "none" else "info"


def _severity_zh(value: Any) -> str:
    return _SEVERITY_ZH.get(_severity_label(value), "提示")


def _strict_number(text: Any) -> Optional[float]:
    """把纯数字串转成 float；任何多余字符返回 None。手写扫描，不进正则。"""
    compact = "".join(str(text).split())
    if not compact:
        return None
    index = 1 if compact[0] in "+-" else 0
    if index >= len(compact):
        return None
    digits = 0
    seen_dot = False
    while index < len(compact):
        char = compact[index]
        if "0" <= char <= "9":
            digits += 1
        elif char == "." and not seen_dot:
            seen_dot = True
        else:
            return None
        index += 1
    if not digits:
        return None
    return float(compact)


def _bounded_number(value: Any, name: str, minimum: float, maximum: float) -> float:
    number = _strict_number(value)
    if number is None:
        raise ValueError(f"{name} 必须是数字")
    if not math.isfinite(number) or number < minimum or number > maximum:
        raise ValueError(f"{name} 需在 {minimum:g} ~ {maximum:g} 之间")
    return number


def _bounded_int(value: Any, name: str, minimum: int, maximum: int) -> int:
    return int(_bounded_number(value, name, minimum, maximum))


def _clip_text(value: Any, limit: int) -> str:
    return str(value if value is not None else "")[:limit]


def _mapping_get(item: Mapping[str, Any], *keys: str, default: Any = "") -> Any:
    """兼容注册式规则的大写键与常见小写键。"""
    for key in keys:
        if key in item and item[key] is not None:
            return item[key]
    return default


def _normalize_finding(raw: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, Mapping):
        return None
    severity = _severity_label(
        _mapping_get(raw, "Severity", "severity", default="info")
    )
    evidence = _clip_text(_mapping_get(raw, "Evidence", "evidence"), MAX_EVIDENCE_CHARS)
    return {
        "severity": severity,
        "category": _clip_text(_mapping_get(raw, "Category", "category"), 80),
        "title": _clip_text(_mapping_get(raw, "Title", "title"), 200),
        "target": _clip_text(_mapping_get(raw, "Target", "target"), MAX_PATH_CHARS),
        "evidence": evidence,
        "owasp": _clip_text(_mapping_get(raw, "OWASP", "owasp"), 60),
        "recommendation": _clip_text(_mapping_get(raw, "Recommendation", "recommendation"), MAX_EVIDENCE_CHARS),
    }


def normalize_findings(findings: Any) -> List[Dict[str, Any]]:
    """把被动审计/基线探测/多角色回归的 findings 归一为小写键结构。"""
    if not isinstance(findings, (list, tuple)):
        raise ValueError("findings 必须是列表")
    if len(findings) > MAX_FINDINGS:
        raise ValueError(f"findings 最多 {MAX_FINDINGS} 条")
    items: List[Dict[str, Any]] = []
    for raw in findings:
        item = _normalize_finding(raw)
        if item is not None:
            items.append(item)
    return items


def _normalize_interface(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, Mapping):
        return {"method": "GET", "path": "", "name": "", "description": ""}
    return {
        "method": _clip_text(_mapping_get(raw, "method", "Method", default="GET"), 16).upper(),
        "path": _clip_text(_mapping_get(raw, "path", "Path", "url", default=""), MAX_PATH_CHARS),
        "name": _clip_text(_mapping_get(raw, "name", "Name", default=""), 200),
        "description": _clip_text(_mapping_get(raw, "description", "Description", default=""), MAX_TEXT_CHARS),
    }


def normalize_interfaces(interfaces: Any) -> List[Dict[str, Any]]:
    if not isinstance(interfaces, (list, tuple)):
        raise ValueError("interfaces 必须是列表")
    if len(interfaces) > MAX_INTERFACES:
        raise ValueError(f"interfaces 最多 {MAX_INTERFACES} 条")
    return [_normalize_interface(raw) for raw in interfaces]


# ---------------------------------------------------------------------------
# VulnAPI：CVSS 启发的风险分级
# ---------------------------------------------------------------------------

_EVIDENCE_BOOST_TERMS: Tuple[str, ...] = (
    "越权", "未授权", "anonymous", "unauth", "明文", "泄露", "public", "wildcard", "通配",
)
_HIGH_IMPACT_OWASP: Tuple[str, ...] = ("API1:2023", "API3:2023", "API5:2023", "API8:2023")


def _contains_any(text: str, terms: Sequence[str]) -> bool:
    lower = text.lower()
    for term in terms:
        if term.lower() in lower:
            return True
    return False


def classify_finding_risk(finding: Mapping[str, Any]) -> Dict[str, Any]:
    """单条 finding 的启发式风险分与等级。

    基础分取严重级别，证据里出现越权/明文/泄露等线索时小幅上调，
    OWASP 命中高风险类别时再上调；分数钳制在 0-10。
    明确声明：这不是官方 CVSS 4.0 评分，只是本地排序用的基础分。
    """
    item = _normalize_finding(finding)
    if item is None:
        raise ValueError("finding 必须是键值结构")
    score = _SEVERITY_BASE.get(item["severity"], 0.5)
    reasons: List[str] = [f"基础级别 {item['severity']}"]

    combined = " ".join((item["title"], item["category"], item["evidence"]))
    if _contains_any(combined, _EVIDENCE_BOOST_TERMS):
        score += 0.6
        reasons.append("证据含越权/明文/泄露等可行动线索")
    if item["owasp"] and _contains_any(item["owasp"], _HIGH_IMPACT_OWASP):
        score += 0.4
        reasons.append("命中高风险 OWASP API 类别")
    score = round(min(10.0, max(0.0, score)), 2)
    return {
        "title": item["title"],
        "severity": item["severity"],
        "severity_zh": _severity_zh(item["severity"]),
        "score": score,
        "level": _severity_label_from_score(score),
        "owasp": item["owasp"],
        "target": item["target"],
        "reasons": "；".join(reasons),
    }


def _severity_label_from_score(score: float) -> str:
    if score >= 9.0:
        return "critical"
    if score >= 7.0:
        return "high"
    if score >= 4.0:
        return "medium"
    if score >= 0.1:
        return "low"
    return "info"


def grade_findings_risks(findings: Any) -> Dict[str, Any]:
    """汇总风险分级：计数、最高等级、按分排序的明细。"""
    items = normalize_findings(findings)
    rows = [classify_finding_risk(item) for item in items]
    rows.sort(key=lambda row: (-row["score"], row["title"]))
    counts = {name: 0 for name in _SEVERITY_BASE}
    for row in rows:
        counts[row["level"]] += 1
    top = min((row["level"] for row in rows), key=_severity_rank, default="none")
    return {
        "rows": rows,
        "counts": counts,
        "total": len(rows),
        "top_level": top,
        "top_level_zh": _severity_zh(top),
        "explanation": (
            "风险分受 CVSS 0-10 区间启发，按严重级别与证据线索做本地排序，"
            "不是官方 CVSS 4.0 评分，也不能替代人工安全定级。"
        ),
    }


# ---------------------------------------------------------------------------
# VulnAPI：discover 侦察清单
# ---------------------------------------------------------------------------

def discover_attack_surface(interfaces: Any, base_url: str = "") -> Dict[str, Any]:
    """从接口清单推导「待人工核实」的暴露面候选，不发起任何请求。

    借鉴 VulnAPI ``discover`` 的输出形态：类型 / 路径 / 理由。
    这里只做本地线索匹配（路径、契约关键词、技术指纹），
    每条都标注需要在授权范围内人工确认，绝不代替真实探测。
    """
    normalized = normalize_interfaces(interfaces)
    host = _clip_text(base_url, MAX_PATH_CHARS).strip().rstrip("/")
    if host:
        if not host.startswith(("http://", "https://")):
            raise ValueError("Base URL 需以 http:// 或 https:// 开头")
        authority = host.split("//", 1)[-1].split("/", 1)[0]
        if "@" in authority:
            raise ValueError("Base URL 不允许携带 userinfo（用户名/密码）")
    rows: List[Dict[str, str]] = []
    seen = set()

    def add(path: str, kind: str, reason: str, source: str) -> None:
        if path in seen or len(rows) >= MAX_DISCOVERY_ITEMS:
            return
        seen.add(path)
        rows.append({
            "类型": kind,
            "路径": host + path if host.startswith(("http://", "https://")) else path,
            "理由": reason,
            "线索来源": source,
            "核实状态": "待人工核实",
        })

    blob = " ".join(
        " ".join((item["path"], item["name"], item["description"])) for item in normalized
    ).lower()
    for path, kind, reason in _DISCOVERY_CANDIDATES:
        add(path, kind, reason, "清单模板")

    fingerprints = [label for hint, label in _FINGERPRINT_HINTS if hint in blob]
    unique_fingerprints: List[str] = []
    for label in fingerprints:
        if label not in unique_fingerprints:
            unique_fingerprints.append(label)

    return {
        "rows": rows,
        "fingerprints": unique_fingerprints,
        "interface_count": len(normalized),
        "notes": [
            "本清单只根据接口路径/描述做本地匹配，不会向这些路径发送任何请求。",
            "「待人工核实」表示需要在授权范围内确认是否存在、是否可访问、是否属预期暴露。",
            "技术指纹来自文本线索，不能当作已识别的真实服务版本。",
        ],
    }


# ---------------------------------------------------------------------------
# VulnAPI：密钥安全引用审计
# ---------------------------------------------------------------------------

def _is_secret_reference(value: str) -> bool:
    text = value.strip()
    lower = text.lower()
    if lower.startswith(_SECRET_REF_PREFIXES):
        return True
    if text.startswith(("${", "{{")) and text.endswith(("}", "}}")):
        return True
    return text in ("<fill>", "<your-token>", "<redacted>", "***")


def audit_secret_references(config_text: str) -> Dict[str, Any]:
    """检查配置里的 Token/密钥是否为 env/file/command/oauth2 安全引用。

    借鉴 VulnAPI 配置文件「只引用 secret、不写明文」的纪律：
    逐行扫描 ``key: value`` 或 ``key = value``，命中密钥类字段时判断值是否占位引用。
    """
    raw_text = str(config_text if config_text is not None else "")
    if len(raw_text) > MAX_CONFIG_CHARS:
        raise ValueError(f"配置内容超过 {MAX_CONFIG_CHARS:,} 字符上限")
    text = raw_text
    if not text.strip():
        raise ValueError("配置内容不能为空")
    rows: List[Dict[str, str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        split_at = -1
        for index, char in enumerate(line):
            if char in ":=":
                split_at = index
                break
        if split_at <= 0:
            continue
        key = line[:split_at].strip().strip("-").strip().lower()
        value = line[split_at + 1:].strip().strip('"').strip("'")
        if not any(hint in key for hint in _SECRET_KEY_HINTS):
            continue
        if not value:
            verdict = "空值"
            advice = "请填写 env/file/command/oauth2 引用，不要留空。"
        elif _is_secret_reference(value):
            verdict = "安全引用"
            advice = "保持引用形式，运行时由环境/文件/命令注入，避免写入仓库。"
        else:
            verdict = "疑似明文"
            advice = "改用 env:VAR / file:PATH / command:CMD / oauth2 引用，勿把明文密钥写进配置。"
        rows.append({
            "字段": key,
            "值形态": "引用" if _is_secret_reference(value) else ("空" if not value else "明文"),
            "判定": verdict,
            "建议": advice,
        })
    if not rows:
        rows.append({
            "字段": "（无密钥字段）",
            "值形态": "—",
            "判定": "未发现",
            "建议": "若配置确有凭证，请用 env/file/command/oauth2 引用，不要写明文。",
        })
    plain = sum(1 for row in rows if row["判定"] == "疑似明文")
    return {
        "rows": rows,
        "checked": len([row for row in rows if row["判定"] != "未发现"]),
        "plain_count": plain,
        "safe": plain == 0,
        "explanation": "只做本地文本匹配，不解析 YAML 语义、不读取引用指向的文件或环境变量。",
    }


# ---------------------------------------------------------------------------
# Astra：认证流覆盖
# ---------------------------------------------------------------------------

def plan_auth_flow_coverage(interfaces: Any) -> Dict[str, Any]:
    """检查接口清单对常见认证流的覆盖，给出缺口与复核要点。"""
    normalized = normalize_interfaces(interfaces)
    rows: List[Dict[str, str]] = []
    for flow, hints in _AUTH_FLOW_HINTS.items():
        matched: List[str] = []
        for item in normalized:
            blob = " ".join((item["path"], item["name"], item["description"])).lower()
            if _contains_any(blob, hints):
                matched.append(f"{item['method']} {item['path']}")
        covered = bool(matched)
        rows.append({
            "认证流": flow,
            "状态": "已覆盖" if covered else "待补充",
            "命中接口": "、".join(matched[:5]) if matched else "—",
            "复核要点": _AUTH_FLOW_REVIEW.get(flow, "结合授权场景人工复核该流程的边界。"),
        })
    covered_count = sum(1 for row in rows if row["状态"] == "已覆盖")
    return {
        "rows": rows,
        "covered": covered_count,
        "total": len(rows),
        "gap_count": len(rows) - covered_count,
        "explanation": (
            "只按路径/名称/描述里的关键词判断覆盖，命中不等于实现正确；"
            "认证流是否安全仍需人工测试 Token 过期、注销、并发登录与越权场景。"
        ),
    }


_AUTH_FLOW_REVIEW: Dict[str, str] = {
    "登录": "验证失败锁定、弱口令限制、返回体是否泄露敏感字段。",
    "登出": "验证 Token/Session 是否真正失效，而非仅前端清除。",
    "令牌刷新": "验证刷新令牌过期、轮换与撤销是否生效。",
    "密码找回": "验证验证码时效、是否可被枚举账号、重置链接是否一次性。",
    "注册开通": "验证重复注册、批量注册与默认权限是否最小化。",
    "多因素校验": "验证绕过、重放与备用码单次有效性。",
}


# ---------------------------------------------------------------------------
# Strix：PoC 证据充分性（降误报）
# ---------------------------------------------------------------------------

_PLACEHOLDER_EVIDENCE: Tuple[str, ...] = (
    "（响应未提供可观测值）", "响应未提供可观测值", "n/a", "none", "无", "—", "待补充",
)


def audit_poc_evidence(findings: Any) -> Dict[str, Any]:
    """对已有 findings 做证据充分性体检，标出「可复核」与「需补证」。

    借鉴 Strix「真实 PoC 而非误报」的思路：一条发现若没有可观测证据、
    证据过短或只是占位文案，就不能直接当结论，需要人工补证。
    """
    items = normalize_findings(findings)
    rows: List[Dict[str, str]] = []
    for item in items:
        evidence = item["evidence"].strip()
        problems: List[str] = []
        if not evidence:
            problems.append("证据为空")
        elif evidence.lower() in _PLACEHOLDER_EVIDENCE:
            problems.append("证据是占位文案")
        elif len(evidence) < 8:
            problems.append("证据过短")
        if not item["target"]:
            problems.append("缺少目标定位")
        if not item["recommendation"]:
            problems.append("缺少修复建议")
        row = {
            "标题": item["title"] or "（未命名发现）",
            "级别": item["severity"],
            "证据": evidence[:160] or "—",
            "判定": "需补证" if problems else "可复核",
            "问题": "；".join(problems) if problems else "无",
        }
        rows.append(row)
    need = sum(1 for row in rows if row["判定"] == "需补证")
    return {
        "rows": rows,
        "total": len(rows),
        "reviewable": len(rows) - need,
        "needs_evidence": need,
        "explanation": (
            "证据体检只看已有字段是否足以人工复核，不重新发包验证。"
            "「可复核」不等于漏洞真实存在，仍需按授权流程做 PoC 验证。"
        ),
    }


# ---------------------------------------------------------------------------
# Astra：CI 门禁
# ---------------------------------------------------------------------------

def evaluate_security_gate(findings: Any, policy: Any) -> Dict[str, Any]:
    """把严重级别上限写成 Astra 风格的 CI 门禁，逐条给 Pass/Fail。

    policy 形如 ``{"critical": 0, "high": 1}``，缺省级别不设上限。
    上限必须是 0 ~ MAX_FINDINGS 的整数，非法值直接报错。
    """
    if not isinstance(policy, Mapping):
        raise ValueError("门禁策略必须是键值结构，如 {'critical': 0, 'high': 1}")
    if len(policy) > MAX_GATE_RULES:
        raise ValueError(f"门禁规则最多 {MAX_GATE_RULES} 条")
    items = normalize_findings(findings)
    counts = {name: 0 for name in _SEVERITY_BASE}
    for item in items:
        counts[item["severity"]] += 1

    rows: List[Dict[str, Any]] = []
    for key, raw_limit in policy.items():
        name = str(key).strip().lower()
        if name not in _SEVERITY_BASE:
            raise ValueError(f"未知严重级别 {key!r}，仅支持 critical/high/medium/low/info")
        limit = _bounded_int(raw_limit, f"{name} 上限", 0, MAX_FINDINGS)
        actual = counts[name]
        rows.append({
            "级别": name,
            "级别名": _severity_zh(name),
            "实际": actual,
            "上限": limit,
            "结果": "Pass" if actual <= limit else "Fail",
        })
    failed = [row for row in rows if row["结果"] == "Fail"]
    return {
        "rows": rows,
        "counts": counts,
        "passed": len(rows) - len(failed),
        "failed": len(failed),
        "gate": "Pass" if rows and not failed else ("Fail" if failed else "未设置门禁"),
        "explanation": (
            "门禁只按 findings 的严重级别计数，不重新扫描；"
            "用于 CI 里把「不允许出现critical」「高危不超过N条」写成可判定规则。"
        ),
    }


# ---------------------------------------------------------------------------
# Strix：分阶段渗透计划
# ---------------------------------------------------------------------------

_PENETRATION_STAGES: Tuple[Tuple[str, str, str, str], ...] = (
    (
        "1. 侦察 Recon",
        "被动审计 + 攻击面清单",
        "只读接口文档/契约与已有结果，生成待核实清单",
        "不发包、不解析契约外内容、不访问清单里的路径",
    ),
    (
        "2. 验证 Validate",
        "低风险基线探测 + 证据体检",
        "用 OPTIONS/GET/HEAD 检查配置基线，核对证据是否可复核",
        "仅授权目标、默认拦截内网/元数据地址、不发注入 payload",
    ),
    (
        "3. 复核 Triage",
        "认证流覆盖 + 风险分级 + CI 门禁",
        "补齐认证流缺口，按启发式分排序，判定是否放行",
        "分级不是官方定级，越权/业务流必须人工复核",
    ),
    (
        "4. 回归 Report",
        "回归套件 + 剧本 + 报告导出",
        "把可复核发现沉淀成回归场景，导出 JSON/Markdown/CSV",
        "导出前脱敏凭证，仓库不留明文密钥",
    ),
)


def plan_penetration_stages(interface_count: int = 0, finding_count: int = 0) -> Dict[str, Any]:
    """借鉴 Strix 的多智能体分工，输出本地分阶段测试计划与护栏。

    只生成「谁在哪个阶段做什么、允许与禁止什么」的计划文本，
    不编排真实智能体、不执行攻击动作。
    """
    count = _bounded_int(interface_count, "接口数", 0, MAX_INTERFACES)
    findings = _bounded_int(finding_count, "发现数", 0, MAX_FINDINGS)
    rows = [
        {
            "阶段": stage,
            "对应能力": capability,
            "本阶段动作": action,
            "护栏": guardrail,
        }
        for stage, capability, action, guardrail in _PENETRATION_STAGES
    ]
    return {
        "rows": rows,
        "interface_count": count,
        "finding_count": findings,
        "stage_count": len(rows),
        "explanation": (
            "阶段划分借鉴 Strix 的侦察/利用/验证分工，但本工具只做计划与清单化审计，"
            "不启动 AI 智能体、不执行利用动作；涉及越权与业务流的阶段必须人工完成。"
        ),
    }
