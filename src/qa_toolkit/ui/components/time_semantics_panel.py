"""时间处理工具 · 语义时间面板。

对标 dayjs / Joda-Time / date-fns 的语义层能力，作为「高级能力」下的子标签。
所有计算都走 DateTimeUtils 的薄封装，最终落到 datetime_parity 纯函数。
"""

from __future__ import annotations

import datetime
from typing import Any, Dict

import pandas as pd
import streamlit as st

from qa_toolkit.core.datetime_registry import get_timezones
from qa_toolkit.ui.components.action_controls import primary_action_button
from qa_toolkit.ui.components.status_feedback import (
    render_error_feedback,
    render_info_feedback,
    render_success_feedback,
)
from qa_toolkit.utils.datetime_parity import format_period, to_iso_period
from qa_toolkit.utils.datetime_tools import DateTimeUtils


DEFAULT_STATE: Dict[str, Any] = {
    "time_sem_target_date": datetime.date.today(),
    "time_sem_target_time": datetime.time(9, 0),
    "time_sem_base_date": datetime.date.today(),
    "time_sem_base_time": datetime.time(9, 0),
    "time_sem_locale": "中文",
    "time_sem_relative_result": None,
    "time_sem_period_start": datetime.date.today(),
    "time_sem_period_start_time": datetime.time(9, 0),
    "time_sem_period_end": datetime.date.today(),
    "time_sem_period_end_time": datetime.time(18, 0),
    "time_sem_period_result": None,
    "time_sem_strict_text": "2026-04-06 09:30:00",
    "time_sem_strict_format": "%Y-%m-%d %H:%M:%S",
    "time_sem_strict_tz": "北京",
    "time_sem_strict_result": None,
    "time_sem_interval_start": datetime.date.today(),
    "time_sem_interval_end": datetime.date.today() + datetime.timedelta(days=7),
    "time_sem_interval_value": datetime.date.today(),
    "time_sem_interval_step": 1,
    "time_sem_interval_result": None,
    "time_sem_iso_date": datetime.date.today(),
    "time_sem_advanced_pattern": "YYYY-MM-DD HH:mm:ss [Q]Q dddd",
    "time_sem_advanced_result": None,
}


def _ensure_defaults() -> None:
    for key, value in DEFAULT_STATE.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _signature(*parts: Any) -> str:
    return "|".join(str(part) for part in parts)


def _locale_code(label: str) -> str:
    return "en" if label == "English" else "zh"


def _stale_notice() -> None:
    render_info_feedback("输入已变更，请重新点击计算按钮。", title="结果已过期")


def _render_relative_time() -> None:
    st.markdown("#### 相对时间")
    st.caption("把两个时间的差说成人话，例如“3 天前 / in 2 hours”。对标 dayjs relativeTime 与 date-fns formatDistance。")
    cols = st.columns([1, 1, 1])
    with cols[0]:
        target_date = st.date_input("目标日期", key="time_sem_target_date")
        target_time = st.time_input("目标时间", key="time_sem_target_time")
    with cols[1]:
        base_date = st.date_input("基准日期", key="time_sem_base_date")
        base_time = st.time_input("基准时间", key="time_sem_base_time")
    with cols[2]:
        st.selectbox("输出语言", ["中文", "English"], key="time_sem_locale")
        st.caption("月份与年份按 30/365 天近似，中文结果带“约”。")

    sig = _signature(target_date, target_time, base_date, base_time, st.session_state["time_sem_locale"])
    if primary_action_button("计算相对时间", key="time_sem_run_relative"):
        try:
            target = datetime.datetime.combine(target_date, target_time)
            base = datetime.datetime.combine(base_date, base_time)
            text = DateTimeUtils.humanize_relative_time(
                target, base, locale=_locale_code(st.session_state["time_sem_locale"]))
            st.session_state["time_sem_relative_result"] = {"sig": sig, "text": text}
        except Exception as exc:
            st.session_state["time_sem_relative_result"] = None
            render_error_feedback(f"相对时间计算失败: {exc}")

    result = st.session_state.get("time_sem_relative_result")
    if result and result.get("sig") != sig:
        _stale_notice()
    elif result:
        render_success_feedback(result["text"], title="相对时间")


