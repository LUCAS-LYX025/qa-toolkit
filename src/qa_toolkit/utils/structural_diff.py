"""JSON 结构差异：借鉴 difftastic 的「按语法结构比、解析失败回退」取舍。

这里刻意只做 JSON 的轻量结构对比，不引入 tree-sitter：
- 对象的键顺序与缩进不算差异；
- 数组仍然顺序敏感；
- 解析失败、文本过大或节点超出预算时直接回退到既有的行级/词级 diff。

设计边界见 DESIGN.md 第 46 节：不做 AST 合并、不生成结构补丁。
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

MAX_JSON_CHARS = 200_000
MAX_NODES = 5_000
MAX_ROWS = 200
MAX_DEPTH = 20

_ROW_STATUS = {
    "added": "新增",
    "removed": "删除",
    "changed": "修改",
    "type_changed": "类型变化",
}


class _BudgetExceeded(Exception):
    """结构遍历超出预算，调用方回退到文本 diff。"""


def _display(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
    except (TypeError, ValueError):
        return repr(value)


def _child_path(prefix: str, key: str) -> str:
    if key.isascii() and key.isidentifier():
        return f"{prefix}.{key}"
    return f"{prefix}[{json.dumps(key, ensure_ascii=False)}]"


def _flatten(value: Any, path: str, depth: int, counter: List[int]) -> Dict[str, Any]:
    counter[0] += 1
    if counter[0] > MAX_NODES or depth > MAX_DEPTH:
        raise _BudgetExceeded

    if isinstance(value, dict):
        children: Dict[str, Any] = {}
        for key in sorted(value, key=str):
            name = str(key)
            children[name] = _flatten(value[key], _child_path(path, name), depth + 1, counter)
        return {"kind": "dict", "children": children}

    if isinstance(value, list):
        return {
            "kind": "list",
            "children": [
                _flatten(item, f"{path}[{index}]", depth + 1, counter)
                for index, item in enumerate(value)
            ],
        }

    return {"kind": "scalar", "value": _display(value), "raw": value}


def _add_row(
    rows: List[Dict[str, Any]],
    stats: Dict[str, Any],
    *,
    path: str,
    status: str,
    left: Any,
    right: Any,
    left_type: str,
    right_type: str,
) -> None:
    if len(rows) >= MAX_ROWS:
        stats["truncated"] = True
        return
    rows.append(
        {
            "path": path,
            "status": _ROW_STATUS[status],
            "left": left,
            "right": right,
            "left_type": left_type,
            "right_type": right_type,
        }
    )


def _compare_nodes(
    left: Dict[str, Any],
    right: Dict[str, Any],
    path: str,
    rows: List[Dict[str, Any]],
    stats: Dict[str, Any],
) -> None:
    if len(rows) >= MAX_ROWS:
        stats["truncated"] = True
        return

    left_kind = left["kind"]
    right_kind = right["kind"]
    if left_kind != right_kind:
        _add_row(
            rows, stats, path=path, status="type_changed",
            left=left.get("value", left_kind), right=right.get("value", right_kind),
            left_type=left_kind, right_type=right_kind,
        )
        return

    if left_kind == "dict":
        for key in sorted(set(left["children"]) | set(right["children"])):
            child_path = _child_path(path, key)
            if key not in right["children"]:
                _add_row(
                    rows, stats, path=child_path, status="removed",
                    left=_display(left["children"][key].get("value", left["children"][key]["kind"])),
                    right="-", left_type=left["children"][key]["kind"], right_type="-",
                )
            elif key not in left["children"]:
                _add_row(
                    rows, stats, path=child_path, status="added",
                    left="-", right=_display(right["children"][key].get("value", right["children"][key]["kind"])),
                    left_type="-", right_type=right["children"][key]["kind"],
                )
            else:
                _compare_nodes(left["children"][key], right["children"][key], child_path, rows, stats)
        return

    if left_kind == "list":
        for index in range(max(len(left["children"]), len(right["children"]))):
            child_path = f"{path}[{index}]"
            if index >= len(right["children"]):
                _add_row(
                    rows, stats, path=child_path, status="removed",
                    left=_display(left["children"][index].get("value", "list")), right="-",
                    left_type=left["children"][index]["kind"], right_type="-",
                )
            elif index >= len(left["children"]):
                _add_row(
                    rows, stats, path=child_path, status="added",
                    left="-", right=_display(right["children"][index].get("value", "list")),
                    left_type="-", right_type=right["children"][index]["kind"],
                )
            else:
                _compare_nodes(left["children"][index], right["children"][index], child_path, rows, stats)
        return

    if left["value"] != right["value"] or type(left["raw"]) is not type(right["raw"]):
        _add_row(
            rows, stats, path=path, status="changed",
            left=left["value"], right=right["value"],
            left_type=type(left["raw"]).__name__, right_type=type(right["raw"]).__name__,
        )


def compare_json_structures(left_text: str, right_text: str) -> Dict[str, Any]:
    """比较两侧 JSON 的结构差异；不可用时给出明确原因，让 UI 回退文本 diff。"""
    unavailable = {
        "available": False,
        "reason": "",
        "rows": [],
        "summary": {
            "semantic_equal": False,
            "row_count": 0,
            "truncated": False,
            "checked_nodes": 0,
            "strategy": "fallback",
        },
    }

    if not left_text.strip() or not right_text.strip():
        unavailable["reason"] = "至少一侧为空，无法做 JSON 结构对比。"
        return unavailable
    if max(len(left_text), len(right_text)) > MAX_JSON_CHARS:
        unavailable["reason"] = f"单侧文本超过 {MAX_JSON_CHARS:,} 字符，已跳过结构对比。"
        return unavailable

    try:
        left_value = json.loads(left_text)
        right_value = json.loads(right_text)
    except (ValueError, TypeError, RecursionError) as exc:
        unavailable["reason"] = f"JSON 解析失败（{type(exc).__name__}），已回退到行级/词级对比。"
        return unavailable

    counter = [0]
    try:
        left_flat = _flatten(left_value, "$", 0, counter)
        right_flat = _flatten(right_value, "$", 0, counter)
    except (RecursionError, _BudgetExceeded):
        unavailable["reason"] = "JSON 节点过多或层级过深，已回退到行级/词级对比。"
        return unavailable

    rows: List[Dict[str, Any]] = []
    stats: Dict[str, Any] = {"truncated": False}
    try:
        _compare_nodes(left_flat, right_flat, "$", rows, stats)
    except RecursionError:
        unavailable["reason"] = "JSON 层级过深，已回退到行级/词级对比。"
        return unavailable

    return {
        "available": True,
        "reason": "",
        "rows": rows,
        "summary": {
            "semantic_equal": not rows and not stats["truncated"],
            "row_count": len(rows),
            "truncated": stats["truncated"],
            "checked_nodes": counter[0],
            "strategy": "json-structure",
        },
    }
