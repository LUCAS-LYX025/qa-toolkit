"""安全语义面板：攻击面发现 / 风险分级 / 认证与证据 / CI 门禁 / 密钥引用。

对标 Strix 的分阶段渗透与 PoC 证据验证、Astra 的认证流覆盖与 CI 门禁、
VulnAPI 的 discover 侦察、CVSS 风格分级与密钥安全引用。
全部只解读已有数据与本地文本，不发请求、不执行攻击动作。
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
    render_warning_feedback,
)
from qa_toolkit.utils.security_parity import (
    audit_poc_evidence,
    audit_secret_references,
    discover_attack_surface,
    evaluate_security_gate,
    grade_findings_risks,
    plan_auth_flow_coverage,
    plan_penetration_stages,
)

_SAMPLE_SECRET_CONFIG = (
    "identities:\n"
    "  default:\n"
    "    token: env:JWT_TOKEN\n"
    "    api_key: file:/run/secrets/api_key\n"
    "    password: command:op read op://vault/password\n"
    "    authorization: oauth2:default"
)
_SAMPLE_GATE = "critical = 0\nhigh = 0\nmedium = 2"


def _current_findings() -> List[Dict[str, Any]]:
    """收集页面上已执行动作产生的 findings，作为分级/门禁/证据的数据源。"""
    merged: List[Dict[str, Any]] = []
    for state_key in (
        "api_sec_passive_report",
        "api_sec_probe_report",
        "api_sec_role_regression",
    ):
        result = st.session_state.get(state_key) or {}
        for item in list(result.get("findings") or []):
            merged.append(dict(item))
    return merged


def _current_interfaces() -> List[Dict[str, Any]]:
    return list(st.session_state.get("api_sec_interfaces") or [])


def _download_json(data: Any, name: str, label: str) -> None:
    action_download_button(
        label,
        data=json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
        file_name=f"{name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
        mime="application/json",
    )


def _parse_keyword_lines(text: str, label: str) -> Dict[str, int]:
    """解析每行「级别 = 上限」，返回门禁策略；非法行给出友好错误。"""
    policy: Dict[str, int] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [chunk.strip() for chunk in line.split("=", 1)]
        if len(parts) != 2 or not parts[0] or not parts[1].isdigit():
            raise ValueError(f"{label}「{line}」格式不对，请用「high = 0」这样的写法")
        policy[parts[0].lower()] = int(parts[1])
    if not policy:
        raise ValueError(f"请至少填写一条{label}")
    return policy


def render_security_semantics_panel() -> None:
    """渲染安全语义层五个子区。"""
    discover_tab, risk_tab, auth_tab, gate_tab, secret_tab = st.tabs(
        ["攻击面发现", "风险分级", "认证与证据", "CI 门禁", "密钥引用"]
    )
    findings = _current_findings()
    interfaces = _current_interfaces()

    with discover_tab:
        st.caption(
            "借鉴 VulnAPI discover 的侦察清单：从接口路径/描述匹配暴露面与技术指纹，"
            "只生成待核实清单，不会向这些路径发送任何请求。"
        )
        base_url = st.text_input("Base URL（可选，仅用于拼展示路径）", key="sec_parity_base_url")
        stages = plan_penetration_stages(len(interfaces), len(findings))
        if primary_action_button("生成发现清单", key="sec_parity_discover_btn"):
            try:
                report = discover_attack_surface(interfaces, base_url=base_url)
                st.metric("候选暴露面", len(report["rows"]))
                if report["fingerprints"]:
                    render_info_feedback("技术指纹线索：" + "、".join(report["fingerprints"]))
                st.dataframe(pd.DataFrame(report["rows"]), use_container_width=True, hide_index=True)
                for note in report["notes"]:
                    st.caption(note)
                _download_json(report, "security_discovery", "导出发现清单 JSON")
            except ValueError as exc:
                render_error_feedback(str(exc))
        st.divider()
        st.markdown("**分阶段测试计划（Strix 侦察 / 验证 / 复核 / 回归）**")
        st.dataframe(pd.DataFrame(stages["rows"]), use_container_width=True, hide_index=True)
        st.caption(stages["explanation"])

    with risk_tab:
        st.caption(
            "受 VulnAPI 的 CVSS / OWASP 分级启发：按严重级别与证据线索给已有发现排序，"
            "不是官方 CVSS 评分，也不重新扫描。"
        )
        if not findings:
            render_info_feedback("还没有安全发现。先执行被动审计或基线探测，再回来做风险分级。")
        else:
            st.caption(f"当前可读取 {len(findings)} 条发现。")
        if primary_action_button("计算风险分级", key="sec_parity_grade_btn"):
            try:
                report = grade_findings_risks(findings)
                c1, c2 = st.columns(2)
                c1.metric("发现总数", report["total"])
                c2.metric("最高等级", report["top_level_zh"])
                if report["rows"]:
                    st.dataframe(
                        pd.DataFrame([
                            {
                                "标题": row["title"], "级别": row["severity_zh"],
                                "风险分": row["score"], "等级": row["level"],
                                "OWASP": row["owasp"], "依据": row["reasons"],
                            }
                            for row in report["rows"]
                        ]),
                        use_container_width=True, hide_index=True,
                    )
                st.caption(report["explanation"])
                _download_json(report, "security_risk_grade", "导出风险分级 JSON")
            except ValueError as exc:
                render_error_feedback(str(exc))

    with auth_tab:
        st.caption(
            "Astra 的认证流自动检测 + Strix 的 PoC 证据验证：先看认证流程覆盖缺口，"
            "再检查已有发现是否足以人工复核。"
        )
        if primary_action_button("检查认证流覆盖", key="sec_parity_auth_btn"):
            try:
                report = plan_auth_flow_coverage(interfaces)
                render_info_feedback(
                    f"覆盖 {report['covered']}/{report['total']} 类认证流，缺口 {report['gap_count']} 类。"
                )
                st.dataframe(pd.DataFrame(report["rows"]), use_container_width=True, hide_index=True)
                st.caption(report["explanation"])
                _download_json(report, "security_auth_coverage", "导出认证流覆盖 JSON")
            except ValueError as exc:
                render_error_feedback(str(exc))
        st.divider()
        if primary_action_button("体检证据充分性", key="sec_parity_evidence_btn"):
            try:
                report = audit_poc_evidence(findings)
                render_info_feedback(
                    f"可复核 {report['reviewable']} 条，需补证 {report['needs_evidence']} 条。"
                )
                st.dataframe(pd.DataFrame(report["rows"]), use_container_width=True, hide_index=True)
                st.caption(report["explanation"])
                _download_json(report, "security_evidence_audit", "导出证据体检 JSON")
            except ValueError as exc:
                render_error_feedback(str(exc))

    with gate_tab:
        st.caption(
            "Astra 的 CI/CD 门禁视角：把「不允许 critical」「高危不超过 N 条」写成上限，"
            "对已有发现逐条判 Pass/Fail，不重新扫描。"
        )
        policy_text = st.text_area("门禁规则（每行「级别 = 上限」）", value=_SAMPLE_GATE, key="sec_parity_gate_text", height=100)
        if primary_action_button("判定门禁", key="sec_parity_gate_btn"):
            try:
                policy = _parse_keyword_lines(policy_text, "门禁规则")
                report = evaluate_security_gate(findings, policy)
                gate = report["gate"]
                if gate == "Pass":
                    render_success_feedback(f"门禁通过：{report['passed']} 条规则全部达标")
                elif gate == "Fail":
                    render_error_feedback(f"门禁未通过：{report['failed']} 条规则未达标")
                else:
                    render_info_feedback("未设置门禁，请至少填写一条规则。")
                if report["rows"]:
                    st.dataframe(pd.DataFrame(report["rows"]), use_container_width=True, hide_index=True)
                    _download_json(report, "security_gate", "导出门禁判定 JSON")
                st.caption(report["explanation"])
            except ValueError as exc:
                render_error_feedback(str(exc))

    with secret_tab:
        st.caption(
            "VulnAPI 的配置文件纪律：Token / 密钥应为 env / file / command / oauth2 引用，"
            "不写明文。只做本地文本匹配，不读取引用指向的文件或环境变量。"
        )
        config_text = st.text_area(
            "配置片段（每行「key: value」或「key = value」）",
            value=_SAMPLE_SECRET_CONFIG, key="sec_parity_secret_text", height=170,
        )
        if primary_action_button("审计密钥引用", key="sec_parity_secret_btn"):
            try:
                report = audit_secret_references(config_text)
                if report["safe"]:
                    render_success_feedback("密钥均为安全引用，未发现明文。")
                elif report["plain_count"]:
                    render_warning_feedback(f"发现 {report['plain_count']} 处疑似明文密钥，请改用引用形式。")
                else:
                    render_info_feedback("配置里没有识别到密钥字段。")
                st.dataframe(pd.DataFrame(report["rows"]), use_container_width=True, hide_index=True)
                st.caption(report["explanation"])
                _download_json(report, "security_secret_audit", "导出密钥引用审计 JSON")
            except ValueError as exc:
                render_error_feedback(str(exc))
