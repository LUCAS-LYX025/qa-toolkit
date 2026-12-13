"""API 协作语义层单测：Swagger UI / Scalar / MSW / Karate 的本地表达层能力。"""
from __future__ import annotations

import time

import pytest

from qa_toolkit.utils import api_dev_parity as ap


SAMPLE_INTERFACES = [
    {"method": "GET", "path": "/users/{id}", "name": "查询用户"},
    {"method": "POST", "path": "/users", "name": "创建用户"},
    {"method": "GET", "path": "/health", "name": "健康检查"},
]

OPENAPI_31 = """openapi: 3.1.0
info:
  title: demo
paths:
  /users/{id}:
    get:
      responses:
        '200':
          description: ok
          content:
            application/json:
              schema:
                type: object
              example:
                id: 1
"""


class TestDialectInspection:
    def test_openapi_31_recognized(self):
        report = ap.inspect_spec_dialect(OPENAPI_31)
        assert report["dialect"] == "openapi 3.1"
        assert report["supported"] is True
        assert "3.1" in report["label"]

    def test_swagger_2_recognized(self):
        report = ap.inspect_spec_dialect('{"swagger": "2.0", "paths": {}}')
        assert report["dialect"] == "swagger 2.0"
        assert report["supported"] is True

    def test_openapi_32_recognized(self):
        report = ap.inspect_spec_dialect("openapi: 3.2.0\ninfo: {}")
        assert report["dialect"] == "openapi 3.2"
        assert report["supported"] is True

    def test_json_schema_is_not_openapi(self):
        report = ap.inspect_spec_dialect('{"$schema": "https://json-schema.org/draft/2020-12/schema"}')
        assert report["dialect"] == "json-schema"
        assert report["supported"] is False
        assert "JSON Schema" in report["label"]

    def test_asyncapi_rejected(self):
        report = ap.inspect_spec_dialect("asyncapi: 2.6.0\nchannels: {}")
        assert report["dialect"] == "asyncapi"
        assert report["supported"] is False

    def test_unknown_document_honest(self):
        report = ap.inspect_spec_dialect("随便一段文本")
        assert report["supported"] is False
        assert "未识别" in report["label"]

    def test_version_scan_stops_at_junk(self):
        report = ap.inspect_spec_dialect("openapi: 3.1.0; drop table")
        assert report["version"] == "3.1.0"

    def test_huge_document_is_bounded(self):
        start = time.monotonic()
        ap.inspect_spec_dialect("x" * (ap.MAX_DOC_CHARS + 10000))
        assert time.monotonic() - start < 2


class TestCodeExampleMatrix:
    def test_all_languages_planned(self):
        report = ap.plan_code_example_matrix(SAMPLE_INTERFACES)
        assert report["count"] == len(SAMPLE_INTERFACES) * len(ap._LANGUAGES)
        assert {row["语言"] for row in report["rows"]} >= {"cURL", "Python requests", "Karate given().when()"}

    def test_subset_selected(self):
        report = ap.plan_code_example_matrix(SAMPLE_INTERFACES[:1], languages="curl, requests")
        assert report["count"] == 2
        assert "cURL" in report["languages"]

    def test_unknown_language_yields_no_plan(self):
        report = ap.plan_code_example_matrix(SAMPLE_INTERFACES, languages="foobar")
        assert report["count"] == 0
        assert report["missing"]

    def test_empty_interfaces_rejected(self):
        with pytest.raises(ValueError, match="接口清单"):
            ap.plan_code_example_matrix([])

    def test_duplicate_interfaces_deduped(self):
        report = ap.plan_code_example_matrix(SAMPLE_INTERFACES + SAMPLE_INTERFACES[:1])
        assert report["count"] == len(SAMPLE_INTERFACES) * len(ap._LANGUAGES)


