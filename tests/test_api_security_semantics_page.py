"""接口安全测试页：安全语义层接入的 AppTest 回归。"""
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest


ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"

PAGE_SCRIPT = f"""
import sys
sys.path.insert(0, {str(SRC_DIR)!r})

import streamlit as st
from qa_toolkit.ui.components.security_semantics_panel import render_security_semantics_panel

st.session_state["api_sec_interfaces"] = [
    {{"method": "POST", "path": "/api/login", "name": "登录", "description": "login"}},
    {{"method": "POST", "path": "/api/logout", "name": "登出", "description": "sign out"}},
    {{"method": "GET", "path": "/api/swagger.json", "name": "契约", "description": "swagger"}},
]
st.session_state["api_sec_passive_report"] = {{
    "findings": [
        {{
            "Severity": "high", "Category": "cors", "Title": "CORS 通配",
            "Target": "GET /api/user", "Evidence": "Access-Control-Allow-Origin=* with credentials",
            "OWASP": "API8:2023", "Recommendation": "改白名单",
        }},
        {{
            "Severity": "medium", "Category": "auth", "Title": "缺鉴权提示",
            "Target": "POST /api/order", "Evidence": "（响应未提供可观测值）",
            "OWASP": "API5:2023", "Recommendation": "确认鉴权",
        }},
    ]
}}
render_security_semantics_panel()
"""


def _build_app() -> AppTest:
    return AppTest.from_string(PAGE_SCRIPT, default_timeout=5)


def _feedback_text(app: AppTest) -> str:
    return "\n".join(m.value for m in app.markdown)


def test_panel_has_five_sub_tabs():
    app = _build_app().run()
    assert not app.exception, [e.value for e in app.exception]
    labels = [tab.label for tab in app.tabs]
    assert labels[:5] == ["攻击面发现", "风险分级", "认证与证据", "CI 门禁", "密钥引用"]


def test_discover_generates_list():
    app = _build_app().run()
    app.button(key="sec_parity_discover_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert any("候选暴露面" in m.label for m in app.metric)


def test_grade_shows_top_level():
    app = _build_app().run()
    app.button(key="sec_parity_grade_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert any("最高等级" in m.label for m in app.metric)


def test_gate_reports_when_high_exceeds_zero():
    app = _build_app().run()
    app.button(key="sec_parity_gate_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert "门禁未通过" in _feedback_text(app)


def test_secret_audit_reports_safe_references():
    app = _build_app().run()
    app.button(key="sec_parity_secret_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert "密钥均为安全引用" in _feedback_text(app)


def test_invalid_gate_line_shows_error_not_exception():
    app = _build_app().run()
    app.text_area(key="sec_parity_gate_text").set_value("high > 0").run()
    app.button(key="sec_parity_gate_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert "格式不对" in _feedback_text(app)
