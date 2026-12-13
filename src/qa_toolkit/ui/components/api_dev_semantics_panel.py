"""API 协作语义面板：规范体检 / 示例语言 / Mock 场景 / Karate 骨架。

对标 Swagger UI 与 Scalar 的版本兼容矩阵与多语言示例、MSW 的 handler 场景编排、
Karate 的 Gherkin + match 断言。只读会话中已有的接口清单或用户粘贴的本地文本，
不发包、不启动服务、不解释执行用户脚本。
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List

import streamlit as st

from qa_toolkit.ui.components.action_controls import action_download_button, primary_action_button
from qa_toolkit.ui.components.status_feedback import (
    render_error_feedback,
    render_info_feedback,
    render_success_feedback,
)
from qa_toolkit.utils.api_dev_parity import (
    audit_example_values,
    build_karate_outline,
    inspect_spec_dialect,
    plan_code_example_matrix,
    plan_mock_scenarios,
)

_SAMPLE_SPEC = """openapi: 3.1.0
info:
  title: demo
paths:
  /users/{id}:
    get:
      responses:
        '200':
          description: ok
          content:
            application/json:
              schema:
                type: object
              example:
                id: 1
"""

_SAMPLE_INTERFACES = """[{"method": "GET", "path": "/users/{id}", "name": "查询用户"},
 {"method": "POST", "path": "/users", "name": "创建用户"}]"""


def _download_json(data: Any, name: str, label: str) -> None:
    action_download_button(
        label,
        data=json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
        file_name=f"{name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
        mime="application/json",
    )


def _current_interfaces() -> List[Dict[str, Any]]:
    """只读会话里已有的接口清单（API 开发助手各 tab 解析后写入），不主动解析上传文件。"""
    for key in (
        "interface_dev_quality_interfaces",
        "interface_dev_mock_interfaces",
        "interface_dev_assertion_interfaces",
        "interface_dev_checklist_interfaces",
        "interface_dev_normalize_interfaces",
    ):
        data = st.session_state.get(key)
        if isinstance(data, list) and data:
            return data
    return []


def _parse_interfaces(text: str) -> List[Dict[str, Any]]:
    """仅解析本地粘贴的 JSON 数组，不执行任何表达式。"""
    stripped = text.strip()
    if not stripped:
        return []
    parsed = json.loads(stripped)
    if not isinstance(parsed, list):
        raise ValueError("接口清单需要是 JSON 数组，例如 [{\"method\": \"GET\", \"path\": \"/users\"}]")
    return parsed


def render_api_dev_semantics_panel() -> None:
    """渲染 API 协作语义层四个子区。"""
    spec_tab, lang_tab, mock_tab, karate_tab = st.tabs(
        ["规范体检", "示例语言", "Mock 场景", "Karate 骨架"]
    )
    session_interfaces = _current_interfaces()
    use_session = bool(session_interfaces)

    with spec_tab:
        st.caption("Swagger UI / Scalar 视角：只读体检规范方言与版本，不解析 $ref、不验证 Schema。")
        spec_text = st.text_area(
            "粘贴 OpenAPI / Swagger 文档（JSON 或 YAML）",
            value=_SAMPLE_SPEC,
            height=170,
            key="api_dev_parity_spec_text",
        )
        if primary_action_button("体检规范方言", key="api_dev_parity_spec_btn"):
            try:
                report = inspect_spec_dialect(spec_text)
                st.session_state.api_dev_parity_spec_report = report
                c1, c2, c3 = st.columns(3)
                c1.metric("方言", report["label"])
                c2.metric("能被 Swagger UI 渲染", "是" if report["supported"] else "否")
                c3.metric("版本", report["version"] or "—")
                render_success_feedback(report["reason"]) if report["supported"] else render_info_feedback(report["reason"])
            except Exception as exc:
                render_error_feedback(str(exc))
        report = st.session_state.get("api_dev_parity_spec_report")
        if report:
            st.caption(report["explanation"])
            example_audit = audit_example_values(spec_text)
            if example_audit["passed"]:
                render_success_feedback("发现 example 与 schema 字段，试调用体验较好")
            else:
                for finding in example_audit["findings"]:
                    render_info_feedback(finding)
            _download_json({"dialect": report, "examples": example_audit}, "api_dev_spec_audit", "下载规范体检结果")

    with lang_tab:
        st.caption("Scalar 视角：列出「哪些接口要出哪些语言示例」的覆盖计划，真实代码片段由请求代码片段能力生成。")
        if use_session:
            st.caption(f"已采用当前文档解析出的 {len(session_interfaces)} 个接口作为数据源。")
        interface_text = st.text_area(
            "接口清单（JSON 数组；留空则使用当前文档接口）" if use_session else "接口清单（JSON 数组）",
            value="" if use_session else _SAMPLE_INTERFACES,
            height=110,
            key="api_dev_parity_lang_interfaces",
        )
        lang_text = st.text_input(
            "语言（逗号分隔：curl, requests, fetch, go, karate；留空为全部）",
            value="",
            key="api_dev_parity_languages",
        )
        if primary_action_button("生成语言覆盖计划", key="api_dev_parity_lang_btn"):
            try:
                rows = session_interfaces if (use_session and not interface_text.strip()) else _parse_interfaces(interface_text)
                plan = plan_code_example_matrix(rows, languages=lang_text or None)
                st.session_state.api_dev_parity_lang_report = plan
                c1, c2 = st.columns(2)
                c1.metric("示例计划条数", plan["count"])
                c2.metric("覆盖语言", len(plan["languages"]))
                for note in plan["missing"]:
                    render_info_feedback(note)
            except Exception as exc:
                render_error_feedback(str(exc))
        lang_report = st.session_state.get("api_dev_parity_lang_report")
        if lang_report and lang_report.get("rows"):
            st.dataframe(lang_report["rows"], use_container_width=True, hide_index=True)
            st.caption(lang_report["explanation"])

    with mock_tab:
        st.caption("MSW 视角：把接口编成 method + 路径 + 场景的 mock 计划，不启动服务、不拦截请求。")
        mock_interface_text = st.text_area(
            "接口清单（JSON 数组；留空则使用当前文档接口）" if use_session else "接口清单（JSON 数组）",
            value="" if use_session else _SAMPLE_INTERFACES,
            height=110,
            key="api_dev_parity_mock_interfaces",
        )
        scenario_text = st.text_input(
            "场景（逗号分隔：success, empty, error, delay；留空为全部）",
            value="",
            key="api_dev_parity_scenarios",
        )
        base_url = st.text_input("Base URL（可选，仅用于拼接展示目标）", value="", key="api_dev_parity_base_url")
        if primary_action_button("编排 Mock 场景", key="api_dev_parity_mock_btn"):
            try:
                rows = session_interfaces if (use_session and not mock_interface_text.strip()) else _parse_interfaces(mock_interface_text)
                plan = plan_mock_scenarios(rows, scenarios=scenario_text or None, base_url=base_url or "")
                st.session_state.api_dev_parity_mock_report = plan
                c1, c2 = st.columns(2)
                c1.metric("Handler 计划条数", plan["count"])
                c2.metric("含路径参数的接口", plan["params_interfaces"])
                for note in plan["notes"]:
                    render_info_feedback(note)
            except Exception as exc:
                render_error_feedback(str(exc))
        mock_report = st.session_state.get("api_dev_parity_mock_report")
        if mock_report and mock_report.get("rows"):
            st.dataframe(mock_report["rows"], use_container_width=True, hide_index=True)
            st.caption(mock_report["explanation"])

    with karate_tab:
        st.caption("Karate 视角：为单接口生成 Gherkin 骨架与 match 断言线索，不执行 DSL、不发请求。")
        karate_source = st.text_area(
            "单个接口（JSON 对象）",
            value='{"method": "GET", "path": "/users/{id}", "name": "查询用户"}',
            height=90,
            key="api_dev_parity_karate_interface",
        )
        example_text = st.text_area(
            "Examples 数据行（可选，每行一条）",
            value="| id |\n| 1 |",
            height=70,
            key="api_dev_parity_karate_examples",
        )
        if primary_action_button("生成 Karate 骨架", key="api_dev_parity_karate_btn"):
            try:
                parsed = json.loads(karate_source.strip())
                report = build_karate_outline(parsed, example_rows=example_text)
                st.session_state.api_dev_parity_karate_report = report
                st.code(report["feature"], language="gherkin")
                st.caption("断言线索：")
                st.dataframe(report["assertions"], use_container_width=True, hide_index=True)
                for note in report["notes"]:
                    render_info_feedback(note)
            except Exception as exc:
                render_error_feedback(str(exc))
        karate_report = st.session_state.get("api_dev_parity_karate_report")
        if karate_report and not st.session_state.get("api_dev_parity_karate_btn"):
            st.code(karate_report["feature"], language="gherkin")
