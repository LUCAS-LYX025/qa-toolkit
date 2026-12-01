"""变量三层作用域 + 环境级前后置脚本回归。"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qa_toolkit.core.api_test_core import InterfaceAutoTestCore  # noqa: E402

INTERFACES = [
    {
        "name": "示例",
        "method": "GET",
        "path": "/ping",
        "expected_status": 200,
        "expected_response": {},
        "headers": {},
        "parameters": [],
    }
]


def _generate(tmp_path, environment_config, variables=None, pre_script=None, post_script=None):
    core = InterfaceAutoTestCore()
    core.test_dir = tmp_path
    files = core.generate_test_cases(
        INTERFACES, "pytest", "https://api.example.com", 5, 0,
        environment_config=environment_config,
        variables=variables,
        pre_script=pre_script,
        post_script=post_script,
    )
    import json
    return json.loads(files["interface_manifest.json"])["config"]


def test_environment_variables_merged_with_collection_override(tmp_path):
    config = _generate(
        tmp_path,
        {"active_env": "dev", "environments": {
            "dev": {
                "base_url": "https://dev.example.com",
                "variables": {"tenant": "env-tenant", "shared": "from-env"},
            }
        }},
        variables={"shared": "from-collection", "page": "20"},
    )
    assert config["variables"]["tenant"] == "env-tenant"
    assert config["variables"]["shared"] == "from-collection"
    assert config["variables"]["page"] == "20"
    assert config["variable_scope"]["environment"]["tenant"] == "env-tenant"
    assert config["variable_scope"]["collection"]["shared"] == "from-collection"
    assert config["variable_scope"]["priority"] == "临时(set) > 集合 > 环境"
    assert config["base_url"] == "https://dev.example.com"


def test_environment_scripts_run_before_collection(tmp_path):
    config = _generate(
        tmp_path,
        {"active_env": "dev", "environments": {
            "dev": {
                "base_url": "https://dev.example.com",
                "pre_script": "set from_env = 1",
                "post_script": "expect status == 200",
            }
        }},
        pre_script="set from_collection = 2",
        post_script="expect response_body != None",
    )
    pre = config["pre_script"]
    post = config["post_script"]
    assert pre.index("环境级前置") < pre.index("set from_env = 1") < pre.index("set from_collection = 2")
    assert post.index("环境级后置") < post.index("expect status == 200") < post.index("expect response_body != None")


def test_invalid_environment_script_rejected(tmp_path):
    with pytest.raises(ValueError, match="脚本校验失败"):
        _generate(
            tmp_path,
            {"environments": {"dev": {
                "base_url": "https://dev.example.com",
                "pre_script": "__import__('os').system('echo hack')",
            }}},
        )
