"""回放噪声字段：把易变响应字段声明为“只校验存在、不校验取值”。

借鉴 Keploy 的 noisy field 思路，但不做流量抓取，也不自动猜字段：
用户用点号路径显式声明，例如 ``data.createdAt`` / ``data.items.*.id``。
命中路径的值会被替换成哨兵，生成脚本里的响应比对跳过该值；路径本身
仍然要求存在，避免“字段没了也通过”的漏断言。
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any, Iterable, List, Tuple

NOISE_PLACEHOLDER = "__QA_TOOLKIT_NOISE__"
MAX_NOISE_PATHS = 50
MAX_PATH_LENGTH = 200

_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_\-\*]+$")


def normalize_noise_paths(value: Any) -> List[str]:
    """归一化噪声字段路径；非法输入直接报错，不静默吞掉。"""
    if value is None:
        return []
    if isinstance(value, str):
        raw_items: Iterable[Any] = re.split(r"[\n,，]", value)
    elif isinstance(value, (list, tuple, set)):
        raw_items = value
    else:
        raise ValueError("噪声字段必须是字符串或字符串列表")

    normalized: List[str] = []
    for raw in raw_items:
        text = str(raw or "").strip()
        if not text:
            continue
        if len(text) > MAX_PATH_LENGTH:
            raise ValueError(f"噪声字段路径过长（上限 {MAX_PATH_LENGTH} 字符）: {text[:40]}...")
        segments = text.split(".")
        for segment in segments:
            if not segment or not _SEGMENT_RE.match(segment):
                raise ValueError(f"噪声字段路径含非法段: {text}")
            if "*" in segment and segment != "*":
                raise ValueError(f"通配符只能单独作为一段: {text}")
        if text not in normalized:
            normalized.append(text)
    if len(normalized) > MAX_NOISE_PATHS:
        raise ValueError(f"噪声字段最多 {MAX_NOISE_PATHS} 条，当前 {len(normalized)} 条")
    return normalized


def is_noise_placeholder(value: Any) -> bool:
    """判断一个值是否是被归一化过的噪声哨兵。"""
    return isinstance(value, str) and value == NOISE_PLACEHOLDER


def _apply_one(root: Any, path: str) -> bool:
    segments = path.split(".")

    def walk(node: Any, index: int) -> bool:
        segment = segments[index]
        last = index == len(segments) - 1
        hit = False

        if isinstance(node, dict):
            keys = list(node.keys()) if segment == "*" else [segment]
            for key in keys:
                if key not in node:
                    continue
                if last:
                    node[key] = NOISE_PLACEHOLDER
                    hit = True
                else:
                    hit = walk(node[key], index + 1) or hit
            return hit

        if isinstance(node, list):
            if segment == "*":
                indices = list(range(len(node)))
            elif segment.isdigit():
                index_value = int(segment)
                indices = [index_value] if 0 <= index_value < len(node) else []
            else:
                return False
            for item_index in indices:
                if last:
                    node[item_index] = NOISE_PLACEHOLDER
                    hit = True
                else:
                    hit = walk(node[item_index], index + 1) or hit
            return hit

        return False

    if not segments or not isinstance(root, (dict, list)):
        return False
    return walk(root, 0)


def apply_noise_paths(payload: Any, paths: Any) -> Tuple[Any, List[str], List[str]]:
    """把命中的路径替换成哨兵，返回（新对象, 命中路径, 未命中路径）。"""
    normalized = normalize_noise_paths(paths)
    cloned = deepcopy(payload)
    matched: List[str] = []
    missing: List[str] = []
    for path in normalized:
        if _apply_one(cloned, path):
            matched.append(path)
        else:
            missing.append(path)
    return cloned, matched, missing
