"""ZIP 多文件对比：借鉴 WinMerge 的文件夹对比，但限定在受控边界内。

只比较 ZIP 内的文本文件清单与逐文件行数变化；不做目录树递归浏览或合并编辑。
出于安全考虑对条目数、单文件/总解压体积和路径做了硬限制，见 DESIGN.md 第 46 节。
"""
from __future__ import annotations

import fnmatch
import io
import posixpath
import zipfile
from typing import Any, Dict, List, Optional

from qa_toolkit.utils.text_analysis import decode_uploaded_text
from qa_toolkit.utils.text_comparison import compare_line_texts, normalize_compare_text

MAX_ZIP_ENTRIES = 100
MAX_FILE_BYTES = 200_000
MAX_TOTAL_BYTES = 2_000_000
MAX_PATH_CHARS = 200
MAX_PATTERN_CHARS = 200


def _safe_member_name(name: str) -> Optional[str]:
    normalized = name.replace("\\", "/")
    if not normalized or len(normalized) > MAX_PATH_CHARS:
        return None
    path = posixpath.normpath(normalized)
    if path.startswith("/") or path == ".." or path.startswith("../"):
        return None
    if ":" in path.split("/")[0]:
        return None
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    return path


def read_zip_texts(data: bytes) -> Dict[str, Any]:
    """读取 ZIP 中的文本文件，返回 (路径 -> 文本) 与跳过原因。"""
    files: Dict[str, str] = {}
    errors: List[str] = []
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        return {"ok": False, "files": files, "errors": [f"ZIP 解析失败: {exc}"]}

    total = 0
    with archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            if len(files) >= MAX_ZIP_ENTRIES:
                errors.append(f"文件数超过 {MAX_ZIP_ENTRIES}，剩余条目已跳过。")
                break
            if info.flag_bits & 0x1:
                errors.append(f"{info.filename}: 加密文件已跳过。")
                continue
            safe_name = _safe_member_name(info.filename)
            if safe_name is None:
                errors.append(f"{info.filename}: 路径不安全或过长，已跳过。")
                continue
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                errors.append(f"{safe_name}: 符号链接已跳过。")
                continue
            if info.file_size > MAX_FILE_BYTES:
                errors.append(f"{safe_name}: 单文件超过 {MAX_FILE_BYTES:,} 字节，已跳过。")
                continue
            total += info.file_size
            if total > MAX_TOTAL_BYTES:
                errors.append(f"解压总量超过 {MAX_TOTAL_BYTES:,} 字节，剩余条目已跳过。")
                break
            try:
                raw = archive.read(info)
                if len(raw) > MAX_FILE_BYTES:
                    errors.append(f"{safe_name}: 解压后超过单文件上限，已跳过。")
                    continue
                files[safe_name] = decode_uploaded_text(raw, filename=safe_name)
            except Exception as exc:  # 单个坏条目不能拖垮整包
                errors.append(f"{safe_name}: 读取失败（{type(exc).__name__}）。")
    return {"ok": True, "files": files, "errors": errors}


def _compare_one_file(left_text: str, right_text: str) -> Dict[str, Any]:
    left = normalize_compare_text(left_text)
    right = normalize_compare_text(right_text)
    diff = compare_line_texts(
        left["text"], right["text"],
        left_line_numbers=left["line_numbers"],
        right_line_numbers=right["line_numbers"],
    )
    summary = diff["summary"]
    return {
        "added_lines": summary["added_lines"],
        "removed_lines": summary["removed_lines"],
        "modified_lines": summary["modified_lines"],
        "change_groups": summary["change_groups"],
        "line_similarity": summary["line_similarity"],
        "changed": bool(diff["rows"]),
    }


def compare_archives(
    left_bytes: bytes,
    right_bytes: bytes,
    *,
    pattern: str = "*",
) -> Dict[str, Any]:
    """对比两个 ZIP 的文件清单与共同文件的行级变化。"""
    if len(pattern or "") > MAX_PATTERN_CHARS:
        return {
            "available": False,
            "rows": [],
            "summary": {"left_file_count": 0, "right_file_count": 0, "common_file_count": 0,
                        "changed_file_count": 0, "only_left_count": 0, "only_right_count": 0,
                        "pattern": pattern[:MAX_PATTERN_CHARS]},
            "errors": [f"文件名过滤模式超过 {MAX_PATTERN_CHARS} 字符，已停止对比。"],
        }

    left = read_zip_texts(left_bytes)
    right = read_zip_texts(right_bytes)
    errors = [f"左侧: {msg}" for msg in left["errors"]] + [f"右侧: {msg}" for msg in right["errors"]]

    def matched(name: str) -> bool:
        try:
            return fnmatch.fnmatchcase(name, pattern or "*")
        except Exception:
            return True

    left_files = {name: text for name, text in left["files"].items() if matched(name)}
    right_files = {name: text for name, text in right["files"].items() if matched(name)}
    rows: List[Dict[str, Any]] = []

    for name in sorted(set(left_files) - set(right_files)):
        rows.append({"file": name, "status": "仅左侧", "added_lines": 0, "removed_lines": 0,
                     "modified_lines": 0, "change_groups": 0, "line_similarity": None, "changed": True})
    for name in sorted(set(right_files) - set(left_files)):
        rows.append({"file": name, "status": "仅右侧", "added_lines": 0, "removed_lines": 0,
                     "modified_lines": 0, "change_groups": 0, "line_similarity": None, "changed": True})
    for name in sorted(set(left_files) & set(right_files)):
        row = _compare_one_file(left_files[name], right_files[name])
        row.update({"file": name, "status": "共同" if row["changed"] else "相同"})
        rows.append(row)

    summary = {
        "left_file_count": len(left_files),
        "right_file_count": len(right_files),
        "common_file_count": len(set(left_files) & set(right_files)),
        "changed_file_count": sum(1 for row in rows if row["status"] in ("仅左侧", "仅右侧", "共同")),
        "only_left_count": len(set(left_files) - set(right_files)),
        "only_right_count": len(set(right_files) - set(left_files)),
        "pattern": pattern or "*",
    }
    return {"available": left["ok"] and right["ok"], "rows": rows, "summary": summary, "errors": errors}
