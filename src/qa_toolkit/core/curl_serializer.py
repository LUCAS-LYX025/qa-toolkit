"""curl 命令序列化：把接口执行详情还原成可复现的 curl（纯函数、不联网）。

用途：接口自动化测试报告里「一键复制为 curl」——失败/错误的请求可以直接
拿到终端重放，便于排查。字段命名遵循 api_test_core 的执行详情约定
（``url / method / headers / parameters / body``）。
"""
from __future__ import annotations

import json
from typing import Any, Dict
from urllib.parse import urlencode


def _shell_quote(value: Any) -> str:
    """把值转义为单引号 shell 字符串（内部单引号用 '\\'' 拆接）。"""
    text = value if isinstance(value, str) else str(value)
    return "'" + text.replace("'", "'\\''") + "'"


def build_curl_from_detail(detail: Dict[str, Any]) -> str:
    """把一条执行详情反序列化成可复现的 curl 命令。

    优先用 ``url``（完整请求地址，复现保真），缺省回退 ``path``。
    ``headers`` 映射为 -H，``parameters`` 并入 query string，``body`` 映射为 -d。
    单引号统一转义，避免特殊字符破坏 shell 命令。
    """
    if not isinstance(detail, dict):
        raise ValueError("detail 必须是字典")
    method = str(detail.get("method") or "GET").upper()
    url = str(detail.get("url") or detail.get("path") or "").strip()
    if not url:
        return ""

    parts = [f"curl -X {_shell_quote(method)}"]

    for key, value in (detail.get("headers") or {}).items():
        if value is None:
            continue
        parts.append(f"-H {_shell_quote(f'{key}: {value}')}")

    parameters = detail.get("parameters") or {}
    if isinstance(parameters, dict) and parameters:
        pairs = [(k, v) for k, v in parameters.items() if v is not None]
        query = urlencode(pairs, doseq=True)
        if query:
            # URL 可能含 fragment（#section）；查询参数必须插到 # 之前，
            # 否则参数会被当成 fragment 的一部分，复现时丢失（#536）。
            base, hashmark, fragment = url.partition("#")
            sep = "&" if "?" in base else "?"
            url = f"{base}{sep}{query}" + (f"{hashmark}{fragment}" if hashmark else "")

    body = detail.get("body")
    if body not in (None, ""):
        try:
            body_text = json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body
        except (TypeError, ValueError):
            body_text = str(body)
        parts.append(f"-d {_shell_quote(body_text)}")

    parts.insert(1, _shell_quote(url))
    return " ".join(parts)


def _sanitize_comment(value: Any) -> str:
    """把任意值压成单行注释文本：移除 CR/LF 等控制字符，防止"越狱"注释注入 shell 命令（#559）。"""
    text = str(value if value is not None else "")
    # 用空白替换换行/回车/其他控制字符，确保输出只占一行。
    return " ".join("".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in text).split())


def build_curl_script(details: list) -> str:
    """把多条执行详情拼成可直接执行的 curl 脚本（每条一行 + 注释）。"""
    lines = ["#!/usr/bin/env bash", "# 由 QA Toolkit 报告导出，请在授权目标上执行", ""]
    for index, detail in enumerate(details or [], 1):
        if not isinstance(detail, dict):
            continue
        command = build_curl_from_detail(detail)
        if not command:
            continue
        name = _sanitize_comment(detail.get("name") or detail.get("test_name") or f"case {index}")
        status = _sanitize_comment(detail.get("status", "unknown"))
        lines.append(f"# {index}. {name} ({status})")
        lines.append(command)
        lines.append("")
    return "\n".join(lines)
