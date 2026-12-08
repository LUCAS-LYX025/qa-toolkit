"""IP 语义面板：子网计算 / 日志提取 IP / 归属对照 / WHOIS 解析。

对标 MyIP 的本地 IP 计算器与批量日志提取、ip2region 的五字段归属格式、
weppos/whois 的对象分类与结构化解析。只做本地确定性计算，不发起网络请求。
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
from qa_toolkit.utils.ip_parity import (
    classify_whois_target,
    compare_region_sources,
    describe_network,
    extract_ips,
    group_ips_by_prefix,
    ipv6_eui64,
    parse_region_record,
    parse_whois_text,
    region_record,
)

_SAMPLE_LOG = (
    "2026-12-08 INFO client=8.8.8.8 status=200\n"
    "2026-12-08 WARN upstream 8.8.8.8 timeout, peer=[2001:db8::1]:443\n"
    "2026-12-08 INFO xff=1.2.3.4:8080, 2001:db8::1\n"
)

_SAMPLE_REGION_A = "中国|广东省|深圳市|中国电信|CN"
_SAMPLE_REGION_B = "中国|广东省|广州市|中国电信|CN"


def _rows_from_mapping(data: Dict[str, Any]) -> List[Dict[str, str]]:
    return [{"项目": key, "值": str(value)} for key, value in data.items()]


def _download_json(data: Any, name: str, label: str) -> None:
    action_download_button(
        label,
        data=json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
        file_name=f"{name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
        mime="application/json",
    )


def render_ip_semantics_panel() -> None:
    """渲染 IP 语义层的四个子区。"""
    calc_tab, extract_tab, region_tab, whois_tab = st.tabs(
        ["子网计算", "日志提取 IP", "归属对照", "WHOIS 解析"]
    )

    with calc_tab:
        st.caption("本地算网段、掩码、可用地址与 IPv6 接口标识，不依赖在线子网计算器。")
        target = st.text_input(
            "输入 IP 或 CIDR，也支持 `IP 掩码`",
            value="192.0.2.10/24",
            key="ip_parity_calc_target",
        )
        if primary_action_button("计算网段", key="ip_parity_calc_btn"):
            try:
                report = describe_network(target)
                c1, c2, c3 = st.columns(3)
                c1.metric("网段", report["CIDR"])
                c2.metric("可用地址", report["可用地址数"])
                c3.metric("前缀", f"/{report['前缀长度']}")
                st.caption(
                    f"网络 {report['网络地址']} | 末地址 {report['末地址']} | "
                    f"掩码 {report['掩码']} | 广播 {report['广播地址']}"
                )
                st.caption(
                    f"可用范围 {report['首个可用地址']} ~ {report['末个可用地址']}；"
                    f"地址总数 {report['地址总数']}（{report['地址数表达式']}）"
                )
                st.caption(f"说明：{report['说明']}")
                st.dataframe(_rows_from_mapping(report), use_container_width=True, hide_index=True)
                _download_json(report, "ip_subnet", "导出网段计算 JSON")
                render_success_feedback("网段计算完成")
            except Exception as exc:
                render_error_feedback(f"网段计算失败: {exc}")

        st.divider()
        st.caption("EUI-64：按 MAC 推导 SLAAC 地址，只适用于 /64 前缀。")
        mac_col, prefix_col = st.columns([2, 2])
        with mac_col:
            mac = st.text_input("MAC 地址", value="00:11:22:33:44:55", key="ip_parity_mac")
        with prefix_col:
            prefix = st.text_input("IPv6 前缀", value="2001:db8::/64", key="ip_parity_prefix")
        if primary_action_button("推导 EUI-64", key="ip_parity_eui64_btn"):
            try:
                address = ipv6_eui64(mac, prefix)
                st.caption(f"EUI-64 地址: {address}")
                st.caption("U/L 位已翻转，中间插入 ff:fe；这是本地推导，不代表设备实际已分配该地址。")
                render_success_feedback("EUI-64 推导完成")
            except Exception as exc:
                render_error_feedback(f"EUI-64 推导失败: {exc}")

    with extract_tab:
        st.caption("把 Nginx / 防火墙 / CDN 日志整段粘进来，本地提取 IPv4 与 IPv6，按首次出现顺序去重。")
        st.text_area(
            "原始日志或 IP 列表，每行一个",
            value=_SAMPLE_LOG,
            height=180,
            key="ip_parity_log_text",
        )
        max_items = st.number_input(
            "最多展示唯一 IP", min_value=1, max_value=200, value=50, step=1, key="ip_parity_log_limit"
        )
        if primary_action_button("提取 IP", key="ip_parity_extract_btn"):
            try:
                result = extract_ips(st.session_state.ip_parity_log_text, limit=int(max_items))
                c1, c2, c3 = st.columns(3)
                c1.metric("唯一 IP", str(result["唯一IP数"]))
                c2.metric("总匹配", str(result["总匹配次数"]))
                c3.metric("扫描字符", f"{result['扫描字符数']:,}")
                preview = ", ".join(row["IP"] for row in result["结果"][:8])
                st.caption(f"提取到的 IP: {preview or '无'}")
                st.caption(result["说明"])
                if result["结果"]:
                    st.dataframe(result["结果"], use_container_width=True, hide_index=True)
                    grouped = group_ips_by_prefix(result["结果"])
                    st.caption("按 /24（IPv4）或 /64（IPv6）聚合: " + "; ".join(
                        f"{row['网段']} → {row['出现次数']} 次" for row in grouped[:8]
                    ))
                _download_json(result, "ip_extract", "导出提取结果 JSON")
                render_success_feedback("日志 IP 提取完成")
            except Exception as exc:
                render_error_feedback(f"提取失败: {exc}")
        st.caption("注意：单次最多扫描 20 万字符、展示 200 个唯一 IP；超出会截断并提示，不做第三方情报查询。")

    with region_tab:
        st.caption("ip2region 风格五字段：国家|省份|城市|运营商|ISO。把两个数据源的结果并列，逐字段找分歧。")
        st.text_input("来源 A（五字段）", value=_SAMPLE_REGION_A, key="ip_parity_region_a")
        st.text_input("来源 B（五字段）", value=_SAMPLE_REGION_B, key="ip_parity_region_b")
        if primary_action_button("对照两个来源", key="ip_parity_region_btn"):
            try:
                left = parse_region_record(st.session_state.ip_parity_region_a)
                right = parse_region_record(st.session_state.ip_parity_region_b)
                compared = compare_region_sources({"来源 A": left, "来源 B": right})
                verdict = "完全一致" if compared["完全一致"] else f"{compared['分歧字段数']} 个字段有分歧"
                st.caption(f"对照结果: {verdict}")
                st.caption("；".join(row["展示"] for row in compared["字段对照"]))
                st.dataframe(_rows_from_mapping({
                    row["字段"]: "一致" if row["一致"] else "有分歧"
                    for row in compared["字段对照"]
                }), use_container_width=True, hide_index=True)
                _download_json(compared, "ip_region_compare", "导出归属对照 JSON")
                render_success_feedback("归属对照完成")
            except Exception as exc:
                render_error_feedback(f"归属对照失败: {exc}")

        st.divider()
        st.caption("也可以从零散字段生成标准五格式，便于复制到测试用例或报告。")
        c1, c2 = st.columns(2)
        with c1:
            country = st.text_input("国家", value="中国", key="ip_parity_region_country")
            province = st.text_input("省份", value="广东省", key="ip_parity_region_province")
        with c2:
            city = st.text_input("城市", value="深圳市", key="ip_parity_region_city")
            isp = st.text_input("运营商", value="中国电信", key="ip_parity_region_isp")
        code = st.text_input("ISO 两位代码", value="CN", key="ip_parity_region_code")
        if primary_action_button("生成五字段格式", key="ip_parity_region_make_btn"):
            record = region_record(country, province, city, isp, code)
            st.caption(f"五字段归属: {record['展示']}")
            st.caption("字段里的竖线会替换成斜杠，避免破坏分隔符；缺失字段填「未知」。")
            render_success_feedback("五字段归属已生成")
        st.caption("注意：离线归属是靠数据源提供的，本工具只做格式归一与并列对照，不保证数据本身正确。")

    with whois_tab:
        st.caption("先识别该查哪类对象，再解析你粘贴的原始 WHOIS 文本。本页不联网、不替你查询注册局。")
        whois_target = st.text_input("域名 / TLD / IP / ASN", value="8.8.8.8", key="ip_parity_whois_target")
        if primary_action_button("识别查询对象", key="ip_parity_whois_classify_btn"):
            try:
                classification = classify_whois_target(whois_target)
                st.caption(
                    f"对象类型: {classification['对象说明']} | "
                    f"建议服务器: {classification['建议服务器']} | "
                    f"默认超时 {classification['默认超时秒']} 秒"
                )
                st.caption(classification["说明"])
                render_info_feedback("服务器提示仅供核对，需在注册局或本机 whois 客户端实际查询。", title="离线提示")
            except Exception as exc:
                render_error_feedback(f"识别失败: {exc}")

        st.divider()
        whois_text = st.text_area(
            "粘贴原始 WHOIS 返回（可含 % 注释行）",
            height=180,
            key="ip_parity_whois_text",
            placeholder="Domain Name: EXAMPLE.COM\nRegistrar: Example Registrar\nCreation Date: 1995-08-14T04:00:00Z\nDomain Status: clientTransferProhibited\nName Server: A.IANA-SERVERS.NET",
        )
        if primary_action_button("解析原始记录", key="ip_parity_whois_parse_btn"):
            try:
                parsed = parse_whois_text(whois_text)
                st.caption(
                    f"解析到 {len(parsed['字段'])} 个字段、{len(parsed['状态'])} 个状态、"
                    f"{len(parsed['域名服务器'])} 个域名服务器；{parsed['说明']}"
                )
                if parsed["字段"]:
                    st.dataframe(_rows_from_mapping(parsed["字段"]), use_container_width=True, hide_index=True)
                st.caption("状态: " + (", ".join(parsed["状态"]) or "未识别"))
                st.caption("域名服务器: " + (", ".join(parsed["域名服务器"]) or "未识别"))
                st.json(parsed)
                _download_json(parsed, "whois_parse", "导出 WHOIS 解析 JSON")
                render_success_feedback("WHOIS 原始记录解析完成")
            except Exception as exc:
                render_error_feedback(f"解析失败: {exc}")
        st.caption("注意：WHOIS 没有统一字段标准，这里只认常见英文/中文字段名；正式结论须以注册局原始返回为准。")
