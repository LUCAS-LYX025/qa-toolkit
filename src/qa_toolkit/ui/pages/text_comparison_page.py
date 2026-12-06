from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from qa_toolkit.core.i18n import t
from qa_toolkit.support.documentation import show_doc
from qa_toolkit.ui.components.status_feedback import (
    render_error_feedback,
    render_info_feedback,
    render_success_feedback,
)
from qa_toolkit.utils.archive_comparison import (
    MAX_FILE_BYTES,
    MAX_PATTERN_CHARS,
    MAX_TOTAL_BYTES,
    MAX_ZIP_ENTRIES,
    compare_archives,
)
from qa_toolkit.utils.structural_diff import (
    MAX_JSON_CHARS,
    MAX_ROWS as MAX_STRUCTURAL_ROWS,
    compare_json_structures,
)
from qa_toolkit.utils.text_analysis import TEXT_UPLOAD_TYPES, decode_uploaded_text
from qa_toolkit.utils.text_comparison import (
    DEFAULT_LEFT_TEXT,
    DEFAULT_RIGHT_TEXT,
    build_comparison_report,
    build_export_payloads,
    build_side_by_side_rows,
    build_text_profile,
    compare_texts,
    format_similarity,
    prepare_line_rows_for_display,
    render_side_by_side_html,
    render_token_diff_html,
)


DEFAULT_STATE = {
    "text_comparison_left_text": "",
    "text_comparison_right_text": "",
    "text_comparison_left_source": "手动输入",
    "text_comparison_right_source": "手动输入",
    "text_comparison_ignore_case": False,
    "text_comparison_trim_edges": False,
    "text_comparison_collapse_spaces": False,
    "text_comparison_ignore_blank_lines": False,
    "text_comparison_hide_equal_tokens": False,
    "text_comparison_ignore_punctuation": False,
    "text_comparison_ignore_all_whitespace": False,
    "text_comparison_syntax_language": "自动",
    "text_comparison_active_group": 0,
    "text_comparison_archive_result": None,
}

STATUS_OPTIONS = ["修改", "新增", "删除"]


def _ensure_defaults():
    for key, value in DEFAULT_STATE.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _load_side_text(side: str, text: str, source_name: str):
    st.session_state[f"text_comparison_{side}_text"] = text
    st.session_state[f"text_comparison_{side}_source"] = source_name


def _load_example_pair():
    _load_side_text("left", DEFAULT_LEFT_TEXT, "示例原文")
    _load_side_text("right", DEFAULT_RIGHT_TEXT, "示例对比文")


def _clear_all():
    _load_side_text("left", "", "手动输入")
    _load_side_text("right", "", "手动输入")


def _swap_sides():
    left_text = st.session_state.text_comparison_left_text
    right_text = st.session_state.text_comparison_right_text
    left_source = st.session_state.text_comparison_left_source
    right_source = st.session_state.text_comparison_right_source

    _load_side_text("left", right_text, right_source)
    _load_side_text("right", left_text, left_source)


def _render_source_panel(side: str, label: str):
    source_key = f"text_comparison_{side}_source"
    text_key = f"text_comparison_{side}_text"
    upload_key = f"text_comparison_{side}_upload"
    load_button_key = f"text_comparison_{side}_load_button"

    st.markdown(f"### {label}")
    st.caption(t("当前来源: `{src}`", src=st.session_state[source_key]))

    uploaded_file = st.file_uploader(
        f"导入{label}",
        type=TEXT_UPLOAD_TYPES,
        key=upload_key,
        help="支持 txt / md / json / csv / log / yaml / yml / doc / docx",
    )
    if uploaded_file is not None:
        st.caption(f"已选择: `{uploaded_file.name}` | {uploaded_file.size:,} bytes")
        if st.button("导入文件到当前文本框", key=load_button_key, width="stretch"):
            try:
                decoded_text = decode_uploaded_text(uploaded_file.getvalue(), filename=uploaded_file.name)
                _load_side_text(side, decoded_text, uploaded_file.name)
                st.rerun()
            except ValueError as exc:
                render_error_feedback(f"导入失败: {exc}")

    text_value = st.text_area(
        label,
        height=260,
        key=text_key,
        placeholder="粘贴配置、接口返回、需求文档、日志片段或代码片段...",
    )

    profile = build_text_profile(text_value)
    stat_cols = st.columns(4)
    stat_cols[0].metric("字符", profile["chars"])
    stat_cols[1].metric("行数", profile["lines"])
    stat_cols[2].metric("非空行", profile["non_empty_lines"])
    stat_cols[3].metric("词数", profile["words"])


