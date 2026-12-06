from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List

import pandas as pd
import plotly.express as px
import streamlit as st
from qa_toolkit.ui.components.session_state_bridge import make_multi_setter

from qa_toolkit.core.i18n import t
from qa_toolkit.core.text_analysis_registry import (
    configure_settings,
    configure_stopwords,
    settings,
    stopwords,
)
from qa_toolkit.support.documentation import show_doc
from qa_toolkit.utils.text_analysis import (
    DEFAULT_SAMPLE_TEXT,
    TEXT_UPLOAD_TYPES,
    analyze_text,
    build_export_payload,
    build_text_report,
    decode_uploaded_text,
    export_rows,
    preprocess_text,
    sanitize_report_text,
)


@st.cache_data(show_spinner=False, max_entries=6)
def _cached_analyze(text: str, ignore_case: bool, config_snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """同文本+同配置的统计结果跨 rerun 缓存，避免大文本每次重扫。"""
    configure_settings(**config_snapshot["settings"])
    configure_stopwords(config_snapshot["stopwords"])
    return analyze_text(text, ignore_case=ignore_case)


def _analysis_config_snapshot() -> Dict[str, Any]:
    return {"settings": settings(), "stopwords": sorted(stopwords())}


def _markdown_text(value: Any) -> str:
    """Markdown 报告动态文本转义：先折叠换行，再转义反引号/链接语法与 HTML。"""
    import html
    text = sanitize_report_text(value).replace("`", "\\`").replace("*", "\\*")
    text = text.replace("[", "\\[").replace("]", "\\]").replace("<", "&lt;").replace(">", "&gt;")
    return html.escape(text, quote=False)


def _safe_csv_bytes(rows: List[Dict[str, Any]]) -> bytes:
    """CSV 导出：UTF-8 BOM 兼容 Excel；= + - @ 前缀降级为文本防公式注入。"""
    safe_rows = []
    for row in rows:
        safe_rows.append({
            key: ("'" + value if isinstance(value, str) and value[:1] in ("=", "+", "-", "@") else value)
            for key, value in row.items()
        })
    csv_text = pd.DataFrame(safe_rows).to_csv(index=False)
    return ("\ufeff" + csv_text).encode("utf-8")


DEFAULT_STATE = {
    "word_counter_text": "",
    "word_counter_source_name": "手动输入",
    "word_counter_target_words": 1000,
    "word_counter_target_chars": 5000,
    "word_counter_show_charts": True,
    "word_counter_ignore_case": True,
    "word_counter_trim_edges": False,
    "word_counter_collapse_blank_lines": False,
    "word_counter_collapse_spaces": False,
}

SPECIAL_CHARS_DISPLAY = {
    " ": "[空格]",
    "\n": "[换行]",
    "\t": "[制表符]",
    "\r": "[回车]",
}


def _ensure_defaults():
    for key, value in DEFAULT_STATE.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _display_char(char: str) -> str:
    return SPECIAL_CHARS_DISPLAY.get(char, char)


def _render_progress(label: str, current: int, target: int):
    if target <= 0:
        return

    progress_ratio = min(current / target, 1.0) if target else 0.0
    st.write(f"{label}: {current:,} / {target:,}")
    st.progress(progress_ratio)
    if current >= target:
        st.success(f"{label}目标已达成")
    else:
        st.caption(f"完成度 {progress_ratio * 100:.1f}%")


def _build_markdown_report(payload: Dict[str, Any]) -> str:
    top_keywords = payload.get("top_keywords", [])
    keyword_lines = "\n".join(
        f"- `{_markdown_text(item['keyword'])}`: {item['count']}" for item in top_keywords[:10]
    ) or "- 无"
    suggestion_lines = "\n".join(
        f"- **{_markdown_text(item['title'])}**: {_markdown_text(item['message'])}"
        for item in payload.get("suggestions", [])
    ) or "- 无"
    preprocess_lines = "\n".join(
        f"- {_markdown_text(line)}" for line in payload.get("preprocess", {}).get("changes", [])
    ) or "- 未启用预处理"

    readability = payload.get("readability", {})
    if readability.get("available"):
        readability_block = "\n".join([
            f"- Flesch 易读度: {readability['flesch_reading_ease']}（{readability['level']}）",
            f"- Flesch-Kincaid 年级: {readability['flesch_kincaid_grade']}",
            f"- Gunning Fog: {readability['gunning_fog']}",
            f"- 英文词 / 音节 / 三音节以上词: {readability['word_count']} / "
            f"{readability['total_syllables']} / {readability['complex_words']}",
        ])
    else:
        readability_block = f"- {_markdown_text(readability.get('reason', '文本不适合英文公式'))}"

    tiers = payload.get("reading_time_tiers", {})
    tier_block = "\n".join([
        f"- 朗读（{tiers.get('speaking_wpm', 150)}/分钟）: {tiers.get('speaking_minutes', 0)} 分钟",
        f"- 常规（{tiers.get('normal_wpm', 220)}/分钟）: {tiers.get('normal_minutes', 0)} 分钟",
        f"- 快速（{tiers.get('fast_wpm', 400)}/分钟）: {tiers.get('fast_minutes', 0)} 分钟",
    ])
    limit_block = "\n".join(
        f"- {_markdown_text(item['name'])}: {item['current']}/{item['max']}（{'可发布' if item['ok'] else '超出'}）"
        for item in payload.get("social_limits", [])
    ) or "- 无"

    return f"""# 文本统计报告

- 生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
- 来源: {_markdown_text(payload.get("source", "手动输入"))}

## 基础统计

- 字符数（含空格）: {payload["basic"]["total_chars"]}
- 字符数（不含空格）: {payload["basic"]["total_chars_no_spaces"]}
- 字符数（不含空白）: {payload["basic"]["total_chars_no_whitespace"]}
- 单词数: {payload["basic"]["total_words"]}
- 阅读单元: {payload["basic"]["reading_units"]}
- 行数: {payload["basic"]["total_lines"]}
- 非空行: {payload["basic"]["non_empty_lines"]}
- 句子数: {payload["basic"]["total_sentences"]}
- 段落数: {payload["basic"]["total_paragraphs"]}

## 质量指标

- 平均词长: {payload["quality"]["avg_word_length"]}
- 平均句长: {payload["quality"]["avg_sentence_length"]}
- 平均段落长: {payload["quality"]["avg_paragraph_length"]}
- 阅读时间: {payload["quality"]["reading_time_minutes"]} 分钟
- 词汇多样性: {payload["quality"]["lexical_diversity"]}

## 可读性与发布时间

{readability_block}

### 阅读时间分档

{tier_block}

### 社交渠道字数检查

{limit_block}

## 预处理

{preprocess_lines}

## 关键词 Top10

{keyword_lines}

## 建议

{suggestion_lines}
"""


def _render_summary_metrics(analysis: Dict[str, Any]):
    basic = analysis["basic"]
    metrics_row1 = st.columns(6)
    metrics_row1[0].metric("字符数（含空格）", f"{basic['total_chars']:,}")
    metrics_row1[1].metric("字符数（不含空格）", f"{basic['total_chars_no_spaces']:,}")
    metrics_row1[2].metric("字符数（不含空白）", f"{basic['total_chars_no_whitespace']:,}")
    metrics_row1[3].metric("空格分词数", f"{basic['total_words']:,}")
    metrics_row1[4].metric("阅读单元", f"{basic['reading_units']:,}")
    metrics_row1[5].metric("段落数", f"{basic['total_paragraphs']:,}")

    metrics_row2 = st.columns(4)
    metrics_row2[0].metric("总行数", f"{basic['total_lines']:,}")
    metrics_row2[1].metric("非空行", f"{basic['non_empty_lines']:,}")
    metrics_row2[2].metric("句子数", f"{basic['total_sentences']:,}")
    metrics_row2[3].metric("拉丁词数", f"{basic['latin_words']:,}")

    with st.expander("各项口径说明（中文文本请重点看这里）", expanded=False):
        st.markdown(
            "- **字符数（含空格）**：文本全部字符，含空格、换行、标点、emoji 与不可见字符。\n"
            "- **字符数（不含空格）**：剔除所有可见空白（含全角空格、NBSP），保留换行与制表。\n"
            "- **字符数（不含空白）**：再剔除换行、制表等所有空白与不可见字符。\n"
            "- **空格分词数**：按空白切分，中文连写会被算作 1 个词，仅适合英文/带空格文本写作目标管理。\n"
            "- **阅读单元**：每个表意文字 + 每个拉丁词各算 1，阅读时长按此口径估算，更适合中文。\n"
            "- **拉丁词数**：Unicode 拉丁字母词（支持 café/ÄPFEL 等重音写法），不含中日韩文字。"
        )


def _render_key_findings(analysis: Dict[str, Any], preprocess_result: Dict[str, Any]):
    diagnostics = analysis["diagnostics"]
    quality = analysis["quality"]
    top_keywords = analysis["frequencies"]["top_keywords"]

    findings: List[str] = []
    if preprocess_result["changed"]:
        findings.append(f"预处理后减少 {preprocess_result['character_delta']} 个字符")
    if diagnostics["repeated_line_count"] > 0:
        findings.append(f"检测到 {diagnostics['repeated_line_count']} 组重复行")
    if diagnostics["blank_lines"] > 0:
        findings.append(f"包含 {diagnostics['blank_lines']} 个空行")
    if diagnostics["lines_with_edge_spaces"] > 0:
        findings.append(f"{diagnostics['lines_with_edge_spaces']} 行带首尾空白")
    if top_keywords:
        findings.append(f"高频关键词: {top_keywords[0][0]} x {top_keywords[0][1]}")
    findings.append(f"预计阅读时间 {quality['reading_time_minutes']:.1f} 分钟")

    st.info(" | ".join(findings))


def _render_overview_tab(analysis: Dict[str, Any]):
    char_types = analysis["char_types"]
    quality = analysis["quality"]
    suggestions = analysis["suggestions"]

    st.markdown("### 字符类型")
    char_cols = st.columns(6)
    char_cols[0].metric("中文字", f"{char_types['chinese_chars']:,}")
    char_cols[1].metric("非中文字母", f"{char_types['latin_letters']:,}")
    char_cols[2].metric("数字", f"{char_types['digits']:,}")
    char_cols[3].metric("标点", f"{char_types['punctuation']:,}")
    char_cols[4].metric("空格", f"{char_types['spaces']:,}")
    char_cols[5].metric("Emoji", f"{char_types.get('emoji', 0):,}")

    char_cols2 = st.columns(6)
    char_cols2[0].metric("换行/制表", f"{char_types['tabs'] + char_types['newlines']:,}")
    char_cols2[1].metric("不可见字符", f"{char_types.get('invisible_chars', 0):,}")
    char_cols2[2].metric("其他字符", f"{char_types.get('other_chars', 0):,}")
    char_cols2[3].metric("空白字符总数", f"{char_types['whitespace_chars']:,}")
    char_cols2[4].metric("平假名", f"{char_types.get('hiragana', 0):,}")
    char_cols2[5].metric("片假名", f"{char_types.get('katakana', 0):,}")

    st.markdown("### 文本质量")
    quality_cols = st.columns(5)
    quality_cols[0].metric("平均词长", f"{quality['avg_word_length']:.1f}")
    quality_cols[1].metric("平均句长", f"{quality['avg_sentence_length']:.1f}")
    quality_cols[2].metric("平均段落长", f"{quality['avg_paragraph_length']:.1f}")
    quality_cols[3].metric("阅读时间", f"{quality['reading_time_minutes']:.1f} 分钟")
    quality_cols[4].metric("词汇多样性", f"{quality['lexical_diversity']:.2f}")

    st.markdown("### 诊断建议")
    for item in suggestions:
        if item["level"] == "warning":
            st.warning(f"**{item['title']}**: {item['message']}")
        elif item["level"] == "success":
            st.success(f"**{item['title']}**: {item['message']}")
        else:
            st.info(f"**{item['title']}**: {item['message']}")


def _render_readability_tab(analysis: Dict[str, Any]):
    readability = analysis["readability"]
    tiers = analysis["reading_time_tiers"]
    limits = analysis["social_limits"]

    st.markdown("### 英文可读性")
    if readability["available"]:
        read_cols = st.columns(4)
        read_cols[0].metric("Flesch 易读度", readability["flesch_reading_ease"])
        read_cols[1].metric("FK 年级", readability["flesch_kincaid_grade"])
        read_cols[2].metric("Gunning Fog", readability["gunning_fog"])
        read_cols[3].metric("难度判断", readability["level"])
        st.caption(
            f"英文词 {readability['word_count']} 个 · 音节 {readability['total_syllables']} 个 · "
            f"三音节以上词 {readability['complex_words']} 个 · "
            f"平均句长 {readability['avg_words_per_sentence']} 词"
        )
        st.info("公式只适用于英文；中文/日文请忽略本区评分。音节为规则估算，同音异义词无法按上下文区分。")
    else:
        st.info(readability["reason"])

    st.markdown("### 阅读与朗读时间")
    time_cols = st.columns(3)
    time_cols[0].metric("朗读", f"{tiers['speaking_minutes']} 分钟", f"{tiers['speaking_wpm']} 单位/分钟")
    time_cols[1].metric("常规阅读", f"{tiers['normal_minutes']} 分钟", f"{tiers['normal_wpm']} 单位/分钟")
    time_cols[2].metric("快速浏览", f"{tiers['fast_minutes']} 分钟", f"{tiers['fast_wpm']} 单位/分钟")
    st.caption("按阅读单元估算：每个表意文字 + 每个拉丁词各算 1，emoji 不计入。")

    st.markdown("### 社交渠道字数检查")
    over_limit = [item for item in limits if not item["ok"]]
    if over_limit:
        st.error(
            f"有 {len(over_limit)} 个渠道超出上限："
            + "、".join(item["name"] for item in over_limit)
        )
    else:
        st.success("所有渠道都在字数上限内。")
    limit_rows = [
        {
            "渠道": item["name"],
            "当前": item["current"],
            "上限": item["max"],
            "剩余": item["remaining"],
            "状态": "可发布" if item["ok"] else "超出",
        }
        for item in limits
    ]
    st.dataframe(pd.DataFrame(limit_rows), use_container_width=True, hide_index=True)
    st.caption("按 Unicode 字符数粗算；X / SMS 对 CJK 实际按更重权重计费，未超限不等于平台一定接受。")


def _render_frequency_tab(analysis: Dict[str, Any], show_charts: bool):
    keyword_rows = analysis["frequencies"]["top_keywords"]
    repeated_keywords = analysis["keyword_stats"]["repeated_keywords"]
    repeated_lines = analysis["repeated_lines"]
    top_characters = analysis["frequencies"]["top_characters"]

    left_col, right_col = st.columns(2)

    with left_col:
        st.markdown("### 关键词频率")
        if keyword_rows:
            keyword_df = pd.DataFrame(keyword_rows, columns=["关键词", "次数"])
            st.dataframe(keyword_df, use_container_width=True, hide_index=True)
            if show_charts:
                fig = px.bar(
                    keyword_df.head(10),
                    x="次数",
                    y="关键词",
                    orientation="h",
                    title="Top 10 关键词",
                )
                fig.update_layout(yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("当前文本没有可用的关键词统计结果。")

    with right_col:
        st.markdown("### 字符频率")
        if top_characters:
            char_df = pd.DataFrame(
                [{"字符": _display_char(char), "次数": count} for char, count in top_characters]
            )
            st.dataframe(char_df.head(10), use_container_width=True, hide_index=True)
            if show_charts:
                fig = px.bar(
                    char_df.head(10),
                    x="次数",
                    y="字符",
                    orientation="h",
                    title="Top 10 字符",
                )
                fig.update_layout(yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("当前文本没有字符频率数据。")

    bottom_left, bottom_right = st.columns(2)
    with bottom_left:
        st.markdown("### 高频重复关键词")
        if repeated_keywords:
            st.dataframe(
                pd.DataFrame(repeated_keywords, columns=["关键词", "出现次数"]),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.success("未发现重复关键词。")

    with bottom_right:
        st.markdown("### 重复行")
        if repeated_lines:
            st.dataframe(pd.DataFrame(repeated_lines), use_container_width=True, hide_index=True)
        else:
            st.success("未发现重复行。")

    if show_charts:
        st.markdown("### 文本结构")
        structure_df = pd.DataFrame(
            [
                {"维度": "字符", "数量": analysis["basic"]["total_chars"]},
                {"维度": "单词", "数量": analysis["basic"]["total_words"]},
                {"维度": "句子", "数量": analysis["basic"]["total_sentences"]},
                {"维度": "行数", "数量": analysis["basic"]["total_lines"]},
                {"维度": "段落", "数量": analysis["basic"]["total_paragraphs"]},
            ]
        )
        st.plotly_chart(
            px.bar(structure_df, x="维度", y="数量", color="维度", title="文本结构概览"),
            use_container_width=True,
        )


def _render_diagnostics_tab(
    analysis: Dict[str, Any],
    preprocess_result: Dict[str, Any],
    source_name: str,
):
    diagnostics = analysis["diagnostics"]
    long_lines = analysis["long_lines"]

    diag_cols = st.columns(5)
    diag_cols[0].metric("空行数", diagnostics["blank_lines"])
    diag_cols[1].metric("首尾空白行", diagnostics["lines_with_edge_spaces"])
    diag_cols[2].metric("连续空格段", diagnostics["double_space_runs"])
    diag_cols[3].metric("重复行组数", diagnostics["repeated_line_count"])
    diag_cols[4].metric("长行数", diagnostics["long_line_count"])

    if preprocess_result["changed"]:
        info_col1, info_col2 = st.columns([4, 1.2])
        with info_col1:
            st.info("当前统计基于预处理后的文本。你可以直接把清洗结果覆盖回编辑区，继续修改或导出。")
            st.caption("；".join(preprocess_result["changes"]))
        with info_col2:
            st.button("回填清洗结果", use_container_width=True,
                      on_click=make_multi_setter({
                          "word_counter_text": preprocess_result["text"],
                          "word_counter_source_name": f"{source_name}（已清洗）",
                      }))

        st.markdown("### 清洗后预览")
        st.text_area(
            "清洗结果",
            value=preprocess_result["text"],
            height=220,
            disabled=True,
            label_visibility="collapsed",
        )
    else:
        st.caption("当前未触发预处理变更。")

    st.markdown("### 长行预警")
    if long_lines:
        long_line_df = pd.DataFrame(long_lines)
        st.dataframe(long_line_df, use_container_width=True, hide_index=True)
    else:
        st.success("未发现明显过长的行。")


def _render_export_tab(
    analysis: Dict[str, Any],
    preprocess_result: Dict[str, Any],
    source_name: str,
):
    payload = build_export_payload(analysis, preprocess_result=preprocess_result, source_label=source_name)
    csv_rows = export_rows(payload)
    text_report = build_text_report(payload)
    markdown_report = _build_markdown_report(payload)
    cleaned_text = preprocess_result["text"] if preprocess_result["changed"] else analysis["normalized_text"]

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.download_button(
            "导出 JSON",
            data=json.dumps(payload, ensure_ascii=False, indent=2),
            file_name="文本统计报告.json",
            mime="application/json",
            use_container_width=True,
        )
    with col2:
        st.download_button(
            "导出 CSV",
            data=_safe_csv_bytes(csv_rows),
            file_name="文本统计报告.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with col3:
        st.download_button(
            "导出 TXT",
            data=("\ufeff" + text_report).encode("utf-8"),
            file_name="文本统计报告.txt",
            mime="text/plain",
            use_container_width=True,
        )
    with col4:
        st.download_button(
            "导出 Markdown",
            data=("\ufeff" + markdown_report).encode("utf-8"),
            file_name="文本统计报告.md",
            mime="text/markdown",
            use_container_width=True,
        )

    extra_col1, extra_col2 = st.columns(2)
    with extra_col1:
        st.download_button(
            "下载清洗后文本",
            data=cleaned_text,
            file_name="文本清洗结果.txt",
            mime="text/plain",
            use_container_width=True,
        )
    with extra_col2:
        st.code(markdown_report, language="markdown")


def render_word_counter_page():
    _ensure_defaults()
    show_doc("word_counter")

    st.sidebar.markdown("---")
    st.sidebar.markdown("### 目标设置")
    target_words = st.sidebar.number_input(
        "目标单词数",
        min_value=0,
        step=100,
        key="word_counter_target_words",
    )
    target_chars = st.sidebar.number_input(
        "目标字符数",
        min_value=0,
        step=500,
        key="word_counter_target_chars",
    )

    st.sidebar.markdown("### 统计选项")
    show_charts = st.sidebar.checkbox("显示图表", key="word_counter_show_charts")
    ignore_case = st.sidebar.checkbox("关键词忽略大小写", key="word_counter_ignore_case")

    # 拓展口径：阅读速度、长行阈值、自定义停用词，改动进入缓存快照自动触发重算。
    with st.sidebar.expander("高级统计口径（可拓展）", expanded=False):
        reading_speed = st.number_input(
            "阅读速度（每分钟）",
            min_value=1,
            value=int(settings().get("reading_speed_per_minute", 220)),
            key="word_counter_reading_speed",
            help="中文常用 300-500 字/分钟，英文常用 200-250 词/分钟。",
        )
        long_line_threshold = st.number_input(
            "长行预警阈值（字符）",
            min_value=1,
            value=int(settings().get("long_line_threshold", 40)),
            key="word_counter_long_line_threshold",
        )
        extra_stopwords = st.text_input(
            "追加停用词（空格分隔）",
            value="",
            key="word_counter_extra_stopwords",
            help="例如：需求 测试 备注；会与内置中英文停用词合并。",
        )
    configure_settings(
        reading_speed_per_minute=reading_speed,
        long_line_threshold=long_line_threshold,
    )
    from qa_toolkit.core.text_analysis_registry import DEFAULT_STOPWORDS
    configure_stopwords(set(DEFAULT_STOPWORDS), append=False)
    extra_terms = [w for w in extra_stopwords.split() if w]
    if extra_terms:
        configure_stopwords(extra_terms, append=True)

    st.sidebar.markdown("### 预处理")
    trim_edges = st.sidebar.checkbox("清理每行首尾空白", key="word_counter_trim_edges")
    collapse_blank_lines = st.sidebar.checkbox(
        "合并连续空行",
        key="word_counter_collapse_blank_lines",
    )
    collapse_spaces = st.sidebar.checkbox(
        "压缩行内连续空格",
        key="word_counter_collapse_spaces",
    )

    st.caption("支持手动输入、示例载入和文件导入。统计结果会覆盖基础指标、结构诊断、关键词频率和导出报告。")

    action_col1, action_col2, action_col3 = st.columns([1, 1, 2.5])
    with action_col1:
        if st.button("载入示例", use_container_width=True):
            st.session_state.word_counter_text = DEFAULT_SAMPLE_TEXT
            st.session_state.word_counter_source_name = "示例文本"
            st.rerun()
    with action_col2:
        if st.button("清空文本", use_container_width=True):
            st.session_state.word_counter_text = ""
            st.session_state.word_counter_source_name = "手动输入"
            st.rerun()
    with action_col3:
        st.caption(t("当前来源: `{src}`", src=st.session_state.word_counter_source_name))

    with st.expander("文件导入与快捷操作", expanded=True):
        upload_col1, upload_col2 = st.columns([2.4, 1])
        with upload_col1:
            uploaded_file = st.file_uploader(
                "导入文本文件",
                type=TEXT_UPLOAD_TYPES,
                help="支持 txt / md / json / csv / log / yaml / yml / doc / docx",
            )
            if uploaded_file is not None:
                st.caption(f"已选择: `{uploaded_file.name}` | {uploaded_file.size:,} bytes")
        with upload_col2:
            if st.button("导入到编辑器", disabled=uploaded_file is None, use_container_width=True):
                try:
                    st.session_state.word_counter_text = decode_uploaded_text(
                        uploaded_file.getvalue(),
                        filename=uploaded_file.name,
                    )
                    st.session_state.word_counter_source_name = uploaded_file.name
                    st.rerun()
                except ValueError as exc:
                    st.error(f"导入失败: {exc}")

    text_input = st.text_area(
        "输入要统计的文本",
        height=260,
        placeholder="在这里粘贴文本、日志、需求说明、接口文档或 Markdown 内容...",
        key="word_counter_text",
    )

    if not text_input:
        st.info("请先输入文本，或直接载入示例 / 导入文件。")
        return

    preprocess_result = preprocess_text(
        text_input,
        trim_line_edges=trim_edges,
        collapse_blank_lines=collapse_blank_lines,
        collapse_inner_spaces=collapse_spaces,
    )

    analysis_source_text = preprocess_result["text"] if preprocess_result["changed"] else text_input
    # 大文本保护：超限直接提示，避免百万字符全量扫描卡死页面。
    if len(analysis_source_text) > 1_000_000:
        st.error("文本超过 100 万字符，统计耗时过长，请拆分后再分析。")
        return
    analysis = _cached_analyze(
        analysis_source_text,
        ignore_case,
        _analysis_config_snapshot(),
    )

    _render_summary_metrics(analysis)
    _render_key_findings(analysis, preprocess_result)

    if target_words > 0 or target_chars > 0:
        st.markdown("### 目标进度")
        progress_col1, progress_col2 = st.columns(2)
        with progress_col1:
            _render_progress("单词进度", analysis["basic"]["total_words"], int(target_words))
        with progress_col2:
            _render_progress("字符进度", analysis["basic"]["total_chars"], int(target_chars))

    overview_tab, frequency_tab, readability_tab, diagnostics_tab, export_tab = st.tabs(
        ["概览", "词频与结构", "可读性与渠道", "诊断与清洗", "导出"]
    )

    with overview_tab:
        _render_overview_tab(analysis)

    with frequency_tab:
        _render_frequency_tab(analysis, show_charts=show_charts)

    with readability_tab:
        _render_readability_tab(analysis)

    with diagnostics_tab:
        _render_diagnostics_tab(
            analysis,
            preprocess_result=preprocess_result,
            source_name=st.session_state.word_counter_source_name,
        )

    with export_tab:
        _render_export_tab(
            analysis,
            preprocess_result=preprocess_result,
            source_name=st.session_state.word_counter_source_name,
        )