def _render_period() -> None:
    st.markdown("#### 日历期与精确时长")
    st.caption("Joda-Time 把 Period（日历字段）与 Duration（精确秒）分开：1 个月不是固定 30 天。")
    cols = st.columns(2)
    with cols[0]:
        start_date = st.date_input("起始日期", key="time_sem_period_start")
        start_time = st.time_input("起始时间", key="time_sem_period_start_time")
    with cols[1]:
        end_date = st.date_input("结束日期", key="time_sem_period_end")
        end_time = st.time_input("结束时间", key="time_sem_period_end_time")

    sig = _signature(start_date, start_time, end_date, end_time)
    if primary_action_button("分解日历期", key="time_sem_run_period"):
        try:
            start = datetime.datetime.combine(start_date, start_time)
            end = datetime.datetime.combine(end_date, end_time)
            period = DateTimeUtils.describe_period(start, end)
            st.session_state["time_sem_period_result"] = {
                "sig": sig,
                "rows": [
                    {"字段": "年", "值": period.years},
                    {"字段": "月", "值": period.months},
                    {"字段": "日", "值": period.days},
                    {"字段": "小时", "值": period.hours},
                    {"字段": "分钟", "值": period.minutes},
                    {"字段": "秒", "值": period.seconds},
                    {"字段": "精确秒数(Duration)", "值": period.exact_seconds},
                ],
                "text": format_period(period, locale="zh"),
                "iso": to_iso_period(period),
            }
        except Exception as exc:
            st.session_state["time_sem_period_result"] = None
            render_error_feedback(f"日历期分解失败: {exc}")

    result = st.session_state.get("time_sem_period_result")
    if result and result.get("sig") != sig:
        _stale_notice()
    elif result:
        st.code(f"{result['text']}  |  ISO-8601: {result['iso']}")
        st.dataframe(pd.DataFrame(result["rows"]), use_container_width=True, hide_index=True)
        st.caption("月偏移按目标月最后一天钳制：1 月 31 日加 1 个月落在 2 月 28/29 日。")


def _render_strict_parse() -> None:
    st.markdown("#### 严格格式解析")
    st.caption("对标 dayjs customParseFormat 严格模式：要求文本与格式化结果逐字一致，非补零写法会被拒绝。")
    cols = st.columns([2, 1])
    with cols[0]:
        text = st.text_input("待解析文本", key="time_sem_strict_text")
        fmt = st.text_input("解析格式(strptime)", key="time_sem_strict_format")
    with cols[1]:
        tz_options = get_timezones()
        tz_label = st.selectbox("时区", list(tz_options.keys()), key="time_sem_strict_tz")
        st.caption("格式示例：%Y-%m-%d %H:%M:%S")

    sig = _signature(text, fmt, tz_label)
    if primary_action_button("严格解析", key="time_sem_run_strict"):
        try:
            result = DateTimeUtils.parse_strict_datetime(text, fmt, tz_options[tz_label])
            result["sig"] = sig
            st.session_state["time_sem_strict_result"] = result
        except Exception as exc:
            st.session_state["time_sem_strict_result"] = None
            render_error_feedback(f"严格解析失败: {exc}")

    result = st.session_state.get("time_sem_strict_result")
    if result and result.get("sig") != sig:
        _stale_notice()
    elif result:
        render_success_feedback(
            f"解析成功：{result['display']} | {result['weekday_zh']} | "
            f"秒级时间戳 {result['timestamp_seconds']}", title="严格解析")
        st.code(result["isoformat"])