def _render_normalization_notes(comparison: Dict[str, Any]):
    notes: List[str] = []
    left_changes = comparison["left"]["normalized"]["changes"]
    right_changes = comparison["right"]["normalized"]["changes"]

    if left_changes:
        notes.append(f"原始文本: {'；'.join(left_changes)}")
    if right_changes:
        notes.append(f"对比文本: {'；'.join(right_changes)}")

    if notes:
        render_info_feedback("本次对比已应用以下规则:\n" + "\n".join(notes), title="规则预处理")


def _build_profile_table(comparison: Dict[str, Any]) -> pd.DataFrame:
    left_profile = comparison["left"]["profile"]
    right_profile = comparison["right"]["profile"]
    left_normalized = comparison["left"]["normalized_profile"]
    right_normalized = comparison["right"]["normalized_profile"]

    return pd.DataFrame(
        [
            {"指标": "字符数", "原始文本": left_profile["chars"], "对比文本": right_profile["chars"], "规范化后原始": left_normalized["chars"], "规范化后对比": right_normalized["chars"]},
            {"指标": "行数", "原始文本": left_profile["lines"], "对比文本": right_profile["lines"], "规范化后原始": left_normalized["lines"], "规范化后对比": right_normalized["lines"]},
            {"指标": "非空行", "原始文本": left_profile["non_empty_lines"], "对比文本": right_profile["non_empty_lines"], "规范化后原始": left_normalized["non_empty_lines"], "规范化后对比": right_normalized["non_empty_lines"]},
            {"指标": "词数", "原始文本": left_profile["words"], "对比文本": right_profile["words"], "规范化后原始": left_normalized["words"], "规范化后对比": right_normalized["words"]},
            {"指标": "段落数", "原始文本": left_profile["paragraphs"], "对比文本": right_profile["paragraphs"], "规范化后原始": left_normalized["paragraphs"], "规范化后对比": right_normalized["paragraphs"]},
        ]
    )


def _render_overview_tab(comparison: Dict[str, Any]):
    summary = comparison["summary"]
    _render_normalization_notes(comparison)

    if summary.get("empty_both"):
        render_info_feedback("两侧文本均为空，没有可对比内容。粘贴文本或载入示例后即可开始。", title="等待输入")
        return
    if summary.get("empty_side"):
        render_info_feedback("仅有一侧文本，相似度不代表内容重合度，请补充另一侧文本。", title="单侧输入")
        return
    if not summary["changed"]:
        render_success_feedback("两侧文本在当前对比规则下完全一致。", title="对比完成")
    else:
        finding_parts = [
            f"共识别 {summary['change_group_count']} 组差异",
            f"修改 {summary['modified_lines']} 行",
            f"新增 {summary['added_lines']} 行",
            f"删除 {summary['removed_lines']} 行",
        ]
        if summary["first_change_left_line"] or summary["first_change_right_line"]:
            finding_parts.append(
                f"首个变化位置 左 {summary['first_change_left_line'] or '-'} / 右 {summary['first_change_right_line'] or '-'}"
            )
        render_info_feedback(" | ".join(finding_parts), title="差异摘要")
        if summary["first_change_left_line"] or summary["first_change_right_line"]:
            st.markdown(
                '<a href="#tc-first-change" style="color:#2563eb;">跳转到首个差异 →</a>',
                unsafe_allow_html=True,
            )

    if summary.get("matching_mode") == "sampled":
        render_info_feedback(
            "文本较大，已启用采样匹配模式；小改动可能被合并成较大的差异块。",
            title="匹配模式",
        )

    st.markdown("### 对比概览")
    metric_cols = st.columns(6)
    metric_cols[0].metric("文本相似度", format_similarity(summary["text_similarity"]))
    metric_cols[1].metric("行相似度", format_similarity(summary["line_similarity"]))
    metric_cols[2].metric("词级相似度", format_similarity(summary["token_similarity"]))
    metric_cols[3].metric("差异组", summary["change_group_count"])
    metric_cols[4].metric("修改行", summary["modified_lines"])
    metric_cols[5].metric("新增/删除", f"{summary['added_lines']}/{summary['removed_lines']}")

    st.markdown("### 文本画像")
    st.dataframe(_build_profile_table(comparison), width="stretch", hide_index=True)


