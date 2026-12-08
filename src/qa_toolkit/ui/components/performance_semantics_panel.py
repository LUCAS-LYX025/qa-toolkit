"""性能语义面板：负载计划 / 阈值门禁 / 报告体检 / 配置估算。

对标 k6 的 stages + thresholds、Locust 的 load shape + wait_time、
JMeter 的 Aggregate Report 视角。只解读既有结果和本地算术，不发起请求。
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from qa_toolkit.ui.components.action_controls import action_download_button, primary_action_button
from qa_toolkit.ui.components.status_feedback import (
    render_error_feedback,
    render_info_feedback,
    render_success_feedback,
)
from qa_toolkit.utils.performance_parity import (
    compare_load_shapes,
    diagnose_report,
    estimate_ramp_plan,
    evaluate_thresholds,
    parse_load_stages,
    plan_load_stages,
)

_SAMPLE_STAGES = "30s 10\n1m 20\n20s 0"
_SAMPLE_THRESHOLDS = "p95 < 500\nerror_rate < 1%\nrps > 10"


def _rows_from_mapping(data: Dict[str, Any]) -> List[Dict[str, str]]:
    return [{"项目": key, "值": str(value)} for key, value in data.items()]


def _download_json(data: Any, name: str, label: str) -> None:
    action_download_button(
        label,
        data=json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
        file_name=f"{name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
        mime="application/json",
    )


def _current_summary() -> Dict[str, Any]:
    result = st.session_state.get("interface_perf_result") or {}
    return dict(result.get("summary") or {})


def render_performance_semantics_panel() -> None:
    """渲染性能语义层四个子区。"""
    load_tab, gate_tab, report_tab, ramp_tab = st.tabs(
        ["负载计划", "阈值门禁", "报告体检", "配置估算"]
    )

    with load_tab:
        st.caption("用 k6 stages / Locust load shape 的写法描述加压过程，本地估算不会发起请求。")
        stages_text = st.text_area(
            "负载曲线（每行「时长 目标VU」，如 30s 10）",
            value=_SAMPLE_STAGES,
            height=110,
            key="perf_parity_stages_text",
        )
        initial = st.number_input("起始 VU", min_value=0, max_value=10000, value=0, key="perf_parity_initial_vu")
        rate = st.number_input(
            "单 VU 预估 RPS", min_value=0.0, max_value=1000.0, value=1.0, step=0.1,
            key="perf_parity_per_user_rps",
        )
        if primary_action_button("生成负载计划", key="perf_parity_plan_btn"):
            try:
                plan = plan_load_stages(
                    parse_load_stages(stages_text),
                    initial_users=int(initial),
                    per_user_rps=float(rate),
                )
                st.success("负载计划生成完成")
                c1, c2, c3 = st.columns(3)
                c1.metric("总时长(s)", plan["总时长秒"])
                c2.metric("峰值 VU", plan["峰值VU"])
                c3.metric("预估总请求", plan["预估总请求"])
                st.dataframe(pd.DataFrame(plan["stages"]), use_container_width=True, hide_index=True)
                st.caption(plan["说明"])
                _download_json(plan, "performance_load_plan", "导出负载计划 JSON")
            except ValueError as exc:
                render_error_feedback(str(exc))

        st.divider()
        st.markdown("**并列比较两套负载曲线**")
        right_text = st.text_area(
            "方案 B（可选）", value="30s 10\n1m 20\n20s 0", height=90, key="perf_parity_stages_right"
        )
        if primary_action_button("并列比较", key="perf_parity_compare_btn"):
            try:
                comparison = compare_load_shapes(
                    parse_load_stages(stages_text), parse_load_stages(right_text)
                )
                st.dataframe(pd.DataFrame(comparison["rows"]), use_container_width=True, hide_index=True)
                render_info_feedback(
                    f"总时长{'一致' if comparison['same_total'] else '不同'}；"
                    f"峰值{'一致' if comparison['same_peak'] else '不同'}。并列对照不判优劣。"
                )
            except ValueError as exc:
                render_error_feedback(str(exc))

    with gate_tab:
        st.caption("把 SLO 写成 k6 风格阈值，对上一次压测结果逐条判 Pass/Fail；不会重新发请求。")
        expressions = st.text_area(
            "阈值（每行一条，如 p95 < 500 / error_rate < 1%）",
            value=_SAMPLE_THRESHOLDS,
            height=100,
            key="perf_parity_thresholds_text",
        )
        summary = _current_summary()
        if not summary:
            render_info_feedback("还没有压测结果。先执行一次压测，再回来跑阈值门禁。")
        else:
            st.caption(f"当前结果：{summary.get('total_requests', 0)} 个样本，P95 {summary.get('p95_ms', 0):.1f}ms")
        if primary_action_button("判定阈值", key="perf_parity_gate_btn"):
            try:
                lines = [line.strip() for line in expressions.splitlines() if line.strip()]
                report = evaluate_thresholds(summary, lines)
                gate = report["gate"]
                if gate == "Pass":
                    render_success_feedback(f"门禁通过：{report['passed']} 条阈值全部达标")
                elif gate == "Fail":
                    render_error_feedback(f"门禁未通过：{report['failed']} 条阈值未达标")
                else:
                    render_info_feedback("未设置阈值，请输入至少一条阈值表达式。")
                if report["rows"]:
                    st.dataframe(pd.DataFrame(report["rows"]), use_container_width=True, hide_index=True)
                    _download_json(report, "performance_threshold_gate", "导出阈值判定 JSON")
                st.caption(report["说明"])
            except ValueError as exc:
                render_error_feedback(str(exc))

    with report_tab:
        st.caption("按 JMeter Aggregate 与 Locust 统计视角解读已有结果，标出常见误判。")
        summary = _current_summary()
        if primary_action_button("体检上次结果", key="perf_parity_diagnose_btn"):
            try:
                report = diagnose_report(summary)
                st.metric("健康度", report["健康度"])
                st.dataframe(pd.DataFrame(report["rows"]), use_container_width=True, hide_index=True)
                st.caption(report["说明"])
                _download_json(report, "performance_report_checkup", "导出报告体检 JSON")
            except ValueError as exc:
                render_error_feedback(str(exc))

    with ramp_tab:
        st.caption("用线程组参数估算并发爬坡与迭代量，提前发现「Ramp-Up 超过 Duration」类配置问题。")
        c1, c2, c3 = st.columns(3)
        users = c1.number_input("并发用户", min_value=1, max_value=10000, value=10, key="perf_parity_users")
        ramp = c2.number_input("Ramp-Up(s)", min_value=0.0, max_value=3600.0, value=5.0, key="perf_parity_ramp")
        loops = c3.number_input("循环次数", min_value=1, max_value=100000, value=1, key="perf_parity_loops")
        think = st.number_input(
            "思考时间(ms)", min_value=0.0, max_value=600000.0, value=0.0, key="perf_parity_think"
        )
        jitter = st.number_input(
            "随机抖动(ms)", min_value=0.0, max_value=600000.0, value=0.0, key="perf_parity_jitter"
        )
        strategy = st.selectbox(
            "定时器策略",
            options=["constant", "constant_jitter", "uniform", "gaussian"],
            key="perf_parity_strategy",
        )
        if primary_action_button("估算配置", key="perf_parity_estimate_btn"):
            try:
                report = estimate_ramp_plan(
                    int(users), float(ramp), int(loops),
                    think_time_ms=float(think), jitter_ms=float(jitter), strategy=strategy,
                )
                st.dataframe(
                    pd.DataFrame(_rows_from_mapping({k: v for k, v in report.items() if k != "提醒"})),
                    use_container_width=True,
                    hide_index=True,
                )
                for note in report["提醒"]:
                    render_info_feedback(note)
                _download_json(report, "performance_ramp_estimate", "导出配置估算 JSON")
            except ValueError as exc:
                render_error_feedback(str(exc))
