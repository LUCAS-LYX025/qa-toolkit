"""JSON 处理工具页面：解析/格式化、差异对比、JSONPath 查询。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

import streamlit as st

from qa_toolkit.core.json_registry import (
    get_export_formats,
    get_registry_summary,
    get_samples,
)
from qa_toolkit.support.documentation import show_doc
from qa_toolkit.ui.components.action_controls import action_button
from qa_toolkit.ui.components.status_feedback import render_info_feedback
from qa_toolkit.utils.json_repair import MAX_REPAIR_CHARS, RepairError, repair_json_text
from qa_toolkit.utils.json_utils import (
    MAX_INPUT_CHARS,
    JsonParseError,
    analyze_json_structure_safe,
    build_input_signature,
    compare_json_values,
    execute_jsonpath,
    format_parse_error,
    format_jsonpath_result,
    get_json_depth_safe,
    parse_json_text,
    search_json_values,
    serialize_json,
)

DEFAULT_STATE: Dict[str, Any] = {
    "json_parser_text": '{"name": "Tom", "age": 25, "hobbies": ["reading", "swimming"]}',
    "json_parser_version": 0,
    "json_parser_result": None,
    "json_parser_error": "",
    "json_compare_left": '{"name": "John", "age": 30, "city": "New York"}',
    "json_compare_right": '{"name": "Jane", "age": 25, "country": "USA"}',
    "json_compare_version": 0,
    "json_compare_result": None,
    "json_compare_error": "",
    "json_query_text": '{"store": {"book": [{"title": "Book 1", "author": "Author 1"}, {"title": "Book 2", "author": "Author 2"}]}}',
    "json_query_expression": "$.store.book[*].author",
    "json_query_version": 0,
    "json_query_result": None,
    "json_query_error": "",
    "json_strict": True,
    "json_allow_jsonl": True,
    "json_numeric_equivalent": True,
    "json_ignore_whitespace": False,
    "json_ignore_case": False,
    "json_ignore_array_order": False,
    "json_structure_only": False,
    "json_indent": "2 空格",
    "json_sort_keys": False,
    "json_escape_unicode": False,
    "json_max_chars": MAX_INPUT_CHARS,
    "json_export_format": "JSON",
    "json_live_validate": True,
    "json_search_query": "",
    "json_diff_filter": "全部",
    "json_query_live": False,
    "json_upload_sig": "",
}

JSONPATH_CHEATSHEET = [
    ("`$.store.book[0].title`", "按属性与下标取值"),
    ("`$..author`", "递归查找所有 author（每个节点只返回一次）"),
    ("`$.store.*`", "取 store 下的所有值"),
    ("`$..book[?(@.price<10)].title`", "过滤：价格低于 10 的书名"),
    ("`$['store']['book'][0]['title']`", "标准括号字符串索引"),
    ("`$.items.length()`", "调用注册的函数（支持 length/keys/values）"),
]


def _ensure_state() -> None:
    for key, value in DEFAULT_STATE.items():
        st.session_state.setdefault(key, value)


def _serialize_options() -> Dict[str, Any]:
    indent = st.session_state.json_indent
    if indent == "紧凑":
        parsed_indent, compact = None, True
    elif indent == "Tab":
        parsed_indent, compact = "\t", False
    else:
        parsed_indent, compact = int(indent.split()[0]), False
    return {
        "indent": parsed_indent,
        "compact": compact,
        "ensure_ascii": bool(st.session_state.json_escape_unicode),
        "sort_keys": bool(st.session_state.json_sort_keys),
        "allow_nan": False,
    }


def _comparison_options() -> Dict[str, Any]:
    return {
        "numeric_equivalent": bool(st.session_state.json_numeric_equivalent),
        "ignore_string_whitespace": bool(st.session_state.json_ignore_whitespace),
        "ignore_case": bool(st.session_state.json_ignore_case),
        "ignore_array_order": bool(st.session_state.json_ignore_array_order),
        "structure_only": bool(st.session_state.json_structure_only),
    }


def _structure_metrics(value: Any) -> Dict[str, int]:
    tree = analyze_json_structure_safe(value)
    key_count = array_count = node_count = 0
    stack = [tree]
    while stack:
        node = stack.pop()
        node_count += 1
        if node.get("type") == "dict":
            key_count += int(node.get("size", 0))
        elif node.get("type") == "list":
            array_count += 1
        stack.extend(node.get("children", []))
    payload = serialize_json(value, compact=True, allow_nan=False)
    return {
        "chars": len(payload),
        "bytes": len(payload.encode("utf-8")),
        "depth": get_json_depth_safe(value),
        "keys": key_count,
        "arrays": array_count,
        "nodes": node_count,
    }


def _classify_difference(diff: str) -> str:
    if "缺失于 JSON2" in diff:
        return "仅 JSON1 有"
    if "缺失于 JSON1" in diff:
        return "仅 JSON2 有"
    return "值/类型差异"


def _parse_options() -> Dict[str, Any]:
    return {
        "strict": bool(st.session_state.json_strict),
        "allow_jsonl": bool(st.session_state.json_allow_jsonl),
        "max_chars": int(st.session_state.json_max_chars),
    }


def _export(value: Any, *, label: str, default_name: str) -> None:
    formats = get_export_formats()
    selected = st.session_state.json_export_format
    spec = formats.get(selected)
    if spec is None:
        selected, spec = next(iter(formats.items()))
    if selected == "JSON" and label == "result":
        data = serialize_json(value, **_serialize_options())
    else:
        data = spec.serializer(value)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    st.download_button(
        f"⬇️ 下载{default_name}（{selected}）",
        data=data.encode("utf-8"),
        file_name=f"{label}_{stamp}.{spec.extension}",
        mime=spec.mime,
        use_container_width=True,
        key=f"json_download_{default_name}_{stamp}",
    )


def _render_options() -> None:
    with st.expander("解析与导出选项", expanded=False):
        st.checkbox("严格 JSON（拒绝 NaN / Infinity）", key="json_strict")
        st.checkbox("尝试按 JSONL 逐行解析", key="json_allow_jsonl")
        st.checkbox("输入变化时实时校验（≤20 万字符）", key="json_live_validate")
        st.checkbox("数值等价（1 与 1.0 视为相同）", key="json_numeric_equivalent")
        st.selectbox("缩进", ["2 空格", "3 空格", "4 空格", "Tab", "紧凑"], key="json_indent")
        st.checkbox("键排序", key="json_sort_keys")
        st.checkbox("转义中文为 \\uXXXX", key="json_escape_unicode")
        st.number_input(
            "输入字符上限", min_value=1_000, max_value=20_000_000,
            step=100_000, key="json_max_chars",
        )
        st.selectbox("导出格式", list(get_export_formats().keys()), key="json_export_format")
        summary = get_registry_summary()
        st.caption(
            f"当前扩展点：JSONPath 函数 {summary['jsonpath_functions']} 个 / "
            f"导出格式 {summary['export_formats']} 种 / "
            f"示例 {summary['samples']} 个 / 校验器 {summary['validators']} 条。"
        )


def _render_sample_loader(target: str) -> None:
    samples = get_samples()
    choice = st.selectbox("载入示例", ["不载入"] + list(samples.keys()), key=f"json_sample_{target}")
    if choice == "不载入":
        return
    sample = samples[choice]
    if target == "query":
        st.session_state.json_query_text = sample.text
        st.session_state.json_query_expression = sample.expression
        st.session_state.json_query_version += 1
    else:
        st.session_state.json_parser_text = sample.text
        st.session_state.json_parser_version += 1
    st.session_state[f"json_{target}_result"] = None
    st.session_state[f"json_{target}_error"] = ""
    st.rerun()


def _render_parser() -> None:
    show_doc("json_parser")
    _render_options()
    _render_sample_loader("parser")
    uploaded = st.file_uploader(
        f"上传本地 JSON / JSONL（≤ {MAX_REPAIR_CHARS // 1000} KB，UTF-8）",
        type=["json", "jsonl", "txt"],
        key="json_parser_upload",
    )
    if uploaded is not None:
        upload_sig = f"{uploaded.name}:{uploaded.size}"
        if st.session_state.json_upload_sig != upload_sig:
            if uploaded.size > MAX_REPAIR_CHARS:
                st.error(f"文件超过 {MAX_REPAIR_CHARS:,} 字节上限，未载入。")
            else:
                try:
                    content = uploaded.getvalue().decode("utf-8")
                except UnicodeDecodeError:
                    st.error("文件不是 UTF-8 编码，未载入。请另存为 UTF-8 后重试。")
                else:
                    st.session_state.json_parser_text = content
                    st.session_state.json_parser_version += 1
                    st.session_state.json_parser_result = None
                    st.session_state.json_parser_error = ""
                    st.session_state.json_upload_sig = upload_sig
                    st.rerun()
    text = st.text_area(
        "JSON 输入",
        value=st.session_state.json_parser_text,
        height=300,
        key=f"json_parser_input_{st.session_state.json_parser_version}",
        placeholder='请输入 JSON，例如 {"name": "Tom"}',
    )
    if (
        st.session_state.json_live_validate
        and text.strip()
        and len(text) <= MAX_REPAIR_CHARS
    ):
        try:
            parse_json_text(text, **_parse_options())
            st.caption("✅ 本地语法校验通过。")
        except Exception as exc:
            first_line = format_parse_error(exc, text).splitlines()[0]
            st.caption(f"⚠️ 本地语法校验未通过：{first_line}")
    cols = st.columns(5)
    parse_clicked = action_button("🚀 解析 JSON", key="json_parse")
    format_clicked = action_button("✨ 格式化", key="json_format")
    repair_clicked = action_button("🛠️ 容错修复", key="json_repair")
    clear_clicked = action_button("🗑️ 清空", key="json_parser_clear")

    if format_clicked:
        try:
            parsed = parse_json_text(text, **_parse_options())
            st.session_state.json_parser_text = serialize_json(parsed.value, **_serialize_options())
            st.session_state.json_parser_version += 1
            st.session_state.json_parser_result = None
            st.session_state.json_parser_error = ""
            st.rerun()
        except Exception as exc:
            st.session_state.json_parser_error = format_parse_error(exc, text)

    if repair_clicked:
        try:
            serialize_options = _serialize_options()
            serialize_options.pop("allow_nan", None)
            repaired = repair_json_text(text, **serialize_options)
            st.session_state.json_parser_text = repaired.text
            st.session_state.json_parser_version += 1
            st.session_state.json_parser_result = {
                "value": repaired.value,
                "warnings": repaired.warnings,
                "jsonl": False,
                "repair_steps": repaired.steps,
                "signature": build_input_signature(repaired.text, _parse_options()),
            }
            st.session_state.json_parser_error = ""
            st.session_state.json_upload_sig = ""
            st.rerun()
        except (RepairError, ValueError) as exc:
            st.session_state.json_parser_result = None
            st.session_state.json_parser_error = f"容错修复失败：{exc}"

    if clear_clicked:
        st.session_state.json_parser_text = ""
        st.session_state.json_parser_version += 1
        st.session_state.json_parser_result = None
        st.session_state.json_parser_error = ""
        st.rerun()

    if parse_clicked:
        signature = build_input_signature(text, _parse_options())
        try:
            parsed = parse_json_text(text, **_parse_options())
            st.session_state.json_parser_result = {
                "value": parsed.value,
                "warnings": parsed.warnings,
                "jsonl": parsed.jsonl,
                "signature": signature,
            }
            st.session_state.json_parser_error = ""
        except Exception as exc:
            st.session_state.json_parser_result = None
            st.session_state.json_parser_error = format_parse_error(exc, text)

    if st.session_state.json_parser_error:
        st.error(f"解析失败：{st.session_state.json_parser_error}")

    result = st.session_state.json_parser_result
    if not result:
        return
    if result.get("signature") != build_input_signature(text, _parse_options()):
        render_info_feedback("输入已变更，请重新点击“解析 JSON”。", title="结果已过期")
        return

    st.markdown("### 📊 解析结果")
    for warning in result.get("warnings", []):
        st.warning(warning)
    repair_steps = result.get("repair_steps") or []
    if repair_steps:
        st.caption("修复是启发式推断，不保证与原意等价，请人工复核：")
        for step in repair_steps:
            st.warning(f"修复动作：{step}")
    else:
        st.caption("输入已是合法 JSON，未执行修复。")
    metrics = _structure_metrics(result["value"])
    cols = st.columns(6)
    cols[0].metric("字符数", f"{metrics['chars']:,}")
    cols[1].metric("UTF-8 字节", f"{metrics['bytes']:,}")
    cols[2].metric("最大深度", metrics["depth"])
    cols[3].metric("键数量", f"{metrics['keys']:,}")
    cols[4].metric("数组数", f"{metrics['arrays']:,}")
    cols[5].metric("节点数", f"{metrics['nodes']:,}")
    st.code(serialize_json(result["value"], **_serialize_options()), language="json")

    with st.expander("🌳 树形视图与搜索（借鉴 json-formatter）", expanded=False):
        st.json(result["value"], expanded=False)
        query = st.text_input("搜索键名或标量文本", key="json_search_query")
        hits, truncated = search_json_values(result["value"], query)
        if query.strip():
            st.caption(f"命中 {len(hits)} 条" + ("（已截断到上限）" if truncated else ""))
            for hit in hits:
                st.code(
                    f"{hit.path}  [{hit.matched_in}]  {serialize_json(hit.value, compact=True)}",
                    language="text",
                )
    _export(result["value"], label="result", default_name="解析结果")


def _render_comparison() -> None:
    show_doc("json_comparison")
    _render_options()
    with st.expander("对比选项（借鉴 JSONify）", expanded=False):
        st.checkbox("忽略字符串首尾空格", key="json_ignore_whitespace")
        st.checkbox("忽略大小写", key="json_ignore_case")
        st.checkbox("忽略数组顺序", key="json_ignore_array_order")
        st.checkbox("仅比较结构（忽略标量的值与类型）", key="json_structure_only")
        st.caption("数组顺序无关比较用规范化键做多重集匹配；结构模式只看对象 / 数组 / 标量的形状。")
    cols = st.columns(2)
    with cols[0]:
        left = st.text_area(
            "JSON 1",
            value=st.session_state.json_compare_left,
            height=300,
            key=f"json_compare_left_{st.session_state.json_compare_version}",
        )
    with cols[1]:
        right = st.text_area(
            "JSON 2",
            value=st.session_state.json_compare_right,
            height=300,
            key=f"json_compare_right_{st.session_state.json_compare_version}",
        )

    buttons = st.columns(4)
    format_clicked = action_button("✨ 格式化全部", key="json_format_all")
    compare_clicked = action_button("🔍 开始对比", key="json_compare")
    swap_clicked = action_button("🔄 交换数据", key="json_swap")
    clear_clicked = action_button("🗑️ 清空全部", key="json_compare_clear")

    if format_clicked:
        try:
            left_text = serialize_json(parse_json_text(left, **_parse_options()).value, **_serialize_options()) if left.strip() else ""
            right_text = serialize_json(parse_json_text(right, **_parse_options()).value, **_serialize_options()) if right.strip() else ""
            st.session_state.json_compare_left = left_text
            st.session_state.json_compare_right = right_text
            st.session_state.json_compare_version += 1
            st.session_state.json_compare_result = None
            st.session_state.json_compare_error = ""
            st.rerun()
        except Exception as exc:
            st.session_state.json_compare_error = format_parse_error(exc, left or right)

    if swap_clicked:
        st.session_state.json_compare_left, st.session_state.json_compare_right = right, left
        st.session_state.json_compare_version += 1
        st.session_state.json_compare_result = None
        st.session_state.json_compare_error = ""
        st.rerun()

    if clear_clicked:
        st.session_state.json_compare_left = ""
        st.session_state.json_compare_right = ""
        st.session_state.json_compare_version += 1
        st.session_state.json_compare_result = None
        st.session_state.json_compare_error = ""
        st.rerun()

    if compare_clicked:
        signature = build_input_signature(left, right, _comparison_options())
        if not left.strip() or not right.strip():
            st.session_state.json_compare_result = None
            st.session_state.json_compare_error = "两侧都需要输入 JSON 内容。"
        else:
            try:
                obj1 = parse_json_text(left, **_parse_options()).value
                obj2 = parse_json_text(right, **_parse_options()).value
                differences, stats = compare_json_values(
                    obj1, obj2, **_comparison_options()
                )
                st.session_state.json_compare_result = {
                    "differences": differences,
                    "stats": {"differences_count": stats.differences_count, "keys_compared": stats.keys_compared},
                    "signature": signature,
                }
                st.session_state.json_compare_error = ""
            except Exception as exc:
                st.session_state.json_compare_result = None
                st.session_state.json_compare_error = format_parse_error(exc, left if "left" in str(exc) else right)

    if st.session_state.json_compare_error:
        st.error(st.session_state.json_compare_error)

    result = st.session_state.json_compare_result
    if not result:
        return
    if result.get("signature") != build_input_signature(left, right, _comparison_options()):
        render_info_feedback("输入已变更，请重新点击“开始对比”。", title="结果已过期")
        return

    st.markdown("### 📋 对比结果")
    differences = result["differences"]
    buckets = {label: [] for label in ("仅 JSON1 有", "仅 JSON2 有", "值/类型差异")}
    for diff in differences:
        buckets[_classify_difference(diff)].append(diff)
    metrics = st.columns(5)
    metrics[0].metric("差异数", result["stats"]["differences_count"])
    metrics[1].metric("已比较节点", result["stats"]["keys_compared"])
    metrics[2].metric("仅 JSON1 有", len(buckets["仅 JSON1 有"]))
    metrics[3].metric("仅 JSON2 有", len(buckets["仅 JSON2 有"]))
    metrics[4].metric("值/类型差异", len(buckets["值/类型差异"]))
    selected = st.radio(
        "差异筛选",
        ["全部", "仅 JSON1 有", "仅 JSON2 有", "值/类型差异"],
        horizontal=True,
        key="json_diff_filter",
    )
    visible = differences if selected == "全部" else buckets[selected]
    if not differences:
        report = "- 两个 JSON 对象完全相同"
    elif not visible:
        report = "- 当前筛选下没有差异"
    else:
        report = "\n".join(f"- {item}" for item in visible)
    st.code(report, language="text")
    _export(visible, label="diff", default_name="差异结果")


def _render_jsonpath() -> None:
    show_doc("jsonpath_tool")
    _render_options()

    def run_query(source: str, expr: str) -> None:
        signature = build_input_signature(source, expr)
        try:
            parsed = parse_json_text(source, **_parse_options())
            values = execute_jsonpath(parsed.value, expr)
            st.session_state.json_query_result = {
                "values": values,
                "warnings": parsed.warnings,
                "signature": signature,
            }
            st.session_state.json_query_error = ""
        except Exception as exc:
            st.session_state.json_query_result = None
            if isinstance(exc, JsonParseError):
                st.session_state.json_query_error = (
                    f"JSON 数据格式错误：{format_parse_error(exc, source)}"
                    if exc.kind != "jsonpath"
                    else exc.message
                )
            else:
                st.session_state.json_query_error = str(exc)

    left, right = st.columns([1, 1])
    with left:
        st.markdown("**📝 JSON 数据**")
        data_text = st.text_area(
            "JSON 数据",
            value=st.session_state.json_query_text,
            height=360,
            key=f"json_query_input_{st.session_state.json_query_version}",
            placeholder="输入 JSON 数据，可开启 JSONL 模式",
        )
        st.markdown("**🎯 JSONPath 表达式**")
        expression = st.text_input(
            "JSONPath 表达式",
            value=st.session_state.json_query_expression,
            key=f"json_query_expr_{st.session_state.json_query_version}",
            placeholder="例如 $.store.book[*].author",
        )
        st.checkbox("实时查询（输入变化即执行，借鉴 JSONify）", key="json_query_live")
        run_clicked = action_button("🚀 执行查询", key="json_query_run")

    _render_sample_loader("query")

    with st.expander("JSONPath 速查", expanded=False):
        for expression_text, description in JSONPATH_CHEATSHEET:
            st.markdown(f"- {expression_text}：{description}")

    signature = build_input_signature(data_text, expression)
    current = st.session_state.json_query_result
    if st.session_state.json_query_live and (
        not current or current.get("signature") != signature
    ):
        run_query(data_text, expression)
    if run_clicked:
        run_query(data_text, expression)

    with right:
        st.markdown("### 📋 查询结果")
        if st.session_state.json_query_error:
            st.error(st.session_state.json_query_error)
        result = st.session_state.json_query_result
        if not result:
            return
        if result.get("signature") != build_input_signature(data_text, expression):
            render_info_feedback("输入或表达式已变更，请重新执行查询。", title="结果已过期")
            return
        for warning in result.get("warnings", []):
            st.warning(warning)
        values = result["values"]
        st.success(f"✅ 找到 {len(values)} 个匹配项")
        st.metric("匹配数量", len(values))
        if not values:
            st.info("没有匹配项，可检查属性名或使用 `$..` 递归查找。")
        for index, item in enumerate(values, 1):
            with st.expander(f"结果 #{index}", expanded=len(values) <= 3):
                if isinstance(item, (dict, list)):
                    st.json(item)
                else:
                    st.code(serialize_json(item, compact=True), language="text")
        _export(values, label="jsonpath", default_name="查询结果")


def render_json_tools_page() -> None:
    _ensure_state()
    st.markdown('<div class="qa-tool-content">', unsafe_allow_html=True)
    mode = st.radio(
        "选择处理模式",
        ["JSON解析与格式化", "JSON数据对比", "JSONPath查询"],
        horizontal=True,
        key="json_tool_mode",
    )
    if mode == "JSON解析与格式化":
        _render_parser()
    elif mode == "JSON数据对比":
        _render_comparison()
    else:
        _render_jsonpath()
    st.markdown("</div>", unsafe_allow_html=True)
