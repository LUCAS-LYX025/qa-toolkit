"""对标 Cypress 的状态隔离 / 可重试断言 / 请求级断言 / 夹具 stub 测试。"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qa_toolkit.core.api_test_core import InterfaceAutoTestCore  # noqa: E402
from qa_toolkit.core import assertion_rules as ar  # noqa: E402


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path_factory.mktemp("cy-generated"))
    files = core.generate_test_cases(
        interfaces=[
            {"path": "/api/users", "method": "GET", "expected_status": 200},
            {
                "path": "/api/orders", "method": "GET", "expected_status": 200,
                "carry_over": ["token"],
                "assert_requests": [{"method": "GET", "path_glob": "/api/*", "count_min": 1}],
                "stub": {"fixture": "users.json", "routes": ["/api/orders*"]},
            },
        ],
        framework="requests_script",
        base_url="https://example.com",
        timeout=10,
        retry_times=0,
        fixtures={"users.json": {"ok": True}},
        auth_validate='len(str(token)) > 3',
        auth_retry=1,
        assertion_rules=[{
            "source": "jq", "expression": ".ok", "operator": "==", "expected": "true",
            "retry": {"max_attempts": 3, "interval_ms": 50},
        }],
    )
    path = tmp_path_factory.mktemp("cy-script") / "run_interfaces.py"
    path.write_text(files["run_interfaces.py"], encoding="utf-8")
    namespace: dict = {"__name__": "cy_generated"}
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), namespace)
    namespace["_files"] = files
    return namespace


# ---- 生成期校验 ----

def test_assertion_retry_normalize_and_split(generated):
    assert generated["RETRY_SPECS"]
    spec = generated["RETRY_SPECS"][0]
    assert spec["max_attempts"] == 3
    assert spec["interval_ms"] == 50
    # 可重试断言行被拆走，普通后置脚本不再重复执行它
    assert "jq_query(response_body" not in generated["NORMAL_POST_SCRIPT"]
    assert generated["CONFIG"]["assertion_retry_rules"]
    assert json.loads(generated["_files"]["fixtures/users.json"]) == {"ok": True}


def test_retry_rejected_for_write_sources():
    with pytest.raises(Exception):
        ar.compile_assertion_rules(
            [{"source": "script", "expression": "expect status == 200", "retry": {"max_attempts": 3}}],
            None,
        )


def test_case_fields_normalized():
    core = InterfaceAutoTestCore()
    case = core._normalize_interface({
        "path": "/x", "method": "GET",
        "carry_over": "token",
        "reuse_session": True,
        "assert_requests": [{"method": "GET", "path": "/x", "count_min": 1, "body_jq": ".data | length"}],
        "stub": {"fixture": "x.json", "routes": ["/x"]},
    })
    assert case["carry_over"] == ["token"]
    assert case["reuse_session"] is True
    assert case["assert_requests"][0]["method"] == "GET"
    assert case["stub"]["fixture"] == "x.json"
    with pytest.raises(ValueError):
        core._normalize_interface({"path": "/x", "carry_over": "__bad__"})


# ---- P0 状态隔离 ----

def test_reset_case_state_isolates_and_carries(generated):
    ns = generated
    ns["VARIABLES"].clear()
    ns["VARIABLES"]["leak"] = "bad"
    ns["CARRY_OVER_BAG"].clear()
    ns["CARRY_OVER_BAG"]["token"] = "carried"

    ns["reset_case_state"]({"iteration_vars": {"row": 1}, "carry_over": ["token"]})
    assert "leak" not in ns["VARIABLES"]
    assert ns["VARIABLES"]["token"] == "carried"
    assert ns["VARIABLES"]["row"] == 1

    ns["reset_case_state"]({})
    assert "token" not in ns["VARIABLES"]
    assert "row" not in ns["VARIABLES"]


def test_session_reused_only_when_declared(generated, monkeypatch):
    ns = generated
    closed = []
    seen = []

    class FakeSession:
        def close(self):
            closed.append(True)

    def fake_execute(session, case):
        seen.append(session)
        return session

    monkeypatch.setitem(ns, "_execute_case_with_session", fake_execute)
    monkeypatch.setattr(ns["requests"], "Session", FakeSession)
    shared = FakeSession()
    isolated = ns["execute_case"](shared, {})
    assert isolated is not shared
    assert len(closed) == 1
    reused = ns["execute_case"](shared, {"reuse_session": True})
    assert reused is shared
    assert len(closed) == 1


# ---- P0 声明式可重试断言 ----

class FakeResponse:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload
        self.text = json.dumps(payload)
        self.headers = {}

    def json(self):
        return self._payload


def test_retry_assertion_reruns_request(generated, monkeypatch):
    ns = generated
    spec = {"script": "expect jq_query(response_body, '.ok') == True", "max_attempts": 3, "interval_ms": 50}
    calls = []

    def fake_send(session, case):
        calls.append(1)
        return FakeResponse(200, {"ok": True}), "https://example.com/api/x", "custom", {}

    monkeypatch.setitem(ns, "send_request", fake_send)
    failures, attempts, response, url, headers = ns["run_retry_assertions"](
        [spec], FakeResponse(200, {"ok": False}), 0.1, None, {"method": "GET"}, "/api/x", {}
    )
    assert not failures
    assert attempts == 1
    assert len(calls) == 1
    assert response.json() == {"ok": True}


def test_retry_assertion_never_repeats_write(generated, monkeypatch):
    ns = generated
    spec = {"script": "expect jq_query(response_body, '.ok') == True", "max_attempts": 3, "interval_ms": 50}
    calls = []

    def fake_send(session, case):
        calls.append(1)
        return FakeResponse(200, {"ok": True}), "https://example.com/api/x", "custom", {}

    monkeypatch.setitem(ns, "send_request", fake_send)
    failures, attempts, _, _, _ = ns["run_retry_assertions"](
        [spec], FakeResponse(200, {"ok": False}), 0.1, None, {"method": "POST"}, "/api/x", {}
    )
    assert failures and attempts == 0 and not calls


# ---- P1 请求级断言 ----

def test_assert_request_log(generated):
    ns = generated
    ns["REQUEST_LOG"].clear()
    ns["REQUEST_LOG"].extend([
        {"method": "GET", "path": "/api/items", "url": "https://example.com/api/items?page=1",
         "query": {"page": "1"}, "body": {"data": [1, 2]}},
        {"method": "POST", "path": "/api/order", "url": "https://example.com/api/order",
         "query": {}, "body": {"data": [3]}},
    ])
    failures = ns["assert_request_log"]([{
        "method": "GET", "path_glob": "/api/items*", "count_min": 1, "count_max": 2,
        "query": {"page": "1"}, "body_jq": ".data | length",
    }])
    assert failures == []
    failures = ns["assert_request_log"]([{
        "method": "GET", "path_glob": "/api/missing", "count_min": 1,
    }])
    assert len(failures) == 1 and "调用 0 次" in failures[0]


# ---- P1 夹具 stub ----

def test_stub_uses_fixture_without_network(generated):
    ns = generated
    ns["CONFIG"]["fixtures"] = {"users.json": {"ok": True}}
    case = {
        "method": "GET", "path": "/api/orders", "headers": {}, "timeout": 5,
        "stub": {"fixture": "users.json", "routes": ["/api/orders*"], "status_code": 200},
    }

    class ExplodingSession:
        def request(self, **kwargs):
            raise AssertionError("stub 不应发起真实请求")

    response, url, _, _ = ns["send_request"](ExplodingSession(), case)
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert ns["REQUEST_LOG"][-1]["stubbed"] is True
    assert "orders" in url


# ---- P2 认证态自愈 ----

def test_auth_validate_retries_pre_script(generated, tmp_path, monkeypatch):
    ns = generated
    ns["CONFIG"]["attachment_dir"] = str(tmp_path)
    ns["CONFIG"]["auth_validate"] = "len(str(token)) > 10"
    ns["CONFIG"]["auth_retry"] = 1
    ns["CONFIG"]["pre_script"] = 'set token = "short"'
    ns["CONFIG"]["fixtures"] = {"users.json": {"ok": True}}
    ns["CONFIG"]["base_url"] = "https://example.com"
    captured = {}

    def fake_emit(detail):
        captured.update(detail)

    monkeypatch.setitem(ns, "emit_case_result", fake_emit)
    case = {
        "case_id": "case_auth", "test_name": "auth_case", "method": "GET", "path": "/api/orders",
        "expected_status": 200, "headers": {}, "timeout": 5,
        "stub": {"fixture": "users.json", "routes": ["/api/orders*"], "status_code": 200},
    }
    with pytest.raises(AssertionError):
        ns["execute_case"](None, case)
    assert captured["auth_checks"] == 1
    assert "认证态校验失败" in captured["error"]


def test_poll_suppresses_retry_budget(generated, tmp_path, monkeypatch):
    ns = generated
    ns["CONFIG"]["attachment_dir"] = str(tmp_path)
    ns["CONFIG"]["fixtures"] = {"users.json": {"ok": False}}
    ns["CONFIG"]["auth_validate"] = ""
    ns["CONFIG"]["pre_script"] = ""
    ns["CONFIG"]["base_url"] = "https://example.com"
    captured = {}

    def fake_emit(detail):
        captured.update(detail)

    monkeypatch.setitem(ns, "emit_case_result", fake_emit)
    case = {
        "case_id": "case_poll", "test_name": "poll_case", "method": "GET", "path": "/api/orders",
        "expected_status": 200, "headers": {}, "timeout": 5,
        "poll": {"expression": "status == 200", "interval_ms": 50, "max_attempts": 3, "timeout_ms": 1000},
        "stub": {"fixture": "users.json", "routes": ["/api/orders*"], "status_code": 200},
    }
    with pytest.raises(AssertionError):
        ns["execute_case"](None, case)
    assertion_phase = next(p for p in captured["trace_phases"] if p["phase"] == "assertion")
    assert assertion_phase["retry_suppressed_by_poll"] is True
    assert assertion_phase["retry_attempts"] == 0
