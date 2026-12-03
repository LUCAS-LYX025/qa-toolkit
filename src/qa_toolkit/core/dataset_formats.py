"""把结构化测试数据导出成 LLM 评测常用格式。

借鉴 easy-dataset / distilabel 的导出设计，但映射到 QA 场景：
一条测试记录 = 一组 instruction/output，可用于 RAG 召回测试或
模型生成测试数据的评测集。输出均为 UTF-8 文本，直接交给 st.download_button。
"""

from __future__ import annotations

import json
from typing import Any, Dict, List


def _record_to_text(record: Dict[str, Any]) -> str:
    return json.dumps(record, ensure_ascii=False, sort_keys=True)


def to_jsonl(records: List[Dict[str, Any]]) -> str:
    """逐行 JSON（JSONL），通用性最强。"""
    return "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n"


def to_alpaca(records: List[Dict[str, Any]], instruction: str = "") -> str:
    """Alpaca 格式：instruction / input / output 三元组。"""
    default_instruction = "根据给定字段，生成一条符合约束的测试数据记录。"
    lines = []
    for record in records:
        item = {
            "instruction": instruction or default_instruction,
            "input": _record_to_text(record),
            "output": _record_to_text(record),
        }
        lines.append(json.dumps(item, ensure_ascii=False))
    return "\n".join(lines) + "\n"


def to_sharegpt(records: List[Dict[str, Any]]) -> str:
    """ShareGPT 格式：human/gpt 对话轮次。"""
    conversations = []
    for record in records:
        text = _record_to_text(record)
        conversations.append({
            "conversations": [
                {"from": "human", "value": "请给出一条测试数据记录。"},
                {"from": "gpt", "value": text},
            ]
        })
    return json.dumps(conversations, ensure_ascii=False, indent=2)


EXPORT_FORMATS = {
    "JSONL": (to_jsonl, "application/json", "jsonl"),
    "Alpaca": (to_alpaca, "application/json", "jsonl"),
    "ShareGPT": (to_sharegpt, "application/json", "json"),
}


def export_records(records: List[Dict[str, Any]], fmt: str, instruction: str = "") -> tuple:
    """按格式名导出，返回 (文本内容, mime, 扩展名)。"""
    if fmt not in EXPORT_FORMATS:
        raise ValueError(f"不支持的导出格式: {fmt}，可用: {list(EXPORT_FORMATS)}")
    func, mime, ext = EXPORT_FORMATS[fmt]
    if fmt == "Alpaca":
        content = func(records, instruction)
    else:
        content = func(records)
    return content, mime, ext
