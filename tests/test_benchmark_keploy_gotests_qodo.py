import json

import pytest

from qa_toolkit.cli import _build_parser
from qa_toolkit.config import prompt_registry
from qa_toolkit.core import noise_fields, test_case_quality
from qa_toolkit.core.api_test_core import InterfaceAutoTestCore
from qa_toolkit.tools.test_case_generator import TestCaseGenerator


def test_noise_paths_normalize_and_validate():
    paths = noise_fields.normalize_noise_paths("data.createdAt, data.items.*.id\n data.token")
    assert paths == ["data.createdAt", "data.items.*.id", "data.token"]

    with pytest.raises(ValueError):
        noise_fields.normalize_noise_paths("data..id")
    with pytest.raises(ValueError):
        noise_fields.normalize_noise_paths("data.[0].id")


def test_noise_paths_apply_with_wildcard_and_missing():
    payload = {"data": {"createdAt": "2026-01-01", "items": [{"id": 1}, {"id": 2}]}}
    masked, matched, missing = noise_fields.apply_noise_paths(
        payload, ["data.createdAt", "data.items.*.id", "data.absent"]
    )
    assert matched == ["data.createdAt", "data.items.*.id"]
    assert missing == ["data.absent"]
    assert masked == {
        "data": {
            "createdAt": noise_fields.NOISE_PLACEHOLDER,
            "items": [
                {"id": noise_fields.NOISE_PLACEHOLDER},
                {"id": noise_fields.NOISE_PLACEHOLDER},
            ],
        }
    }
    assert payload["data"]["createdAt"] == "2026-01-01"


def test_generated_artifact_marks_noise_fields():
    core = InterfaceAutoTestCore()
    files = core.generate_test_cases(
        interfaces=[{
            "name": "示例接口",
            "method": "GET",
            "path": "/api/user",
            "expected_status": 200,
            "expected_response": {"data": {"createdAt": "2026-01-01", "name": "张三"}},
        }],
        framework="requests_script",
        base_url="https://example.com",
        timeout=5,
        retry_times=0,
        noise_fields=["data.createdAt"],
    )
    manifest = json.loads(files["interface_manifest.json"])
    assert manifest["config"]["noise_fields"] == ["data.createdAt"]
    assert manifest["cases"][0]["expected_response"]["data"]["createdAt"] == noise_fields.NOISE_PLACEHOLDER
    assert noise_fields.NOISE_PLACEHOLDER in files["run_interfaces.py"]
    compile(files["run_interfaces.py"], "run_interfaces.py", "exec")


def test_cli_exposes_noise_field_flag():
    parser = _build_parser()
    args = parser.parse_args(["replay", "demo.har", "--noise-field", "data.createdAt"])
    assert args.noise_field == ["data.createdAt"]


def test_template_params_normalize_and_render():
    params = prompt_registry.normalize_template_params(
        '{"行业": "电商", "断言风格": "给出可核对的数字"}'
    )
    assert params == {"行业": "电商", "断言风格": "给出可核对的数字"}
    text = prompt_registry.format_template_params(params)
    assert "行业: 电商" in text

    with pytest.raises(ValueError):
        prompt_registry.normalize_template_params('{"requirement": "覆盖内置变量"}')

    generator = TestCaseGenerator()
    generator._template_params = params
    prompt = generator._build_prompt("需求原文", "TC", "标准格式", "中文")
    assert "行业: 电商" in prompt


def test_template_params_do_not_leak_between_calls(monkeypatch):
    """模板参数只作用于本次调用：异常或下次生成都必须清空，不能串到下一批。"""
    generator = TestCaseGenerator()
    captured = []

    def fake_call(requirement, api_config, id_prefix, case_style, language, target, focus):
        captured.append(generator._build_prompt(requirement, id_prefix, case_style, language))
        return []

    monkeypatch.setattr(generator, "_call_glm_api", fake_call)
    api_config = {"api_key": "test", "model_version": "glm-4.7-flash"}

    generator.generate_testcases(
        "需求", platform="glm", api_config=api_config, template_params='{"行业": "电商"}'
    )
    generator.generate_testcases("需求", platform="glm", api_config=api_config)

    assert "行业: 电商" in captured[0]
    assert "行业: 电商" not in captured[1]
    assert generator._template_params == {}

    # 非法参数在入口抛错，也不能把上一次的参数留在实例上。
    with pytest.raises(ValueError):
        generator.generate_testcases(
            "需求", platform="glm", api_config=api_config, template_params='{"requirement": "x"}'
        )
    assert generator._template_params == {}


def test_noise_paths_reject_too_many_entries():
    with pytest.raises(ValueError):
        noise_fields.normalize_noise_paths([f"data.field{i}" for i in range(51)])


def test_quality_assessment_detects_duplicates_and_missing_fields():
    cases = [
        {
            "用例ID": "TC001", "用例名称": "登录成功", "前置条件": "服务可用",
            "测试步骤": "输入账号密码", "预期结果": "进入首页", "优先级": "高", "测试类型": "功能",
        },
        {
            "用例ID": "TC001", "用例名称": "登录成功", "前置条件": "服务可用",
            "测试步骤": "输入账号密码", "预期结果": "进入首页", "优先级": "高", "测试类型": "功能",
        },
        {"用例ID": "TC003", "用例名称": "", "优先级": "低"},
    ]
    report = test_case_quality.assess_cases(cases, target_count=3)
    assert report["total"] == 3
    assert report["duplicate_ids"] == ["TC001"]
    assert len(report["missing_fields"]) == 1
    assert report["score"] < 100


def test_failed_attempt_log_is_auditable():
    log = test_case_quality.build_attempt_log(
        [], status="failed", reason="模型额度不足", target_count=12, config={"platform": "glm"}
    )
    assert log["status"] == "failed"
    assert log["reason"] == "模型额度不足"
    assert log["quality"]["total"] == 0
    assert log["config"] == {"platform": "glm"}
