"""受限变量池与前后置脚本：静态校验 + 生成脚本集成。"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.core import script_sandbox as sb
from qa_toolkit.core.api_test_core import InterfaceAutoTestCore


class _Response:
    status_code = 200
    text = '{"token": "abc123", "code": 0}'
    headers = {"X-Request-Id": "req-1"}

    def json(self) -> Dict[str, Any]:
        return {"token": "abc123", "code": 0}


class _Session:
    def __init__(self) -> None:
        self.calls = []

    def request(self, **kwargs: Any) -> _Response:
        self.calls.append(kwargs)
        return _Response()


def _load_module(source: str, path: Path, name: str):
    """把源码写成临时文件后用标准 import 机制加载（不用 exec，避免动态执行告警）。"""
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_validate_script_accepts_supported_dsl() -> None:
    script = (
        "# 前置\n"
        'set tenant = "demo"\n'
        "set ts = now()\n"
        'set token = json_path(response_body, "data.token")\n'
        "expect status == 200\n"
        'expect json_path(response_body, "code") == 0\n'
        "expect response_text\n"
    )
    assert len(sb.validate_script(script)) == 6


@pytest.mark.parametrize(
    "script",
    [
        'set x = __import__("os")',
        'set x = os.system("ls")',
        "set x = [1, 2]",
        "set x = lambda: 1",
        'expect eval("1+1")',
        "set x = (1).__class__",
        "import os",
        "set x = 1; set y = 2",
        "set __x__ = 1",
    ],
)
def test_validate_script_rejects_dangerous_syntax(script: str) -> None:
    with pytest.raises(sb.ScriptValidationError):
        sb.validate_script(script)


def test_expect_in_and_not_in_work(tmp_path: Path) -> None:
    module = _load_module(sb.RUNTIME_SOURCE, tmp_path / "runtime_in.py", "runtime_in_under_test")
    assert module.run_script(
        'expect "a" in "abc"\nexpect "z" not in "abc"', response=_Response()
    ) == []
    assert len(module.run_script('expect "z" in "abc"', response=_Response())) == 1


def test_normalize_variables_filters_invalid_names() -> None:
    cleaned, warnings = sb.normalize_variables(
        {"tenant": "demo", "bad-name": "x", "__dunder__": "y", "n": 42}
    )
    assert cleaned == {"tenant": "demo", "n": "42"}
    assert len(warnings) == 2


def test_runtime_reports_assertion_failures(tmp_path: Path) -> None:
    module = _load_module(sb.RUNTIME_SOURCE, tmp_path / "script_runtime.py", "script_runtime_under_test")
    failures = module.run_script(
        'expect status == 404\nexpect json_path(response_body, "code") == 9',
        response=_Response(),
    )
    assert len(failures) == 2
    assert "断言失败" in failures[0]


def test_generated_script_injects_variables_and_applies_them(tmp_path: Path) -> None:
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    interfaces = [
        {
            "name": "取 token",
            "method": "GET",
            "path": "/api/{{tenant}}/token",
            "expected_status": 200,
            "expected_response": {},
            # 状态隔离默认开启：跨用例传值必须显式声明，注入的测试会话也要显式复用。
            "carry_over": ["token"],
            "reuse_session": True,
        },
        {
            "name": "带 token 访问",
            "method": "GET",
            "path": "/api/{{tenant}}/orders",
            "headers": {"Authorization": "Bearer {{token}}"},
            "expected_status": 200,
            "expected_response": {},
            "carry_over": ["token"],
            "reuse_session": True,
        },
    ]
    files = core.generate_test_cases(
        interfaces=interfaces,
        framework="requests_script",
        base_url="https://example.com",
        timeout=5,
        retry_times=0,
        verify_ssl=True,
        variables={"tenant": "demo"},
        pre_script="set nonce = random_str(6)",
        post_script=(
            'set token = json_path(response_body, "token")\n'
            "expect status == 200\n"
        ),
    )
    script = files["run_interfaces.py"]
    compile(script, "generated_run_interfaces.py", "exec")  # 生成脚本必须可编译

    namespace = _load_module(script, tmp_path / "generated_run_interfaces.py", "generated_under_test")
    session = _Session()
    for case in namespace.CASES:
        namespace.execute_case(session, case)

    assert len(session.calls) == 2
    # 前置脚本注入的变量、变量池初始值都要替换进 URL。
    assert session.calls[0]["url"] == "https://example.com/api/demo/token"
    # 显式 carry_over 后，后置脚本 set 的 token 才跨用例生效，headers 也完成替换。
    assert session.calls[1]["url"] == "https://example.com/api/demo/orders"
    assert session.calls[1]["headers"]["Authorization"] == "Bearer abc123"
    assert namespace.VARIABLES["token"] == "abc123"
    assert len(namespace.VARIABLES["nonce"]) == 6


def test_invalid_script_rejected_before_generation(tmp_path: Path) -> None:
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    with pytest.raises(ValueError, match="脚本校验失败"):
        core.generate_test_cases(
            interfaces=[{"name": "x", "method": "GET", "path": "/x"}],
            framework="requests_script",
            base_url="https://example.com",
            timeout=5,
            retry_times=0,
            verify_ssl=True,
            pre_script='set x = __import__("os")',
        )
