from __future__ import annotations

import html
import json
import re
from datetime import datetime
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from qa_toolkit.core.regex_registry import (
    get_code_language,
    get_code_languages,
    get_pattern_presets,
    get_registry_summary,
    get_sample_cases,
)
from qa_toolkit.support.documentation import show_doc
from qa_toolkit.ui.components.status_feedback import (
    push_status_feedback,
    render_error_feedback,
    render_flash_status_feedback,
    render_info_feedback,
    render_warning_feedback,
)
from qa_toolkit.utils.regex_tools import (
    DEFAULT_TIMEOUT_MS,
    MAX_MATCH_RECORDS,
    MAX_TEXT_CHARS,
    REGEX_ENGINE_NOTES,
    analyze_regex,
    build_input_signature,
    build_regex_code,
    build_regex_flags,
    explain_regex_pattern,
    generate_regex_from_examples,
    get_regex_quick_reference,
    parse_example_items,
    safe_csv_cell,
    suggest_field_patterns,
)

DEFAULT_STATE = {
    "regex_tool_pattern": "",
    "regex_tool_text": "",
    "regex_tool_selected_preset": "自定义",
    "regex_tool_selected_sample": "接口响应字段提取",
    "regex_tool_global_match": True,
    "regex_tool_ignore_case": False,
    "regex_tool_multiline": False,
    "regex_tool_dotall": False,
    "regex_tool_enable_replacement": False,
    "regex_tool_replacement_text": "",
    "regex_tool_replace_all": True,
    "regex_tool_replace_scope": "全部匹配",
    "regex_tool_recent_patterns": [],
    "regex_tool_recent_choice": "",
    "regex_tool_favorites": [],
    "regex_tool_favorite_name": "",
    "regex_tool_favorite_note": "",
    "regex_tool_favorite_import_text": "",
    "regex_tool_test_result": None,
    "regex_tool_test_error": "",
    "regex_tool_codegen_source": "沿用测试页表达式",
    "regex_tool_codegen_preset": "邮箱地址",
    "regex_tool_codegen_custom_pattern": "",
    "regex_tool_codegen_language": "Python",
    "regex_tool_codegen_operation": "匹配",
    "regex_tool_codegen_flags": [],
    "regex_tool_codegen_global_match": "全局匹配",
    "regex_tool_codegen_replacement": "",
    "regex_tool_generated_code": None,
    "regex_tool_examples_source": "",
    "regex_tool_examples_input": "",
    "regex_tool_generated_example_result": None,
    "regex_tool_examples_error": "",
    "regex_tool_quick_field_name": "",
    "regex_tool_quick_extract_source": "",
    "regex_tool_quick_extract_result": [],
    "regex_tool_quick_extract_error": "",
    "regex_tool_context_chars": 40,
    "regex_tool_max_windows": 6,
    "regex_tool_explain_pattern": "",
    "regex_tool_explain_result": None,
}

# 兼容旧导入的只读视图；页面运行时通过注册表取值，支持业务方注册新样例。
SAMPLE_CASES = get_sample_cases()

CODE_LANGUAGE_MAP = {
    "JavaScript": "javascript",
    "Python": "python",
    "PHP": "php",
    "Java": "java",
    "Go": "go",
    "C#": "csharp",
    "Ruby": "ruby",
}

MAX_MATCH_PREVIEW_ROWS = 500
MAX_UNIQUE_PREVIEW_ROWS = 200
REGEX_FLASH_SLOT = "regex_tester"


def _ensure_defaults():
    for key, value in DEFAULT_STATE.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _flash_regex_feedback(kind: str, description: str, title: str | None = None) -> None:
    push_status_feedback(REGEX_FLASH_SLOT, kind, description, title=title)


def _reset_playground_result() -> None:
    st.session_state.regex_tool_test_result = None
    st.session_state.regex_tool_test_error = ""


def _load_selected_preset():
    preset_name = st.session_state.regex_tool_selected_preset
    if preset_name != "自定义":
        st.session_state.regex_tool_pattern = get_pattern_presets()[preset_name].pattern
        _reset_playground_result()


def _load_selected_sample():
    sample = get_sample_cases()[st.session_state.regex_tool_selected_sample]
    st.session_state.regex_tool_pattern = sample.pattern
    st.session_state.regex_tool_text = sample.text
    st.session_state.regex_tool_enable_replacement = True
    st.session_state.regex_tool_replacement_text = sample.replacement
    st.session_state.regex_tool_replace_scope = "全部匹配"
    st.session_state.regex_tool_replace_all = True
    _reset_playground_result()


def _apply_recent_pattern():
    if st.session_state.regex_tool_recent_choice:
        st.session_state.regex_tool_pattern = st.session_state.regex_tool_recent_choice
        _reset_playground_result()


def _clear_playground():
    st.session_state.regex_tool_pattern = ""
    st.session_state.regex_tool_text = ""
    st.session_state.regex_tool_selected_preset = "自定义"
    st.session_state.regex_tool_enable_replacement = False
    st.session_state.regex_tool_replacement_text = ""
    st.session_state.regex_tool_replace_scope = "全部匹配"
    st.session_state.regex_tool_replace_all = True
    _reset_playground_result()


