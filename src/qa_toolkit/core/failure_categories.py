"""失败自动归类 + 链接模板（对标 Allure 的 Categories 与 allure.link.*.pattern）。

设计取舍（见 DESIGN.md）：
- 归类规则按「first-match」顺序匹配，内置默认规则可被配置覆盖/追加；
- 归类只读 error 文本 + status + status_code，不引入正则回溯风险的复杂模式
  （模式用普通子串 + 少量安全正则，与 script_sandbox 的防 ReDoS 原则一致）；
- 链接模板用 `{}` 占位符（与 Allure 语义一致），只做字符串替换，不解析 URL。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

# 默认归类规则：key 稳定（写入结果/报告），label 用于展示。
# 匹配条件为 AND：status 集合（可选）+ 错误文本子串（可选，大小写不敏感）+ 状态码范围（可选）。
# 顺序即优先级（first-match）：具体特征规则在前，状态兜底桶在后。
DEFAULT_CATEGORY_RULES: List[Dict[str, Any]] = [
    {
        "key": "timeout",
        "label": "连接超时",
        "contains": ["timeout", "timed out", "超时", "read timeout", "connect timeout"],
    },
    {
        "key": "connection",
        "label": "连接/网络错误",
        "contains": [
            "connection", "connect ", "dns", "name or service", "max retries",
            "connection refused", "connection reset", "连接", "网络", "ssl", "certificate",
        ],
    },
    {
        "key": "ssrf_guard",
        "label": "目标地址安全校验",
        "contains": ["目标地址校验失败", "ssrf", "private", "内网"],
    },
    {
        "key": "script_error",
        "label": "脚本执行异常",
        "contains": ["脚本错误", "scriptsandbox", "脚本行数", "脚本校验"],
    },
    {
        "key": "http_5xx",
        "label": "HTTP 5xx 服务端错误",
        "status_code": [500, 599],
    },
    {
        "key": "http_4xx",
        "label": "HTTP 4xx 客户端错误",
        "status_code": [400, 499],
    },
    {
        "key": "assertion",
        "label": "断言失败（产品缺陷）",
        "status": ["failed"],
    },
    {
        "key": "broken",
        "label": "环境/测试自身异常",
        "status": ["error"],
    },
    {
        "key": "other",
        "label": "其他失败",
    },
]

def normalize_category_rules(raw: Any) -> List[Dict[str, Any]]:
    """把配置里的规则归一化；非法项跳过，至少保留默认末尾兜底桶。"""
    rules: List[Dict[str, Any]] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "").strip()
            label = str(item.get("label") or key or "").strip()
            if not key:
                continue
            entry: Dict[str, Any] = {"key": key, "label": label or key}
            status = item.get("status")
            if isinstance(status, list):
                entry["status"] = [str(s).lower() for s in status if str(s).strip()]
            contains = item.get("contains")
            if isinstance(contains, list):
                entry["contains"] = [str(c).lower() for c in contains if str(c).strip()]
            code_range = item.get("status_code")
            if isinstance(code_range, list) and len(code_range) == 2:
                try:
                    entry["status_code"] = [int(code_range[0]), int(code_range[1])]
                except (TypeError, ValueError):
                    pass
            rules.append(entry)
    # 兜底：没有任何规则时用内置默认
    if not rules:
        return [dict(rule) for rule in DEFAULT_CATEGORY_RULES]
    if not any(rule.get("key") == "other" for rule in rules):
        rules.append({"key": "other", "label": "其他失败"})
    return rules


def _match_rule(rule: Dict[str, Any], detail: Dict[str, Any], error_l: str) -> bool:
    status = str(detail.get("status") or "").lower()
    if "status" in rule and rule["status"]:
        if status not in rule["status"]:
            return False
    if "status_code" in rule and rule["status_code"]:
        try:
            code = int(detail.get("status_code") or 0)
        except (TypeError, ValueError):
            code = 0
        low, high = rule["status_code"]
        if not (low <= code <= high):
            return False
    if "contains" in rule and rule["contains"]:
        if not any(token in error_l for token in rule["contains"]):
            return False
    # 无任何条件的规则（如 other）作为兜底匹配
    if not any(k in rule for k in ("status", "status_code", "contains")):
        return True
    return "status" in rule or "status_code" in rule or "contains" in rule


def categorize_failure(detail: Dict[str, Any], rules: Optional[List[Dict[str, Any]]] = None) -> Dict[str, str]:
    """给单条用例结果归类，返回 {"category_key", "category"}。"""
    status = str(detail.get("status") or "").lower()
    if status == "passed":
        return {"category_key": "", "category": ""}

    active_rules = rules if rules else [dict(rule) for rule in DEFAULT_CATEGORY_RULES]
    error_l = str(detail.get("error") or "").lower()
    for rule in active_rules:
        if _match_rule(rule, detail, error_l):
            return {
                "category_key": str(rule.get("key") or "other"),
                "category": str(rule.get("label") or rule.get("key") or "其他失败"),
            }
    return {"category_key": "other", "category": "其他失败"}


def apply_categories(details: List[Dict[str, Any]], rules: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """就地给每条结果补 category / category_key 字段，返回原列表。"""
    active_rules = rules if rules else None
    for detail in details or []:
        if not isinstance(detail, dict):
            continue
        info = categorize_failure(detail, active_rules)
        detail["category_key"] = info["category_key"]
        detail["category"] = info["category"]
    return details or []


def group_failures_by_category(details: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """把失败/错误用例按归类分组，返回 [{key, label, count, items}]，按数量降序。"""
    buckets: Dict[str, Dict[str, Any]] = {}
    for detail in details or []:
        if not isinstance(detail, dict):
            continue
        if str(detail.get("status") or "").lower() == "passed":
            continue
        key = str(detail.get("category_key") or "other")
        label = str(detail.get("category") or "其他失败")
        bucket = buckets.setdefault(key, {"key": key, "label": label, "items": []})
        bucket["items"].append(detail)
    groups = []
    for bucket in buckets.values():
        bucket["count"] = len(bucket["items"])
        groups.append(bucket)
    groups.sort(key=lambda g: (-g["count"], g["key"]))
    return groups


def build_link(url_pattern: str, identifier: Any) -> str:
    """按模板把单号渲染成 URL；模板为空或单号为空时返回空串。"""
    pattern = str(url_pattern or "").strip()
    ident = str(identifier or "").strip()
    if not pattern or not ident:
        return ""
    if "{}" not in pattern:
        return ""
    return pattern.replace("{}", ident, 1)


def resolve_case_links(detail: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
    """给用例结果补 issue_url / tms_url（来自单号 + 模板）。"""
    config = config or {}
    issue_pattern = str(config.get("issue_url_pattern") or "").strip()
    tms_pattern = str(config.get("tms_url_pattern") or "").strip()
    issue = detail.get("issue") or detail.get("issue_id") or ""
    tms = detail.get("tms") or detail.get("tms_id") or ""
    return {
        "issue_url": build_link(issue_pattern, issue),
        "tms_url": build_link(tms_pattern, tms),
    }
