from __future__ import annotations

import difflib
import hashlib
import html
import json
import re
from time import perf_counter
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from qa_toolkit.core.regex_registry import get_code_language, get_field_extractors

try:  # regex 模块提供方法级 timeout，缺失时退回标准库（静态风险提示仍有效）
    import regex as _regex_engine
except ImportError:  # pragma: no cover - 取决于部署环境
    _regex_engine = None

_REGEX_ERROR = getattr(_regex_engine, "error", re.error) if _regex_engine else re.error

_VISIBLE_FLAG_ITEMS: Sequence[Tuple[str, int, str]] = (
    ("忽略大小写", re.IGNORECASE, "i"),
    ("多行模式", re.MULTILINE, "m"),
    ("点号匹配换行", re.DOTALL, "s"),
)

_TOKEN_PATTERN = re.compile(r"\d+|[A-Za-z]+|[\u4e00-\u9fff]+|\s+|[_-]+|[^A-Za-z0-9_\-\s\u4e00-\u9fff]+")

# 单次分析最多保留的匹配记录数，避免海量匹配拖垮页面。
MAX_MATCH_RECORDS = 5000
# 执行超时与文本上限：拒绝服务保护，统一由核心层执行，页面层不再各自硬编码。
DEFAULT_TIMEOUT_MS = 2000
MAX_TEXT_CHARS = 100_000
# 高亮窗口参数可由 configure_highlight 调整。
HIGHLIGHT_CONTEXT_CHARS = 40
HIGHLIGHT_MAX_WINDOWS = 6


def configure_highlight(*, context_chars: Optional[int] = None, max_windows: Optional[int] = None) -> None:
    """配置长文本高亮的上下文长度与窗口数量。"""
    global HIGHLIGHT_CONTEXT_CHARS, HIGHLIGHT_MAX_WINDOWS
    if context_chars is not None:
        if not isinstance(context_chars, int) or context_chars < 0:
            raise ValueError("context_chars 必须是非负整数")
        HIGHLIGHT_CONTEXT_CHARS = context_chars
    if max_windows is not None:
        if not isinstance(max_windows, int) or max_windows < 1:
            raise ValueError("max_windows 必须是正整数")
        HIGHLIGHT_MAX_WINDOWS = max_windows


