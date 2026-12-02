"""对标 Playwright 的轮询断言 / 执行留痕 / 标签筛选 / xfail 能力测试。"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qa_toolkit.core import api_automation_registry as auto_reg  # noqa: E402
from qa_toolkit.core.api_test_core import InterfaceAutoTestCore  # noqa: E402
from qa_toolkit.core import script_sandbox as sb  # noqa: E402


@pytest.fixture(scope="module")
def runtime(tmp_path_factory):
    path = tmp_path_factory.mktemp("pw-runtime") / "runtime.py"
    path.write_text(sb.RUNTIME_SOURCE, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("pw_runtime", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---- P0-1 轮询断言 ----

def test_poll_normalize_bounds_and_validation():
    core = InterfaceAutoTestCore()
    poll = core._normalize_poll({
        "expression": "jq_query(response_body, '.status') == 'done'",
        "interval_ms": 100,
        "max_attempts": 3,
        "timeout_ms": 2000,
    })
    assert poll["interval_ms"] == 100
    assert poll["max_attempts"] == 3
    assert poll["timeout_ms"] == 2000
    assert core._normalize_poll({}) == {}


def test_poll_rejects_unsafe_expression():
    core = InterfaceAutoTestCore()
    with pytest.raises(ValueError):
        core._normalize_poll({"expression": "__import__('os').system('id')"})
    with pytest.raises(ValueError):
        core._normalize_poll({"expression": ""})


def test_poll_clamps_extremes():
    core = InterfaceAutoTestCore()
    poll = core._normalize_poll({
        "expression": "status == 200",
        "interval_ms": 999999,
        "max_attempts": 9999,
        "timeout_ms": 9999999,
    })
    assert poll["interval_ms"] <= 5000
    assert poll["max_attempts"] <= 30
    assert poll["timeout_ms"] <= 60000


def test_evaluate_poll_uses_jq(runtime):
    # 在真实运行时源码上验证 jq 求值（evaluate_poll 的表达式语义）
    class FakeResponse:
        status_code = 200
        text = '{"status":"done"}'
        headers = {}

        def json(self):
            return {"status": "done"}

    sb_eval = runtime._sb_eval
    funcs = runtime._sb_funcs(FakeResponse())
    body = runtime._sb_response_json(FakeResponse())
    assert sb_eval("jq_query(response_body, '.status') == 'done'", {
        "status": 200, "response_body": body, "response_text": FakeResponse.text,
        "response_time": 0, "_functions": funcs,
    })


# ---- P0-2 执行过程留痕 ----

@pytest.fixture(scope="module")
def generated_runtime(tmp_path_factory):
    """生成脚本是模板产物，模板内函数（trace/execute）要从生成脚本里取。"""
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path_factory.mktemp("pw-generated"))
    files = core.generate_test_cases(
        interfaces=[{"path": "/x", "method": "GET", "expected_status": 200}],
        framework="requests_script", base_url="https://example.com", timeout=10, retry_times=0,
    )
    namespace: dict = {"__name__": "pw_generated"}
    exec(compile(files["run_interfaces.py"], "run_interfaces.py", "exec"), namespace)
    return namespace


def test_trace_attachment_written(generated_runtime, tmp_path):
    ns = generated_runtime
    ns["CONFIG"]["attachment_dir"] = str(tmp_path)
    ns["VARIABLES"].clear()
    phases = [
        {"phase": "setup", "duration_ms": 1.2, "summary": "ok", "variables": {"token": "abc"}},
        {"phase": "request", "duration_ms": 12.3, "summary": "GET /x -> 200"},
    ]
    path, safe = ns["write_trace_attachment"](
        {"case_id": "case_001", "test_name": "用例1"}, phases, "passed"
    )
    assert path and Path(path).exists()
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    assert payload["status"] == "passed"
    assert [p["phase"] for p in payload["phases"]] == ["setup", "request"]
    assert safe == phases


def test_trace_attachment_masks_secrets(generated_runtime, tmp_path, monkeypatch):
    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode()
    monkeypatch.setenv("QA_TOOLKIT_SECRET_KEY", key)
    encrypted = "enc:" + Fernet(key.encode()).encrypt(b"plain-secret-value").decode()

    ns = generated_runtime
    ns["CONFIG"]["attachment_dir"] = str(tmp_path)
    ns["VARIABLES"].clear()
    ns["VARIABLES"]["secret_token"] = encrypted
    phases = [{"phase": "request", "summary": "token=plain-secret-value"}]
    _, safe = ns["write_trace_attachment"]({"case_id": "c1"}, phases, "passed")
    assert "plain-secret-value" not in json.dumps(safe, ensure_ascii=False)


# ---- P0-3 标签筛选 ----

def test_grep_by_tag_and_regex():
    cases = [
        {"name": "登录", "path": "/login", "tags": ["smoke", "auth"]},
        {"name": "下单", "path": "/order", "tags": ["regression"]},
        {"name": "支付回调", "path": "/pay/callback", "tags": []},
    ]
    selected, warnings = auto_reg.filter_cases_by_grep(cases, "@smoke")
    assert len(selected) == 1 and selected[0]["name"] == "登录"
    assert not warnings

    selected, _ = auto_reg.filter_cases_by_grep(cases, "支付")
    assert len(selected) == 1 and selected[0]["name"] == "支付回调"

    selected, _ = auto_reg.filter_cases_by_grep(cases, "", "/pay")
    assert len(selected) == 2 and all(c["name"] != "支付回调" for c in selected)


def test_grep_invalid_regex_is_warned_not_fatal():
    cases = [{"name": "登录", "path": "/login", "tags": []}]
    selected, warnings = auto_reg.filter_cases_by_grep(cases, "[")
    assert len(selected) == 1 and warnings


def test_normalize_tags_normalizes_case_and_prefix():
    core = InterfaceAutoTestCore()
    assert core._normalize_tags("@Smoke, REGRESSION, @smoke") == ["smoke", "regression"]


# ---- xfail ----

def test_xfail_field_in_normalized_case():
    core = InterfaceAutoTestCore()
    case = core._normalize_interface({"path": "/known-bug", "xfail": True})
    assert case["xfail"] is True
    assert core._normalize_interface({"path": "/ok"})["xfail"] is False


def test_generated_script_contains_new_capabilities():
    core = InterfaceAutoTestCore()
    core.test_dir = tempfile.mkdtemp()
    files = core.generate_test_cases(
        interfaces=[{
            "path": "/api/poll", "method": "GET", "expected_status": 200,
            "poll": {"expression": "status == 200", "interval_ms": 100, "max_attempts": 2},
            "tags": "@smoke", "xfail": False,
        }],
        framework="requests_script", base_url="https://example.com", timeout=10, retry_times=0,
    )
    script = files["run_interfaces.py"]
    compile(script, "run_interfaces.py", "exec")
    for token in ("def evaluate_poll", "def write_trace_attachment", "poll_attempts", "xfail", "trace_phases"):
        assert token in script, token


# ---- P1-4 环境矩阵汇总 ----

def test_merge_environment_results():
    results = [
        {"environment": "dev", "total": 3, "passed": 2, "failed": 1, "errors": 0,
         "test_details": [{"case_id": "c1", "name": "登录", "status": "passed"},
                          {"case_id": "c2", "name": "下单", "status": "failed"}]},
        {"environment": "staging", "total": 3, "passed": 3, "failed": 0, "errors": 0,
         "test_details": [{"case_id": "c1", "name": "登录", "status": "passed"}]},
    ]
    merged = auto_reg.merge_environment_results(results)
    assert (merged["total"], merged["passed"], merged["failed"], merged["errors"]) == (6, 5, 1, 0)
    assert set(merged["environments"]) == {"dev", "staging"}
    assert merged["environments"]["dev"]["pass_rate"] == 66.7
    assert len(merged["test_details"]) == 3


# ---- P1-5 HAR 回放 ----

def test_har_replay_parses_in_order():
    core = InterfaceAutoTestCore()
    har = {"log": {"entries": [
        {"request": {"method": "GET", "url": "https://example.com/a"},
         "response": {"status": 200, "content": {"text": "{}"}}},
        {"request": {"method": "POST", "url": "https://example.com/b"},
         "response": {"status": 201, "content": {"text": "{}"}}},
    ]}}
    interfaces = core.parse_har_data(har)
    assert len(interfaces) == 2
    assert interfaces[0]["method"] == "GET" and "a" in interfaces[0]["path"]
    assert interfaces[1]["method"] == "POST"


# ---- P1-6 AI 三角色 ----

def test_ai_agents_prompts_and_artifacts(monkeypatch):
    from qa_toolkit.tools import ai_test_agents as agents

    prompt = agents.build_plan_prompt("登录功能", "接口文档：/login")
    assert "登录功能" in prompt and "覆盖清单" in prompt
    healing = agents.build_healing_prompt("登录用例", "状态码断言失败", "GET /login", "500")
    assert "登录用例" in healing and "状态码断言失败" in healing

    monkeypatch.setattr(agents.llm_client, "call_llm", lambda *a, **k: "结论：产品缺陷。建议：报缺陷。")
    result = agents.heal("登录用例", "状态码失败", "openai", {"api_key": "x"})
    assert result["artifact_type"] == "healing" and result["verdict"] == "产品缺陷"


# ---- P2-7 报告 zip ----

def test_bundle_report_cli():
    from qa_toolkit.cli import main
    import zipfile
    tmp = tempfile.mkdtemp()
    result_json = Path(tmp) / "results.json"
    result_json.write_text(json.dumps({"total": 1, "passed": 1, "failed": 0, "errors": 0,
                                       "test_details": []}), encoding="utf-8")
    out = Path(tmp) / "report.zip"
    assert main(["bundle-report", str(result_json), "--output", str(out)]) == 0
    with zipfile.ZipFile(out) as zf:
        assert "results.json" in zf.namelist()


# ---- P2-10 依赖清单存在 ----

def test_deps_file_exists():
    deps = ROOT / "src" / "qa_toolkit" / "core" / "DEPS.md"
    assert deps.exists() and "沙箱是唯一的用户表达式入口" in deps.read_text(encoding="utf-8")