def _explain_current_pattern():
    """把「表达式测试」页当前表达式带入详解。"""
    st.session_state.regex_tool_explain_pattern = st.session_state.regex_tool_pattern or ""


def _apply_explained_pattern():
    """把详解里的表达式带回测试页，便于接着跑匹配。"""
    st.session_state.regex_tool_pattern = st.session_state.regex_tool_explain_pattern or ""
    _reset_playground_result()


def _clear_codegen():
    st.session_state.regex_tool_generated_code = None
    st.session_state.regex_tool_codegen_custom_pattern = ""
    st.session_state.regex_tool_codegen_replacement = ""
    st.session_state.regex_tool_codegen_flags = []


def _clear_examples():
    st.session_state.regex_tool_examples_source = ""
    st.session_state.regex_tool_examples_input = ""
    st.session_state.regex_tool_generated_example_result = None
    st.session_state.regex_tool_examples_error = ""


def _filter_flags_for_language(language: str, selected_flags: List[str]) -> List[str]:
    """仅保留目标语言支持的 flags；切换语言后旧 flag 不再适用。"""
    supported = get_code_languages().get(language)
    flags = supported.flags if supported else {}
    return [flag for flag in (selected_flags or []) if flag in flags]


def _favorite_at(favorites: List[dict], index: int) -> dict:
    """带边界校验地读取收藏项，避免陈旧索引越界。"""
    if not isinstance(index, int) or not 0 <= index < len(favorites):
        return {}
    return favorites[index]


def _favorite_context() -> Dict[str, Any]:
    """收藏项连同运行上下文一起保存，避免只留一个孤零零的表达式。"""
    return {
        "ignore_case": bool(st.session_state.regex_tool_ignore_case),
        "multiline": bool(st.session_state.regex_tool_multiline),
        "dotall": bool(st.session_state.regex_tool_dotall),
        "global_match": bool(st.session_state.regex_tool_global_match),
        "text": st.session_state.regex_tool_text,
        "replacement_enabled": bool(st.session_state.regex_tool_enable_replacement),
        "replacement": st.session_state.regex_tool_replacement_text,
        "replace_all": bool(st.session_state.regex_tool_replace_all),
    }


def _add_current_favorite():
    pattern = st.session_state.regex_tool_pattern.strip()
    if not pattern:
        _flash_regex_feedback("warning", "当前没有可收藏的表达式。", title="收藏失败")
        return

    name = st.session_state.regex_tool_favorite_name.strip() or f"收藏表达式 {len(st.session_state.regex_tool_favorites) + 1}"
    note = st.session_state.regex_tool_favorite_note.strip()

    favorites = [item for item in st.session_state.regex_tool_favorites if item["pattern"] != pattern]
    favorites.insert(0, {"name": name, "pattern": pattern, "note": note, **_favorite_context()})
    st.session_state.regex_tool_favorites = favorites[:20]
    st.session_state.regex_tool_favorite_name = ""
    st.session_state.regex_tool_favorite_note = ""
    _flash_regex_feedback("success", "已加入收藏夹。", title="收藏成功")


def _apply_favorite(index: int):
    favorite = _favorite_at(list(st.session_state.regex_tool_favorites), index)
    if not favorite:
        return
    st.session_state.regex_tool_pattern = favorite["pattern"]
    # 旧版收藏项只有 pattern，用默认值补齐上下文，保持向后兼容。
    context = _favorite_context()
    for key, default in context.items():
        st.session_state[f"regex_tool_{key}"] = favorite.get(key, default)
    st.session_state.regex_tool_replace_scope = (
        "全部匹配" if st.session_state.regex_tool_replace_all else "仅首个匹配"
    )
    _reset_playground_result()


def _delete_favorite(index: int):
    favorites = list(st.session_state.regex_tool_favorites)
    if 0 <= index < len(favorites):
        favorites.pop(index)
    st.session_state.regex_tool_favorites = favorites


def _import_favorites():
    raw_text = st.session_state.regex_tool_favorite_import_text.strip()
    if not raw_text:
        _flash_regex_feedback("warning", "请先粘贴收藏夹 JSON。", title="导入失败")
        return

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        _flash_regex_feedback("error", f"收藏夹 JSON 解析失败: {exc}", title="导入失败")
        return

    if not isinstance(payload, list):
        _flash_regex_feedback("error", "收藏夹 JSON 需要是数组格式。", title="导入失败")
        return

    imported_items = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        pattern = str(item.get("pattern", "")).strip()
        if not pattern:
            continue
        imported = {
            "name": str(item.get("name", "")).strip() or f"导入表达式 {len(imported_items) + 1}",
            "pattern": pattern,
            "note": str(item.get("note", "")).strip(),
        }
        for key, default in _favorite_context().items():
            imported[key] = item.get(key, default)
        imported_items.append(imported)

    if not imported_items:
        _flash_regex_feedback("warning", "没有导入到有效的收藏项。", title="导入结果")
        return

    merged = imported_items + list(st.session_state.regex_tool_favorites)
    deduped: List[Dict[str, str]] = []
    seen_patterns = set()
    for item in merged:
        if item["pattern"] in seen_patterns:
            continue
        seen_patterns.add(item["pattern"])
        deduped.append(item)

    st.session_state.regex_tool_favorites = deduped[:20]
    st.session_state.regex_tool_favorite_import_text = ""
    _flash_regex_feedback("success", f"已导入 {len(imported_items)} 条收藏。", title="导入完成")