def build_input_signature(
    pattern: str,
    text: str,
    *,
    flags: int,
    global_match: bool,
    replacement: Optional[str],
    replace_all: bool,
    context_chars: int,
    max_windows: int,
) -> str:
    """计算结果签名：输入任一变化即可判定展示中的结果已过期。"""
    payload = {
        "pattern": pattern,
        "text": text,
        "flags": flags,
        "global_match": bool(global_match),
        "replacement": replacement,
        "replace_all": bool(replace_all),
        "context_chars": context_chars,
        "max_windows": max_windows,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def build_regex_flags(
    *,
    ignore_case: bool = False,
    multiline: bool = False,
    dotall: bool = False,
) -> int:
    flags = 0
    if ignore_case:
        flags |= re.IGNORECASE
    if multiline:
        flags |= re.MULTILINE
    if dotall:
        flags |= re.DOTALL
    return flags


def describe_enabled_flags(flags: int) -> List[str]:
    enabled: List[str] = []
    for label, flag_value, flag_code in _VISIBLE_FLAG_ITEMS:
        if flags & flag_value:
            enabled.append(f"{flag_code} ({label})")
    return enabled


def _position_to_line_column(text: str, offset: int) -> Tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    last_newline = text.rfind("\n", 0, offset)
    if last_newline == -1:
        column = offset + 1
    else:
        column = offset - last_newline
    return line, column


def _summarize_groups(match: Any) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    indexed_groups = [{"index": index, "value": value} for index, value in enumerate(match.groups(), start=1)]
    named_groups = {name: value for name, value in match.groupdict().items()}
    return indexed_groups, named_groups


def _excerpt_text(
    text: str,
    spans: Sequence[Tuple[int, int]],
    *,
    context_chars: Optional[int] = None,
    max_windows: Optional[int] = None,
) -> Tuple[str, List[Tuple[int, int]], bool]:
    context_chars = HIGHLIGHT_CONTEXT_CHARS if context_chars is None else context_chars
    max_windows = HIGHLIGHT_MAX_WINDOWS if max_windows is None else max_windows

    if len(text) <= 4000 or not spans:
        return text, list(spans), False

    windows: List[List[int]] = []
    for start, end in spans[:max_windows]:
        window_start = max(start - context_chars, 0)
        window_end = min(end + context_chars, len(text))
        if windows and window_start <= windows[-1][1]:
            windows[-1][1] = max(windows[-1][1], window_end)
        else:
            windows.append([window_start, window_end])

    parts: List[str] = []
    new_spans: List[Tuple[int, int]] = []
    cursor = 0
    inserted_gap = False
    for index, (window_start, window_end) in enumerate(windows):
        if index > 0:
            gap = "\n...\n"
            parts.append(gap)
            cursor += len(gap)
            inserted_gap = True

        chunk = text[window_start:window_end]
        parts.append(chunk)

        for start, end in spans:
            if start >= window_start and end <= window_end:
                new_spans.append((cursor + (start - window_start), cursor + (end - window_start)))

        cursor += len(chunk)

    return "".join(parts), new_spans, inserted_gap


def highlight_regex_matches(
    text: str,
    spans: Sequence[Tuple[int, int]],
    *,
    context_chars: Optional[int] = None,
    max_windows: Optional[int] = None,
) -> str:
    excerpt, excerpt_spans, truncated = _excerpt_text(
        text, spans, context_chars=context_chars, max_windows=max_windows
    )

    if not excerpt_spans:
        return (
            "<div style='padding:14px;border:1px solid #dbeafe;border-radius:12px;background:#f8fafc;"
            "white-space:pre-wrap;word-break:break-word;font-family:Menlo,Consolas,monospace;'>"
            f"{html.escape(excerpt)}"
            "</div>"
        )

    parts: List[str] = []
    cursor = 0
    for start, end in excerpt_spans:
        if start > cursor:
            parts.append(html.escape(excerpt[cursor:start]))
        parts.append(
            "<mark style='background:#fde68a;color:#7c2d12;padding:0 2px;border-radius:4px;'>"
            f"{html.escape(excerpt[start:end])}"
            "</mark>"
        )
        cursor = end
    if cursor < len(excerpt):
        parts.append(html.escape(excerpt[cursor:]))

    effective_windows = HIGHLIGHT_MAX_WINDOWS if max_windows is None else max_windows
    title = f"高亮预览（已截取前 {effective_windows} 个匹配窗口的上下文）" if truncated else "高亮预览"
    return (
        "<div style='padding:14px;border:1px solid #dbeafe;border-radius:12px;background:#f8fafc;'>"
        f"<div style='font-size:12px;font-weight:700;color:#1d4ed8;margin-bottom:8px;'>{title}</div>"
        "<div style='white-space:pre-wrap;word-break:break-word;font-family:Menlo,Consolas,monospace;'>"
        + "".join(parts)
        + "</div></div>"
    )


def _build_match_records(matches: Iterable[Any], text: str) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for index, match in enumerate(matches, start=1):
        start = match.start()
        end = match.end()
        line, column = _position_to_line_column(text, start)
        groups, named_groups = _summarize_groups(match)
        records.append(
            {
                "index": index,
                "match_text": match.group(),
                "start": start,
                "end": end,
                "length": end - start,
                "line": line,
                "column": column,
                "groups": groups,
                "named_groups": named_groups,
            }
        )
    return records


def _build_unique_rows(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    counter: Dict[str, int] = {}
    for record in records:
        text = record["match_text"]
        counter[text] = counter.get(text, 0) + 1

    return [
        {"match_text": match_text, "count": count}
        for match_text, count in sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    ]


def safe_csv_cell(value: Any) -> str:
    """防止 Excel / WPS 把用户内容当作公式执行。"""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def build_replacement_diff(original_text: str, replaced_text: str, *, context_lines: int = 2) -> str:
    diff_lines = list(
        difflib.unified_diff(
            original_text.splitlines(),
            replaced_text.splitlines(),
            fromfile="before",
            tofile="after",
            lineterm="",
            n=context_lines,
        )
    )
    return "\n".join(diff_lines)


def detect_regex_risks(
    pattern: str,
    *,
    text_length: int = 0,
    global_match: bool = True,
) -> List[Dict[str, str]]:
    """静态风险提示：与运行时超时保护互补，提示里给出可执行的改写建议。"""
    warnings: List[Dict[str, str]] = []
    timeout_hint = f"页面已启用 {DEFAULT_TIMEOUT_MS} 毫秒执行超时保护。"

    nested_quantifier = re.compile(
        r"\((?:[^()\\]|\\.)*?(?:[+*]|\{\d+(?:,\d*)?\})(?:[^()\\]|\\.)*?\)"
        r"\s*(?:[+*]|\{\d+(?:,\d*)?\})"
    )
    if nested_quantifier.search(pattern):
        warnings.append(
            {
                "level": "warning",
                "title": "疑似嵌套量词",
                "message": "分组内部已有重复量词，外层又重复匹配，长文本下可能触发灾难性回溯。建议合并量词或加锚点；" + timeout_hint,
            }
        )

    repeated_alternation = re.compile(
        r"\(([^()]*\|[^()]*)\)\s*(?:[+*]|\{\d+(?:,\d*)?\})"
    )
    overlap_match = repeated_alternation.search(pattern)
    if overlap_match:
        branches = [branch.strip() for branch in overlap_match.group(1).split("|") if branch.strip()]
        first_chars = {branch[0] for branch in branches if branch and branch[0].isalnum()}
        overlapping = len(branches) >= 2 and len(first_chars) == 1
        warnings.append(
            {
                "level": "warning",
                "title": "重复分支存在重叠前缀" if overlapping else "分支回溯成本较高",
                "message": (
                    "重复分组内的分支共享相同前缀（如 a / aa），长文本上会指数级回溯；建议合并分支、提取公共前缀或加锚点。"
                    if overlapping else "带 alternation 的分组又被重复匹配，长文本下可能明显变慢。"
                ) + timeout_hint,
            }
        )

    if re.search(r"(^|[^\\])\.\*", pattern) and text_length >= 20000:
        warnings.append(
            {
                "level": "info",
                "title": "大文本全量扫描",
                "message": "表达式包含 `.*` 且当前文本较大，建议增加锚点或更明确的前缀。",
            }
        )

    if global_match:
        try:
            compiled = _compile_pattern(pattern, 0)
            if compiled.search("") or compiled.match(""):
                warnings.append(
                    {
                        "level": "info",
                        "title": "可命中空字符串",
                        "message": "全局匹配时可能出现大量零宽匹配，结果数量会快速放大。",
                    }
                )
        except (re.error, _REGEX_ERROR):
            pass

    if len(pattern) >= 120:
        warnings.append(
            {
                "level": "info",
                "title": "表达式较长",
                "message": "当前表达式较复杂，建议拆分验证并保留注释说明用途。",
            }
        )

    return warnings


def _compile_pattern(pattern: str, flags: int) -> Any:
    if _regex_engine is not None:
        return _regex_engine.compile(pattern, flags)
    return re.compile(pattern, flags)


def _iter_matches(compiled: Any, text: str, timeout_seconds: Optional[float]) -> Iterable[Any]:
    if _regex_engine is not None and timeout_seconds is not None:
        return compiled.finditer(text, timeout=timeout_seconds)
    return compiled.finditer(text)


def _subn(compiled: Any, replacement: str, text: str, count: int, timeout_seconds: Optional[float]) -> Tuple[str, int]:
    if _regex_engine is not None and timeout_seconds is not None:
        return compiled.subn(replacement, text, count=count, timeout=timeout_seconds)
    return compiled.subn(replacement, text, count=count)


def _count_total_matches(compiled: Any, text: str, timeout_seconds: Optional[float]) -> Optional[int]:
    try:
        return sum(1 for _ in _iter_matches(compiled, text, timeout_seconds))
    except TimeoutError:
        return None


def suggest_field_patterns(text: str, field_name: str) -> List[Dict[str, Any]]:
    normalized_field = field_name.strip()
    if not text or not normalized_field:
        return []

    suggestions: List[Dict[str, Any]] = []
    seen_patterns: Set[str] = set()
    for extractor in get_field_extractors().values():
        try:
            candidate = extractor.build(text, normalized_field)
        except (re.error, ValueError):
            continue
        if not candidate or candidate in seen_patterns:
            continue
        seen_patterns.add(candidate)

        try:
            matches = re.findall(candidate, text, re.MULTILINE)
        except re.error:
            continue

        if not matches:
            continue

        normalized_matches = [match if isinstance(match, str) else match[0] for match in matches]
        suggestions.append(
            {
                "label": extractor.description or extractor.name,
                "pattern": candidate,
                "match_count": len(normalized_matches),
                "sample_values": normalized_matches[:5],
                "extractor": extractor.name,
            }
        )

    return suggestions


def analyze_regex(
    pattern: str,
    text: str,
    *,
    global_match: bool = True,
    ignore_case: bool = False,
    multiline: bool = False,
    dotall: bool = False,
    replacement: Optional[str] = None,
    replace_all: Optional[bool] = None,
    timeout_ms: Optional[int] = DEFAULT_TIMEOUT_MS,
    context_chars: Optional[int] = None,
    max_windows: Optional[int] = None,
) -> Dict[str, Any]:
    flags = build_regex_flags(ignore_case=ignore_case, multiline=multiline, dotall=dotall)
    effective_context = HIGHLIGHT_CONTEXT_CHARS if context_chars is None else context_chars
    effective_windows = HIGHLIGHT_MAX_WINDOWS if max_windows is None else max_windows
    signature = build_input_signature(
        pattern, text, flags=flags, global_match=global_match,
        replacement=replacement, replace_all=bool(replace_all) if replace_all is not None else global_match,
        context_chars=effective_context, max_windows=effective_windows,
    )
    timeout_seconds = None if timeout_ms is None else max(timeout_ms, 1) / 1000.0

    def _failure(title: str, message: str, elapsed: float) -> Dict[str, Any]:
        return {
            "pattern": pattern,
            "flags": flags,
            "flags_display": describe_enabled_flags(flags),
            "global_match": global_match,
            "match_count": 0,
            "has_match": False,
            "total_match_count": 0,
            "truncated": False,
            "unique_match_count": 0,
            "zero_length_match_count": 0,
            "group_count": 0,
            "named_group_names": [],
            "execution_ms": round(elapsed, 3),
            "risk_warnings": [{"level": "error", "title": title, "message": message}],
            "error": message,
            "matches": [],
            "unique_matches": [],
            "preview_html": highlight_regex_matches(
                text, [], context_chars=effective_context, max_windows=effective_windows
            ),
            "replacement": None,
            "signature": signature,
        }

    start_time = perf_counter()
    try:
        compiled = _compile_pattern(pattern, flags)
    except (re.error, _REGEX_ERROR) as exc:
        error_message = f"正则表达式错误: {exc}"
        return _failure("正则表达式无效", error_message, (perf_counter() - start_time) * 1000)

    if len(text) > MAX_TEXT_CHARS:
        message = f"测试文本超过 {MAX_TEXT_CHARS} 字符，请截断后再运行以避免页面卡死。"
        return _failure("文本过长", message, 0.0)

    match_objects: List[Any] = []
    truncated = False
    try:
        if global_match:
            for match in _iter_matches(compiled, text, timeout_seconds):
                match_objects.append(match)
                if len(match_objects) >= MAX_MATCH_RECORDS:
                    truncated = True
                    break
        else:
            first_match = (
                compiled.search(text, timeout=timeout_seconds)
                if _regex_engine is not None and timeout_seconds is not None
                else compiled.search(text)
            )
            match_objects = [first_match] if first_match else []
    except TimeoutError:
        message = (
            f"表达式执行超时（超过 {DEFAULT_TIMEOUT_MS if timeout_ms is None else timeout_ms} 毫秒），"
            "疑似灾难性回溯，已中止。请检查嵌套量词或重叠分支后重试。"
        )
        return _failure("执行超时", message, (perf_counter() - start_time) * 1000)

    elapsed_ms = (perf_counter() - start_time) * 1000

    records = _build_match_records(match_objects, text)
    spans = [(record["start"], record["end"]) for record in records]
    unique_rows = _build_unique_rows(records)
    zero_length_matches = sum(1 for record in records if record["length"] == 0)

    if replace_all is None:
        replace_all = global_match

    replacement_result = None
    if replacement is not None:
        replace_limit = 0 if replace_all else 1
        try:
            replaced_text, replacement_count = _subn(
                compiled, replacement, text, replace_limit, timeout_seconds
            )
        except TimeoutError:
            message = (
                f"替换阶段执行超时（超过 {DEFAULT_TIMEOUT_MS if timeout_ms is None else timeout_ms} 毫秒），"
                "疑似灾难性回溯，已中止。请检查表达式后重试。"
            )
            return _failure("替换执行超时", message, (perf_counter() - start_time) * 1000)
        replacement_result = {
            "text": replaced_text,
            "count": replacement_count,
            "mode": "全部替换" if replace_all else "仅替换首个匹配",
            "diff": build_replacement_diff(text, replaced_text),
        }

    risk_warnings = detect_regex_risks(pattern, text_length=len(text), global_match=global_match)

    total_match_count: Optional[int] = len(records)
    if truncated:
        total_match_count = _count_total_matches(compiled, text, timeout_seconds)
        total_display = str(total_match_count) if total_match_count is not None else "超过"
        risk_warnings.append(
            {
                "level": "warning",
                "title": "匹配结果已截断",
                "message": (
                    f"匹配数量超过 {MAX_MATCH_RECORDS} 条（共 {total_display} 条），"
                    f"仅展示前 {MAX_MATCH_RECORDS} 条；唯一值指标基于截断样本。"
                ),
            }
        )

    return {
        "pattern": pattern,
        "flags": flags,
        "flags_display": describe_enabled_flags(flags),
        "global_match": global_match,
        "match_count": len(records),
        "has_match": bool(records),
        "total_match_count": total_match_count,
        "truncated": truncated,
        "unique_match_count": len(unique_rows),
        "unique_match_count_is_partial": truncated,
        "zero_length_match_count": zero_length_matches,
        "group_count": compiled.groups,
        "named_group_names": list(compiled.groupindex.keys()),
        "execution_ms": round(elapsed_ms, 3),
        "risk_warnings": risk_warnings,
        "matches": records,
        "unique_matches": unique_rows,
        "preview_html": highlight_regex_matches(
            text, spans, context_chars=effective_context, max_windows=effective_windows
        ),
        "replacement": replacement_result,
        "signature": signature,
    }


def parse_example_items(examples: str) -> List[str]:
    raw = (examples or "").strip()
    if not raw:
        return []
    if "\n" in raw or "\r" in raw:
        return [item.strip() for item in re.split(r"[\r\n]+", raw) if item.strip()]
    # 千分位数字（1,000 / 1,000,000）是单个示例，不应被逗号切开。
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw):
        return [raw]
    return [item.strip() for item in re.split(r"[,，]+", raw) if item.strip()]


def _build_length_pattern(charset: str, values: Sequence[str]) -> str:
    lengths = sorted({len(value) for value in values})
    if not lengths:
        return ""
    if lengths == [1]:
        return charset
    if len(lengths) == 1:
        return f"{charset}{{{lengths[0]}}}"
    return f"{charset}{{{lengths[0]},{lengths[-1]}}}"


def _segment_kind(segment: str) -> str:
    if re.fullmatch(r"\d+", segment):
        return "digit"
    if re.fullmatch(r"[A-Za-z]+", segment):
        return "alpha"
    if re.fullmatch(r"[\u4e00-\u9fff]+", segment):
        return "chinese"
    if re.fullmatch(r"\s+", segment):
        return "space"
    if re.fullmatch(r"[_-]+", segment):
        return "joiner"
    return "literal"


def _build_segment_pattern(values: Sequence[str]) -> str:
    unique_values = sorted(set(values))
    kinds = {_segment_kind(value) for value in values}
    if len(unique_values) == 1:
        return re.escape(unique_values[0])
    if len(kinds) != 1:
        return "(?:" + "|".join(re.escape(value) for value in unique_values) + ")"

    kind = next(iter(kinds))
    if kind == "digit":
        return _build_length_pattern(r"\d", values)
    if kind == "alpha":
        return _build_length_pattern(r"[A-Za-z]", values)
    if kind == "chinese":
        return _build_length_pattern(r"[\u4e00-\u9fff]", values)
    if kind == "space":
        return _build_length_pattern(r"\s", values)
    if kind == "joiner":
        return _build_length_pattern(r"[_-]", values)
    return "(?:" + "|".join(re.escape(value) for value in unique_values) + ")"


def _build_tokenized_pattern(examples: Sequence[str]) -> str:
    tokenized = [_TOKEN_PATTERN.findall(example) for example in examples]
    token_lengths = {len(tokens) for tokens in tokenized}
    if len(token_lengths) != 1:
        return ""

    pieces: List[str] = []
    token_count = token_lengths.pop()
    for index in range(token_count):
        values = [tokens[index] for tokens in tokenized]
        pieces.append(_build_segment_pattern(values))
    return "".join(pieces)


def _build_prefix_suffix_pattern(examples: Sequence[str]) -> str:
    prefix = examples[0]
    suffix = examples[0]

    for example in examples[1:]:
        prefix_len = 0
        while prefix_len < min(len(prefix), len(example)) and prefix[prefix_len] == example[prefix_len]:
            prefix_len += 1
        prefix = prefix[:prefix_len]

        suffix_len = 0
        while (
            suffix_len < min(len(suffix), len(example))
            and suffix[-(suffix_len + 1)] == example[-(suffix_len + 1)]
        ):
            suffix_len += 1
        suffix = suffix[-suffix_len:] if suffix_len else ""

    middles = [example[len(prefix): len(example) - len(suffix) if suffix else len(example)] for example in examples]
    if all(middle for middle in middles):
        middle_pattern = _build_segment_pattern(middles)
        return re.escape(prefix) + middle_pattern + re.escape(suffix)
    return re.escape(examples[0])


def _build_repetition_pattern(value: str) -> str:
    """借鉴 grex：检测重复子串并量化，如 ``ababab`` -> ``(?:ab){3}``。

    只接受能完整覆盖输入的最短重复单元，且长度至少 4，避免把 ``aba`` 之类
    误判为重复。返回空串表示未发现可量化结构。
    """
    n = len(value)
    if n < 4:
        return ""
    for size in range(1, n // 2 + 1):
        if n % size:
            continue
        unit = value[:size]
        if unit * (n // size) == value:
            escaped = re.escape(unit)
            body = escaped if len(unit) == 1 else f"(?:{escaped})"
            return f"{body}{{{n // size}}}"
    return ""


def generate_regex_from_examples(text: str, examples: str) -> str:
    del text
    example_list = parse_example_items(examples)
    if not example_list:
        return ""

    if len(set(example_list)) == 1:
        # 借鉴 grex 的重复子串量化：ababab -> (?:ab){3}，否则退化为字面量转义。
        return _build_repetition_pattern(example_list[0]) or re.escape(example_list[0])

    candidates = [
        _build_tokenized_pattern(example_list),
        _build_prefix_suffix_pattern(example_list),
        "(?:" + "|".join(re.escape(item) for item in sorted(set(example_list))) + ")",
    ]

    for candidate in candidates:
        if not candidate:
            continue
        try:
            if all(re.fullmatch(candidate, example) for example in example_list):
                return candidate
        except re.error:
            continue

    return re.escape(example_list[0])


def build_regex_code(
    pattern: str,
    *,
    target_language: str,
    operation_type: str,
    selected_flags: Sequence[str],
    replacement: str = "",
    global_match: bool = True,
) -> Dict[str, Any]:
    """按注册的语言规格生成代码：转义、flags、匹配范围都由扩展点决定。"""
    spec = get_code_language(target_language)

    if operation_type == "匹配":
        template_key = "match_all" if global_match else "match_first"
        if template_key not in spec.templates:
            template_key = "match"
    elif operation_type == "测试":
        template_key = "test"
    else:
        template_key = "replace"
    template = spec.templates[template_key]

    selected = list(selected_flags or [])
    effective_pattern = pattern

    if spec.inline_flags:
        inline_flags = "".join(spec.flags.get(flag, "") for flag in selected)
        if inline_flags:
            # 内联 flag 必须对整个表达式生效，否则 (?i)cat|dog 只影响左分支。
            effective_pattern = inline_flags + "(?:" + pattern + ")"
        flag_payload = inline_flags
    elif spec.flag_style == "named":
        flag_payload = " | ".join(selected) if selected else "0"
    else:
        flag_payload = "".join(spec.flags.get(flag, "") for flag in selected)

    if (
        spec.global_flag
        and global_match
        and operation_type in {"匹配", "替换"}
        and spec.global_flag not in selected
        and spec.flag_style != "named"
    ):
        flag_payload += spec.global_flag

    generated_code = template.format(
        pattern=spec.escape_pattern(effective_pattern),
        flags=flag_payload,
        flags_value=flag_payload,
        replacement=spec.escape_replacement(replacement),
    )

    return {
        "language": target_language,
        "operation": operation_type,
        "code": generated_code,
        "pattern": effective_pattern,
        "flags": flag_payload,
        "global_match": bool(global_match),
    }


# ===== 表达式详解：逐 token 的大白话解释 =====
# 借鉴 regexr（悬停看详情 / Reference 速查）与 regex-tester-with-explainer
# （token-by-token plain-English breakdown）的核心体验，纯字符串解析、不依赖正则引擎，
# 因此即使表达式非法也能给出逐段说明，不会抛异常。

_EXPLAIN_KIND_LABELS: Dict[str, str] = {
    "anchor": "锚点",
    "class": "字符类",
    "charclass": "字符集合",
    "quantifier": "量词",
    "group": "分组",
    "lookaround": "环视",
    "alternation": "分支",
    "wildcard": "通配符",
    "escape": "转义",
    "backref": "反向引用",
    "comment": "注释",
    "literal": "字面量",
    "flag": "内联开关",
}

_EXPLAIN_ANCHOR_MAP: Dict[str, str] = {
    "^": "匹配文本（或多行模式下的每一行）的开始位置，本身不消耗字符",
    "$": "匹配文本（或多行模式下的每一行）的结束位置，本身不消耗字符",
    r"\b": "匹配单词边界：单词字符与非单词字符之间的位置",
    r"\B": "匹配非单词边界：两个单词字符之间或两个非单词字符之间",
    r"\A": "匹配整个文本的开头，忽略多行模式",
    r"\Z": "匹配整个文本的结尾，忽略多行模式",
    r"\z": "匹配整个文本的绝对结尾（部分引擎支持）",
}

_EXPLAIN_CLASS_MAP: Dict[str, str] = {
    r"\d": "匹配 1 个数字（0-9，Unicode 模式下含其他数字）",
    r"\D": "匹配 1 个非数字字符",
    r"\w": "匹配 1 个单词字符（字母、数字或下划线）",
    r"\W": "匹配 1 个非单词字符",
    r"\s": "匹配 1 个空白字符（空格、制表符、换行等）",
    r"\S": "匹配 1 个非空白字符",
    r"\h": "匹配 1 个水平空白字符（部分引擎支持）",
    r"\v": "匹配 1 个垂直空白字符",
}

_EXPLAIN_ESCAPE_MAP: Dict[str, str] = {
    r"\n": "匹配换行符",
    r"\r": "匹配回车符",
    r"\t": "匹配制表符",
    r"\f": "匹配换页符",
    r"\a": "匹配响铃符",
    r"\0": "匹配空字符",
    r"\.": "匹配字面的点号 “.”",
    r"\*": "匹配字面的星号 “*”",
    r"\+": "匹配字面的加号 “+”",
    r"\?": "匹配字面的问号 “?”",
    r"\\": "匹配字面的反斜杠 “\\”",
    r"\/": "匹配字面的斜杠 “/”",
    r"\|": "匹配字面的竖线 “|”",
    r"\(": "匹配字面的左括号 “(”",
    r"\)": "匹配字面的右括号 “)”",
    r"\[": "匹配字面的左方括号 “[”",
    r"\]": "匹配字面的右方括号 “]”",
    r"\{": "匹配字面的左花括号 “{”",
    r"\}": "匹配字面的右花括号 “}”",
    r"\-": "匹配字面的连字符 “-”",
}

# 各正则引擎的差异提示（借鉴 explainer 项目的 Engine 一节）。
REGEX_ENGINE_NOTES: Sequence[str] = (
    "本工具底层用 Python 的 re / regex 引擎执行；生成的表达式主要是 PCRE 风格。",
    "JavaScript 与 Python 的具名分组写法不同：JS 用 (?<name>...)，Python 用 (?P<name>...)。",
    "后顾断言 (?<=...) / (?<!...) 在 Go、RE2 中不支持；环视在部分引擎中也不可用。",
    "反斜杠在代码字符串里通常需要写成两个（如 \\d），生成代码时已按目标语言自动转义。",
    "Unicode 属性、占有量词、递归等高级特性并非所有引擎都支持，跨平台使用前请复查。",
)


def _explain_class_end(pattern: str, start: int) -> int:
    """返回字符集合右方括号的索引；遇转义跳过，未闭合返回 -1。"""
    i = start + 1
    if i < len(pattern) and pattern[i] == "^":
        i += 1
    if i < len(pattern) and pattern[i] == "]":  # 首位 ] 视为字面量
        i += 1
    while i < len(pattern):
        if pattern[i] == "\\":
            i += 2
            continue
        if pattern[i] == "]":
            return i
        i += 1
    return -1


def _explain_describe_class(content: str, negated: bool) -> Tuple[str, str, str]:
    """生成字符集合的说明与提示。"""
    parts: List[str] = []
    tip = ""
    i = 0
    while i < len(content):
        if content[i] == "\\" and i + 1 < len(content):
            pair = content[i : i + 2]
            parts.append(_EXPLAIN_CLASS_MAP.get(pair, f"转义 {pair}"))
            i += 2
            continue
        if i + 2 < len(content) and content[i + 1] == "-":
            parts.append(f"{content[i]} 到 {content[i + 2]} 的范围")
            i += 3
            continue
        parts.append(content[i])
        i += 1
    detail = "、".join(parts) if parts else "（空）"
    if negated:
        description = f"匹配 1 个不在集合内的字符：{detail}"
        tip = "否定字符集合会匹配换行符，除非显式排除。"
    else:
        description = f"匹配 1 个集合内的字符：{detail}"
    if r"\d" in content or r"\w" in content:
        tip = "集合内混入预定义字符类时，范围写法（如 [a-\\d]）在部分引擎中行为不同。"
    return description, tip, detail


def _explain_classify_group(pattern: str, start: int) -> Tuple[int, str, str, str]:
    """识别分组类型，返回 (标记长度, kind, label, description)。"""
    tail = pattern[start:]
    named = re.match(r"\(\?(?:P<[^>]+>|<[^=!][^>]*>)", tail)
    if named:
        name = re.search(r"<([^>]+)>", named.group(0))
        label = name.group(1) if name else "具名"
        return len(named.group(0)), "group", "分组", f"命名捕获组“{label}”：匹配内容会按名字保存，便于取值"
    if tail.startswith("(?<="):
        return 4, "lookaround", "环视", "正向后顾：要求当前位置左侧匹配括号内内容，本身不消耗字符"
    if tail.startswith("(?<!"):
        return 4, "lookaround", "环视", "负向后顾：要求当前位置左侧不匹配括号内内容，本身不消耗字符"
    if tail.startswith("(?="):
        return 3, "lookaround", "环视", "正向前瞻：要求当前位置右侧匹配括号内内容，本身不消耗字符"
    if tail.startswith("(?!"):
        return 3, "lookaround", "环视", "负向前瞻：要求当前位置右侧不匹配括号内内容，本身不消耗字符"
    if tail.startswith("(?<"):
        return 3, "group", "分组", "命名捕获组（PCRE/JS 风格）：匹配内容会按名字保存"
    if tail.startswith("(?P="):
        return 4, "backref", "反向引用", "按名字引用此前捕获组匹配到的内容"
    if tail.startswith("(?#"):
        end = pattern.find(")", start + 3)
        return (end - start + 1) if end != -1 else len(tail), "comment", "注释", "注释内容，不参与匹配"
    if tail.startswith("(?:"):
        return 3, "group", "分组", "非捕获组：只把内容归为一组，不单独保存结果"
    if tail.startswith("(?>") :
        return 3, "group", "分组", "原子组：匹配后不回溯（部分引擎支持）"
    flag_match = re.match(r"\(\?[aiLmsux]+\)", tail)
    if flag_match:
        flags = flag_match.group(0)[2:-1]
        meaning = {
            "i": "忽略大小写", "m": "多行模式", "s": "点号匹配换行",
            "x": "忽略空白与注释", "a": "ASCII 模式", "u": "Unicode 模式", "L": "区域设置",
        }
        detail = "、".join(meaning.get(flag, flag) for flag in flags)
        return len(flag_match.group(0)), "flag", "内联开关", f"从这里开始启用：{detail}"
    # 带作用域的内联开关：(?i:...) 只对括号内生效。
    scoped_flag = re.match(r"\(\?[aiLmsux-]+:", tail)
    if scoped_flag:
        flags = scoped_flag.group(0)[2:-1].rstrip("-")
        meaning = {
            "i": "忽略大小写", "m": "多行模式", "s": "点号匹配换行",
            "x": "忽略空白与注释", "a": "ASCII 模式", "u": "Unicode 模式", "L": "区域设置",
        }
        detail = "、".join(meaning.get(flag, flag) for flag in flags) or "作用域开关"
        return len(scoped_flag.group(0)), "flag", "内联开关", f"仅对括号内片段启用：{detail}"
    if tail.startswith("(?"):
        return 2, "group", "分组", "特殊分组或内联开关（用法取决于正则引擎）"
    return 1, "group", "分组", "捕获组：把括号内内容归为一组，并保存匹配结果供后续引用"


def _explain_describe_quantifier(token: str) -> Tuple[str, str]:
    """返回量词说明与提示。"""
    lazy = token.endswith("?") and not token.endswith("{1}") and token[-2:-1] not in ("{", ",")
    core = token[:-1] if lazy else token
    tips = ""
    if core == "*":
        base = "前一个元素出现 0 次或多次（贪婪：尽量多匹配）"
    elif core == "+":
        base = "前一个元素出现 1 次或多次（贪婪：尽量多匹配）"
    elif core == "?":
        base = "前一个元素出现 0 次或 1 次（可选）"
    elif core.startswith("{") and core.endswith("}"):
        inner = core[1:-1]
        if "," in inner:
            lo, hi = inner.split(",", 1)
            base = f"前一个元素出现 {lo or '0'} 到 {hi or '不限'} 次"
        else:
            base = f"前一个元素恰好出现 {inner} 次"
    else:
        base = "量词：修饰前一个元素的重复次数"
    if lazy:
        base += "；这里带惰性后缀，改为尽量少匹配"
        tips = "惰性量词常用于避免跨越多个字段的过度匹配。"
    if core.startswith("{") and re.fullmatch(r"\{\d{4,}", core):
        tips = "大次数重复配合嵌套量词可能带来回溯风险。"
    return base, tips


def explain_regex_pattern(pattern: str) -> Dict[str, Any]:
    """把正则表达式拆成 token，逐段给出中文大白话说明。

    纯字符串扫描，不编译表达式，因此对不完整或非法输入也能给出解释且不抛异常。
    返回 ``{"pattern", "token_count", "tokens": [...]}``，每个 token 含
    ``index / token / kind / label / description / tip``。
    """
    tokens: List[Dict[str, Any]] = []
    literal_buf = ""
    literal_start = 0
    n = len(pattern)

    def flush_literal() -> None:
        nonlocal literal_buf
        if literal_buf:
            tokens.append({
                "index": len(tokens) + 1,
                "token": literal_buf,
                "kind": "literal",
                "label": _EXPLAIN_KIND_LABELS["literal"],
                "description": f"按字面匹配文本 “{literal_buf}”",
                "tip": "",
            })
            literal_buf = ""

    i = 0
    while i < n:
        ch = pattern[i]

        if ch == "\\":
            flush_literal()
            if i + 1 < n:
                pair = pattern[i : i + 2]
                if pair in _EXPLAIN_ANCHOR_MAP:
                    desc, kind = _EXPLAIN_ANCHOR_MAP[pair], "anchor"
                elif pair in _EXPLAIN_CLASS_MAP:
                    desc, kind = _EXPLAIN_CLASS_MAP[pair], "class"
                elif pair in _EXPLAIN_ESCAPE_MAP:
                    desc, kind = _EXPLAIN_ESCAPE_MAP[pair], "escape"
                elif pair[1].isdigit():
                    desc, kind = f"引用第 {pair[1]} 个捕获组此前匹配到的内容", "backref"
                elif pair[1] in "uUx":
                    desc, kind = "匹配一个按 Unicode / 十六进制码点指定的字符", "escape"
                else:
                    desc, kind = f"匹配字面的 “{pair[1]}”（转义后按普通字符处理）", "escape"
                tokens.append({
                    "index": len(tokens) + 1, "token": pair, "kind": kind,
                    "label": _EXPLAIN_KIND_LABELS[kind], "description": desc, "tip": "",
                })
                i += 2
            else:
                tokens.append({
                    "index": len(tokens) + 1, "token": "\\", "kind": "escape",
                    "label": _EXPLAIN_KIND_LABELS["escape"],
                    "description": "孤立的反斜杠：通常表示后面的字符被转义，此处表达式不完整",
                    "tip": "检查是否漏写了转义字符。",
                })
                i += 1
            continue

        if ch == "[":
            flush_literal()
            end = _explain_class_end(pattern, i)
            if end == -1:
                tokens.append({
                    "index": len(tokens) + 1, "token": pattern[i:], "kind": "charclass",
                    "label": _EXPLAIN_KIND_LABELS["charclass"],
                    "description": "未闭合的字符集合：缺少右方括号 ]，表达式不完整",
                    "tip": "补全右方括号后再运行。",
                })
                i = n
                continue
            body = pattern[i + 1 : end]
            negated = body.startswith("^")
            content = body[1:] if negated else body
            desc, tip, _ = _explain_describe_class(content, negated)
            tokens.append({
                "index": len(tokens) + 1, "token": pattern[i : end + 1], "kind": "charclass",
                "label": _EXPLAIN_KIND_LABELS["charclass"], "description": desc, "tip": tip,
            })
            i = end + 1
            continue

        if ch == "(":
            flush_literal()
            marker_len, kind, label, desc = _explain_classify_group(pattern, i)
            token_text = pattern[i : i + marker_len]
            if kind == "group" and marker_len == 1:
                token_text = "("
            tokens.append({
                "index": len(tokens) + 1, "token": token_text, "kind": kind,
                "label": label, "description": desc,
                "tip": "环视只做条件判断、不消耗字符，可用于“后面必须/不能出现某内容”的约束。" if kind == "lookaround" else "",
            })
            i += marker_len
            continue

        if ch == ")" :
            flush_literal()
            tokens.append({
                "index": len(tokens) + 1, "token": ")", "kind": "group",
                "label": _EXPLAIN_KIND_LABELS["group"],
                "description": "结束前面开启的分组", "tip": "",
            })
            i += 1
            continue

        if ch in "*+?":
            flush_literal()
            lazy = i + 1 < n and pattern[i + 1] == "?"
            token_text = pattern[i : i + 2] if lazy else ch
            desc, tip = _explain_describe_quantifier(token_text)
            tokens.append({
                "index": len(tokens) + 1, "token": token_text, "kind": "quantifier",
                "label": _EXPLAIN_KIND_LABELS["quantifier"], "description": desc, "tip": tip,
            })
            i += 2 if lazy else 1
            continue

        if ch == "{":
            match = re.match(r"\{\d+(?:,\d*)?\}", pattern[i:])
            if match:
                flush_literal()
                core = match.group(0)
                lazy = i + len(core) < n and pattern[i + len(core)] == "?"
                token_text = core + "?" if lazy else core
                desc, tip = _explain_describe_quantifier(token_text)
                tokens.append({
                    "index": len(tokens) + 1, "token": token_text, "kind": "quantifier",
                    "label": _EXPLAIN_KIND_LABELS["quantifier"], "description": desc, "tip": tip,
                })
                i += len(core) + (1 if lazy else 0)
                continue
            # 不是合法量词，按字面左花括号处理
            if not literal_buf:
                literal_start = i
            literal_buf += ch
            i += 1
            continue

        if ch == "|":
            flush_literal()
            tokens.append({
                "index": len(tokens) + 1, "token": "|", "kind": "alternation",
                "label": _EXPLAIN_KIND_LABELS["alternation"],
                "description": "分支：匹配竖线左边或右边的任意一种", "tip": "分支从左到右尝试，优先匹配先出现的。",
            })
            i += 1
            continue

        if ch == ".":
            flush_literal()
            tokens.append({
                "index": len(tokens) + 1, "token": ".", "kind": "wildcard",
                "label": _EXPLAIN_KIND_LABELS["wildcard"],
                "description": "通配符：匹配除换行外的任意单个字符（开启“点号匹配换行”后也可匹配换行）",
                "tip": "",
            })
            i += 1
            continue

        if ch in "^$":
            flush_literal()
            tokens.append({
                "index": len(tokens) + 1, "token": ch, "kind": "anchor",
                "label": _EXPLAIN_KIND_LABELS["anchor"],
                "description": _EXPLAIN_ANCHOR_MAP[ch], "tip": "开启多行模式后，锚点作用于每一行的首尾。",
            })
            i += 1
            continue

        if not literal_buf:
            literal_start = i
        literal_buf += ch
        i += 1

    flush_literal()
    return {
        "pattern": pattern,
        "token_count": len(tokens),
        "tokens": tokens,
    }


_REGEX_QUICK_REFERENCE: Sequence[Tuple[str, str]] = (
    (r"\d \w \s", "数字 / 单词字符 / 空白，大写形式表示取反"),
    (r"[abc] [^abc] [a-z]", "字符集合 / 否定集合 / 范围"),
    (r"* + ? {n,m}", "重复 0+ / 1+ / 可选 / 指定次数"),
    (r"*? +? ??", "在量词后加 ? 变为惰性（尽量少匹配）"),
    (r"(...) (?:...) (?<name>...)", "捕获组 / 非捕获组 / 命名组"),
    (r"(?=...) (?!...) (?<=...) (?<!...)", "正/负 前瞻 / 后顾"),
    (r"^ $ \b", "开头 / 结尾 / 单词边界"),
    (r"| .", "分支（或） / 任意字符"),
    (r"i m s", "忽略大小写 / 多行 / 点号匹配换行"),
)


def get_regex_quick_reference() -> List[Dict[str, str]]:
    """返回语法速查表（借鉴 regexr 的 Reference 区）。"""
    return [{"syntax": syntax, "meaning": meaning} for syntax, meaning in _REGEX_QUICK_REFERENCE]