def _render_line_diff_tab(comparison: Dict[str, Any], *, syntax_language: str = "text"):
    rows = comparison["line_diff"]["rows"]
    blocks = comparison["line_diff"]["blocks"]
    unified_diff = comparison["line_diff"]["unified_diff"]

    st.markdown('<a id="tc-first-change"></a>', unsafe_allow_html=True)

    if not rows:
        render_success_feedback("当前没有行级差异。", title="行级差异")
        if unified_diff:
            st.code(unified_diff, language="diff")
        return

    filter_col1, filter_col2 = st.columns([1.2, 2])
    with filter_col1:
        selected_statuses = st.multiselect("差异类型", STATUS_OPTIONS, default=STATUS_OPTIONS)
    with filter_col2:
        keyword = st.text_input("关键词过滤", placeholder="只看包含某个关键词的差异行")

    group_options = [0] + [block["group"] for block in blocks]

    def group_label(group: int) -> str:
        if group == 0:
            return "全部差异组"
        block = blocks[group - 1]
        return f"第 {group} 组 · {block['tag']} · 左 {block['left_range']} / 右 {block['right_range']}"

    # 按钮不能在选择框实例化后直接写它的 key。先写 request，下一次 rerun 在 widget 创建前应用。
    requested_group = st.session_state.pop("text_comparison_group_request", None)
    if requested_group in group_options:
        st.session_state["text_comparison_active_group"] = requested_group
    if st.session_state.get("text_comparison_active_group") not in group_options:
        st.session_state["text_comparison_active_group"] = 0
    active_group = st.session_state["text_comparison_active_group"]
    nav_prev, nav_select, nav_next = st.columns([1, 4, 1])
    with nav_prev:
        if st.button("上一组", width="stretch", key="text_comparison_prev_group"):
            st.session_state["text_comparison_group_request"] = group_options[max(0, group_options.index(active_group) - 1)]
            st.rerun()
    with nav_select:
        # 必须绑定 key：无 key 的 selectbox 会在 rerun 时保留旧的内部选中项，
        # 让「下一组」按钮写入 session_state 后被 widget 自身状态覆盖。
        chosen_group = st.selectbox(
            "跳转到差异组", options=group_options, format_func=group_label,
            index=group_options.index(active_group),
            key="text_comparison_active_group",
        )
    with nav_next:
        if st.button("下一组", width="stretch", key="text_comparison_next_group"):
            last = len(group_options) - 1
            st.session_state["text_comparison_group_request"] = group_options[min(last, group_options.index(active_group) + 1)]
            st.rerun()
    if chosen_group != active_group:
        st.session_state["text_comparison_active_group"] = chosen_group
        active_group = chosen_group

    filtered_rows = []
    normalized_keyword = keyword.strip().casefold()
    for row in rows:
        if active_group and row["group"] != active_group:
            continue
        if row["status"] not in selected_statuses:
            continue
        if normalized_keyword:
            haystack = f"{row.get('left_text', '')}\n{row.get('right_text', '')}".casefold()
            if normalized_keyword not in haystack:
                continue
        filtered_rows.append(row)

    st.caption(f"当前显示 {len(filtered_rows)} / {len(rows)} 条差异行（差异组：{group_label(active_group)}）。")

    if filtered_rows:
        display_rows, truncated = prepare_line_rows_for_display(filtered_rows)
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "差异组": row["group"],
                        "状态": row["status"],
                        "原始行号": row["left_line_number"],
                        "对比行号": row["right_line_number"],
                        "原始文本": row["left_text"],
                        "对比文本": row["right_text"],
                        "行内相似度": row["similarity"],
                    }
                    for row in display_rows
                ]
            ),
            width="stretch",
            hide_index=True,
        )
        if truncated:
            st.caption(f"有 {truncated} 个长文本单元格已截断显示，完整内容请到『导出』Tab 下载。")
    else:
        render_info_feedback("当前过滤条件下没有匹配的差异行。", title="过滤结果")

    inline_words = st.checkbox("行内词级高亮", key="text_comparison_inline_words")
    include_context = st.checkbox("并排显示上下文", key="text_comparison_include_context")
    if st.checkbox("并排查看差异", key="text_comparison_side_by_side"):
        side_view = build_side_by_side_rows(
            comparison["left"]["normalized"]["text"],
            comparison["right"]["normalized"]["text"],
            left_line_numbers=comparison["left"]["normalized"]["line_numbers"],
            right_line_numbers=comparison["right"]["normalized"]["line_numbers"],
            include_context=include_context,
            group_filter=active_group or None,
        )
        st.caption(
            f"并排视图 {len(side_view['rows'])} / {side_view['total_rows']} 行"
            f"（共 {side_view['group_count']} 组差异）。"
        )
        if side_view["truncated"]:
            st.caption("并排视图超过 500 行，已截断；请用差异组导航或导出查看完整内容。")
        if side_view["rows"]:
            st.markdown(
                render_side_by_side_html(side_view["rows"], inline_highlight=inline_words),
                unsafe_allow_html=True,
            )
        with st.expander("语法高亮视图", expanded=False):
            plain_rows = [row for row in side_view["rows"] if row["kind"] != "gap"]
            left_code = "\n".join(
                f"{row['left_line_number']}: {row.get('left_text', '')}" for row in plain_rows
            )
            right_code = "\n".join(
                f"{row['right_line_number']}: {row.get('right_text', '')}" for row in plain_rows
            )
            side_left, side_right = st.columns(2)
            with side_left:
                st.markdown("#### 原始文本")
                st.code(left_code or "（无内容）", language=syntax_language)
            with side_right:
                st.markdown("#### 对比文本")
                st.code(right_code or "（无内容）", language=syntax_language)

    st.markdown("### 差异块")
    st.dataframe(pd.DataFrame(blocks), width="stretch", hide_index=True)

    with st.expander("Unified Diff 预览", expanded=False):
        st.code(unified_diff or "(无差异)", language="diff")