def _push_recent_pattern(pattern: str):
    normalized = pattern.strip()
    if not normalized:
        return

    history = list(st.session_state.regex_tool_recent_patterns)
    history = [item for item in history if item != normalized]
    history.insert(0, normalized)
    st.session_state.regex_tool_recent_patterns = history[:8]
    st.session_state.regex_tool_recent_choice = normalized


def _apply_replaced_text(text: str) -> None:
    st.session_state.regex_tool_text = text
    _reset_playground_result()
    _flash_regex_feedback("success", "已用替换结果覆盖测试文本。", title="回填成功")


def _apply_generated_pattern_to_playground(pattern: str, source_text: str) -> None:
    st.session_state.regex_tool_pattern = pattern
    st.session_state.regex_tool_text = source_text
    _reset_playground_result()
    _flash_regex_feedback("success", "已把生成结果带回测试页表达式和测试文本。", title="回填成功")


def _copy_text_to_quick_extract(source_text: str) -> None:
    st.session_state.regex_tool_quick_extract_source = source_text


def _apply_quick_candidate_to_playground(pattern: str, source_text: str) -> None:
    st.session_state.regex_tool_pattern = pattern
    st.session_state.regex_tool_text = source_text
    _reset_playground_result()
    _flash_regex_feedback("success", "已带回测试页。", title="回填成功")


def _resolve_codegen_pattern() -> str:
    source = st.session_state.regex_tool_codegen_source
    if source == "沿用测试页表达式":
        return st.session_state.regex_tool_pattern.strip()
    if source == "预定义模式":
        return get_pattern_presets()[st.session_state.regex_tool_codegen_preset].pattern
    return st.session_state.regex_tool_codegen_custom_pattern.strip()


def _build_match_dataframe(result: Dict[str, Any], limit: int | None = None) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for item in result["matches"][:limit] if limit else result["matches"]:
        group_summary = ", ".join(
            f"{group['index']}={repr(group['value'])}" for group in item["groups"]
        ) or "-"
        named_summary = json.dumps(item["named_groups"], ensure_ascii=False) if item["named_groups"] else "-"
        rows.append(
            {
                "序号": item["index"],
                "匹配文本": item["match_text"],
                "位置": f"{item['start']}-{item['end']}",
                "行:列": f"{item['line']}:{item['column']}",
                "长度": item["length"],
                "捕获组": group_summary,
                "命名分组": named_summary,
            }
        )
    return pd.DataFrame(rows)


def _build_match_csv(result: Dict[str, Any]) -> str:
    frame = _build_match_dataframe(result).copy()
    for column in ("匹配文本", "捕获组", "命名分组"):
        frame[column] = frame[column].map(safe_csv_cell)
    return frame.to_csv(index=False)


def _build_unique_csv(result: Dict[str, Any]) -> str:
    rows = result["unique_matches"]
    if not rows:
        return "match_text,count\n"
    frame = pd.DataFrame(rows).copy()
    frame["match_text"] = frame["match_text"].map(safe_csv_cell)
    return frame.to_csv(index=False)


def _current_result_signature() -> str:
    replacement = (
        st.session_state.regex_tool_replacement_text
        if st.session_state.regex_tool_enable_replacement else None
    )
    return build_input_signature(
        st.session_state.regex_tool_pattern,
        st.session_state.regex_tool_text,
        flags=build_regex_flags(
            ignore_case=st.session_state.regex_tool_ignore_case,
            multiline=st.session_state.regex_tool_multiline,
            dotall=st.session_state.regex_tool_dotall,
        ),
        global_match=st.session_state.regex_tool_global_match,
        replacement=replacement,
        replace_all=st.session_state.regex_tool_replace_scope == "全部匹配",
        context_chars=int(st.session_state.regex_tool_context_chars),
        max_windows=int(st.session_state.regex_tool_max_windows),
    )


def _render_result_summary(result: Dict[str, Any]):
    metrics = st.columns(6)
    truncated = result.get("truncated", False)
    metrics[0].metric("匹配数", f"{result['match_count']}+" if truncated else result["match_count"])
    metrics[1].metric("唯一值", result["unique_match_count"])
    metrics[2].metric("捕获组", result["group_count"])
    metrics[3].metric("命名组", len(result["named_group_names"]))
    metrics[4].metric("耗时", f"{result['execution_ms']:.3f} ms")
    metrics[5].metric("模式", "全局" if result["global_match"] else "首个")

    if truncated:
        total = result.get("total_match_count")
        total_text = str(total) if total is not None else "未知（统计超时）"
        st.caption(f"匹配数已截断：展示前 {result['match_count']} 条 / 共 {total_text} 条；唯一值基于截断样本。")

    if result["flags_display"]:
        st.caption("已启用 flags: " + " / ".join(result["flags_display"]))
    for warning_item in result.get("risk_warnings", []):
        if warning_item["level"] == "warning":
            render_warning_feedback(warning_item["message"], title=warning_item["title"])
        else:
            render_info_feedback(warning_item["message"], title=warning_item["title"])
    if result["zero_length_match_count"]:
        render_warning_feedback(
            f"检测到 {result['zero_length_match_count']} 个零宽匹配，表达式可能在空位置反复命中。",
            title="零宽匹配提醒",
        )
    if not result["has_match"]:
        render_info_feedback("当前文本未命中任何结果，可以切换 flags 或调小约束后重试。", title="匹配结果")


