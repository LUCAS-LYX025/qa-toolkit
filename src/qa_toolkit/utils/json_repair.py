"""有界、可审计的 JSON 容错修复。

借鉴 json_repair 的思路：合法 JSON 直接走标准库快路径，只有严格解析失败时才
做启发式修复，并把每一步修复动作记录下来供人工复核。这里不执行输入、不引入
第三方运行时，也不宣称修复后与原文语义等价。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, List, Tuple

from qa_toolkit.utils.json_utils import (
    JsonParseError,
    format_parse_error,
    parse_json_text,
    serialize_json,
)

MAX_REPAIR_CHARS = 200_000
MAX_REPAIR_STEPS = 12
MAX_REPAIR_EDITS = 1_000


@dataclass
class RepairResult:
    """修复结果：value 为解析后的对象，text 为规范化 JSON 文本。"""

    value: Any
    text: str
    steps: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class RepairError(ValueError):
    """修复后仍无法得到 JSON 时抛出。"""


def _append_step(steps: List[str], message: str) -> None:
    if len(steps) >= MAX_REPAIR_STEPS:
        raise RepairError(f"修复步骤超过 {MAX_REPAIR_STEPS} 步，已停止以避免不可预期的结果。")
    steps.append(message)


def _strip_surrounding_prose(text: str, steps: List[str]) -> str:
    starts = [pos for pos in (text.find("{"), text.find("[")) if pos >= 0]
    if not starts:
        return text
    start = min(starts)
    ends = [pos for pos in (text.rfind("}"), text.rfind("]")) if pos >= 0]
    end = max(ends) + 1 if ends else len(text)
    if start > 0 or end < len(text):
        _append_step(steps, "移除 JSON 前后的多余描述文字")
    return text[start:end]


def _scan_outside_strings(text: str) -> List[Tuple[int, str]]:
    """返回不在字符串内的字符位置与字符，跳过转义。"""
    result: List[Tuple[int, str]] = []
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
            continue
        result.append((index, char))
    return result


def _remove_comments(text: str, steps: List[str]) -> str:
    chars = list(text)
    in_string = False
    escaped = False
    index = 0
    changed = False
    edits = 0
    while index < len(chars):
        char = chars[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            index += 1
            continue
        if char == "/" and index + 1 < len(chars) and chars[index + 1] == "/":
            end = index + 2
            while end < len(chars) and chars[end] not in "\r\n":
                end += 1
            del chars[index:end]
            changed = True
            edits += 1
            if edits > MAX_REPAIR_EDITS:
                raise RepairError(f"注释数量超过 {MAX_REPAIR_EDITS}，已停止修复。")
            continue
        if char == "/" and index + 1 < len(chars) and chars[index + 1] == "*":
            end = index + 2
            while end + 1 < len(chars) and not (chars[end] == "*" and chars[end + 1] == "/"):
                end += 1
            end = min(end + 2, len(chars))
            del chars[index:end]
            changed = True
            edits += 1
            if edits > MAX_REPAIR_EDITS:
                raise RepairError(f"注释数量超过 {MAX_REPAIR_EDITS}，已停止修复。")
            continue
        index += 1
    if changed:
        _append_step(steps, "移除 // 与 /* */ 注释")
    return "".join(chars)


def _normalize_single_quotes(text: str, steps: List[str]) -> str:
    chars = list(text)
    index = 0
    changed = False
    while index < len(chars):
        char = chars[index]
        if char == '"':
            index += 1
            while index < len(chars):
                if chars[index] == "\\":
                    index += 2
                elif chars[index] == '"':
                    index += 1
                    break
                else:
                    index += 1
            continue
        if char != "'":
            index += 1
            continue
        start = index + 1
        end = start
        while end < len(chars):
            if chars[end] == "\\" and end + 1 < len(chars):
                end += 2
            elif chars[end] == "'":
                break
            else:
                end += 1
        if end >= len(chars):
            # 没有闭合的单引号先改成双引号，后面的补齐步骤会加结束引号。
            chars[index] = '"'
            index += 1
            changed = True
            continue
        raw = "".join(chars[start:end])
        raw = raw.replace("\\'", "'").replace('\\"', '"')
        replacement = json.dumps(raw, ensure_ascii=False)
        chars[index : end + 1] = list(replacement)
        index += len(replacement)
        changed = True
    if changed:
        _append_step(steps, "把单引号字符串改成标准双引号字符串")
    return "".join(chars)


_KEY_STOP = set(":,{}[]\r\n\t ")


def _quote_unquoted_keys(text: str, steps: List[str]) -> str:
    outside = _scan_outside_strings(text)
    insert_at: List[Tuple[int, int, str]] = []
    for position, char in outside:
        if char not in "{,":
            continue
        cursor = position + 1
        while cursor < len(text) and text[cursor].isspace():
            cursor += 1
        start = cursor
        while cursor < len(text) and text[cursor] not in _KEY_STOP:
            cursor += 1
        key = text[start:cursor]
        if not key or key[0] in "\"'":
            continue
        probe = cursor
        while probe < len(text) and text[probe].isspace():
            probe += 1
        if probe < len(text) and text[probe] == ":":
            insert_at.append((start, len(key), json.dumps(key, ensure_ascii=False)))
    if not insert_at:
        return text
    if len(insert_at) > MAX_REPAIR_EDITS:
        raise RepairError(f"待补引号的键数量超过 {MAX_REPAIR_EDITS}，已停止修复。")
    parts: List[str] = []
    cursor = 0
    for start, original_len, replacement in insert_at:
        if start < cursor:
            continue
        parts.append(text[cursor:start])
        parts.append(replacement)
        cursor = start + original_len
    parts.append(text[cursor:])
    _append_step(steps, f"给 {len(insert_at)} 个未加引号的键补上双引号")
    return "".join(parts)


_LITERAL_MAP = {"true": "true", "false": "false", "null": "null", "none": "null"}


def _normalize_literals(text: str, steps: List[str]) -> str:
    outside = _scan_outside_strings(text)
    changes: List[Tuple[int, int, str]] = []
    for position, char in outside:
        if not char.isalpha() and char != "_":
            continue
        if position > 0 and (text[position - 1].isalnum() or text[position - 1] == "_"):
            continue
        end = position
        while end < len(text) and (text[end].isalnum() or text[end] == "_"):
            end += 1
        if end < len(text) and (text[end].isalnum() or text[end] == "_"):
            continue
        word = text[position:end]
        replacement = _LITERAL_MAP.get(word.lower())
        if replacement and word != replacement:
            changes.append((position, end, replacement))
    if not changes:
        return text
    parts: List[str] = []
    cursor = 0
    for start, end, replacement in changes:
        if start < cursor:
            continue
        parts.append(text[cursor:start])
        parts.append(replacement)
        cursor = end
    parts.append(text[cursor:])
    _append_step(steps, "把 Python 风格 True / False / None 改成 JSON 字面量")
    return "".join(parts)


def _remove_trailing_commas(text: str, steps: List[str]) -> str:
    outside = _scan_outside_strings(text)
    positions = set(position for position, _ in outside)
    removals: List[int] = []
    for index, char in enumerate(text):
        if char != "," or index not in positions:
            continue
        probe = index + 1
        while probe < len(text) and text[probe].isspace():
            probe += 1
        if probe < len(text) and text[probe] in "}]":
            removals.append(index)
    if not removals:
        return text
    if len(removals) > MAX_REPAIR_EDITS:
        raise RepairError(f"尾随逗号数量超过 {MAX_REPAIR_EDITS}，已停止修复。")
    chars = list(text)
    for index in reversed(removals):
        del chars[index]
    _append_step(steps, f"移除 {len(removals)} 处尾随逗号")
    return "".join(chars)


def _close_containers(text: str, steps: List[str]) -> str:
    stack: List[str] = []
    quote = ""
    escaped = False
    insertions: List[Tuple[int, str]] = []
    removals: set = set()
    for position, char in enumerate(text):
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
            continue
        if char in "\"'":
            quote = char
        elif char in "{[":
            stack.append("}" if char == "{" else "]")
        elif char in "}]":
            if stack and stack[-1] == char:
                stack.pop()
            elif char in stack:
                # `{"a":[1,2}` 这类截断：在 `}` 前补 `]`，而不是在末尾补重复的 `}`。
                index = len(stack) - 1 - stack[::-1].index(char)
                insertions.append((position, "".join(reversed(stack[index + 1 :]))))
                del stack[index:]
            else:
                removals.add(position)
    additions_at = dict(insertions)
    parts: List[str] = []
    cursor = 0
    for position in sorted(set(additions_at) | removals):
        if position < cursor:
            continue
        parts.append(text[cursor:position])
        parts.append(additions_at.get(position, ""))
        cursor = position + 1 if position in removals else position
    parts.append(text[cursor:])
    repaired = "".join(parts)
    if removals:
        _append_step(steps, f"移除 {len(removals)} 个多余闭合括号")
    if insertions:
        _append_step(steps, f"补齐 {len(insertions)} 处错配的括号")
    if quote:
        repaired += quote
        _append_step(steps, "补齐未闭合的字符串引号")
    if stack:
        repaired += "".join(reversed(stack))
        _append_step(steps, f"补齐 {len(stack)} 个未闭合的括号")
    return repaired


def repair_json_text(
    text: str,
    *,
    indent: int = 2,
    ensure_ascii: bool = False,
    sort_keys: bool = False,
    compact: bool = False,
) -> RepairResult:
    """严格解析优先，失败后做有界启发式修复。

    返回每一步修复动作；任何一步超限或最终仍无法解析都会抛 :class:`RepairError`。
    """
    source = "" if text is None else str(text)
    if len(source) > MAX_REPAIR_CHARS:
        raise RepairError(f"输入超过 {MAX_REPAIR_CHARS:,} 字符上限，请拆分后再修复。")
    try:
        parsed = parse_json_text(source, strict=True, allow_jsonl=False, max_chars=MAX_REPAIR_CHARS)
    except JsonParseError as exc:
        if exc.kind == "limit":
            raise RepairError(exc.message) from exc
    else:
        return RepairResult(
            value=parsed.value,
            text=serialize_json(
                parsed.value,
                indent=None if compact else indent,
                ensure_ascii=ensure_ascii,
                sort_keys=sort_keys,
                compact=compact,
                allow_nan=False,
            ),
            warnings=list(parsed.warnings),
        )

    steps: List[str] = []
    repaired = _strip_surrounding_prose(source, steps)
    for transform in (
        _remove_comments,
        _normalize_single_quotes,
        _quote_unquoted_keys,
        _normalize_literals,
        _remove_trailing_commas,
        _close_containers,
    ):
        repaired = transform(repaired, steps)
    if len(repaired) > MAX_REPAIR_CHARS:
        raise RepairError(f"修复后文本超过 {MAX_REPAIR_CHARS:,} 字符上限。")
    try:
        parsed = parse_json_text(repaired, strict=False, allow_jsonl=False, max_chars=MAX_REPAIR_CHARS)
    except JsonParseError as exc:
        raise RepairError(format_parse_error(exc, repaired)) from exc
    if not steps:
        _append_step(steps, "重新解析成功（未识别到具体修复动作）")
    return RepairResult(
        value=parsed.value,
        text=serialize_json(
            parsed.value,
            indent=None if compact else indent,
            ensure_ascii=ensure_ascii,
            sort_keys=sort_keys,
            compact=compact,
            allow_nan=False,
        ),
        steps=steps,
        warnings=list(parsed.warnings),
    )
