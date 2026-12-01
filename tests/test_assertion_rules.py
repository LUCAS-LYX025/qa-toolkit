"""结构化断言 / 提取参数：编译 → 生成 → 运行时执行 全链路回归。"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qa_toolkit.core import api_automation_registry as auto_reg  # noqa: E402
from qa_toolkit.core import assertion_rules as rules  # noqa: E402
from qa_toolkit.core import script_sandbox as sandbox  # noqa: E402
from qa_toolkit.core.api_test_core import InterfaceAutoTestCore  # noqa: E402

INTERFACES = [
    {
        "name": "登录",
        "method": "POST",
        "path": "/login",
        "expected_status": 200,
        "expected_response": {"code": 0},
        "headers": {},
        "parameters": [],
        "body": None,
    }
]


def _runtime_module(tmp_path):
    """加载 RUNTIME_SOURCE 得到可调用的 run_script / VARIABLES。"""
    path = tmp_path / "sb_runtime.py"
    path.write_text(sandbox.RUNTIME_SOURCE, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("sb_runtime", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _runtime_ns(core, manifest):
    helpers = core._build_runtime_helpers(manifest["config"], manifest["cases"])
    ns = {}
    exec(helpers, ns)  # noqa: S102 - 生成脚本由本项目自身产出，测试内加载
    return ns


def _generate(core, tmp_path, **kwargs):
    core.test_dir = tmp_path
    files = core.generate_test_cases(INTERFACES, "pytest", "https://api.example.com", 5, 0, **kwargs)
    manifest = __import__("json").loads(files["interface_manifest.json"])
    return files, manifest


def test_compile_rules_into_dsl_lines():
    sets, expects = rules.compile_assertion_rules(
        [
            {"source": "body", "expression": "code", "operator": "==", "expected": "0"},
            {"source": "header", "expression": "Content-Type", "operator": "contains", "expected": "json"},
            {"source": "time", "expression": "", "operator": "<=", "expected": "3000"},
            {"source": "variable", "expression": "token", "operator": "exists"},
        ],
        [{"name": "token", "source": "json_path", "expression": "data.token"}],
    )
    assert sets == ['set token = json_path(response_body, "data.token")']
    assert any("json_path(response_body, \"code\") == 0" in line for line in expects)
    assert any("in str(header(\"Content-Type\"))" in line for line in expects)
    assert any("response_time <= 3" in line for line in expects)
    assert any("expect bool(token)" in line for line in expects)


def test_compile_rejects_bad_variable_and_operator():
    with pytest.raises(sandbox.ScriptValidationError):
        rules.compile_assertion_rules(
            [{"source": "variable", "expression": "__bad__", "operator": "exists"}], []
        )
    with pytest.raises(sandbox.ScriptValidationError):
        rules.compile_assertion_rules(
            [{"source": "body", "expression": "code", "operator": "drop", "expected": "0"}], []
        )


def test_generated_config_contains_rules(tmp_path):
    core = InterfaceAutoTestCore()
    _, manifest = _generate(
        core,
        tmp_path,
        assertion_rules=[{"source": "body", "expression": "code", "operator": "==", "expected": "0"}],
        extractors=[{"name": "tid", "source": "json_path", "expression": "data.id"}],
    )
    config = manifest["config"]
    assert config["assertion_rules"][0]["expression"] == "code"
    assert config["extractors"][0]["name"] == "tid"
    assert "json_path(response_body, \"data.id\")" in config["pre_script"]
    assert "json_path(response_body, \"code\") == 0" in config["post_script"]


def test_invalid_rule_rejected_before_generation(tmp_path):
    core = InterfaceAutoTestCore()
    with pytest.raises(ValueError, match="断言/提取规则校验失败"):
        _generate(
            core,
            tmp_path,
            assertion_rules=[{"source": "body", "expression": "code", "operator": ">", "expected": "不是数值"}],
        )


def test_extractor_and_assertion_run_against_response(tmp_path):
    runtime = _runtime_module(tmp_path)
    runtime.reset_variables()

    class Response:
        status_code = 200
        headers = {"Content-Type": "application/json"}
        text = '{"code":0,"data":{"token":"abc","id":"T-1"}}'

        def json(self):
            return {"code": 0, "data": {"token": "abc", "id": "T-1"}}
    sets, expects = rules.compile_assertion_rules(
        [
            {"source": "body", "expression": "data.token", "operator": "==", "expected": "abc"},
            {"source": "header", "expression": "Content-Type", "operator": "contains", "expected": "json"},
            {"source": "variable", "expression": "tid", "operator": "exists"},
        ],
        [
            {"name": "tid", "source": "json_path", "expression": "data.id"},
            {"name": "fallback", "source": "regex", "expression": '"id":"([^"]+)"', "default": "none"},
        ],
    )
    # 提取先跑，断言后跑
    runtime.run_script("\n".join(sets), response=Response())
    failures = runtime.run_script("\n".join(expects), response=Response(), response_time=0.1)
    assert failures == []
    assert runtime.VARIABLES["tid"] == "T-1"
    assert runtime.VARIABLES["fallback"] == "T-1"


def test_failed_rule_reports_readable_description(tmp_path):
    runtime = _runtime_module(tmp_path)

    class Response:
        status_code = 200
        headers = {}
        text = '{"code":1}'

        def json(self):
            return {"code": 1}

    _, expects = rules.compile_assertion_rules(
        [{"source": "body", "expression": "code", "operator": "==", "expected": "0", "description": "业务码必须为 0"}],
        [],
    )
    failures = runtime.run_script("\n".join(expects), response=Response())
    assert len(failures) == 1
    assert "断言失败" in failures[0]