def _render_playground_result():
    result = st.session_state.regex_tool_test_result
    if not result:
        return

    if result.get("signature") and result["signature"] != _current_result_signature():
        render_info_feedback("输入已变更，请重新点击“运行正则测试”。", title="结果已过期")
        return

    st.markdown("### 运行结果")
    _render_result_summary(result)
    st.markdown(result["preview_html"], unsafe_allow_html=True)
    st.download_button(
        "下载分析结果 JSON",
        data=json.dumps(result, ensure_ascii=False, indent=2, default=str),
        file_name=f"regex_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
        mime="application/json",
    )

    matches_tab, unique_tab, replace_tab = st.tabs(["匹配明细", "唯一值提取", "替换预览"])
    with matches_tab:
        if result["matches"]:
            match_df = _build_match_dataframe(result, limit=MAX_MATCH_PREVIEW_ROWS)
            if result["match_count"] > MAX_MATCH_PREVIEW_ROWS:
                st.caption(f"当前仅预览前 {MAX_MATCH_PREVIEW_ROWS} 条匹配，完整数据请下载 CSV。")
            st.dataframe(match_df, use_container_width=True, hide_index=True)
            st.download_button(
                "下载匹配明细 CSV",
                data=_build_match_csv(result).encode("utf-8-sig"),
                file_name=f"regex_matches_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
            )
        else:
            render_info_feedback("暂无匹配明细。", title="匹配明细")

    with unique_tab:
        if result["unique_matches"]:
            unique_df = pd.DataFrame(result["unique_matches"][:MAX_UNIQUE_PREVIEW_ROWS])
            if result["unique_match_count"] > MAX_UNIQUE_PREVIEW_ROWS:
                st.caption(f"当前仅预览前 {MAX_UNIQUE_PREVIEW_ROWS} 条唯一值，完整数据请下载 CSV。")
            st.dataframe(unique_df, use_container_width=True, hide_index=True)
            st.download_button(
                "下载唯一值 CSV",
                data=_build_unique_csv(result).encode("utf-8-sig"),
                file_name=f"regex_unique_matches_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
            )
        else:
            render_info_feedback("当前没有可提取的唯一值。", title="唯一值提取")

    with replace_tab:
        replacement_result = result.get("replacement")
        if not replacement_result:
            render_info_feedback("未启用替换预览。勾选“启用替换预览”后可查看替换结果。", title="替换预览")
            return

        replace_cols = st.columns(3)
        replace_cols[0].metric("替换次数", replacement_result["count"])
        replace_cols[1].metric("替换范围", replacement_result["mode"])
        replace_cols[2].metric("结果长度", len(replacement_result["text"]))

        st.text_area(
            "替换后的文本",
            value=replacement_result["text"],
            height=220,
            disabled=True,
        )
        action_col1, action_col2 = st.columns(2)
        with action_col1:
            st.button(
                "用替换结果覆盖测试文本",
                key="regex_tool_apply_replaced_text",
                use_container_width=True,
                on_click=_apply_replaced_text,
                args=(replacement_result["text"],),
            )
        with action_col2:
            st.download_button(
                "下载替换结果",
                data=replacement_result["text"],
                file_name=f"regex_replace_result_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
                mime="text/plain",
                use_container_width=True,
            )

        if replacement_result["diff"]:
            st.markdown("### 替换前后 Diff")
            st.code(replacement_result["diff"], language="diff")
        else:
            st.caption("替换结果与原文一致，没有生成 diff。")


def _render_favorites_panel():
    with st.expander("收藏夹", expanded=False):
        st.text_input("收藏名称", key="regex_tool_favorite_name", placeholder="例如: 订单号提取")
        st.text_input("备注", key="regex_tool_favorite_note", placeholder="例如: 适用于 OMS 返回 / 日志脱敏")
        st.button("收藏当前表达式", key="regex_tool_add_favorite", use_container_width=True, on_click=_add_current_favorite)

        favorites = st.session_state.regex_tool_favorites
        if favorites:
            st.download_button(
                "导出收藏夹 JSON",
                data=json.dumps(favorites, ensure_ascii=False, indent=2),
                file_name=f"regex_favorites_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                mime="application/json",
                use_container_width=True,
            )
            for index, item in enumerate(favorites):
                st.markdown(f"**{item['name']}**")
                st.code(item["pattern"], language="regex")
                if item["note"]:
                    st.caption(item["note"])
                button_col1, button_col2 = st.columns(2)
                with button_col1:
                    st.button(
                        "应用",
                        key=f"regex_tool_apply_favorite_{index}",
                        use_container_width=True,
                        on_click=_apply_favorite,
                        args=(index,),
                    )
                with button_col2:
                    st.button(
                        "删除",
                        key=f"regex_tool_delete_favorite_{index}",
                        use_container_width=True,
                        on_click=_delete_favorite,
                        args=(index,),
                    )
        else:
            st.caption("还没有收藏的表达式。")

        st.text_area(
            "导入收藏夹 JSON",
            key="regex_tool_favorite_import_text",
            height=120,
            placeholder='例如: [{"name":"订单号","pattern":"ORD-\\\\d+","note":"OMS"}]',
        )
        st.button("导入收藏夹", key="regex_tool_import_favorites", use_container_width=True, on_click=_import_favorites)


