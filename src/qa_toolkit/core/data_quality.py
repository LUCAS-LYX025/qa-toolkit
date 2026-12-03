"""造数据修饰符与质量体检。

借鉴 Faker 的 unique()/optional()/valid() 与 SDV 的「生成→评估」闭环，
但保持纯 Python、零新增依赖。设计原则：

- 修饰符是声明式配置（dict），不接收任意 callable，避免执行任意代码；
- valid 只支持白名单校验器，regex 用受限长度防止 ReDoS；
- 质量评估是启发式统计，不承诺统计学严谨，只给 QA 一个「够不够用」的信号。
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

# 单个 regex 上限，防止灾难性回溯
_MAX_PATTERN_LEN = 128

_MODIFIER_KEYS = ("unique", "optional", "valid")


class ModifierOverflowError(ValueError):
    """候选池耗尽仍无法满足 unique/valid 约束。"""


def _matches_regex(value: str, pattern: str) -> bool:
    if len(pattern) > _MAX_PATTERN_LEN:
        raise ValueError(f"正则过长（上限 {_MAX_PATTERN_LEN} 字符）")
    return re.search(pattern, value) is not None


# 白名单校验器：名字 -> (判定函数, 参数个数)
_VALIDATORS: Dict[str, Callable[[str, Any], bool]] = {
    "startswith": lambda v, p: v.startswith(str(p)),
    "endswith": lambda v, p: v.endswith(str(p)),
    "contains": lambda v, p: str(p) in v,
    "regex": lambda v, p: _matches_regex(v, str(p)),
    "min_length": lambda v, p: len(v) >= int(p),
    "max_length": lambda v, p: len(v) <= int(p),
    "numeric": lambda v, p: v.isdigit(),
    "nonempty": lambda v, p: bool(v.strip()),
}


def normalize_modifiers(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """校验并归一化修饰符配置，拒绝未知键与非法参数。"""
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise TypeError("修饰符必须是字典")

    unknown = set(raw) - set(_MODIFIER_KEYS)
    if unknown:
        raise ValueError(f"不支持的修饰符: {sorted(unknown)}")

    result: Dict[str, Any] = {}
    if raw.get("unique"):
        if not isinstance(raw["unique"], bool):
            raise TypeError("unique 必须是布尔值")
        result["unique"] = True

    if "optional" in raw:
        opt = raw["optional"]
        if not isinstance(opt, dict):
            raise TypeError("optional 必须是 {weight, default} 字典")
        weight = opt.get("weight", 0.5)
        if not isinstance(weight, (int, float)) or not 0 <= weight <= 1:
            raise ValueError("optional.weight 必须在 0~1 之间")
        result["optional"] = {"weight": float(weight), "default": opt.get("default", "")}

    if "valid" in raw:
        valid = raw["valid"]
        if isinstance(valid, str):
            valid = {"rule": "nonempty", "value": ""}
        if not isinstance(valid, dict):
            raise TypeError("valid 必须是 {rule, value} 字典")
        rule = valid.get("rule", "nonempty")
        if rule not in _VALIDATORS:
            raise ValueError(f"不支持的 valid 规则: {rule}，可用: {sorted(_VALIDATORS)}")
        value = valid.get("value", "")
        if rule == "regex" and len(str(value)) > _MAX_PATTERN_LEN:
            raise ValueError(f"正则过长（上限 {_MAX_PATTERN_LEN} 字符）")
        result["valid"] = {"rule": rule, "value": value}

    return result


def _passes_valid(value: str, rule: Dict[str, Any]) -> bool:
    try:
        return _VALIDATORS[rule["rule"]](value, rule.get("value", ""))
    except (TypeError, ValueError):
        return False


def apply_modifiers(
    candidates: Sequence[str],
    modifiers: Optional[Dict[str, Any]],
    *,
    count: int,
    max_attempts: Optional[int] = None,
) -> List[str]:
    """对候选值应用修饰符并返回恰好 count 条。

    候选池是「超采样」的结果——unique/valid 会消耗候选，所以调用方应
    传入多于 count 的候选。耗尽时抛 ModifierOverflowError 而不是静默少给。
    """
    mods = normalize_modifiers(modifiers)
    if not mods:
        return [str(v) for v in candidates[:count]]

    pool = [str(v) for v in candidates]
    limit = max_attempts or max(len(pool) * 2, count * 10)
    valid_rule = mods.get("valid")
    unique = mods.get("unique", False)
    optional = mods.get("optional")

    picked: List[str] = []
    seen = set()
    attempts = 0

    for value in pool:
        if len(picked) >= count:
            break
        attempts += 1
        if attempts > limit:
            break
        if valid_rule and not _passes_valid(value, valid_rule):
            continue
        if unique:
            if value in seen:
                continue
            seen.add(value)
        picked.append(value)

    if len(picked) < count:
        raise ModifierOverflowError(
            f"候选池耗尽：需要 {count} 条满足条件的数据，只找到 {len(picked)} 条；"
            "请放宽约束或增大生成数量"
        )

    if optional:
        # optional 用确定性采样（按索引奇偶混合权重），避免破坏 seed 可复现性
        weight = optional["weight"]
        default = optional["default"]
        if weight > 0:
            step = 1 / weight if weight < 1 else 1
            picked = [
                default if (idx % step) < 1 else value
                for idx, value in enumerate(picked)
            ]

    return picked


def assess_quality(values: Iterable[Any]) -> Dict[str, Any]:
    """对一批生成数据做轻量体检，返回可 JSON 序列化的报告。

    指标解释：
    - uniqueness：唯一值占比（1.0 表示无重复）
    - empty_ratio：空字符串/None 占比
    - avg_length / length_range：长度分布
    - top_values：出现次数最多的 3 个值（帮用户 spotting 卡住的随机源）
    - score：0~100 的启发式综合分，权重 uniqueness 0.7 / empty 0.3
    """
    items = ["" if v is None else str(v) for v in values]
    total = len(items)
    if total == 0:
        return {
            "count": 0,
            "uniqueness": 0.0,
            "empty_ratio": 0.0,
            "avg_length": 0.0,
            "length_range": [0, 0],
            "top_values": [],
            "score": 0.0,
            "verdict": "空数据集",
        }

    counts = Counter(items)
    empty = sum(1 for v in items if not v.strip())
    lengths = [len(v) for v in items]
    uniqueness = len(counts) / total
    empty_ratio = empty / total
    score = round((uniqueness * 0.7 + (1 - empty_ratio) * 0.3) * 100, 1)

    if score >= 90:
        verdict = "良好：多样性充足，无明显空值"
    elif score >= 70:
        verdict = "可用：存在少量重复或空值，按测试目标决定是否接受"
    else:
        verdict = "需关注：重复率高或空值多，检查约束配置或随机种子"

    return {
        "count": total,
        "unique_count": len(counts),
        "uniqueness": round(uniqueness, 4),
        "empty_ratio": round(empty_ratio, 4),
        "avg_length": round(sum(lengths) / total, 1),
        "length_range": [min(lengths), max(lengths)],
        "top_values": [{"value": v, "count": c} for v, c in counts.most_common(3)],
        "score": score,
        "verdict": verdict,
    }
