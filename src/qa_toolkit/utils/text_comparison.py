from __future__ import annotations

import csv
import difflib
import html
import io
import json
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from qa_toolkit.core.text_comparison_registry import (
    MAX_EXACT_MATCH_ITEMS,
    ExporterSpec,
    exporters,
    get_matcher,
    get_normalizer,
    get_tokenizer,
)
from qa_toolkit.utils.text_analysis import normalize_line_endings

# #560: 全文字符级 ratio 的采样上限（字符）。超过则只比较前缀，避免 O(n²) 卡顿。
MAX_FULLTEXT_RATIO_CHARS = 20_000


DEFAULT_LEFT_TEXT = """接口返回示例
status: success
message: 创建订单成功
data:
  id: 1001
  amount: 199
  coupon: null
"""

DEFAULT_RIGHT_TEXT = """接口返回示例
status: success
message: 订单创建成功
data:
  id: 1001
  amount: 299
  discount: 20
"""

WORD_RE = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9]+(?:['’_-][A-Za-z0-9]+)*")
TOKEN_RE = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9]+(?:['’_-][A-Za-z0-9]+)*|[^\w\s]|\s+")


def split_lines(text: str) -> List[str]:
    normalized = normalize_line_endings(text)
    if not normalized:
        return []
    lines = normalized.split("\n")
    # 文件末尾的换行只是排版习惯，不该被当成一行真实的空行。
    if len(lines) > 1 and lines[-1] == "":
        lines.pop()
    return lines


def tokenize_text(text: str, tokenizer_name: str = "default") -> List[str]:
    return get_tokenizer(tokenizer_name).tokenize(normalize_line_endings(text))


def build_text_profile(text: str) -> Dict[str, int]:
    normalized = normalize_line_endings(text)
    lines = split_lines(normalized)
    non_empty_lines = [line for line in lines if line.strip()]
    paragraphs = [block for block in re.split(r"\n\s*\n", normalized) if block.strip()]
    return {
        "chars": len(normalized),
        "lines": len(lines),
        "non_empty_lines": len(non_empty_lines),
        "words": len(WORD_RE.findall(normalized)),
        "paragraphs": len(paragraphs),
    }


def _remap_line_numbers(
    lines_before: List[str], numbers_before: List[int], applied: List[str]
) -> List[int]:
    """把扩展规则处理后的行重新映射回源行号（#555）。

    规则常见用法是删行（过滤 DEBUG/去空行/去重）或改写行内容。对删行场景用
    内容精确对齐；对改写/新增的行，用单调游标给出最近的源行号，保证映射长度
    始终等于处理后行数且行号单调不回退。
    """
    if len(applied) == len(lines_before):
        return list(numbers_before)
    result: List[int] = []
    last_number = 0
    # 源行内容 -> 行号队列（支持重复行）；同时保留 (内容,行号) 顺序流用于单调匹配
    positions: Dict[str, List[int]] = {}
    for line, number in zip(lines_before, numbers_before):
        positions.setdefault(line, []).append(number)
    for line in applied:
        queue = positions.get(line)
        candidate = queue.pop(0) if queue else None
        if candidate is None or candidate <= last_number:
            # 内容被改写或新增行：取第一个大于上次行号的源行号作为近似
            candidate = next((n for n in numbers_before if n > last_number), last_number)
        result.append(candidate)
        last_number = candidate
    return result


def normalize_compare_text(
    text: str,
    *,
    ignore_case: bool = False,
    trim_line_edges: bool = False,
    collapse_inner_spaces: bool = False,
    ignore_blank_lines: bool = False,
    rules: Optional[List[str]] = None,
) -> Dict[str, Any]:
    original_text = normalize_line_endings(text)
    normalized_line_endings = text != original_text
    source_lines = split_lines(original_text)

    trimmed_lines = 0
    collapsed_space_runs = 0
    removed_blank_lines = 0
    case_folded_lines = 0
    normalized_lines: List[str] = []
    line_numbers: List[int] = []

    for line_number, line in enumerate(source_lines, start=1):
        updated_line = line

        if trim_line_edges:
            stripped_line = updated_line.strip()
            if stripped_line != updated_line:
                trimmed_lines += 1
            updated_line = stripped_line

        if collapse_inner_spaces:
            updated_line, replacement_count = re.subn(r"[ \t]{2,}", " ", updated_line)
            collapsed_space_runs += replacement_count

        if ignore_case:
            # casefold 比 lower 更彻底（如 Straße -> strasse），Unicode 文本才不会漏判。
            folded_line = updated_line.casefold()
            if folded_line != updated_line:
                case_folded_lines += 1
            updated_line = folded_line

        if ignore_blank_lines and not updated_line.strip():
            removed_blank_lines += 1
            continue

        normalized_lines.append(updated_line)
        line_numbers.append(line_number)

    changes: List[str] = []
    active_rules = list(rules or [])
    for rule_name in active_rules:
        rule = get_normalizer(rule_name)
        lines_before = list(normalized_lines)
        numbers_before = list(line_numbers)
        applied = list(rule.apply(lines_before))
        # #555: 规则可能删除/新增行，apply 后按内容把每行重新映射回源行号，
        # 否则 compare_line_texts 用错位映射会把差异行号指到错误的源行。
        line_numbers = _remap_line_numbers(lines_before, numbers_before, applied)
        normalized_lines = applied
        changes.append(f"已应用扩展规则: {rule.description or rule.name}")

    normalized_text = "\n".join(normalized_lines)
    if normalized_line_endings:
        changes.append("已统一换行符格式")
    if trimmed_lines:
        changes.append(f"已清理 {trimmed_lines} 行首尾空白")
    if collapsed_space_runs:
        changes.append(f"已压缩 {collapsed_space_runs} 处连续空格或制表符")
    if removed_blank_lines:
        changes.append(f"已忽略 {removed_blank_lines} 个空行")
    if case_folded_lines:
        changes.append(f"已按忽略大小写规则处理 {case_folded_lines} 行")

    return {
        "text": normalized_text,
        "lines": normalized_lines,
        "changed": normalized_text != original_text or len(line_numbers) != len(source_lines),
        "changes": changes,
        "line_numbers": line_numbers,
        "extra_rules": active_rules,
        "normalized_line_endings": normalized_line_endings,
        "trimmed_lines": trimmed_lines,
        "collapsed_space_runs": collapsed_space_runs,
        "removed_blank_lines": removed_blank_lines,
        "case_folded_lines": case_folded_lines,
    }


def _line_similarity(left_line: str, right_line: str) -> float | None:
    if not left_line or not right_line:
        return None
    return round(get_matcher("difflib").build(left_line, right_line).ratio(), 3)


def _mapped_line_number(index: int, mapping: Optional[Sequence[int]]) -> int:
    """把规范化后的行下标映射回源文件的真实行号。"""
    if mapping is not None and index < len(mapping):
        return mapping[index]
    return index + 1


def compare_line_texts(
    left_text: str,
    right_text: str,
    *,
    left_line_numbers: Optional[Sequence[int]] = None,
    right_line_numbers: Optional[Sequence[int]] = None,
    matcher_name: str = "difflib",
) -> Dict[str, Any]:
    left_lines = split_lines(left_text)
    right_lines = split_lines(right_text)
    matcher = get_matcher(matcher_name).build(left_lines, right_lines)

    change_rows: List[Dict[str, Any]] = []
    change_blocks: List[Dict[str, Any]] = []
    equal_lines = 0
    group_index = 0

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            equal_lines += i2 - i1
            continue

        group_index += 1
        left_chunk = left_lines[i1:i2]
        right_chunk = right_lines[j1:j2]
        change_blocks.append(
            {
                "group": group_index,
                "tag": tag,
                "left_range": (
                    f"{_mapped_line_number(i1, left_line_numbers)}-{_mapped_line_number(i2 - 1, left_line_numbers)}"
                    if left_chunk else "-"
                ),
                "right_range": (
                    f"{_mapped_line_number(j1, right_line_numbers)}-{_mapped_line_number(j2 - 1, right_line_numbers)}"
                    if right_chunk else "-"
                ),
                "left_preview": "\n".join(left_chunk[:2]).strip(),
                "right_preview": "\n".join(right_chunk[:2]).strip(),
            }
        )

        if tag == "replace":
            max_len = max(len(left_chunk), len(right_chunk))
            for offset in range(max_len):
                left_exists = offset < len(left_chunk)
                right_exists = offset < len(right_chunk)
                left_line = left_chunk[offset] if left_exists else ""
                right_line = right_chunk[offset] if right_exists else ""

                if left_exists and right_exists:
                    status = "修改"
                elif left_exists:
                    status = "删除"
                else:
                    status = "新增"

                change_rows.append(
                    {
                        "group": group_index,
                        "status": status,
                        "left_line_number": _mapped_line_number(i1 + offset, left_line_numbers) if left_exists else None,
                        "right_line_number": _mapped_line_number(j1 + offset, right_line_numbers) if right_exists else None,
                        "left_text": left_line,
                        "right_text": right_line,
                        "similarity": _line_similarity(left_line, right_line),
                    }
                )
            continue

        if tag == "delete":
            for offset, line in enumerate(left_chunk):
                change_rows.append(
                    {
                        "group": group_index,
                        "status": "删除",
                "left_line_number": _mapped_line_number(i1 + offset, left_line_numbers),
                "right_line_number": None,
                        "left_text": line,
                        "right_text": "",
                        "similarity": None,
                    }
                )
            continue

        if tag == "insert":
            for offset, line in enumerate(right_chunk):
                change_rows.append(
                    {
                        "group": group_index,
                        "status": "新增",
                "left_line_number": None,
                "right_line_number": _mapped_line_number(j1 + offset, right_line_numbers),
                        "left_text": "",
                        "right_text": line,
                        "similarity": None,
                    }
                )

    unified_diff = "\n".join(
        difflib.unified_diff(
            left_lines,
            right_lines,
            fromfile="原始文本",
            tofile="对比文本",
            lineterm="",
        )
    )

    added_lines = sum(1 for row in change_rows if row["status"] == "新增")
    removed_lines = sum(1 for row in change_rows if row["status"] == "删除")
    modified_lines = sum(1 for row in change_rows if row["status"] == "修改")
    first_change = change_rows[0] if change_rows else None

    return {
        "rows": change_rows,
        "blocks": change_blocks,
        "unified_diff": unified_diff,
        "summary": {
            "left_line_count": len(left_lines),
            "right_line_count": len(right_lines),
            "equal_lines": equal_lines,
            "added_lines": added_lines,
            "removed_lines": removed_lines,
            "modified_lines": modified_lines,
            "change_groups": len(change_blocks),
            "line_similarity": round(matcher.ratio(), 4),
            "matching_mode": (
                "exact" if max(len(left_lines), len(right_lines)) <= MAX_EXACT_MATCH_ITEMS else "sampled"
            ),
            "first_change_left_line": first_change.get("left_line_number") if first_change else None,
            "first_change_right_line": first_change.get("right_line_number") if first_change else None,
        },
    }


MAX_SIDE_BY_SIDE_ROWS = 500
MAX_INLINE_CHARS = 400


def build_side_by_side_rows(
    left_text: str,
    right_text: str,
    *,
    left_line_numbers: Optional[Sequence[int]] = None,
    right_line_numbers: Optional[Sequence[int]] = None,
    matcher_name: str = "difflib",
    include_context: bool = False,
    context_lines: int = 2,
    group_filter: Optional[int] = None,
    max_rows: int = MAX_SIDE_BY_SIDE_ROWS,
) -> Dict[str, Any]:
    """构建并排视图行：差异组、源行号、可选上下文，行数有硬上限。

    delta 的并排视图启发了这里的「行号 + 差异分组 + 上下文折叠」；不做 TUI 按键，
    改由页面上的上一组/下一组按钮驱动。
    """
    left_lines = split_lines(left_text)
    right_lines = split_lines(right_text)
    matcher = get_matcher(matcher_name).build(left_lines, right_lines)
    opcodes = list(matcher.get_opcodes())

    change_indices = [index for index, opcode in enumerate(opcodes) if opcode[0] != "equal"]
    context_indices: set[int] = set()
    if include_context and change_indices:
        radius = max(0, min(context_lines, 5))
        for index in change_indices:
            for neighbor in range(max(0, index - radius), min(len(opcodes), index + radius + 1)):
                if opcodes[neighbor][0] == "equal":
                    context_indices.add(neighbor)
    last_change_index = change_indices[-1] if change_indices else -1

    rows: List[Dict[str, Any]] = []
    row_count = 0
    group_index = 0

    def append_row(kind: str, group: Optional[int], left_no: Any, right_no: Any,
                   left: str, right: str, status: str = "") -> None:
        nonlocal row_count
        row_count += 1
        if len(rows) >= max_rows:
            return
        rows.append({
            "kind": kind,
            "group": group,
            "left_line_number": left_no,
            "right_line_number": right_no,
            "left_text": left,
            "right_text": right,
            "status": status,
        })

    for index, (tag, i1, i2, j1, j2) in enumerate(opcodes):
        if tag == "equal":
            if index in context_indices:
                for offset in range(i2 - i1):
                    append_row(
                        "context", None,
                        _mapped_line_number(i1 + offset, left_line_numbers),
                        _mapped_line_number(j1 + offset, right_line_numbers),
                        left_lines[i1 + offset], right_lines[j1 + offset],
                    )
            elif rows and rows[-1]["kind"] != "gap" and index < last_change_index:
                append_row("gap", None, "", "", "", "", "")
            continue

        group_index += 1
        if group_filter is not None and group_index != group_filter:
            continue

        if tag == "replace":
            for offset in range(max(i2 - i1, j2 - j1)):
                left_exists = offset < i2 - i1
                right_exists = offset < j2 - j1
                append_row(
                    "change", group_index,
                    _mapped_line_number(i1 + offset, left_line_numbers) if left_exists else "-",
                    _mapped_line_number(j1 + offset, right_line_numbers) if right_exists else "-",
                    left_lines[i1 + offset] if left_exists else "",
                    right_lines[j1 + offset] if right_exists else "",
                    "修改" if left_exists and right_exists else ("删除" if left_exists else "新增"),
                )
        elif tag == "delete":
            for offset in range(i2 - i1):
                append_row(
                    "change", group_index,
                    _mapped_line_number(i1 + offset, left_line_numbers), "-",
                    left_lines[i1 + offset], "", "删除",
                )
        else:
            for offset in range(j2 - j1):
                append_row(
                    "change", group_index, "-",
                    _mapped_line_number(j1 + offset, right_line_numbers),
                    "", right_lines[j1 + offset], "新增",
                )

    return {
        "rows": rows,
        "total_rows": row_count,
        "truncated": row_count > max_rows,
        "group_count": group_index,
    }


def render_inline_diff_html(left_text: str, right_text: str, *, max_chars: int = MAX_INLINE_CHARS) -> Tuple[str, str]:
    """返回左右两段带词级高亮的 HTML 片段；所有动态文本都先转义。"""
    segments: List[Dict[str, str]] = []
    if left_text and right_text:
        segments = compare_token_texts(left_text, right_text)["segments"]

    if not segments:
        return html.escape(left_text[:max_chars]), html.escape(right_text[:max_chars])

    left_parts: List[str] = []
    right_parts: List[str] = []
    for segment in segments:
        text = str(segment.get("text", ""))[:max_chars]
        escaped = html.escape(text)
        kind = segment.get("type", "equal")
        if kind == "delete":
            left_parts.append(f"<span class='tc-del'>{escaped}</span>")
        elif kind == "insert":
            right_parts.append(f"<span class='tc-ins'>{escaped}</span>")
        else:
            left_parts.append(escaped)
            right_parts.append(escaped)
    return "".join(left_parts), "".join(right_parts)


def render_side_by_side_html(rows: List[Dict[str, Any]], *, inline_highlight: bool = False) -> str:
    """把并排行渲染成 HTML 表格；不信任的文本统一走 html.escape。"""
    style = (
        "<style>.tc-table{border-collapse:collapse;width:100%;font-family:ui-monospace,monospace;"
        "font-size:13px;table-layout:fixed}.tc-table th,.tc-table td{border:1px solid #d6dde8;"
        "padding:5px 7px;vertical-align:top;white-space:pre-wrap;word-break:break-word}"
        ".tc-table th{background:#eef2f7}.tc-change{background:#fff8e6}.tc-context{color:#64748b}"
        ".tc-gap{text-align:center;color:#94a3b8;background:#f8fafc}"
        ".tc-del{background:#fee2e2;color:#991b1b;text-decoration:line-through}"
        ".tc-ins{background:#dcfce7;color:#166534}</style>"
    )
    parts = [
        style,
        "<table class='tc-table'><thead><tr><th style='width:8%'>左行号</th><th style='width:42%'>原始文本</th>"
        "<th style='width:8%'>右行号</th><th style='width:42%'>对比文本</th></tr></thead><tbody>",
    ]
    for row in rows:
        if row.get("kind") == "gap":
            parts.append("<tr><td colspan='4' class='tc-gap'>… 省略未变化内容 …</td></tr>")
            continue
        left_text = str(row.get("left_text") or "")
        right_text = str(row.get("right_text") or "")
        if inline_highlight and row.get("kind") == "change":
            left_html, right_html = render_inline_diff_html(left_text, right_text)
        else:
            left_html = html.escape(left_text)
            right_html = html.escape(right_text)
        css_class = "tc-change" if row.get("kind") == "change" else "tc-context"
        parts.append(
            f"<tr class='{css_class}'><td>{html.escape(str(row.get('left_line_number') or ''))}</td>"
            f"<td>{left_html}</td><td>{html.escape(str(row.get('right_line_number') or ''))}</td>"
            f"<td>{right_html}</td></tr>"
        )
    parts.append("</tbody></table>")
    return "".join(parts)


def _count_significant_tokens(tokens: List[str]) -> int:
    return sum(1 for token in tokens if token.strip())


def compare_token_texts(
    left_text: str,
    right_text: str,
    *,
    tokenizer_name: str = "default",
    matcher_name: str = "difflib",
) -> Dict[str, Any]:
    left_tokens = tokenize_text(left_text, tokenizer_name)
    right_tokens = tokenize_text(right_text, tokenizer_name)
    matcher = get_matcher(matcher_name).build(left_tokens, right_tokens)

    segments: List[Dict[str, str]] = []
    change_rows: List[Dict[str, Any]] = []
    equal_count = 0
    inserted_count = 0
    deleted_count = 0
    replaced_blocks = 0

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        left_chunk = left_tokens[i1:i2]
        right_chunk = right_tokens[j1:j2]
        left_text_chunk = "".join(left_chunk)
        right_text_chunk = "".join(right_chunk)

        if tag == "equal":
            equal_count += _count_significant_tokens(left_chunk)
            if left_text_chunk:
                segments.append({"type": "equal", "text": left_text_chunk})
            continue

        if tag == "replace":
            replaced_blocks += 1
            deleted_count += _count_significant_tokens(left_chunk)
            inserted_count += _count_significant_tokens(right_chunk)
            if left_text_chunk:
                segments.append({"type": "delete", "text": left_text_chunk})
            if right_text_chunk:
                segments.append({"type": "insert", "text": right_text_chunk})
            change_rows.append(
                {
                    "status": "修改",
                    "left_text": left_text_chunk,
                    "right_text": right_text_chunk,
                    "similarity": round(get_matcher("difflib").build(left_text_chunk, right_text_chunk).ratio(), 3),
                }
            )
            continue

        if tag == "delete":
            deleted_count += _count_significant_tokens(left_chunk)
            if left_text_chunk:
                segments.append({"type": "delete", "text": left_text_chunk})
                change_rows.append(
                    {
                        "status": "删除",
                        "left_text": left_text_chunk,
                        "right_text": "",
                        "similarity": None,
                    }
                )
            continue

        if tag == "insert":
            inserted_count += _count_significant_tokens(right_chunk)
            if right_text_chunk:
                segments.append({"type": "insert", "text": right_text_chunk})
                change_rows.append(
                    {
                        "status": "新增",
                        "left_text": "",
                        "right_text": right_text_chunk,
                        "similarity": None,
                    }
                )

    return {
        "segments": segments,
        "rows": change_rows,
        "summary": {
            "left_token_count": _count_significant_tokens(left_tokens),
            "right_token_count": _count_significant_tokens(right_tokens),
            "equal_tokens": equal_count,
            "inserted_tokens": inserted_count,
            "deleted_tokens": deleted_count,
            "replaced_blocks": replaced_blocks,
            "token_similarity": round(matcher.ratio(), 4),
        },
    }


def render_token_diff_html(segments: List[Dict[str, str]], *, hide_equal: bool = False) -> str:
    html_parts = [
        "<div style='background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:14px;"
        "font-family:monospace;white-space:pre-wrap;line-height:1.7;'>"
    ]

    for segment in segments:
        segment_type = segment.get("type", "equal")
        text = segment.get("text", "")
        if not text:
            continue
        if hide_equal and segment_type == "equal":
            continue

        escaped_text = html.escape(text)
        if segment_type == "delete":
            html_parts.append(
                "<span style='background:#fee2e2;color:#991b1b;padding:1px 3px;border-radius:4px;"
                "text-decoration:line-through;'>"
                f"{escaped_text}</span>"
            )
        elif segment_type == "insert":
            html_parts.append(
                "<span style='background:#dcfce7;color:#166534;padding:1px 3px;border-radius:4px;'>"
                f"{escaped_text}</span>"
            )
        else:
            html_parts.append(f"<span style='color:#475569;'>{escaped_text}</span>")

    html_parts.append("</div>")
    return "".join(html_parts)


def compare_texts(
    left_text: str,
    right_text: str,
    *,
    ignore_case: bool = False,
    trim_line_edges: bool = False,
    collapse_inner_spaces: bool = False,
    ignore_blank_lines: bool = False,
    rules: Optional[List[str]] = None,
    matcher_name: str = "difflib",
    tokenizer_name: str = "default",
) -> Dict[str, Any]:
    left_normalized = normalize_compare_text(
        left_text,
        ignore_case=ignore_case,
        trim_line_edges=trim_line_edges,
        collapse_inner_spaces=collapse_inner_spaces,
        ignore_blank_lines=ignore_blank_lines,
        rules=rules,
    )
    right_normalized = normalize_compare_text(
        right_text,
        ignore_case=ignore_case,
        trim_line_edges=trim_line_edges,
        collapse_inner_spaces=collapse_inner_spaces,
        ignore_blank_lines=ignore_blank_lines,
        rules=rules,
    )

    line_diff = compare_line_texts(
        left_normalized["text"],
        right_normalized["text"],
        left_line_numbers=left_normalized["line_numbers"],
        right_line_numbers=right_normalized["line_numbers"],
        matcher_name=matcher_name,
    )
    # 性能基准（v1.7.6）：全文 token 级 SequenceMatcher 同为 O(n²)。
    # 3000 行 / 14 万字符的 compare_token_texts 约 3.7s，与 text_similarity 一起构成
    # compare_texts 的主要耗时（cProfile 显示 find_longest_match 占 >90%）。
    # 与下方 text_similarity 采用一致的前缀采样策略，避免 UI 每次 rerun 卡死。
    lt = left_normalized["text"]
    rt = right_normalized["text"]
    text_similarity_sampled = max(len(lt), len(rt)) > MAX_FULLTEXT_RATIO_CHARS
    if text_similarity_sampled:
        token_left, token_right = lt[:MAX_FULLTEXT_RATIO_CHARS], rt[:MAX_FULLTEXT_RATIO_CHARS]
    else:
        token_left, token_right = lt, rt
    token_diff = compare_token_texts(
        token_left,
        token_right,
        tokenizer_name=tokenizer_name,
        matcher_name=matcher_name,
    )
    # #560: 全文字符级 SequenceMatcher 是 O(n²)，常规规模（数千行）就会卡死。
    # 超过阈值时改用前缀采样（保留字符级语义），并在结果中标记 sampled。
    if text_similarity_sampled:
        text_similarity = get_matcher(matcher_name).build(
            lt[:MAX_FULLTEXT_RATIO_CHARS], rt[:MAX_FULLTEXT_RATIO_CHARS]
        ).ratio()
    else:
        text_similarity = get_matcher(matcher_name).build(lt, rt).ratio()

    return {
        "left": {
            "original_text": normalize_line_endings(left_text),
            "normalized": left_normalized,
            "profile": build_text_profile(left_text),
            "normalized_profile": build_text_profile(left_normalized["text"]),
        },
        "right": {
            "original_text": normalize_line_endings(right_text),
            "normalized": right_normalized,
            "profile": build_text_profile(right_text),
            "normalized_profile": build_text_profile(right_normalized["text"]),
        },
        "settings": {
            "ignore_case": ignore_case,
            "trim_line_edges": trim_line_edges,
            "collapse_inner_spaces": collapse_inner_spaces,
            "ignore_blank_lines": ignore_blank_lines,
            "rules": list(rules or []),
            "matcher_name": matcher_name,
            "tokenizer_name": tokenizer_name,
        },
        "summary": {
            "text_similarity": round(text_similarity, 4),
            "text_similarity_sampled": text_similarity_sampled,
            "token_diff_sampled": text_similarity_sampled,
            "changed": bool(line_diff["rows"]),
            "change_row_count": len(line_diff["rows"]),
            "change_group_count": line_diff["summary"]["change_groups"],
            "added_lines": line_diff["summary"]["added_lines"],
            "removed_lines": line_diff["summary"]["removed_lines"],
            "modified_lines": line_diff["summary"]["modified_lines"],
            "line_similarity": line_diff["summary"]["line_similarity"],
            "token_similarity": token_diff["summary"]["token_similarity"],
            "first_change_left_line": line_diff["summary"]["first_change_left_line"],
            "first_change_right_line": line_diff["summary"]["first_change_right_line"],
            "empty_both": not left_text and not right_text,
            "empty_side": bool(left_text) != bool(right_text),
            "matching_mode": line_diff["summary"]["matching_mode"],
        },
        "line_diff": line_diff,
        "token_diff": token_diff,
    }


MAX_REPORT_ROWS = 50
MAX_DISPLAY_CHARS = 240


def _markdown_text(value: Any) -> str:
    """把动态文本降级成 Markdown 字面量，避免生成链接、标题或强调。"""
    text = str(value).replace("\\", "\\\\")
    for token in ("`", "*", "_", "[", "]", "<", ">", "#"):
        text = text.replace(token, "\\" + token)
    return text.replace("\r", "\\r").replace("\n", "\\n")


def format_similarity(value: Any) -> str:
    """避免 99.99% 被显示成 100.0% 却同时提示有差异。"""
    if value is None:
        return "-"
    number = float(value)
    if 0 < number < 1 and number >= 0.9995:
        return ">99.9%"
    if 0 < number < 0.0005:
        return "<0.1%"
    return f"{number * 100:.1f}%"


def _neutralize_formula(value: Any) -> Any:
    if isinstance(value, str) and value:
        # #557: Excel 会忽略前导空白/换行后识别公式，必须跳过所有前导空白再判断首字符。
        stripped = value.lstrip(" \t\r\n\x00")
        if stripped[:1] in {"=", "+", "-", "@"}:
            return "'" + value
    return value


def safe_csv_bytes(rows: List[Dict[str, Any]], columns: Optional[List[str]] = None) -> bytes:
    """导出差异 CSV：UTF-8 BOM 防 Excel 中文乱码，公式前缀降级为纯文本。"""
    default_columns = [
        "group", "status", "left_line_number", "right_line_number",
        "left_text", "right_text", "similarity",
    ]
    fieldnames = columns or (list(rows[0].keys()) if rows else default_columns)
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _neutralize_formula(row.get(key, "")) for key in fieldnames})
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def prepare_line_rows_for_display(
    rows: List[Dict[str, Any]], max_chars: int = MAX_DISPLAY_CHARS
) -> tuple[List[Dict[str, Any]], int]:
    """长行在表格中截断显示，返回显示行与被截断的单元格数。"""
    display_rows: List[Dict[str, Any]] = []
    truncated = 0
    for row in rows:
        item = dict(row)
        for key in ("left_text", "right_text"):
            text = str(item.get(key) or "")
            if len(text) > max_chars:
                item[key] = text[:max_chars] + " …（已截断，完整内容请查看导出）"
                truncated += 1
        display_rows.append(item)
    return display_rows, truncated


def _inline_text(value: Any) -> str:
    """把任意值压成单行文本，防止来源名中的换行伪造 TXT 摘要行（#556）。"""
    text = str(value if value is not None else "")
    return " ".join(text.replace("\r", " ").replace("\n", " ").split())


def build_summary_text(result: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> str:
    context = context or {}
    summary = result.get("summary", {})
    rows = [
        "文本对比摘要",
        f"原始来源: {_inline_text(context.get('left_source', '原始文本'))}",
        f"对比来源: {_inline_text(context.get('right_source', '对比文本'))}",
        f"文本相似度: {format_similarity(summary.get('text_similarity'))}",
        f"行相似度: {format_similarity(summary.get('line_similarity'))}",
        f"词级相似度: {format_similarity(summary.get('token_similarity'))}",
        f"差异组: {summary.get('change_group_count', 0)}",
        f"修改/新增/删除行: {summary.get('modified_lines', 0)}/{summary.get('added_lines', 0)}/{summary.get('removed_lines', 0)}",
    ]
    if summary.get("empty_both"):
        rows.append("说明: 两侧文本均为空。")
    elif summary.get("empty_side"):
        rows.append("说明: 仅有一侧文本，相似度不代表内容重合度。")
    if summary.get("matching_mode") == "sampled":
        rows.append("提示: 文本较大，已使用采样匹配模式。")
    return "\n".join(rows) + "\n"


def _render_json_export(result: Dict[str, Any], context: Dict[str, Any]) -> str:
    return json.dumps(result, ensure_ascii=False, indent=2)


def _render_markdown_export(result: Dict[str, Any], context: Dict[str, Any]) -> str:
    return build_comparison_report(
        result,
        left_source=context.get("left_source", "原始文本"),
        right_source=context.get("right_source", "对比文本"),
    )


def _render_diff_export(result: Dict[str, Any], context: Dict[str, Any]) -> str:
    return result.get("line_diff", {}).get("unified_diff") or "# 两侧文本无差异\n"


def _render_csv_export(result: Dict[str, Any], context: Dict[str, Any]) -> bytes:
    return safe_csv_bytes(result.get("line_diff", {}).get("rows", []))


def _render_txt_export(result: Dict[str, Any], context: Dict[str, Any]) -> str:
    return build_summary_text(result, context)


def default_exporters() -> Dict[str, ExporterSpec]:
    return {
        "JSON": ExporterSpec("JSON", "text_comparison_report.json", "application/json", _render_json_export, "完整对比结果"),
        "Markdown": ExporterSpec("Markdown", "text_comparison_report.md", "text/markdown", _render_markdown_export, "可读报告"),
        "Unified Diff": ExporterSpec("Unified Diff", "text_comparison.diff", "text/x-diff", _render_diff_export, "标准 diff"),
        "CSV": ExporterSpec("CSV", "text_comparison_changes.csv", "text/csv", _render_csv_export, "差异明细表格"),
        "TXT": ExporterSpec("TXT", "text_comparison_summary.txt", "text/plain", _render_txt_export, "纯文本摘要"),
    }


def build_export_payloads(
    result: Dict[str, Any], context: Optional[Dict[str, Any]] = None
) -> List[tuple[str, str, str, Any]]:
    context = context or {}
    return [
        (name, spec.filename, spec.mime, spec.render(result, context))
        for name, spec in exporters().items()
    ]


def build_comparison_report(
    result: Dict[str, Any],
    *,
    left_source: str = "原始文本",
    right_source: str = "对比文本",
) -> str:
    summary = result.get("summary", {})
    line_rows = result.get("line_diff", {}).get("rows", [])
    lines = [
        "# 文本对比报告",
        "",
        f"- 原始来源: {_markdown_text(left_source)}",
        f"- 对比来源: {_markdown_text(right_source)}",
        f"- 文本相似度: {format_similarity(summary.get('text_similarity'))}",
        f"- 行相似度: {format_similarity(summary.get('line_similarity'))}",
        f"- 词级相似度: {format_similarity(summary.get('token_similarity'))}",
        f"- 修改行: {summary.get('modified_lines', 0)}",
        f"- 新增行: {summary.get('added_lines', 0)}",
        f"- 删除行: {summary.get('removed_lines', 0)}",
    ]
    if summary.get("empty_both"):
        lines.append("- 说明: 两侧文本均为空。")
    elif summary.get("empty_side"):
        lines.append("- 说明: 仅有一侧文本，相似度不代表内容重合度。")
    if summary.get("matching_mode") == "sampled":
        lines.append("- 提示: 文本较大，已使用采样匹配模式，小改动可能合并成较大差异块。")
    lines.extend(["", "## 行级差异"])

    if not line_rows:
        lines.append("- 未发现差异")
    else:
        for row in line_rows[:MAX_REPORT_ROWS]:
            lines.append(
                f"- [{_markdown_text(row['status'])}] 左 {row.get('left_line_number') or '-'}"
                f" / 右 {row.get('right_line_number') or '-'}"
            )
            lines.append(f"  原始: {_markdown_text(row.get('left_text', ''))}")
            lines.append(f"  对比: {_markdown_text(row.get('right_text', ''))}")
        if len(line_rows) > MAX_REPORT_ROWS:
            lines.append(
                f"> 仅展示前 {MAX_REPORT_ROWS} 条，共 {len(line_rows)} 条差异；"
                "完整内容请查看 JSON 导出。"
            )

    unified_diff = result.get("line_diff", {}).get("unified_diff", "") or "(无差异)"
    # 正文里出现 ``` 会提前闭合围栏并让后续内容被当作正文渲染。
    diff_body = unified_diff.replace("```", "\\`\\`\\`")
    lines.extend(["", "## Unified Diff", "```diff", diff_body, "```"])
    return "\n".join(lines).strip() + "\n"