def _run_playground():
    pattern = st.session_state.regex_tool_pattern
    text = st.session_state.regex_tool_text
    if not pattern.strip():
        st.session_state.regex_tool_test_result = None
        st.session_state.regex_tool_test_error = "请输入正则表达式。"
        return
    if not text:
        st.session_state.regex_tool_test_result = None
        st.session_state.regex_tool_test_error = "请输入测试文本。"
        return

    try:
        replacement = None
        if st.session_state.regex_tool_enable_replacement:
            replacement = st.session_state.regex_tool_replacement_text

        # 运行时保护统一在核心层执行：regex 模块方法级 timeout + 文本长度上限。
        # 页面层不再用字符串黑名单，避免 (a|aa)+$ 这类模式绕过保护卡死线程。
        result = analyze_regex(
            pattern,
            text,
            global_match=bool(st.session_state.regex_tool_global_match),
            ignore_case=bool(st.session_state.regex_tool_ignore_case),
            multiline=bool(st.session_state.regex_tool_multiline),
            dotall=bool(st.session_state.regex_tool_dotall),
            replacement=replacement,
            replace_all=st.session_state.regex_tool_replace_scope == "全部匹配",
            timeout_ms=DEFAULT_TIMEOUT_MS,
            context_chars=int(st.session_state.regex_tool_context_chars),
            max_windows=int(st.session_state.regex_tool_max_windows),
        )
        if result.get("error"):
            st.session_state.regex_tool_test_result = None
            st.session_state.regex_tool_test_error = result["error"]
            return
        st.session_state.regex_tool_test_result = result
        st.session_state.regex_tool_test_error = ""
        _push_recent_pattern(pattern)
    except (ValueError, OverflowError) as exc:
        st.session_state.regex_tool_test_result = None
        st.session_state.regex_tool_test_error = f"运行参数无效: {exc}"


def _render_explain_tab():
    """逐 token 大白话解释表达式（借鉴 regexr 悬停详情 / explainer 编号解释）。"""
    st.markdown(
        "粘贴任意表达式，逐段看懂它的含义——"
        "把鼠标移到彩色片段上可看大白话解释，表格列出每一段的类别与说明。"
    )
    explain_col, action_col = st.columns([3, 1])
    with explain_col:
        st.text_input(
            "要解释的表达式",
            key="regex_tool_explain_pattern",
            placeholder=r"例如: ^(?P<id>ORD-\d{6})[A-Za-z]+?$",
        )
    with action_col:
        st.write("")
        st.button(
            "带入测试页表达式", key="regex_tool_explain_from_test",
            use_container_width=True, on_click=_explain_current_pattern,
        )

    pattern = st.session_state.regex_tool_explain_pattern
    st.session_state.regex_tool_explain_result = None

    if not pattern:
        st.info("输入表达式后，这里会给出逐段解释；非法或不完整的表达式同样可以解析。")
    else:
        explanation = explain_regex_pattern(pattern)
        st.session_state.regex_tool_explain_result = explanation
        st.caption(f"共解析出 {explanation['token_count']} 个片段。")

        # 借鉴 regexr：把各片段拼成可悬停的彩色徽标，title 属性承载大白话解释。
        kind_colors = {
            "anchor": "#7c3aed", "class": "#2563eb", "charclass": "#0891b2",
            "quantifier": "#c2410c", "group": "#15803d", "lookaround": "#a16207",
            "alternation": "#be123c", "wildcard": "#4f46e5", "escape": "#0f766e",
            "backref": "#7e22ce", "comment": "#64748b", "literal": "#334155", "flag": "#b45309",
        }
        badges = []
        for token_item in explanation["tokens"]:
            color = kind_colors.get(token_item["kind"], "#334155")
            hover = token_item["description"]
            if token_item["tip"]:
                hover += "；" + token_item["tip"]
            safe_token = html.escape(token_item["token"]).replace(" ", "&nbsp;")
            safe_hover = html.escape(hover, quote=True)
            badges.append(
                f'<code title="{safe_hover}" style="display:inline-block;padding:2px 6px;margin:2px 3px 2px 0;'
                f'border-radius:5px;background:{color};color:#fff;font-size:13px;cursor:help;">{safe_token}</code>'
            )
        st.markdown("".join(badges), unsafe_allow_html=True)
        st.caption("提示：彩色片段按类别着色，鼠标悬停查看该段含义。")

        rows = [
            {
                "序号": token_item["index"],
                "片段": token_item["token"],
                "类别": token_item["label"],
                "说明": token_item["description"],
                "提示": token_item["tip"],
            }
            for token_item in explanation["tokens"]
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)

        st.button(
            "带回测试页继续验证", key="regex_tool_explain_apply",
            use_container_width=True, on_click=_apply_explained_pattern,
        )

    with st.expander("语法速查表", expanded=False):
        ref_rows = [
            {"语法": item["syntax"], "含义": item["meaning"]}
            for item in get_regex_quick_reference()
        ]
        st.dataframe(ref_rows, use_container_width=True, hide_index=True)

    with st.expander("引擎差异与注意事项", expanded=False):
        for note in REGEX_ENGINE_NOTES:
            st.markdown(f"- {html.escape(note)}")


