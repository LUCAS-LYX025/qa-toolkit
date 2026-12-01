"""代码片段：新增语言必须真实生成对应代码，而不是只登记标签。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.core import api_dev_registry as dev_registry
from qa_toolkit.core.api_dev_tools import InterfaceDevTools

INTERFACE = {
    "name": "创建用户",
    "method": "POST",
    "path": "/api/users",
    "headers": {"X-Demo": "yes"},
    "body": {"name": "tester"},
    "expected_status": 201,
}


def test_seven_languages_registered_with_renderers() -> None:
    labels = [spec.label for spec in dev_registry.get_snippet_languages()]
    for label in (
        "Python requests", "JavaScript fetch", "curl",
        "Node.js axios", "Go net/http", "Java OkHttp", "PHP cURL",
    ):
        assert label in labels
        spec, warning = dev_registry.resolve_snippet_language(label)
        assert spec is not None and not warning
        assert dev_registry.get_snippet_renderer(spec.renderer_key) is not None


def test_new_language_snippets_contain_real_code() -> None:
    tool = InterfaceDevTools()
    expectations = {
        "Node.js axios": "axios.request(",
        "Go net/http": "package main",
        "Java OkHttp": "OkHttpClient",
        "PHP cURL": "curl_init(",
    }
    for label, marker in expectations.items():
        snippet = tool.generate_request_snippet(INTERFACE, label, "https://api.example.com")
        assert marker in snippet, f"{label} 未生成真实代码"
        assert tool.get_warnings() == [], f"{label} 产生了意外告警: {tool.get_warnings()}"


def test_new_languages_escape_payload() -> None:
    tool = InterfaceDevTools()
    payload_interface = dict(INTERFACE, body={"note": 'quote " and $dollar'})
    for label in ("Node.js axios", "Go net/http", "Java OkHttp", "PHP cURL"):
        snippet = tool.generate_request_snippet(payload_interface, label, "https://api.example.com")
        assert "quote" in snippet
        assert "import requests" not in snippet