class TestMockScenarios:
    def test_scenarios_planned(self):
        report = ap.plan_mock_scenarios(SAMPLE_INTERFACES)
        assert {row["场景"] for row in report["rows"]} == {"成功", "空数据", "错误", "延迟"}
        assert report["params_interfaces"] == 1

    def test_placeholder_hint(self):
        report = ap.plan_mock_scenarios(SAMPLE_INTERFACES[:1])
        assert any("id" in row["响应线索"] for row in report["rows"])

    def test_subset_scenarios(self):
        report = ap.plan_mock_scenarios(SAMPLE_INTERFACES[:1], scenarios="success,error")
        assert {row["场景"] for row in report["rows"]} == {"成功", "错误"}

    def test_unknown_scenario_rejected(self):
        with pytest.raises(ValueError, match="未知场景"):
            ap.plan_mock_scenarios(SAMPLE_INTERFACES, scenarios="success,explode")

    def test_base_url_validation(self):
        with pytest.raises(ValueError, match="http"):
            ap.plan_mock_scenarios(SAMPLE_INTERFACES, base_url="ftp://api.example.com")
        with pytest.raises(ValueError, match="userinfo"):
            ap.plan_mock_scenarios(SAMPLE_INTERFACES, base_url="https://u:p@api.example.com")

    def test_duplicate_route_note(self):
        report = ap.plan_mock_scenarios(SAMPLE_INTERFACES * 2)
        assert any("重复路由" in note for note in report["notes"])

    def test_target_includes_host(self):
        report = ap.plan_mock_scenarios(SAMPLE_INTERFACES[:1], base_url="https://api.example.com/")
        assert all(row["目标"].startswith("https://api.example.com/") for row in report["rows"])


class TestKarateOutline:
    def test_outline_contains_gherkin(self):
        report = ap.build_karate_outline(SAMPLE_INTERFACES[0])
        assert "Feature:" in report["feature"]
        assert "Given url baseUrl" in report["feature"]
        assert "When method PUT" not in report["feature"]
        assert "When method GET" in report["feature"]
        assert "match response" in report["feature"]

    def test_assertions_present(self):
        report = ap.build_karate_outline(SAMPLE_INTERFACES[1])
        assert {row["检查点"] for row in report["assertions"]} == {"响应状态码", "响应体字段", "响应头"}

    def test_examples_rows(self):
        report = ap.build_karate_outline(
            SAMPLE_INTERFACES[0],
            example_rows="| id |\n| 1 |\n| 2 |",
        )
        assert len(report["examples"]) >= 2

    def test_empty_examples_note(self):
        report = ap.build_karate_outline(SAMPLE_INTERFACES[0])
        assert any("Examples" in note for note in report["notes"])

    def test_bad_interface_rejected(self):
        with pytest.raises(ValueError):
            ap.build_karate_outline("not-an-object")


class TestExampleAudit:
    def test_good_doc_passes(self):
        report = ap.audit_example_values(OPENAPI_31)
        assert report["passed"] is True
        assert report["example_hits"] >= 1

    def test_missing_fields_flagged(self):
        report = ap.audit_example_values("info:\n  title: demo")
        assert report["passed"] is False
        assert any("example" in f for f in report["findings"])

    def test_huge_doc_bounded(self):
        start = time.monotonic()
        ap.audit_example_values("example: x" * 50000)
        assert time.monotonic() - start < 2


class TestGuards:
    def test_no_regex_module_imported(self):
        source = open(ap.__file__, encoding="utf-8").read()
        assert "import re" not in source
        assert "re.compile" not in source

    def test_no_eval_or_exec(self):
        source = open(ap.__file__, encoding="utf-8").read()
        assert "eval(" not in source
        assert "exec(" not in source

    def test_hostile_interfaces_bounded(self):
        rows = [{"method": "GET", "path": "/" + "x" * 1000, "name": "y" * 5000} for _ in range(1000)]
        report = ap.plan_mock_scenarios(rows)
        assert report["count"] <= ap.MAX_SCENARIOS * 20

    def test_normalize_dedupes_and_clips(self):
        rows = ap.normalize_interfaces([
            {"method": "get", "path": "users"},
            {"method": "GET", "path": "/users"},
            {"method": "POST", "path": "/users/" + "z" * 1000},
            "not-a-dict",
        ])
        assert len(rows) == 2
        assert rows[0]["method"] == "GET"
        assert rows[0]["path"] == "/users"
        assert len(rows[1]["path"]) <= ap.MAX_PATH_CHARS + 1
