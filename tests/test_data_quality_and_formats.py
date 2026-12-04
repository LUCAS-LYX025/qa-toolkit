"""造数据修饰符 / 质量体检 / LLM 导出格式的回归锁。"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.core.data_quality import (
    ModifierOverflowError,
    apply_modifiers,
    assess_quality,
    normalize_modifiers,
)
from qa_toolkit.core.dataset_formats import export_records
from qa_toolkit.tools.data_generator import DataGenerator


class TestModifiers:
    def test_unique_drops_duplicates_and_keeps_count(self):
        values = ["13800000001"] * 3 + [f"1380000000{i}" for i in range(2, 8)]
        out = apply_modifiers(values, {"unique": True}, count=5)
        assert len(out) == 5
        assert len(set(out)) == 5

    def test_unique_overflow_raises(self):
        with pytest.raises(ModifierOverflowError, match="候选池耗尽"):
            apply_modifiers(["a", "a", "a"], {"unique": True}, count=3)

    def test_optional_creates_empty_values(self):
        out = apply_modifiers([f"v{i}" for i in range(20)],
                              {"optional": {"weight": 0.5, "default": ""}}, count=20)
        assert "" in out
        assert any(v for v in out)

    def test_valid_startswith(self):
        out = apply_modifiers(["13800000001", "13900000002", "13811111111"],
                              {"valid": {"rule": "startswith", "value": "138"}}, count=2)
        assert all(v.startswith("138") for v in out)

    def test_valid_rejects_unknown_rule(self):
        with pytest.raises(ValueError, match="不支持的 valid 规则"):
            normalize_modifiers({"valid": {"rule": "eval", "value": "x"}})

    def test_regex_length_capped(self):
        with pytest.raises(ValueError, match="正则过长"):
            normalize_modifiers({"valid": {"rule": "regex", "value": "a" * 129}})

    def test_unknown_modifier_rejected(self):
        with pytest.raises(ValueError, match="不支持的修饰符"):
            normalize_modifiers({"danger": True})

    def test_no_modifiers_passthrough(self):
        out = apply_modifiers(["a", "b"], {}, count=2)
        assert out == ["a", "b"]

    def test_combined_unique_and_valid(self):
        pool = ["13800000001", "13800000001", "13900000002"] + [f"138{i:08d}" for i in range(10)]
        out = apply_modifiers(pool, {"unique": True, "valid": {"rule": "startswith", "value": "138"}},
                              count=5)
        assert len(out) == 5 and len(set(out)) == 5 and all(v.startswith("138") for v in out)


class TestQualityAssessment:
    def test_all_unique_no_empty_scores_high(self):
        report = assess_quality([f"v{i}" for i in range(20)])
        assert report["score"] >= 90
        assert report["uniqueness"] == 1.0
        assert report["empty_ratio"] == 0.0

    def test_duplicates_and_empty_score_lower(self):
        report = assess_quality(["a", "a", "a", "", ""])
        assert report["score"] < 70
        assert report["empty_ratio"] == 0.4
        assert report["top_values"][0]["value"] == "a"

    def test_empty_input(self):
        report = assess_quality([])
        assert report["verdict"] == "空数据集"
        assert report["score"] == 0.0

    def test_generator_exposes_assess(self):
        assert DataGenerator().assess_data_quality(["a", "b"])["count"] == 2


class TestDatasetFormats:
    @pytest.fixture
    def records(self):
        return [{"name": "张三", "phone": "13800000001"}, {"name": "李四", "phone": "13900000002"}]

    def test_jsonl_line_count(self, records):
        content, mime, ext = export_records(records, "JSONL")
        assert ext == "jsonl"
        assert len(content.strip().splitlines()) == 2

    def test_alpaca_has_three_keys(self, records):
        import json
        content, _, _ = export_records(records, "Alpaca", instruction="生成用户")
        first = json.loads(content.splitlines()[0])
        assert set(first) == {"instruction", "input", "output"}
        assert first["instruction"] == "生成用户"

    def test_sharegpt_conversation_shape(self, records):
        import json
        content, _, _ = export_records(records, "ShareGPT")
        parsed = json.loads(content)
        assert len(parsed) == 2
        assert parsed[0]["conversations"][0]["from"] == "human"
        assert parsed[0]["conversations"][1]["from"] == "gpt"

    def test_unknown_format_rejected(self, records):
        with pytest.raises(ValueError, match="不支持的导出格式"):
            export_records(records, "XML")

    def test_unicode_preserved(self, records):
        content, _, _ = export_records(records, "JSONL")
        assert "张三" in content


class TestGeneratorIntegration:
    def test_faker_data_with_unique_modifier(self):
        generator = DataGenerator()
        if not generator.faker_available:
            pytest.skip("Faker 未安装")
        out = generator.generate_faker_data(
            "其他信息", "随机UUID", count=5,
            modifiers={"unique": True}, seed=42,
        )
        assert len(out) == 5 and len(set(out)) == 5

    def test_faker_data_with_optional_modifier(self):
        generator = DataGenerator()
        if not generator.faker_available:
            pytest.skip("Faker 未安装")
        out = generator.generate_faker_data(
            "文本内容", "随机单词", count=20,
            modifiers={"optional": {"weight": 0.5, "default": ""}}, seed=7,
        )
        assert len(out) == 20
        assert any(not v for v in out)

    def test_existing_faker_behavior_unchanged(self):
        generator = DataGenerator()
        if not generator.faker_available:
            pytest.skip("Faker 未安装")
        out = generator.generate_faker_data("人物信息", "随机姓名", count=3, seed=1)
        assert len(out) == 3


class TestFieldSchema:
    def test_required_and_primary_key_check(self):
        from qa_toolkit.core.field_schema import field_spec_from_dict, validate_dataset

        specs = [field_spec_from_dict({"name": "id", "primary_key": True}),
                 field_spec_from_dict({"name": "name"})]
        good = [{"id": "1", "name": "a"}, {"id": "2", "name": "b"}]
        assert validate_dataset(good, specs)["passed"] is True

        bad = [{"id": "1", "name": "a"}, {"id": "1", "name": ""}]
        result = validate_dataset(bad, specs)
        assert result["passed"] is False
        assert any("必填" in p for p in result["problems"])
        assert any("重复" in p for p in result["problems"])

    def test_typed_constraints(self):
        from qa_toolkit.core.field_schema import field_spec_from_dict, validate_record

        specs = [
            field_spec_from_dict({"name": "age", "kind": "int", "min_value": 18, "max_value": 65}),
            field_spec_from_dict({"name": "phone", "kind": "phone"}),
            field_spec_from_dict({"name": "status", "kind": "choice", "choices": ("A", "B")}),
        ]
        assert validate_record({"age": "30", "phone": "13800000001", "status": "A"}, specs) == []
        problems = validate_record({"age": "10", "phone": "123", "status": "C"}, specs)
        assert len(problems) == 3

    def test_template_keys(self):
        from qa_toolkit.core.field_schema import FIELD_TEMPLATES

        assert set(FIELD_TEMPLATES) >= {"用户账号", "订单记录", "员工档案"}
        assert all(t["fields"] for t in FIELD_TEMPLATES.values())

    def test_int_rejects_non_finite_values(self):
        from qa_toolkit.core.field_schema import field_spec_from_dict, validate_dataset, validate_record

        specs = [field_spec_from_dict({"name": "age", "kind": "int", "min_value": 18, "max_value": 65})]
        for bad in ("nan", "NaN", float("nan"), "inf", "-inf"):
            problems = validate_record({"age": bad}, specs)
            assert any("age" in p for p in problems), f"expected rejection for {bad!r}, got {problems}"
        result = validate_dataset([{"age": "nan"}], specs)
        assert result["passed"] is False
        assert result["problem_count"] == 1

    def test_unknown_kind_rejected(self):
        from qa_toolkit.core.field_schema import field_spec_from_dict

        with pytest.raises(ValueError, match="不支持的字段类型"):
            field_spec_from_dict({"name": "x", "kind": "eval"})


class TestUiValidRules:
    def test_ui_exposes_every_core_validator(self):
        from qa_toolkit.core.data_quality import _VALIDATORS
        from qa_toolkit.ui.pages.data_generator_page import VALID_RULE_LABELS

        exposed = {rule for rule in VALID_RULE_LABELS.values() if rule}
        assert exposed == set(_VALIDATORS), (
            f"UI 规则与核心不一致：UI 缺 {set(_VALIDATORS) - exposed}，"
            f"UI 多 {exposed - set(_VALIDATORS)}"
        )

    def test_parameterless_and_integer_rules_are_disjoint(self):
        from qa_toolkit.ui.pages.data_generator_page import INT_PARAM_RULES, NO_PARAM_RULES

        assert not (INT_PARAM_RULES & NO_PARAM_RULES)
        assert {"numeric", "nonempty"} <= NO_PARAM_RULES
        assert {"min_length", "max_length"} <= INT_PARAM_RULES

    def test_new_rule_labels_are_translated(self):
        import json

        from qa_toolkit.core.i18n import t

        labels = ["以指定文本结尾", "最长长度", "仅为数字", "非空"]
        # 繁体里部分词与简体同形（如「非空」），不能靠值不等判断，查词条是否登记。
        locales = Path(__file__).resolve().parents[1] / "src/qa_toolkit/config/locales"
        for loc in ("en-US", "zh-TW", "ko-KR"):
            messages = json.loads((locales / f"{loc}.json").read_text(encoding="utf-8"))["messages"]
            for label in labels:
                assert label in messages, f"{label} 未登记到 {loc}"
        for label in labels:
            assert t(label, locale="en") != label, f"{label} 缺少英译"
            assert t(label, locale="ko-KR") != label, f"{label} 缺少韩语译文"


class TestResultRendering:
    def test_multiline_result_renders_one_div_per_line(self):
        """DG-20：Streamlit markdown 会折叠 \\n，必须逐行 div 才能保住换行。"""
        from qa_toolkit.ui.pages.data_generator_page import _result_html

        rendered = _result_html("张三\n李四\n\n王五")
        assert rendered == "<div>张三</div><div>李四</div><div></div><div>王五</div>"

    def test_result_html_escapes_injection(self):
        from qa_toolkit.ui.pages.data_generator_page import _result_html

        rendered = _result_html("<img src=x onerror=alert(1)>")
        assert "<img" not in rendered
        assert "&lt;img" in rendered


def test_choice_accepts_numeric_options():
    """#535: choice 候选项为数字时，数字与字符串形式都应判为合法。"""
    from qa_toolkit.core.field_schema import field_spec_from_dict, validate_record

    specs = [field_spec_from_dict({"name": "level", "kind": "choice", "choices": (1, 2, 3)})]
    for value in (1, 2, 3, "1", "2", "3"):
        assert validate_record({"level": value}, specs) == [], f"应接受 {value!r}"
    assert validate_record({"level": 4}, specs) == ["level: 不在候选项内"]
