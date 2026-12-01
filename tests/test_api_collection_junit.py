"""接口集合持久化与 JUnit XML 导出。"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.core import api_automation_registry as auto_reg
from qa_toolkit.core.api_test_core import InterfaceAutoTestCore


INTERFACES = [
    {
        "name": "获取用户",
        "method": "GET",
        "path": "/api/users/1",
        "expected_status": 200,
        "expected_response": {},
    },
    {
        "name": "创建用户",
        "method": "POST",
        "path": "/api/users",
        "body": {"name": "tester"},
        "expected_status": 201,
        "expected_response": {},
    },
]


def test_export_collection_can_be_reimported(tmp_path: Path) -> None:
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    payload = core.export_collection(INTERFACES, base_url="https://example.com", name="回归集合")
    data = json.loads(payload)
    assert data["schema"] == "qa-toolkit/collection-v1"
    assert data["name"] == "回归集合"
    assert len(data["interfaces"]) == 2

    parsed = core.parse_json_data(data)
    assert [item["path"] for item in parsed] == ["/api/users/1", "/api/users"]


def test_junit_export_contains_failure_and_error() -> None:
    results: Dict[str, Any] = {
        "duration": 1.25,
        "test_details": [
            {"test_name": "test_ok", "name": "成功", "status": "passed", "response_time": 0.1},
            {"test_name": "test_fail", "name": "断言失败", "status": "failed",
             "response_time": 0.2, "error": "expected 200"},
            {"test_name": "test_err", "name": "请求异常", "status": "error",
             "response_time": 0.3, "error": "timeout"},
        ],
    }
    ctx = {"test_results": results, "framework": "pytest"}
    items = [item for item in auto_reg.get_export_items(ctx) if item["file_name"].endswith(".xml")]
    assert len(items) == 1
    item = items[0]
    assert item["mime"] == "application/xml"

    root = ET.fromstring(item["data"])
    assert root.tag == "testsuite"
    assert root.attrib["tests"] == "3"
    assert root.attrib["failures"] == "1"
    assert root.attrib["errors"] == "1"
    assert root.attrib["time"] == "1.25"
    cases = list(root.findall("testcase"))
    assert [case.attrib["name"] for case in cases] == ["test_ok", "test_fail", "test_err"]
    assert (cases[1].find("failure") is not None)
    assert (cases[2].find("error") is not None)


def test_junit_export_skipped_without_details() -> None:
    items = auto_reg.get_export_items({"test_results": {"test_details": []}})
    assert not [item for item in items if item["file_name"].endswith(".xml")]