def _render_token_diff_tab(comparison: Dict[str, Any], hide_equal_tokens: bool):
    token_summary = comparison["token_diff"]["summary"]
    token_rows = comparison["token_diff"]["rows"]

    metric_cols = st.columns(5)
    metric_cols[0].metric("原始词项", token_summary["left_token_count"])
    metric_cols[1].metric("对比词项", token_summary["right_token_count"])
    metric_cols[2].metric("新增词项", token_summary["inserted_tokens"])
    metric_cols[3].metric("删除词项", token_summary["deleted_tokens"])
    metric_cols[4].metric("替换块", token_summary["replaced_blocks"])

    st.markdown("### 词级高亮")
    st.markdown(
        render_token_diff_html(
            comparison["token_diff"]["segments"],
            hide_equal=hide_equal_tokens,
        ),
        unsafe_allow_html=True,
    )

    st.markdown("### 词级差异明细")
    if token_rows:
        st.dataframe(pd.DataFrame(token_rows), width="stretch", hide_index=True)
    else:
        render_success_feedback("当前没有词级差异。", title="词级高亮")


def _render_structural_tab(structural: Dict[str, Any]):
    st.markdown("### JSON 结构差异")
    st.caption(
        "借鉴 difftastic 的结构化对比思路：对象键顺序与缩进不算差异，数组顺序敏感；"
        "解析失败或超限会自动回退到行级/词级对比。"
    )
    if not structural["available"]:
        render_info_feedback(
            structural["reason"] + " 现有行级、词级和 Unified Diff 结果不受影响。",
            title="结构对比回退",
        )
        return

    summary = structural["summary"]
    metrics = st.columns(4)
    metrics[0].metric("结构等价", "是" if summary["semantic_equal"] else "否")
    metrics[1].metric("结构差异行", summary["row_count"])
    metrics[2].metric("检查节点", summary["checked_nodes"])
    metrics[3].metric("截断", "是" if summary["truncated"] else "否")

    if summary["semantic_equal"]:
        render_success_feedback(
            "两侧 JSON 语义等价；文本层面的差异来自键顺序、缩进或格式。",
            title="结构等价",
        )
        return

    columns = ["path", "status", "left", "right", "left_type", "right_type"]
    st.dataframe(
        pd.DataFrame(structural["rows"], columns=columns).rename(
            columns={
                "path": "路径", "status": "状态", "left": "原始值",
                "right": "对比值", "left_type": "原始类型", "right_type": "对比类型",
            }
        ),
        width="stretch",
        hide_index=True,
    )
    if summary["truncated"]:
        st.caption(f"结构差异超过 {MAX_STRUCTURAL_ROWS} 行已截断；完整核对请结合行级差异与导出。")
    st.caption(f"结构对比的单个文本上限为 {MAX_JSON_CHARS:,} 字符，超过则不会进入本视图。")


