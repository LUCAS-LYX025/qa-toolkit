"""需求-用例追踪矩阵 + 需求变更增量更新（AI Diff）。

两项能力共用一个思路：**本地确定性算法打底，AI 作为可选增强**。
- 追踪矩阵：从需求文本提取条目 → 与用例建立双向映射 → 算覆盖/缺口 → 缺口补用例
- 变更 Diff：对比新旧需求条目 → 识别 added/modified/removed → 标注受影响用例

没有 api_config 时全部走本地规则（离线可用、可单测）；提供 api_config 时调用
LLM 做语义级提取/映射（失败自动降级到本地结果）。AI 调用统一走 llm_client。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Dict, Iterable, List, Optional, Tuple

from qa_toolkit.config import prompt_registry
from qa_toolkit.tools import llm_client

EXTRACT_NAMESPACE = "requirement_extraction"
DIFF_NAMESPACE = "requirement_diff"

# 本地条目识别关键词（与 test_case_generator.analyze_requirement 同源语义）
_FEATURE_KEYWORDS = ("支持", "可以", "能够", "提供", "允许", "实现", "展示", "导出", "登录", "注册", "查询", "提交", "删除", "编辑")
_RULE_KEYWORDS = ("必须", "需要", "仅", "不能超过", "至少", "长度", "格式", "唯一", "权限", "校验", "限制", "禁止")
_ROLE_KEYWORDS = ("管理员", "用户", "访客", "游客", "角色", "普通用户", "超级管理员")

_CASE_ID_KEYS = ("用例ID", "Case ID", "case_id", "id")
_CASE_NAME_KEYS = ("用例名称", "Case Name", "name", "test_name")


@dataclass(frozen=True)
class RequirementItem:
    req_id: str
    text: str
    source: str = ""       # 原文行号/段落标签
    type: str = "功能点"   # 功能点 / 业务规则 / 角色
    priority_hint: str = "中"


@dataclass(frozen=True)
class TraceLink:
    req_id: str
    case_id: str
    confidence: float = 0.0
    evidence: str = ""


@dataclass(frozen=True)
class TraceMatrixReport:
    items: Tuple[RequirementItem, ...]
    cases: Tuple[Dict[str, Any], ...]
    links: Tuple[TraceLink, ...]
    uncovered_req_ids: Tuple[str, ...]
    uncovered_case_ids: Tuple[str, ...]
    coverage_rate: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "items": [vars(i) for i in self.items],
            "cases": list(self.cases),
            "links": [vars(l) for l in self.links],
            "uncovered_req_ids": list(self.uncovered_req_ids),
            "uncovered_case_ids": list(self.uncovered_case_ids),
            "stats": {
                "requirements": len(self.items),
                "cases": len(self.cases),
                "covered": len(self.items) - len(self.uncovered_req_ids),
                "uncovered": len(self.uncovered_req_ids),
                "coverage_rate": round(self.coverage_rate, 4),
            },
        }


@dataclass(frozen=True)
class RequirementChange:
    req_id: str
    change_type: str  # added / modified / removed / unchanged
    old_text: str = ""
    new_text: str = ""
    similarity: float = 0.0
    impacted_case_ids: Tuple[str, ...] = ()
    suggestion: str = ""


@dataclass(frozen=True)
class DiffReport:
    changes: Tuple[RequirementChange, ...]
    old_count: int = 0
    new_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "changes": [vars(c) for c in self.changes],
            "stats": {
                "old_count": self.old_count,
                "new_count": self.new_count,
                "added": sum(1 for c in self.changes if c.change_type == "added"),
                "modified": sum(1 for c in self.changes if c.change_type == "modified"),
                "removed": sum(1 for c in self.changes if c.change_type == "removed"),
                "unchanged": sum(1 for c in self.changes if c.change_type == "unchanged"),
            },
        }


# ---------------------------------------------------------------------------
# 本地：需求条目提取
# ---------------------------------------------------------------------------
def _classify(text: str) -> Tuple[str, str]:
    if any(k in text for k in _ROLE_KEYWORDS):
        return "角色", "高"
    if any(k in text for k in _RULE_KEYWORDS):
        return "业务规则", "高"
    if any(k in text for k in _FEATURE_KEYWORDS):
        return "功能点", "中"
    return "功能点", "低"


def extract_requirements_local(requirement_text: str) -> List[RequirementItem]:
    """按行/序号切分需求文本，本地识别条目类型（无需 AI）。"""
    text = (requirement_text or "").replace("\r\n", "\n").replace("\r", "\n")
    raw_lines: List[str] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        # 去掉常见列表符号与序号：1. / 1) / - / • / （1）
        cleaned = re.sub(r"^(?:\d+[.、)]|[-\u2022\u00b7]|（\d+）|\(\d+\))\s*", "", stripped).strip()
        if len(cleaned) >= 4:
            raw_lines.append(cleaned)

    items: List[RequirementItem] = []
    for index, line in enumerate(raw_lines, 1):
        item_type, priority = _classify(line)
        items.append(RequirementItem(
            req_id=f"R{index:03d}", text=line, source=f"line:{index}",
            type=item_type, priority_hint=priority,
        ))
    return items


def extract_requirements(text: str, platform: str = "", api_config: Optional[Dict] = None) -> List[RequirementItem]:
    """提取需求条目：本地规则打底，有 api_config 时尝试 AI 语义提取。"""
    local = extract_requirements_local(text)
    if not api_config or not platform:
        return local
    try:
        prompt = prompt_registry.render(
            EXTRACT_NAMESPACE, "zh",
            requirement=text,
            examples="\n".join(f"- R{i+1:03d}: {item.text}" for i, item in enumerate(local[:3])) or "- （无）",
        )
        rows = llm_client.call_llm_json(prompt, platform, api_config)
        ai_items = [
            RequirementItem(
                req_id=str(r.get("req_id") or f"R{i+1:03d}"),
                text=str(r.get("text") or "").strip(),
                source="ai",
                type=str(r.get("type") or "功能点"),
                priority_hint=str(r.get("priority_hint") or "中"),
            )
            for i, r in enumerate(rows) if str(r.get("text") or "").strip()
        ]
        return ai_items or local
    except Exception:
        return local


# ---------------------------------------------------------------------------
# 本地：双向映射 + 覆盖计算
# ---------------------------------------------------------------------------
def _case_id(case: Dict[str, Any], index: int) -> str:
    for key in _CASE_ID_KEYS:
        if case.get(key):
            return str(case[key])
    return f"C{index:03d}"


def _case_name(case: Dict[str, Any]) -> str:
    for key in _CASE_NAME_KEYS:
        if case.get(key):
            return str(case[key])
    return ""


def _tokens(text: str) -> set:
    """中英文混合分词：中文按 2-gram，英文按单词。"""
    s = str(text or "").lower()
    words = set(re.findall(r"[a-z0-9_]{2,}", s))
    zh = re.sub(r"[^一-鿿]", "", s)
    grams = {zh[i:i+2] for i in range(len(zh) - 1)}
    return words | grams


def build_trace_matrix_local(
    items: Iterable[RequirementItem],
    cases: Iterable[Dict[str, Any]],
    threshold: float = 0.12,
) -> TraceMatrixReport:
    """本地关键词映射：需求条目与用例按 token 交集算置信度，取最高者建立链接。"""
    item_list = list(items)
    case_list = [c for c in cases if isinstance(c, dict)]
    case_tokens = [_tokens(_case_name(c) + " " + " ".join(str(v) for v in c.values() if isinstance(v, str))) for c in case_list]

    links: List[TraceLink] = []
    covered_cases = set()
    for item in item_list:
        req_tokens = _tokens(item.text)
        if not req_tokens:
            continue
        best_index, best_score = -1, 0.0
        for i, tokens in enumerate(case_tokens):
            if not tokens:
                continue
            score = len(req_tokens & tokens) / len(req_tokens | tokens)
            if score > best_score:
                best_index, best_score = i, score
        if best_index >= 0 and best_score >= threshold:
            case_id = _case_id(case_list[best_index], best_index)
            links.append(TraceLink(item.req_id, case_id, round(best_score, 3), "关键词匹配"))
            covered_cases.add(case_id)

    covered_reqs = {l.req_id for l in links}
    uncovered_req_ids = tuple(i.req_id for i in item_list if i.req_id not in covered_reqs)
    uncovered_case_ids = tuple(
        _case_id(c, i) for i, c in enumerate(case_list) if _case_id(c, i) not in covered_cases
    )
    coverage_rate = (len(item_list) - len(uncovered_req_ids)) / len(item_list) if item_list else 0.0
    return TraceMatrixReport(
        tuple(item_list), tuple(case_list), tuple(links),
        uncovered_req_ids, uncovered_case_ids, coverage_rate,
    )


def build_trace_matrix(
    requirement_text: str,
    cases: Iterable[Dict[str, Any]],
    platform: str = "",
    api_config: Optional[Dict] = None,
) -> TraceMatrixReport:
    """构建追踪矩阵：本地映射打底；提供 AI 时让其补充语义映射。"""
    items = extract_requirements(requirement_text, platform, api_config)
    report = build_trace_matrix_local(items, cases)
    if not api_config or not platform:
        return report
    try:
        case_list = list(cases)
        prompt = prompt_registry.render(
            DIFF_NAMESPACE, "map",
            requirements="\n".join(f"{i.req_id}: {i.text}" for i in items),
            cases="\n".join(
                f"{_case_id(c, i)}: {_case_name(c)}" for i, c in enumerate(case_list)
            ),
        )
        rows = llm_client.call_llm_json(prompt, platform, api_config)
        ai_links: List[TraceLink] = []
        # #544: AI 可能返回幻觉/格式错误的 case_id，必须与实际用例 ID 集合求交集，
        # 否则幽灵链接会虚增覆盖率、并把真实漏测用例从清单中掩盖。
        valid_req_ids = {i.req_id for i in items}
        valid_case_ids = {_case_id(c, i) for i, c in enumerate(case_list)}
        for r in rows:
            req_id = str(r.get("req_id") or "")
            case_ids = r.get("case_ids") or ([r["case_id"]] if r.get("case_id") else [])
            for cid in case_ids:
                cid = str(cid)
                if req_id in valid_req_ids and cid in valid_case_ids:
                    ai_links.append(TraceLink(req_id, cid, 0.9, "AI 语义映射"))
        if ai_links:
            merged = list(report.links) + ai_links
            covered_reqs = {l.req_id for l in merged}
            uncovered = tuple(i.req_id for i in items if i.req_id not in covered_reqs)
            covered_case_ids = {l.case_id for l in merged}
            uncovered_cases = tuple(
                cid for cid in valid_case_ids if cid not in covered_case_ids
            )
            rate = (len(items) - len(uncovered)) / len(items) if items else 0.0
            return TraceMatrixReport(
                report.items, report.cases, tuple(merged), uncovered,
                uncovered_cases, rate,
            )
    except Exception:
        pass
    return report


# ---------------------------------------------------------------------------
# 需求变更 Diff（本地 SequenceMatcher 打底 + AI 语义标注）
# ---------------------------------------------------------------------------
def diff_requirements_local(
    old_items: Iterable[RequirementItem],
    new_items: Iterable[RequirementItem],
    similarity_threshold: float = 0.55,
) -> DiffReport:
    """按文本相似度对齐新旧条目，识别 added/modified/removed/unchanged。"""
    old_list = list(old_items)
    new_list = list(new_items)
    old_texts = [i.text for i in old_list]
    new_texts = [i.text for i in new_list]
    matcher = SequenceMatcher(None, old_texts, new_texts, autojunk=False)
    changes: List[RequirementChange] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                changes.append(RequirementChange(
                    old_list[i1 + k].req_id, "unchanged",
                    old_texts[i1 + k], new_texts[j1 + k], 1.0,
                ))
        elif tag == "replace":
            # 按相似度一一配对，剩下的分别记为 removed / added
            oi, nj = list(range(i1, i2)), list(range(j1, j2))
            while oi and nj:
                best = max(
                    ((SequenceMatcher(None, old_texts[a], new_texts[b]).ratio(), a, b)
                     for a in oi for b in nj),
                    default=(0.0, -1, -1),
                )
                sim, a, b = best
                if sim >= similarity_threshold:
                    changes.append(RequirementChange(
                        new_list[b].req_id, "modified", old_texts[a], new_texts[b], round(sim, 3),
                        suggestion="需求文案有调整，请复核对应用例",
                    ))
                    oi.remove(a); nj.remove(b)
                else:
                    break
            for a in oi:
                changes.append(RequirementChange(old_list[a].req_id, "removed", old_texts[a], ""))
            for b in nj:
                changes.append(RequirementChange(new_list[b].req_id, "added", "", new_texts[b],
                                                 suggestion="新增需求，建议补充用例"))
        elif tag == "delete":
            for a in range(i1, i2):
                changes.append(RequirementChange(old_list[a].req_id, "removed", old_texts[a], ""))
        elif tag == "insert":
            for b in range(j1, j2):
                changes.append(RequirementChange(new_list[b].req_id, "added", "", new_texts[b],
                                                 suggestion="新增需求，建议补充用例"))

    return DiffReport(tuple(changes), len(old_list), len(new_list))


def diff_requirements(
    old_text: str,
    new_text: str,
    platform: str = "",
    api_config: Optional[Dict] = None,
    matrix: Optional[TraceMatrixReport] = None,
) -> DiffReport:
    """需求变更分析：本地 diff 打底；有 AI 时补充语义说明与受影响用例标注。"""
    old_items = extract_requirements_local(old_text)
    new_items = extract_requirements_local(new_text)
    report = diff_requirements_local(old_items, new_items)

    # 用追踪矩阵标注受影响用例（changed 条目 → 已关联用例）
    if matrix and matrix.links:
        links_by_req: Dict[str, List[str]] = {}
        for link in matrix.links:
            links_by_req.setdefault(link.req_id, []).append(link.case_id)
        enriched = []
        for change in report.changes:
            impacted = tuple(links_by_req.get(change.req_id, ()))
            if impacted and change.change_type != "unchanged":
                enriched.append(RequirementChange(
                    change.req_id, change.change_type, change.old_text, change.new_text,
                    change.similarity, impacted,
                    change.suggestion or "需求变更，请复核关联用例",
                ))
            else:
                enriched.append(change)
        report = DiffReport(tuple(enriched), report.old_count, report.new_count)

    if not api_config or not platform:
        return report
    try:
        prompt = prompt_registry.render(
            DIFF_NAMESPACE, "zh",
            old_requirements="\n".join(f"{i.req_id}: {i.text}" for i in old_items),
            new_requirements="\n".join(f"{i.req_id}: {i.text}" for i in new_items),
            local_diff="\n".join(f"{c.req_id}: {c.change_type}" for c in report.changes),
        )
        rows = llm_client.call_llm_json(prompt, platform, api_config)
        suggestions = {str(r.get("req_id")): str(r.get("suggestion") or "") for r in rows}
        if suggestions:
            final = []
            for c in report.changes:
                note = suggestions.get(c.req_id) or c.suggestion
                final.append(RequirementChange(
                    c.req_id, c.change_type, c.old_text, c.new_text,
                    c.similarity, c.impacted_case_ids, note,
                ))
            return DiffReport(tuple(final), report.old_count, report.new_count)
    except Exception:
        pass
    return report
