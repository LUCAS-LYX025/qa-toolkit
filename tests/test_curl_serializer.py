"""报告一键复制 curl：序列化器回归测试。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.core.curl_serializer import build_curl_from_detail, build_curl_script
from qa_toolkit.core import api_automation_registry as auto_reg


def _detail(**overrides):
    base = {
        "name": "创建订单", "status": "failed", "method": "POST",
        "url": "https://api.example.com/orders?x=1",
        "headers": {"Content-Type": "application/json", "X-Token": "abc"},
        "parameters": {"page": 2, "tag": ["a", "b"]},
        "body": {"name": "it's ok", "qty": 3},
    }
    base.update(overrides)
    return base


def test_生成完整curl命令():
    cmd = build_curl_from_detail(_detail())
    assert cmd.startswith("curl -X 'POST'")
    assert "'https://api.example.com/orders?x=1&page=2&tag=a&tag=b'" in cmd
    assert "-H 'Content-Type: application/json'" in cmd
    assert "-H 'X-Token: abc'" in cmd
    # 单引号被正确转义为 shell 可执行的 '\\'' 拆接
    assert "it'\\''s ok" in cmd


def test_单引号转义安全():
    cmd = build_curl_from_detail(_detail(headers={"X-Quote": "a'b"}, body="say 'hi'"))
    assert "a'\\''b" in cmd
    assert "say '\\''hi'\\''" in cmd


def test_缺url回退path():
    cmd = build_curl_from_detail(_detail(url="", path="https://api.example.com/fallback"))
    assert "'https://api.example.com/fallback?" in cmd


def test_无url返回空():
    assert build_curl_from_detail({"method": "GET"}) == ""


def test_批量脚本():
    script = build_curl_script([_detail(), _detail(name="第二例", status="error")])
    assert script.startswith("#!/usr/bin/env bash")
    assert "# 1. 创建订单 (failed)" in script
    assert "# 2. 第二例 (error)" in script
    assert script.count("curl -X 'POST'") == 2


def test_已注册为导出格式():
    formats = auto_reg.get_export_formats()
    assert "curl" in formats
    # serializer 真能从 ctx 产出脚本，不是只登记 label
    items = auto_reg.get_export_items({
        "test_results": {"test_details": [_detail()]},
    })
    curl_items = [i for i in items if i["file_name"].endswith(".sh")]
    assert curl_items
    assert "curl -X 'POST'" in curl_items[0]["data"]
