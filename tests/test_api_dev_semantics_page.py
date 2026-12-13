"""API 开发助手「API 协作语义层」AppTest 页面锁。"""
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"

PAGE_SCRIPT = f"""
import sys
sys.path.insert(0, {str(SRC_DIR)!r})

from qa_toolkit.ui.components.api_dev_semantics_panel import render_api_dev_semantics_panel

render_api_dev_semantics_panel()
"""

PAGE_SCRIPT_WITH_INTERFACES = f"""
import sys
sys.path.insert(0, {str(SRC_DIR)!r})

import streamlit as st
from qa_toolkit.ui.components.api_dev_semantics_panel import render_api_dev_semantics_panel

st.session_state["interface_dev_mock_interfaces"] = [
    {{"method": "GET", "path": "/users/{{id}}", "name": "查询用户"}},
    {{"method": "POST", "path": "/users", "name": "创建用户"}},
]
render_api_dev_semantics_panel()
"""


def _build_app(with_interfaces: bool = False) -> AppTest:
    return AppTest.from_string(
        PAGE_SCRIPT_WITH_INTERFACES if with_interfaces else PAGE_SCRIPT,
        default_timeout=5,
    )


def test_panel_renders_four_tabs_without_exception():
    app = _build_app().run()
    assert not app.exception, [e.value for e in app.exception]
    labels = [tab.label for tab in app.tabs]
    assert labels[:4] == ["规范体检", "示例语言", "Mock 场景", "Karate 骨架"]


def test_spec_dialect_button():
    app = _build_app().run()
    app.button(key="api_dev_parity_spec_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert any("3.1" in str(m.value) for m in app.metric), [m.value for m in app.metric]


def test_language_plan_button():
    app = _build_app().run()
    app.button(key="api_dev_parity_lang_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert any("示例计划条数" in m.label for m in app.metric)


def test_mock_plan_button():
    app = _build_app().run()
    app.button(key="api_dev_parity_mock_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert any("Handler 计划条数" in m.label for m in app.metric)


def test_karate_outline_button():
    app = _build_app().run()
    app.button(key="api_dev_parity_karate_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert any("Feature:" in code.value for code in app.code)


def test_session_interfaces_used_as_source():
    app = _build_app(with_interfaces=True).run()
    app.button(key="api_dev_parity_lang_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    metric = next(m for m in app.metric if "示例计划条数" in m.label)
    assert metric.value == "10"  # 2 接口 × 5 语言


def test_invalid_base_url_shows_feedback_not_exception():
    app = _build_app().run()
    app.text_input(key="api_dev_parity_base_url").set_value("ftp://bad.example.com")
    app.button(key="api_dev_parity_mock_btn").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert any("http" in m.value for m in app.markdown), [m.value for m in app.markdown]
