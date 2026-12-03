"""生成结果的轻量质量体检（借鉴 qodo-cover 的“生成—校验—留痕”闭环）。

这里不采集代码覆盖率，也不在 CI 调真实模型；只做本地、确定性的静态体检：
必填字段、重复用例、优先级/类型分布和唯一值占比，并产出可审计的尝试记录。
"""

from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from typing import Any, Dict, List

REQUIRED_FIELDS = ("用例ID", "用例名称", "前置条件", "测试步骤", "预期结果", "优先级")
MAX_FINGERPRINTS = 200


def assess_cases(cases: Any, target_count: int = 0) -> Dict[str, Any]:
    """对归一化后的用例做确定性体检，返回可展示/可导出的字典。"""
    normalized: List[Dict[str, Any]] = [
        item if isinstance(item, dict) else {} for item in (cases or [])
    ]
    total = len(normalized)

    missing_fields: List[Dict[str, Any]] = []
    for index, case in enumerate(normalized, start=1):
        missing = [field for field in REQUIRED_FIELDS if not str(case.get(field, "")).strip()]
        if missing:
            missing_fields.append({"index": index, "fields": missing})

    id_counter = Counter(str(case.get("用例ID", "")).strip() for case in normalized if str(case.get("用例ID", "")).strip())
    name_counter = Counter(str(case.get("用例名称", "")).strip() for case in normalized if str(case.get("用例名称", "")).strip())
    duplicate_ids = [key for key, count in id_counter.items() if count > 1]
    duplicate_names = [key for key, count in name_counter.items() if count > 1]

    priority_counts = dict(Counter(
        str(case.get("优先级", "")).strip() or "未标注" for case in normalized
    ))
    type_counts = dict(Counter(
        str(case.get("测试类型", "")).strip() or "未标注" for case in normalized
    ))

    signatures = [
        json.dumps(case, sort_keys=True, ensure_ascii=False, default=str) for case in normalized
    ]
    unique_count = len(set(signatures))
    unique_ratio = round(unique_count / total, 4) if total else 0.0

    issues: List[str] = []
    if missing_fields:
        issues.append(f"{len(missing_fields)} 条用例存在必填字段缺失")
    if duplicate_ids:
        issues.append(f"用例ID重复 {len(duplicate_ids)} 组")
    if duplicate_names:
        issues.append(f"用例名称重复 {len(duplicate_names)} 组")
    if unique_ratio < 1:
        issues.append("存在完全重复用例")
    if target_count and total and abs(total - target_count) > max(2, target_count * 0.5):
        issues.append(f"生成数量 {total} 与目标 {target_count} 偏离较大")

    score = 100
    score -= len(missing_fields) * 8
    score -= len(duplicate_ids) * 10
    score -= len(duplicate_names) * 6
    score -= int((1 - unique_ratio) * 30)
    if target_count and total and abs(total - target_count) > target_count:
        score -= 10
    score = max(0, min(100, score))

    return {
        "total": total,
        "target_count": int(target_count or 0),
        "unique_ratio": unique_ratio,
        "missing_fields": missing_fields,
        "duplicate_ids": duplicate_ids,
        "duplicate_names": duplicate_names,
        "priority_distribution": priority_counts,
        "type_distribution": type_counts,
        "issues": issues,
        "score": score,
    }


def _fingerprint(case: Dict[str, Any]) -> str:
    payload = json.dumps(case, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def build_attempt_log(
    cases: Any,
    *,
    status: str = "success",
    reason: str = "",
    target_count: int = 0,
    config: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """构造一次生成尝试的审计记录；config 由调用方负责脱敏。"""
    normalized = [item if isinstance(item, dict) else {} for item in (cases or [])]
    return {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "status": status,
        "reason": reason,
        "quality": assess_cases(normalized, target_count),
        "case_fingerprints": [_fingerprint(case) for case in normalized[:MAX_FINGERPRINTS]],
        "config": dict(config or {}),
    }
