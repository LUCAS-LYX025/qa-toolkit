"""CLI（对标 Bruno bru run）：参数解析、集合加载、JUnit 输出与退出码。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit import cli
from qa_toolkit.core.api_test_core import InterfaceAutoTestCore

COLLECTION = {
    "schema": "qa-toolkit/collection-v1",
    "base_url": "https://example.com",
    "interfaces": [
        {"name": "登录", "method": "POST", "path": "/api/login", "expected_status": 200}
    ],
}

FAKE_RESULTS = {
    "total": 1,
    "passed": 1,
    "failed": 0,
    "errors": 0,
    "success": True,
    "test_details": [
        {
            "case_id": "case_001",
            "name": "登录",
            "method": "POST",
            "path": "/api/login",
            "status": "passed",
            "status_code": 200,
            "response_time": 0.1,
            "error": "",
            "assertions": [],
        }
    ],
}


def test_cli_run_writes_junit(tmp_path: Path, monkeypatch) -> None:
    collection = tmp_path / "collection.json"
    collection.write_text(json.dumps(COLLECTION, ensure_ascii=False), encoding="utf-8")
    junit_path = tmp_path / "out.junit.xml"

    monkeypatch.setattr(InterfaceAutoTestCore, "generate_test_cases", lambda self, **kw: {})
    monkeypatch.setattr(InterfaceAutoTestCore, "run_tests", lambda self, mode: FAKE_RESULTS)
    code = cli.main(["run", str(collection), "--junit", str(junit_path), "--mode", "requests_script"])
    assert code == 0
    content = junit_path.read_text(encoding="utf-8")
    assert "testsuite" in content and "登录" in content


def test_cli_run_exit_code_on_failure(tmp_path: Path, monkeypatch) -> None:
    collection = tmp_path / "collection.json"
    collection.write_text(json.dumps(COLLECTION, ensure_ascii=False), encoding="utf-8")
    failed = dict(FAKE_RESULTS, passed=0, failed=1, success=False)
    monkeypatch.setattr(InterfaceAutoTestCore, "generate_test_cases", lambda self, **kw: {})
    monkeypatch.setattr(InterfaceAutoTestCore, "run_tests", lambda self, mode: failed)
    assert cli.main(["run", str(collection)]) == 1


def test_cli_missing_base_url_is_usage_error(tmp_path: Path) -> None:
    collection = tmp_path / "collection.json"
    payload = dict(COLLECTION)
    payload.pop("base_url")
    collection.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    assert cli.main(["run", str(collection)]) == 2


def test_cli_missing_file_is_usage_error(tmp_path: Path) -> None:
    assert cli.main(["run", str(tmp_path / "nope.json")]) == 2


def test_cli_env_requires_env_config(tmp_path: Path) -> None:
    collection = tmp_path / "collection.json"
    collection.write_text(json.dumps(COLLECTION, ensure_ascii=False), encoding="utf-8")
    assert cli.main(["run", str(collection), "--env", "dev"]) == 2
