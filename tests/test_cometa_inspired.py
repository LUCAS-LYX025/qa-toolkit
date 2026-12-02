"""对标 Cometa 的受限查询 / 随机数据 / 快照能力测试。"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qa_toolkit.core import assertion_rules as ar  # noqa: E402
from qa_toolkit.core import script_sandbox as sb  # noqa: E402


@pytest.fixture(scope="module")
def runtime(tmp_path_factory):
    path = tmp_path_factory.mktemp("cometa-runtime") / "runtime.py"
    path.write_text(sb.RUNTIME_SOURCE, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("cometa_runtime", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_jq_query_paths_and_pipes(runtime):
    payload = {"data": {"items": [{"name": "a"}, {"name": "b"}], "token": "abc"}, "ok": True}
    q = runtime._sb_jq_query
    assert q(payload, ".data.items[1].name") == "b"
    assert q(payload, ".data.items | length") == 2
    assert q(payload, '.data["token"]') == "abc"
    assert q(payload, ".data | keys") == ["items", "token"]
    assert q(payload, ".ok | tostring") == "True"
    assert q(payload, ".missing.deeper") is None
    assert q(payload, ".data.items[9].name") is None
    assert q(payload, ".data | __import__") is None  # 非法管道函数直接拒绝


def test_jq_query_bounded(runtime):
    q = runtime._sb_jq_query
    assert q({"a": 1}, ".a | length | keys | first | last | tostring | tonumber | length") is None
    assert q({"a": 1}, ".a" * 200) is None
    assert q({"a": 1}, ".a | nonexistent") is None


def test_fake_and_regex_generation(runtime):
    assert "@" in runtime._sb_fake("email")
    assert runtime._sb_fake("__import__") == ""
    value = runtime._sb_fake_regex("[A-Z]{3}[0-9]{4}")
    assert len(value) == 7 and value[:3].isupper() and value[3:].isdigit()
    assert runtime._sb_fake_regex("(a|b)") == ""
    uuid_like = runtime._sb_fake_regex(r"[a-f0-9]{8}-[a-f0-9]{4}")
    assert len(uuid_like) == 13 and "-" in uuid_like


def test_totp_is_six_digits(runtime):
    code = runtime._sb_totp("JBSWY3DPEHPK3PXP")
    assert len(code) == 6 and code.isdigit()
    assert runtime._sb_totp("not-base32!") == ""
    assert len(runtime._sb_totp("JBSWY3DPEHPK3PXP", digits=8)) == 8


def test_secret_decryption(runtime):
    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode()
    encrypted = "enc:" + Fernet(key.encode()).encrypt(b"s3cr3t").decode()
    assert runtime._sb_decrypt_secret(encrypted) == encrypted  # 未配置密钥时原样
    os.environ["QA_TOOLKIT_SECRET_KEY"] = key
    try:
        assert runtime._sb_decrypt_secret(encrypted) == "s3cr3t"
        assert runtime._sb_decrypt_secret("plain") == "plain"
    finally:
        os.environ.pop("QA_TOOLKIT_SECRET_KEY", None)


def test_secret_variable_injection(runtime):
    runtime.VARIABLES.clear()
    runtime.VARIABLES["secret_token"] = "enc:placeholder"
    assert runtime.apply_variables("{{secret_token}}") == "enc:placeholder"
    runtime.VARIABLES.clear()


def test_snapshot_diff(runtime):
    runtime._sb_snapshot_store["snap_1"] = {"data": {"token": "abc", "count": 2}}
    errors = runtime._sb_snapshot_errors(
        {"data": {"token": "new", "count": 2}},
        "snap_1",
        "token",
    )
    assert errors == ""  # token 被忽略，其余一致
    errors = runtime._sb_snapshot_errors(
        {"data": {"count": 3}},
        "snap_1",
        "token",
    )
    assert "count" in errors and "缺少字段 token" not in errors
    assert "未配置" in runtime._sb_snapshot_errors({}, "nope")


def test_assertion_compiles_jq_and_snapshot():
    store = {}
    snap_store = {}
    set_lines, expect_lines = ar.compile_assertion_rules(
        [
            {"source": "jq", "expression": ".data.items | length", "operator": "==", "expected": "2"},
            {"source": "snapshot", "snapshot": {"code": 0}, "ignore": "token"},
        ],
        [{"name": "count", "source": "jq", "expression": ".data.items | length"}],
        schema_store=store,
        snapshot_store=snap_store,
    )
    assert set_lines == ['set count = jq_query(response_body, ".data.items | length")']
    assert 'jq_query(response_body, ".data.items | length") == 2' in expect_lines[0]
    assert 'snapshot_errors(response_body, "snapshot_2", "token") == ""' in expect_lines[1]
    assert snap_store == {"snapshot_2": {"code": 0}}
    assert store == {}
    assert ar.collect_snapshot_store([
        {"source": "snapshot", "snapshot": {"a": 1}},
    ]) == {"snapshot_1": {"a": 1}}


def test_jq_extractor_normalization_rejects_injection():
    with pytest.raises(sb.ScriptValidationError):
        ar.normalize_extractors_for_config([
            {"name": "x", "source": "jq", "expression": ".a | __import__"},
        ])
    with pytest.raises(sb.ScriptValidationError):
        ar.normalize_rules_for_config([
            {"source": "snapshot", "snapshot": {}},
        ])


def test_webhook_validation_and_payload():
    from qa_toolkit.core import notification

    assert notification.validate_webhook("https://qyapi.weixin.qq.com/x") == "https://qyapi.weixin.qq.com/x"
    assert notification.validate_webhook("file:///etc/passwd") == ""
    assert notification.validate_webhook("x" * 1001) == ""
    summary = notification.build_summary({
        "total": 3, "passed": 2, "failed": 1, "errors": 0, "success": False,
        "test_details": [
            {"name": "失败用例", "status": "failed", "error": "boom"},
            {"name": "通过用例", "status": "passed"},
        ],
    })
    payload = notification.build_payload(summary)
    assert payload["msgtype"] == "markdown" and payload["msg_type"] == "text"
    assert payload["summary"]["failed"] == 1
    assert payload["markdown"]["content"].find("失败用例") >= 0


def test_enrich_results_sends_webhook(monkeypatch, tmp_path):
    from qa_toolkit.core.api_test_core import InterfaceAutoTestCore
    from qa_toolkit.core import run_history

    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    (tmp_path / "interface_manifest.json").write_text(
        json.dumps({"config": {"notify_webhook": "https://hooks.example.com/x"}}, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(run_history, "append_run", lambda results: None)
    called = []
    monkeypatch.setattr(
        "qa_toolkit.core.notification.send_webhook",
        lambda url, summary: called.append((url, summary)) or True,
    )
    results = {"total": 1, "passed": 1, "failed": 0, "errors": 0, "success": True, "test_details": []}
    core._enrich_results(results)
    assert called and called[0][0] == "https://hooks.example.com/x"


def test_case_control_fields_generation(tmp_path):
    from qa_toolkit.core.api_test_core import InterfaceAutoTestCore

    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    interfaces = [
        {"name": "正常", "method": "GET", "path": "/ok", "timeout": 7,
         "continue_on_failure": True, "skip_if": "flag == 'yes'"},
        {"name": "禁用", "method": "GET", "path": "/off", "enabled": False},
    ]
    files = core.generate_test_cases(
        interfaces, "requests_script", "https://example.com", 10, 0,
        notify_webhook="https://hooks.example.com/x",
    )
    manifest = json.loads(files["interface_manifest.json"])
    assert len(manifest["cases"]) == 1
    case = manifest["cases"][0]
    assert case["timeout"] == 7 and case["continue_on_failure"] is True
    assert case["skip_if"] == "flag == 'yes'"
    assert manifest["config"]["notify_webhook"] == "https://hooks.example.com/x"
    script = files["run_interfaces.py"]
    assert "blocked = False" in script and "case.get('continue_on_failure')" in script
    assert "skip_if 条件命中" in script and "case.get(\"timeout\")" in script
    assert any("已禁用" in w for w in manifest["config"]["warnings"])


def test_case_control_rejects_invalid_values(tmp_path):
    from qa_toolkit.core.api_test_core import InterfaceAutoTestCore

    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    with pytest.raises(ValueError):
        core.generate_test_cases(
            [{"name": "坏用例", "method": "GET", "path": "/x", "timeout": 999}],
            "requests_script", "https://example.com", 10, 0,
        )
    with pytest.raises(ValueError):
        core.generate_test_cases(
            [{"name": "坏条件", "method": "GET", "path": "/x", "skip_if": "__import__('os')"}],
            "requests_script", "https://example.com", 10, 0,
        )


def test_generated_script_masks_secret_values(tmp_path, monkeypatch):
    from cryptography.fernet import Fernet
    from qa_toolkit.core.api_test_core import InterfaceAutoTestCore

    key = Fernet.generate_key().decode()
    monkeypatch.setenv("QA_TOOLKIT_SECRET_KEY", key)
    encrypted = "enc:" + Fernet(key.encode()).encrypt(b"s3cr3t-token").decode()
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    files = core.generate_test_cases(
        [{"name": "带密钥", "method": "GET", "path": "/x"}],
        "requests_script", "https://example.com", 10, 0,
        variables={"secret_token": encrypted},
    )
    path = tmp_path / "run_interfaces.py"
    path.write_text(files["run_interfaces.py"], encoding="utf-8")
    spec = importlib.util.spec_from_file_location("mask_runtime", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.VARIABLES["secret_token"] == encrypted
    assert module.apply_variables("Bearer {{secret_token}}") == "Bearer s3cr3t-token"
    assert module.mask_secrets({"Authorization": "Bearer s3cr3t-token"}) == {"Authorization": "Bearer ***"}
    assert module.mask_secrets("s3cr3t-token in url") == "*** in url"


def test_cli_secret_helpers(capsys):
    from qa_toolkit import cli

    assert cli.main(["secret-key"]) == 0
    key = capsys.readouterr().out.strip()
    assert len(key) == 44 and key.endswith("=")
    assert cli.main(["encrypt", "s3cr3t", "--key", key]) == 0
    assert capsys.readouterr().out.strip().startswith("enc:")
    assert cli.main(["encrypt", "s3cr3t"]) == 2