def _render_archive_tab():
    st.markdown("### ZIP 文件对比")
    st.caption(
        "借鉴 WinMerge 的文件夹对比：上传两个 ZIP，比对文件清单与共同文件的行级变化。"
        f"安全上限：最多 {MAX_ZIP_ENTRIES} 个文件、单文件 {MAX_FILE_BYTES:,} 字节、总解压 {MAX_TOTAL_BYTES:,} 字节。"
    )
    left_zip = st.file_uploader("左侧 ZIP", type=["zip"], key="text_comparison_left_zip")
    right_zip = st.file_uploader("右侧 ZIP", type=["zip"], key="text_comparison_right_zip")
    pattern = st.text_input(
        "文件名过滤（glob）", value="*", key="text_comparison_file_pattern",
        max_chars=MAX_PATTERN_CHARS,
    )
    if st.button("开始文件对比", width="stretch", key="text_comparison_archive_run"):
        if left_zip is None or right_zip is None:
            render_error_feedback("请先上传左右两侧 ZIP 文件。")
        else:
            st.session_state["text_comparison_archive_result"] = compare_archives(
                left_zip.getvalue(), right_zip.getvalue(), pattern=pattern
            )

    result = st.session_state.get("text_comparison_archive_result")
    if not result:
        render_info_feedback("上传 ZIP 后点击「开始文件对比」，这里会显示文件清单差异。", title="等待输入")
        return
    if not result["available"]:
        render_error_feedback("ZIP 读取失败：" + "；".join(result["errors"]))
        return

    summary = result["summary"]
    metrics = st.columns(5)
    metrics[0].metric("左侧文件", summary["left_file_count"])
    metrics[1].metric("右侧文件", summary["right_file_count"])
    metrics[2].metric("共同文件", summary["common_file_count"])
    metrics[3].metric("仅左侧", summary["only_left_count"])
    metrics[4].metric("仅右侧", summary["only_right_count"])
    st.caption(f"当前过滤模式：`{summary['pattern']}`；变化/缺失文件 {summary['changed_file_count']} 个。")

    if result["rows"]:
        st.dataframe(
            pd.DataFrame(result["rows"]).rename(
                columns={
                    "file": "文件", "status": "状态", "added_lines": "新增行",
                    "removed_lines": "删除行", "modified_lines": "修改行",
                    "change_groups": "差异组", "line_similarity": "行相似度", "changed": "有变化",
                }
            ),
            width="stretch",
            hide_index=True,
        )
    else:
        render_success_feedback("过滤后两侧文件清单一致。", title="文件对比")

    for message in result["errors"]:
        st.caption(f"⚠️ {message}")
    st.caption("文件对比使用默认行级规则，不套用侧栏的忽略选项；不做目录树浏览或合并编辑。")


def _render_export_tab(comparison: Dict[str, Any]):
    left_source = st.session_state.text_comparison_left_source
    right_source = st.session_state.text_comparison_right_source
    context = {"left_source": left_source, "right_source": right_source}
    markdown_report = build_comparison_report(
        comparison,
        left_source=left_source,
        right_source=right_source,
    )

    # 导出格式来自注册表，新增格式不需要再改这里。
    payloads = build_export_payloads(comparison, context)
    st.caption(f"当前提供 {len(payloads)} 种导出格式（可通过注册表扩展）。")
    button_cols = st.columns(len(payloads))
    for column, (name, filename, mime, data) in zip(button_cols, payloads):
        with column:
            st.download_button(
                f"导出 {name}",
                data=data,
                file_name=filename,
                mime=mime,
                width="stretch",
            )

    st.code(markdown_report, language="markdown")


