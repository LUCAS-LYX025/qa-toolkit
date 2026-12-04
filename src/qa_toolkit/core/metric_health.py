"""结果型质量健康分（对标 DevPulse 的 outcome KPI + composite health score）。

设计取舍（见 DESIGN.md 第 42 节）：
- 只做「结果型」指标：超时响应率、一级超时占比、受影响人员占比、平均超时倍率。
  不统计提交数/用例数这类「活动量」，避免指标被刷（DevPulse 的 no vanity metrics）。
- 每个 KPI 有 Elite（好）与 Alert（差）两条阈值，归一到 0-100 后加权成综合健康分；
  再按 Elite/Strong/Moderate/Alert 四档分层，和 DevPulse 的健康分体系对齐。
- 跨期偏移检测需要「本次 + 基线」两份快照，只有一份时不判断（对标 run_history
  的 len(trend)<2 护栏），避免单点数据被误读成趋势。
- 纯函数模块：不读写文件、不依赖 Streamlit，便于单测与 CLI 复用。
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence


@dataclass(frozen=True)
class KpiSpec:
    """单个结果型指标。value 为原始值，elite/alert 为好坏阈值。"""

    key: str
    label: str
    unit: str
    value: float
    elite: float
    alert: float
    lower_is_better: bool = True
    weight: float = 1.0


# 四档分层：分数从高到低，code 与 DevPulse 的 Elite/Strong/Moderate/Alert 对齐。
HEALTH_BANDS: Sequence[Dict[str, Any]] = (
    {"code": "Elite", "min": 90, "label": "卓越"},
    {"code": "Strong", "min": 75, "label": "良好"},
    {"code": "Moderate", "min": 60, "label": "关注"},
    {"code": "Alert", "min": 0, "label": "告警"},
)

_BAND_RANK = {band["code"]: len(HEALTH_BANDS) - i for i, band in enumerate(HEALTH_BANDS)}


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if result == result and abs(result) != float("inf") else default


def normalize_kpi(spec: KpiSpec) -> float:
    """把一个 KPI 原始值归一到 0-100：Elite 阈值=100，Alert 阈值(含更差)=0。"""
    value, elite, alert = spec.value, spec.elite, spec.alert
    if elite == alert:
        meets = value <= elite if spec.lower_is_better else value >= elite
        return 100.0 if meets else 0.0
    if spec.lower_is_better:
        if value <= elite:
            return 100.0
        if value >= alert:
            return 0.0
        return 100.0 * (alert - value) / (alert - elite)
    if value >= elite:
        return 100.0
    if value <= alert:
        return 0.0
    return 100.0 * (value - alert) / (elite - alert)


def band_for_score(score: float) -> Dict[str, Any]:
    """按分数落到四档之一，返回 band 字典（含 code/label/min）。"""
    value = _safe_float(score)
    for band in HEALTH_BANDS:
        if value >= band["min"]:
            return dict(band)
    return dict(HEALTH_BANDS[-1])


def build_tracking_kpis(
    summary_rows: Iterable[Any],
    details: Iterable[Any],
) -> List[KpiSpec]:
    """从缺陷绩效汇总行与超时明细构造 4 个结果型 KPI。

    summary_rows 需有 timeout_rate/total_timeout/high_timeout/count 属性，
    details 需有 duration_hours/threshold_hours 属性（duck typing，便于单测）。
    """
    rows = list(summary_rows)
    detail_rows = list(details)
    people = len(rows)
    total_timeout = sum(int(getattr(r, "total_timeout", 0) or 0) for r in rows)
    high_timeout = sum(int(getattr(r, "high_timeout", 0) or 0) for r in rows)
    affected = sum(1 for r in rows if int(getattr(r, "total_timeout", 0) or 0) > 0)

    rate_sum = sum(_safe_float(getattr(r, "timeout_rate", 0.0)) for r in rows)
    timeout_rate = rate_sum / people if people else 0.0
    high_share = (high_timeout / total_timeout * 100.0) if total_timeout else 0.0
    affected_rate = (affected / people * 100.0) if people else 0.0

    ratios = [
        _safe_float(getattr(d, "duration_hours", 0.0)) / _safe_float(getattr(d, "threshold_hours", 0.0), 1.0)
        for d in detail_rows
        if _safe_float(getattr(d, "threshold_hours", 0.0)) > 0
    ]
    overrun = (sum(ratios) / len(ratios)) if ratios else 0.0

    return [
        KpiSpec("timeout_rate", "超时响应率", "%", round(timeout_rate, 2), 10.0, 30.0),
        KpiSpec("high_share", "一级超时占比", "%", round(high_share, 2), 10.0, 30.0),
        KpiSpec("affected_rate", "受影响人员占比", "%", round(affected_rate, 2), 20.0, 60.0),
        KpiSpec("overrun_ratio", "平均超时倍率", "×", round(overrun, 2), 1.2, 2.0),
    ]


def assess_health(kpis: Sequence[KpiSpec], *, generated_at: str = "") -> Dict[str, Any]:
    """把 KPI 列表合成健康分快照：综合分 + 分层 + 每个 KPI 的归一得分。"""
    items: List[Dict[str, Any]] = []
    total_weight = 0.0
    weighted = 0.0
    for spec in kpis:
        normalized = normalize_kpi(spec)
        weight = max(0.0, _safe_float(spec.weight, 1.0))
        items.append({
            **asdict(spec),
            "score": round(normalized, 1),
        })
        weighted += normalized * weight
        total_weight += weight
    score = round(weighted / total_weight, 1) if total_weight > 0 else 0.0
    return {
        "score": score,
        "band": band_for_score(score),
        "kpis": items,
        "generated_at": generated_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def build_tracking_snapshot(
    summary_rows: Iterable[Any],
    details: Iterable[Any],
    *,
    generated_at: str = "",
) -> Dict[str, Any]:
    """从绩效结果直接构造健康分快照（给页面与导出用）。"""
    return assess_health(build_tracking_kpis(summary_rows, details), generated_at=generated_at)


def detect_shift(current: Mapping[str, Any], baseline: Optional[Mapping[str, Any]]) -> List[str]:
    """对比本次快照与基线，返回可读的偏移提示；没有基线返回空列表。"""
    if not baseline:
        return []
    cur_band = str((current.get("band") or {}).get("code") or "")
    prev_band = str((baseline.get("band") or {}).get("code") or "")
    base_score = _safe_float(baseline.get("score"))
    cur_score = _safe_float(current.get("score"))

    shifts: List[str] = []
    if cur_band and prev_band and cur_band in _BAND_RANK and prev_band in _BAND_RANK:
        if _BAND_RANK[cur_band] < _BAND_RANK[prev_band]:
            shifts.append(f"健康分层由 {prev_band} 降至 {cur_band}")
    delta = cur_score - base_score
    if delta <= -10:
        shifts.append(f"综合健康分下降 {abs(round(delta, 1))} 分")

    prev_kpis = {
        str(k.get("key")): _safe_float(k.get("score"))
        for k in (baseline.get("kpis") or []) if isinstance(k, Mapping)
    }
    for k in (current.get("kpis") or []):
        if not isinstance(k, Mapping):
            continue
        key = str(k.get("key") or "")
        if key not in prev_kpis:
            continue
        kpi_delta = _safe_float(k.get("score")) - prev_kpis[key]
        if kpi_delta <= -15:
            label = str(k.get("label") or key)
            shifts.append(f"{label} 单项下降 {abs(round(kpi_delta, 1))} 分")
    return shifts
