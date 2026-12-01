"""JSON Schema 契约断言（对标 Bruno jsonSchema）：编译 → 运行时校验全链路。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.core import assertion_rules as ar
from qa_toolkit.core import script_sandbox

USER_SCHEMA = {
    "type": "object",
    "required": ["id", "email"],
    "properties": {
        "id": {"type": "integer"},
        "email": {"type": "string"},
    },
}


def _load_runtime():
    namespace = {}
    exec(script_sandbox.RUNTIME_SOURCE, namespace)
    return namespace


def test_compile_schema_rule_emits_whitelist_call():
    rules = [{"source": "schema", "schema": USER_SCHEMA, "description": "用户契约"}]
    store = {}
    set_lines, expect_lines = ar.compile_assertion_rules(rules, [], store)
    assert set_lines == []
    assert len(expect_lines) == 1
    assert 'json_schema_errors(response_body, "schema_1")' in expect_lines[0]
    assert store["schema_1"] == USER_SCHEMA
    # 编译产物必须过静态校验（compile 内部已验，这里防回归）
    script_sandbox.validate_script("\n".join(expect_lines))


def test_schema_accepts_json_string_expression():
    rules = [{"source": "schema", "expression": json.dumps(USER_SCHEMA)}]
    store = ar.collect_schema_store(rules)
    assert store["schema_1"]["required"] == ["id", "email"]


def test_schema_rejects_invalid_json():
    try:
        ar._normalize_rules([{"source": "schema", "expression": "{bad"}])
    except script_sandbox.ScriptValidationError:
        pass
    else:
        raise AssertionError("非法 JSON Schema 应被拒绝")


def test_runtime_schema_validation_pass_and_fail():
    ns = _load_runtime()
    ns["_sb_schema_store"]["schema_1"] = USER_SCHEMA
    ok_payload = {"id": 1, "email": "a@b.com"}
    bad_payload = {"id": "x"}
    assert ns["_sb_json_schema_errors"](ok_payload, "schema_1") == ""
    errors = ns["_sb_json_schema_errors"](bad_payload, "schema_1")
    assert errors != ""
    # 未配置的 key 给出明确错误
    assert "未配置" in ns["_sb_json_schema_errors"](ok_payload, "missing")


def test_runtime_schema_via_dsl_line():
    ns = _load_runtime()
    ns["_sb_schema_store"]["schema_1"] = USER_SCHEMA
    failures = ns["run_script"](
        'expect json_schema_errors(response_body, "schema_1") == ""',
        response=None,
    )
    # response=None → response_body 为 None，契约应失败
    assert failures and "断言失败" in failures[0]


def test_collect_schema_store_keys_match_compile():
    rules = [
        {"source": "status", "operator": "==", "expected": 200},
        {"source": "schema", "schema": USER_SCHEMA},
    ]
    store = ar.collect_schema_store(rules)
    compile_store = {}
    ar.compile_assertion_rules(rules, [], compile_store)
    assert set(store) == set(compile_store) == {"schema_2"}