def _render_playground_tab():
    left_col, right_col = st.columns([1.45, 1])

    with left_col:
        preset_col1, preset_col2 = st.columns([2, 1])
        preset_col1.selectbox(
            "预定义模式",
            ["自定义"] + list(get_pattern_presets().keys()),
            key="regex_tool_selected_preset",
        )
        with preset_col2:
            st.write("")
            st.button("载入模式", key="regex_tool_load_preset", use_container_width=True, on_click=_load_selected_preset)

        st.text_input(
            "正则表达式",
            key="regex_tool_pattern",
            placeholder=r"例如: ^[A-Za-z0-9_]+$ 或 (?P<id>ORD-\d+)",
        )

        sample_col1, sample_col2 = st.columns([2, 1])
        sample_col1.selectbox(
            "QA 场景示例",
            list(get_sample_cases().keys()),
            key="regex_tool_selected_sample",
        )
        with sample_col2:
            st.write("")
            st.button("载入示例", key="regex_tool_load_sample", use_container_width=True, on_click=_load_selected_sample)

        st.text_area(
            "测试文本",
            key="regex_tool_text",
            height=260,
            placeholder="粘贴接口返回、日志片段、URL、页面文本或配置内容...",
        )

    with right_col:
        st.markdown("### 运行选项")
        option_cols = st.columns(2)
        option_cols[0].checkbox("全局匹配", key="regex_tool_global_match")
        option_cols[1].checkbox("忽略大小写", key="regex_tool_ignore_case")
        option_cols[0].checkbox("多行模式", key="regex_tool_multiline")
        option_cols[1].checkbox("点号匹配换行", key="regex_tool_dotall")

        st.markdown("### 替换预览")
        st.checkbox("启用替换预览", key="regex_tool_enable_replacement")
        st.text_input(
            "替换文本",
            key="regex_tool_replacement_text",
            placeholder="留空可用于删除命中的内容",
            disabled=not st.session_state.regex_tool_enable_replacement,
        )
        st.radio(
            "替换范围",
            ["全部匹配", "仅首个匹配"],
            horizontal=True,
            key="regex_tool_replace_scope",
            disabled=not st.session_state.regex_tool_enable_replacement,
        )
        st.session_state.regex_tool_replace_all = st.session_state.regex_tool_replace_scope == "全部匹配"

        st.markdown("### 最近使用")
        history = st.session_state.regex_tool_recent_patterns
        if history:
            if st.session_state.regex_tool_recent_choice not in history:
                st.session_state.regex_tool_recent_choice = history[0]
            st.selectbox(
                "最近使用过的表达式",
                history,
                key="regex_tool_recent_choice",
            )
            st.button("应用最近表达式", key="regex_tool_apply_recent", use_container_width=True, on_click=_apply_recent_pattern)
        else:
            st.caption("本次会话里运行成功的表达式会出现在这里。")

        with st.expander("实用提示", expanded=False):
            st.markdown(
                "- 先用预定义模式或 QA 场景示例快速起步。\n"
                "- 命名分组建议用 `(?P<name>...)`，结果表会直接展开。\n"
                "- 替换预览支持空字符串，可直接验证脱敏和清洗规则。\n"
                f"- 文本超过 {MAX_TEXT_CHARS} 字符会拒绝执行；单次运行上限 {DEFAULT_TIMEOUT_MS} 毫秒。\n"
                "- 大文本只高亮匹配附近上下文，可在下面调整窗口数与上下文长度。"
            )
            st.number_input(
                "高亮上下文字符数", min_value=0, max_value=500, step=10,
                key="regex_tool_context_chars",
            )
            st.number_input(
                "高亮窗口数", min_value=1, max_value=50, step=1,
                key="regex_tool_max_windows",
            )
            summary = get_registry_summary()
            st.caption(
                f"当前扩展点：预定义模式 {len(summary['presets'])} 个 / "
                f"QA 样例 {len(summary['samples'])} 个 / "
                f"代码语言 {len(summary['languages'])} 种 / "
                f"字段提取规则 {len(summary['extractors'])} 条。"
            )

        _render_favorites_panel()

    action_col1, action_col2 = st.columns(2)
    with action_col1:
        st.button("运行正则测试", key="regex_tool_run", use_container_width=True, on_click=_run_playground)
    with action_col2:
        st.button("清空当前输入", key="regex_tool_clear", use_container_width=True, on_click=_clear_playground)

    if st.session_state.regex_tool_test_error:
        render_error_feedback(st.session_state.regex_tool_test_error, title="运行失败")

    _render_playground_result()


