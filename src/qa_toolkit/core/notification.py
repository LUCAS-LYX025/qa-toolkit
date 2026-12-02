"""执行完成通知：一条 webhook 兼容企微 / 钉钉 / 飞书机器人与自定义接收端。

对标 Cometa 的邮件 / Telegram 通知，但本地工具不引入 SMTP/IM 依赖：
一次 HTTP POST，payload 同时携带三家机器人认识的字段，接收端各取所需。
通知失败永远静默，不影响测试结果本身。
"""
from __future__ import annotations

import json
from typing import Any, Dict
from urllib.parse import urlparse

import requests

_MAX_URL_CHARS = 1000
_TIMEOUT_SECONDS = 5


def validate_webhook(value: Any) -> str:
    """校验 webhook 地址；非法返回空串（调用方据此跳过通知）。"""
    url = str(value or "").strip()
    if not url or len(url) > _MAX_URL_CHARS:
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return url


def build_summary(results: Dict[str, Any]) -> Dict[str, Any]:
    """从执行结果抽通知摘要（不携带完整响应体，避免敏感数据外发）。"""
    details = [d for d in (results.get("test_details") or []) if isinstance(d, dict)]
    failures = [
        {"name": d.get("name"), "status": d.get("status"), "error": str(d.get("error") or "")[:300]}
        for d in details
        if d.get("status") in ("failed", "error")
    ][:5]
    return {
        "source": "qa-toolkit",
        "total": int(results.get("total") or 0),
        "passed": int(results.get("passed") or 0),
        "failed": int(results.get("failed") or 0),
        "errors": int(results.get("errors") or 0),
        "skipped": sum(1 for d in details if d.get("status") == "skipped"),
        "success": bool(results.get("success")),
        "failures": failures,
    }


def build_payload(summary: Dict[str, Any]) -> Dict[str, Any]:
    """同一份 payload 兼容企微 / 钉钉 / 飞书机器人。"""
    content = (
        "**qa-toolkit 执行完成**\n"
        f"> 用例：{summary['total']} · 通过：{summary['passed']} · "
        f"失败：{summary['failed']} · 错误：{summary['errors']} · 跳过：{summary['skipped']}\n"
        f"> 结论：{'成功' if summary['success'] else '存在失败'}"
    )
    if summary.get("failures"):
        first = summary["failures"][0]
        content += f"\n> 首个失败：{first.get('name')} — {str(first.get('error'))[:120]}"
    return {
        # 企微 / 钉钉
        "msgtype": "markdown",
        "markdown": {
            "title": "qa-toolkit 执行结果",
            "text": content,
            "content": content,
        },
        # 飞书
        "msg_type": "text",
        "text": {"content": content},
        # 自定义接收端直接消费结构化摘要
        "summary": summary,
    }


def send_webhook(url: str, summary: Dict[str, Any]) -> bool:
    """POST 摘要；任何异常都吞掉，通知失败不影响执行结果。"""
    target = validate_webhook(url)
    if not target:
        return False
    try:
        response = requests.post(
            target,
            data=json.dumps(build_payload(summary), ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=_TIMEOUT_SECONDS,
        )
        return 200 <= response.status_code < 300
    except Exception:
        return False
