"""接口性能测试页：性能语义层接入的 AppTest 回归。"""
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest


ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"

PAGE_SCRIPT = f"""
import sys
sys.path.insert(0, {str(SRC_DIR)!r})

import streamlit as st
from qa_toolkit.ui.components.performance_semantics_panel import render_performance_semantics_panel

st.session_state["interface_perf_result"] = {{
    "summary": {{
        "total_requests": 100, "failed_requests": 2, "success_rate": 98.0,
        "avg_ms": 100.0, "p95_ms": 420.0, "max_ms": 1500.0,
        "throughput_rps": 12.0, "wall_throughput_rps": 10.0,
    }}
}}
render_performance_semantics_panel()
"""


def _build_app() -> AppTest:
    return AppTest.from_string(PAGE_SCRIPT, default_timeout=5)


def test_semantics_panel_has_four_sub_tabs():
    app = _build_app().run()
    assert not app.exception, [e.value for e in app.exception]
    labels = [tab.label for tab in app.tabs]
    assert labels[:4] == ["负载计划", "阈值门禁", "报告体检", "配置估算"]


def test_load_plan_generates_result():
    app = _build_app().run()
    app.text_area(key="perf_parity_stages_text").set_value("30s 10\n1m 20\n20s 0").run()
    app.button(key="perf_parity_plan_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert any("负载计划生成完成" in m.value for m in app.success)


def _feedback_text(app: AppTest) -> str:
    return "\n".join(m.value for m in app.markdown)


def test_threshold_gate_reports_fail():
    app = _build_app().run()
    app.text_area(key="perf_parity_thresholds_text").set_value("p95 < 500\nerror_rate < 1%").run()
    app.button(key="perf_parity_gate_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert "门禁未通过" in _feedback_text(app)


def test_invalid_stage_shows_error_not_exception():
    app = _build_app().run()
    app.text_area(key="perf_parity_stages_text").set_value("abc 10").run()
    app.button(key="perf_parity_plan_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert "无法解析负载阶段" in _feedback_text(app)