def _render_codegen_tab():
    left_col, right_col = st.columns([1.1, 1])

    with left_col:
        st.radio(
            "表达式来源",
            ["沿用测试页表达式", "预定义模式", "手动输入"],
            key="regex_tool_codegen_source",
        )

        if st.session_state.regex_tool_codegen_source == "预定义模式":
            st.selectbox(
                "选择预定义模式",
                list(get_pattern_presets().keys()),
                key="regex_tool_codegen_preset",
            )
            st.code(get_pattern_presets()[st.session_state.regex_tool_codegen_preset].pattern)
        elif st.session_state.regex_tool_codegen_source == "手动输入":
            st.text_input(
                "输入表达式",
                key="regex_tool_codegen_custom_pattern",
                placeholder=r"例如: (?P<order_id>ORD-\d+)",
            )
        else:
            current_pattern = st.session_state.regex_tool_pattern.strip()
            st.caption("沿用测试页当前表达式")
            st.code(current_pattern or "(当前为空)")

        st.selectbox(
            "目标语言",
            list(get_code_languages().keys()),
            key="regex_tool_codegen_language",
        )
        st.radio(
            "匹配范围",
            ["全局匹配", "首个匹配"],
            key="regex_tool_codegen_global_match",
            horizontal=True,
        )
        st.radio(
            "操作类型",
            ["匹配", "测试", "替换"],
            key="regex_tool_codegen_operation",
            horizontal=True,
        )
        st.text_input(
            "替换文本",
            key="regex_tool_codegen_replacement",
            placeholder="仅替换操作需要，可留空",
            disabled=st.session_state.regex_tool_codegen_operation != "替换",
        )

    with right_col:
        language = st.session_state.regex_tool_codegen_language
        flag_options = list(get_code_language(language).flags.keys())
        # 目标语言切换后剔除旧语言专属 flag，避免生成时 KeyError
        current_flags = _filter_flags_for_language(language, st.session_state.get("regex_tool_codegen_flags", []))
        if current_flags != st.session_state.get("regex_tool_codegen_flags", []):
            st.session_state.regex_tool_codegen_flags = current_flags
        st.multiselect(
            "选择 flags",
            flag_options,
            key="regex_tool_codegen_flags",
            help="不同语言支持的正则 flags 会有差异。",
        )
        if get_code_language(language).inline_flags:
            render_info_feedback(
                "该语言会把 flags 以内联形式作用到整个表达式，例如 `(?i)(?:cat|dog)`。",
                title="内联 flags 说明",
            )

        if st.button("生成代码", key="regex_tool_generate_code", use_container_width=True):
            pattern = _resolve_codegen_pattern()
            if not pattern:
                render_warning_feedback("当前没有可用的表达式，请先填写或从测试页带入。", title="生成失败")
            else:
                st.session_state.regex_tool_generated_code = build_regex_code(
                    pattern,
                    target_language=language,
                    operation_type=st.session_state.regex_tool_codegen_operation,
                    selected_flags=_filter_flags_for_language(language, st.session_state.regex_tool_codegen_flags),
                    replacement=st.session_state.regex_tool_codegen_replacement,
                    global_match=st.session_state.regex_tool_codegen_global_match == "全局匹配",
                )

        st.button("清空代码生成区", key="regex_tool_clear_codegen", use_container_width=True, on_click=_clear_codegen)

    generated = st.session_state.regex_tool_generated_code
    if generated:
        st.markdown("### 生成结果")
        st.code(generated["code"], language=CODE_LANGUAGE_MAP.get(generated["language"], "text"))
        st.download_button(
            "下载代码片段",
            data=generated["code"],
            file_name=f"regex_{generated['language'].lower()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
            mime="text/plain",
        )


def _run_example_generator():
    examples = parse_example_items(st.session_state.regex_tool_examples_input)
    if not st.session_state.regex_tool_examples_source.strip():
        st.session_state.regex_tool_generated_example_result = None
        st.session_state.regex_tool_examples_error = "请输入原文内容。"
        return
    if not examples:
        st.session_state.regex_tool_generated_example_result = None
        st.session_state.regex_tool_examples_error = "请至少输入一个示例，支持逗号或换行分隔。"
        return

    pattern = generate_regex_from_examples(
        st.session_state.regex_tool_examples_source,
        st.session_state.regex_tool_examples_input,
    )
    try:
        preview_result = analyze_regex(pattern, st.session_state.regex_tool_examples_source)
        example_covered = all(re.fullmatch(pattern, item) for item in examples)
        st.session_state.regex_tool_generated_example_result = {
            "pattern": pattern,
            "example_count": len(examples),
            "examples": examples,
            "example_covered": example_covered,
            "preview_result": preview_result,
        }
        st.session_state.regex_tool_examples_error = ""
    except re.error as exc:
        st.session_state.regex_tool_generated_example_result = None
        st.session_state.regex_tool_examples_error = f"生成的表达式不可用: {exc}"