def _render_interval() -> None:
    st.markdown("#### 区间判断与枚举")
    st.caption("对标 date-fns isWithinInterval / eachDayOfInterval：默认左闭右开 [start, end)，相邻区间不重叠。")
    cols = st.columns(4)
    with cols[0]:
        start_date = st.date_input("区间起点", key="time_sem_interval_start")
    with cols[1]:
        end_date = st.date_input("区间终点", key="time_sem_interval_end")
    with cols[2]:
        value_date = st.date_input("判断日期", key="time_sem_interval_value")
    with cols[3]:
        step = st.number_input("枚举步长(天)", min_value=1, max_value=100, value=1, key="time_sem_interval_step")

    sig = _signature(start_date, end_date, value_date, step)
    if primary_action_button("分析区间", key="time_sem_run_interval"):
        try:
            within = DateTimeUtils.is_within_interval(value_date, start_date, end_date)
            days = DateTimeUtils.enumerate_interval(start_date, end_date, step_days=int(step))
            diffs = DateTimeUtils.calendar_differences(start_date, end_date)
            st.session_state["time_sem_interval_result"] = {
                "sig": sig,
                "within": within,
                "start_in": DateTimeUtils.is_within_interval(start_date, start_date, end_date),
                "end_in": DateTimeUtils.is_within_interval(end_date, start_date, end_date),
                "count": len(days),
                "first": str(days[0]) if days else "-",
                "last": str(days[-1]) if days else "-",
                "diffs": diffs,
            }
        except Exception as exc:
            st.session_state["time_sem_interval_result"] = None
            render_error_feedback(f"区间分析失败: {exc}")

    result = st.session_state.get("time_sem_interval_result")
    if result and result.get("sig") != sig:
        _stale_notice()
    elif result:
        diffs = result["diffs"]
        render_success_feedback(
            f"判断日期在区间内: {'是' if result['within'] else '否'} | "
            f"起点在内: {'是' if result['start_in'] else '否'} | "
            f"终点在内: {'是' if result['end_in'] else '否'}", title="区间判断")
        metric_cols = st.columns(4)
        metric_cols[0].metric("日历日差", diffs["calendar_days"])
        metric_cols[1].metric("日历周差", diffs["calendar_weeks"])
        metric_cols[2].metric("日历月差", diffs["calendar_months"])
        metric_cols[3].metric("枚举天数", result["count"])
        st.code(f"枚举范围: {result['first']} → {result['last']}（步长 {step} 天）")


def _render_iso_week() -> None:
    st.markdown("#### ISO 周日历")
    st.caption("对标 Joda-Time ISO8601 日历：跨年周按 ISO 周历年归属，例如 2024-12-30 属于 2025-W01。")
    date_value = st.date_input("日期", key="time_sem_iso_date")
    info = DateTimeUtils.iso_week_info(date_value)
    metric_cols = st.columns(3)
    metric_cols[0].metric("ISO 周历年份", info["iso_year"])
    metric_cols[1].metric("周序号", f"W{info['iso_week']:02d}")
    metric_cols[2].metric("周几", info["weekday_zh"])
    render_info_feedback(
        f"标签: {info['week_label']} | 本周: {info['monday']} → {info['sunday']} | "
        f"{'跨年周：与普通年份口径不同' if info['crosses_year'] else '与普通年份口径一致'}",
        title="ISO 周信息")


def _render_advanced_format() -> None:
    st.markdown("#### 高级格式 token")
    st.caption("对标 dayjs advancedFormat：Q 季度、Do 序数、X/x 时间戳、WW 周序号、[] 字面量。")
    cols = st.columns([2, 1])
    with cols[0]:
        pattern = st.text_input("格式串", key="time_sem_advanced_pattern")
        st.caption("示例：YYYY-MM-DD HH:mm:ss [Q]Q dddd")
    with cols[1]:
        locale_label = st.selectbox("语言", ["中文", "English"], key="time_sem_advanced_locale")

    target = datetime.datetime.combine(
        st.session_state["time_sem_target_date"], st.session_state["time_sem_target_time"])
    sig = _signature(pattern, locale_label, target)
    if primary_action_button("格式化", key="time_sem_run_advanced"):
        try:
            text = DateTimeUtils.format_advanced(
                target, pattern, locale=_locale_code(locale_label))
            st.session_state["time_sem_advanced_result"] = {"sig": sig, "text": text}
        except Exception as exc:
            st.session_state["time_sem_advanced_result"] = None
            render_error_feedback(f"格式化失败: {exc}")

    result = st.session_state.get("time_sem_advanced_result")
    if result and result.get("sig") != sig:
        _stale_notice()
    elif result:
        render_success_feedback(result["text"], title="格式化结果")


def render_time_semantics_tab() -> None:
    _ensure_defaults()
    # 语言选择只在相对时间小节注册，这里读不到时退回中文。
    st.session_state.setdefault("time_sem_advanced_locale", "中文")
    st.markdown("### 语义时间（dayjs / Joda-Time / date-fns 对标）")
    render_info_feedback(
        "这一组解决“怎么表达”的问题：相对时间、日历期与精确时长、严格解析、"
        "区间语义、ISO 周历与高级格式。所有计算在本机完成，不联网。",
        title="这一组做什么")
    _render_relative_time()
    st.divider()
    _render_period()
    st.divider()
    _render_strict_parse()
    st.divider()
    _render_interval()
    st.divider()
    _render_iso_week()
    st.divider()
    _render_advanced_format()