def render_text_comparison_page():
    _ensure_defaults()
    show_doc("text_comparison")

    st.sidebar.markdown("---")
    st.sidebar.markdown("### 对比规则")
    ignore_case = st.sidebar.checkbox("忽略大小写", key="text_comparison_ignore_case")
    trim_line_edges = st.sidebar.checkbox("忽略行首尾空白", key="text_comparison_trim_edges")
    collapse_spaces = st.sidebar.checkbox("压缩连续空格", key="text_comparison_collapse_spaces")
    ignore_blank_lines = st.sidebar.checkbox("忽略空行", key="text_comparison_ignore_blank_lines")
    ignore_punctuation = st.sidebar.checkbox("忽略标点符号", key="text_comparison_ignore_punctuation")
    ignore_all_whitespace = st.sidebar.checkbox("忽略所有空白字符", key="text_comparison_ignore_all_whitespace")
    hide_equal_tokens = st.sidebar.checkbox("词级结果仅显示差异", key="text_comparison_hide_equal_tokens")
    syntax_choice = st.sidebar.selectbox(
        "语法高亮",
        ["自动", "纯文本", "JSON", "Python", "JavaScript", "SQL"],
        key="text_comparison_syntax_language",
    )

    st.caption("支持两侧分别导入文件或直接粘贴文本。结果会实时更新，并给出行级差异、词级高亮、结构差异、ZIP 文件对比和导出。")
    if ignore_blank_lines:
        st.caption("已忽略空行：差异行号仍映射回源文件真实行号，可直接按行号定位。")

    action_cols = st.columns([1, 1, 1, 2.2])
    with action_cols[0]:
        if st.button("载入示例", width="stretch"):
            _load_example_pair()
            st.rerun()
    with action_cols[1]:
        if st.button("交换左右", width="stretch"):
            _swap_sides()
            st.rerun()
    with action_cols[2]:
        if st.button("清空全部", width="stretch"):
            _clear_all()
            st.rerun()
    with action_cols[3]:
        st.caption(
            f"原始: `{st.session_state.text_comparison_left_source}` | 对比: `{st.session_state.text_comparison_right_source}`"
        )

    left_col, right_col = st.columns(2)
    with left_col:
        _render_source_panel("left", "原始文本")
    with right_col:
        _render_source_panel("right", "对比文本")

    left_text = st.session_state.text_comparison_left_text
    right_text = st.session_state.text_comparison_right_text

    # difflib.SequenceMatcher 在大文本上是平方级耗时，超限直接提示，避免每次 rerun 卡死。
    if max(len(left_text), len(right_text)) > 200_000:
        st.error("单侧文本超过 20 万字符，diff 计算耗时过长。建议只保留变化附近片段，或按文件分段对比。")
        return

    active_rules: List[str] = []
    if ignore_punctuation:
        active_rules.append("ignore_punctuation")
    if ignore_all_whitespace:
        active_rules.append("ignore_all_whitespace")

    comparison = compare_texts(
        left_text,
        right_text,
        ignore_case=ignore_case,
        trim_line_edges=trim_line_edges,
        collapse_inner_spaces=collapse_spaces,
        ignore_blank_lines=ignore_blank_lines,
        rules=active_rules,
    )

    structural = compare_json_structures(left_text, right_text)
    language_map = {
        "纯文本": "text", "JSON": "json", "Python": "python",
        "JavaScript": "javascript", "SQL": "sql",
    }
    syntax_language = (
        "json" if structural["available"] else "text"
    ) if syntax_choice == "自动" else language_map[syntax_choice]

    overview_tab, line_tab, token_tab, structural_tab, archive_tab, export_tab = st.tabs(
        ["概览", "行级差异", "词级高亮", "结构差异", "文件对比", "导出"]
    )

    with overview_tab:
        _render_overview_tab(comparison)
        if structural["available"]:
            verdict = "语义等价" if structural["summary"]["semantic_equal"] else "存在结构差异"
            st.caption(f"JSON 结构对比：{verdict}（检查 {structural['summary']['checked_nodes']} 个节点）。")

    with line_tab:
        _render_line_diff_tab(comparison, syntax_language=syntax_language)

    with token_tab:
        _render_token_diff_tab(comparison, hide_equal_tokens=hide_equal_tokens)

    with structural_tab:
        _render_structural_tab(structural)

    with archive_tab:
        _render_archive_tab()

    with export_tab:
        _render_export_tab(comparison)