def _render_examples_tab():
    left_col, right_col = st.columns(2)
    with left_col:
        st.text_area(
            "原文内容",
            key="regex_tool_examples_source",
            height=220,
            placeholder="粘贴包含目标字段的原文，例如日志、接口响应、报表片段...",
        )
    with right_col:
        st.text_area(
            "示例文本",
            key="regex_tool_examples_input",
            height=220,
            placeholder="每行一个示例，或使用逗号分隔，例如:\nORD-102401\nORD-102402",
        )

    button_col1, button_col2 = st.columns(2)
    with button_col1:
        if st.button("生成表达式", key="regex_tool_generate_from_examples", use_container_width=True):
            _run_example_generator()
    with button_col2:
        st.button("清空示例区", key="regex_tool_clear_examples", use_container_width=True, on_click=_clear_examples)

    if st.session_state.regex_tool_examples_error:
        render_error_feedback(st.session_state.regex_tool_examples_error, title="生成失败")

    result = st.session_state.regex_tool_generated_example_result
    if not result:
        return

    st.caption("自动生成属于启发式结果，建议生成后继续在测试页里补充边界验证。")
    st.code(result["pattern"], language="regex")

    metrics = st.columns(4)
    metrics[0].metric("示例数", result["example_count"])
    metrics[1].metric("示例覆盖", "是" if result["example_covered"] else "否")
    metrics[2].metric("原文命中", result["preview_result"]["match_count"])
    metrics[3].metric("唯一结果", result["preview_result"]["unique_match_count"])

    action_col1, action_col2 = st.columns(2)
    with action_col1:
        st.button(
            "带回测试页继续调试",
            key="regex_tool_apply_generated_pattern",
            use_container_width=True,
            on_click=_apply_generated_pattern_to_playground,
            args=(result["pattern"], st.session_state.regex_tool_examples_source),
        )
    with action_col2:
        st.download_button(
            "下载生成表达式",
            data=result["pattern"],
            file_name=f"generated_regex_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
            mime="text/plain",
            use_container_width=True,
        )

    st.markdown(result["preview_result"]["preview_html"], unsafe_allow_html=True)
    if result["preview_result"]["matches"]:
        preview_df = _build_match_dataframe(result["preview_result"])
        st.dataframe(preview_df, use_container_width=True, hide_index=True)


def _run_quick_extract():
    field_name = st.session_state.regex_tool_quick_field_name.strip()
    source_text = st.session_state.regex_tool_quick_extract_source
    if not field_name:
        st.session_state.regex_tool_quick_extract_result = []
        st.session_state.regex_tool_quick_extract_error = "请输入字段名。"
        return
    if not source_text:
        st.session_state.regex_tool_quick_extract_result = []
        st.session_state.regex_tool_quick_extract_error = "请输入或带入原文内容。"
        return

    suggestions = suggest_field_patterns(source_text, field_name)
    if suggestions:
        st.session_state.regex_tool_quick_extract_result = suggestions
        st.session_state.regex_tool_quick_extract_error = ""
    else:
        st.session_state.regex_tool_quick_extract_result = []
        st.session_state.regex_tool_quick_extract_error = "没有找到可用模式，建议切到示例反推页用样例生成。"


def _render_quick_extract_tab():
    action_col1, action_col2 = st.columns(2)
    with action_col1:
        st.button(
            "带入测试页文本",
            key="regex_tool_quick_use_test_text",
            use_container_width=True,
            on_click=_copy_text_to_quick_extract,
            args=(st.session_state.regex_tool_text,),
        )
    with action_col2:
        st.button(
            "带入示例页原文",
            key="regex_tool_quick_use_example_text",
            use_container_width=True,
            on_click=_copy_text_to_quick_extract,
            args=(st.session_state.regex_tool_examples_source,),
        )

    st.text_input(
        "字段名 / 参数名",
        key="regex_tool_quick_field_name",
        placeholder="例如: traceId / token / orderId",
    )
    st.text_area(
        "待分析原文",
        key="regex_tool_quick_extract_source",
        height=220,
        placeholder="粘贴 JSON、日志、URL 或表单串，向导会尝试给出字段提取表达式。",
    )

    if st.button("生成字段提取候选", key="regex_tool_quick_extract_run", use_container_width=True):
        _run_quick_extract()

    if st.session_state.regex_tool_quick_extract_error:
        render_error_feedback(st.session_state.regex_tool_quick_extract_error, title="候选生成失败")

    suggestions = st.session_state.regex_tool_quick_extract_result
    if not suggestions:
        return

    st.caption("候选规则按常见 QA 文本格式生成，带回测试页后建议继续验证边界和异常输入。")
    for index, item in enumerate(suggestions):
        st.markdown(f"### 候选 {index + 1}: {item['label']}")
        st.code(item["pattern"], language="regex")
        st.caption(f"命中 {item['match_count']} 次，示例值: {', '.join(item['sample_values'])}")
        st.button(
            f"应用候选 {index + 1} 到测试页",
            key=f"regex_tool_apply_quick_candidate_{index}",
            use_container_width=True,
            on_click=_apply_quick_candidate_to_playground,
            args=(item["pattern"], st.session_state.regex_tool_quick_extract_source),
        )


def render_regex_tester_page():
    _ensure_defaults()
    show_doc("regex_tester")
    render_flash_status_feedback(REGEX_FLASH_SLOT)

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        ["表达式测试", "代码生成", "示例反推", "字段提取向导", "表达式详解"]
    )
    with tab1:
        _render_playground_tab()
    with tab2:
        _render_codegen_tab()
    with tab3:
        _render_examples_tab()
    with tab4:
        _render_quick_extract_tab()
    with tab5:
        _render_explain_tab()
