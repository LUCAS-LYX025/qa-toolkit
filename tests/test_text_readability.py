import sys
from datetime import datetime
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.utils.text_analysis import (
    analyze_text,
    build_export_payload,
    build_text_report,
)
from qa_toolkit.utils.text_readability import (
    SOCIAL_LIMITS,
    clamp_score,
    count_syllables,
    readability_scores,
    reading_time_tiers,
    social_limit_checks,
)


def test_count_syllables_handles_common_english_words():
    assert count_syllables("") == 0
    assert count_syllables("the") == 1
    assert count_syllables("banana") == 3
    assert count_syllables("make") == 1
    assert count_syllables("table") == 2
    # 只统计 ASCII 元音组：带重音的词按基字母估算，café 在这里得到 1，
    # 与界面上「音节为规则估算、同音异义词无法按上下文判断」的边界说明一致。
    assert count_syllables("café") == 1


def test_count_syllables_truncates_pathological_token():
    long_word = "a" * 5000

    assert count_syllables(long_word) == 1


def test_readability_scores_uses_text_statistics_formulas():
    words = ["the", "quick", "brown", "fox", "jumped", "over", "the", "lazy", "dog"]
    result = readability_scores(words, ["The quick brown fox jumped over the lazy dog."])

    assert result["available"] is True
    assert result["word_count"] == 9
    assert result["avg_words_per_sentence"] == 9.0
    assert 0 <= result["flesch_reading_ease"] <= 100
    assert 0 <= result["flesch_kincaid_grade"] <= 12
    assert 0 <= result["gunning_fog"] <= 19
    assert result["level"] in {"很易读", "较易读", "中等难度", "偏难", "很难"}


def test_readability_scores_falls_back_for_chinese_text():
    result = readability_scores([], ["这是一个中文句子。"])

    assert result["available"] is False
    assert "仅适用于英文" in result["reason"]


def test_readability_scores_clamps_extreme_values():
    assert clamp_score(-40, 0, 100) == 0
    assert clamp_score(150, 0, 100) == 100

    words = ["syllable"] * 40
    result = readability_scores(words, ["One sentence."])

    assert result["flesch_reading_ease"] >= 0
    assert result["flesch_kincaid_grade"] <= 12
    assert result["gunning_fog"] <= 19


def test_reading_time_tiers_keeps_three_speeds():
    tiers = reading_time_tiers(300, 220)

    assert tiers["speaking_wpm"] == 150
    assert tiers["normal_wpm"] == 220
    assert tiers["fast_wpm"] == 400
    assert tiers["speaking_minutes"] == 2.0
    assert tiers["normal_minutes"] == 1.36
    assert tiers["fast_minutes"] == 0.75


def test_social_limit_checks_cover_six_platforms_and_flag_overflow():
    checks = social_limit_checks(300)

    assert len(checks) == len(SOCIAL_LIMITS) == 6
    by_key = {item["key"]: item for item in checks}
    assert by_key["twitter"]["ok"] is False
    assert by_key["twitter"]["remaining"] == 0
    assert by_key["sms"]["ok"] is False
    assert by_key["instagram_caption"]["ok"] is True
    assert by_key["instagram_caption"]["remaining"] == 1900


def test_analyze_text_classifies_japanese_scripts_separately():
    result = analyze_text("こんにちは、世界。カタカナと漢字。")

    assert result["char_types"]["hiragana"] > 0
    assert result["char_types"]["katakana"] > 0
    assert result["char_types"]["cjk_chars"] > 0
    assert result["char_types"]["hiragana"] + result["char_types"]["katakana"] + result["char_types"]["cjk_chars"] <= result["basic"]["total_chars"]
    # 假名不能再被当成拉丁词，否则日文文本会意外拿到英文可读性评分。
    assert result["basic"]["latin_words"] == 0
    assert result["readability"]["available"] is False
    assert result["basic"]["reading_units"] >= result["char_types"]["hiragana"] + result["char_types"]["katakana"]


def test_analyze_text_exposes_readability_and_channel_checks():
    result = analyze_text("The quick brown fox jumped over the lazy dog.")

    assert result["readability"]["available"] is True
    assert result["reading_time_tiers"]["normal_wpm"] == 220
    assert len(result["social_limits"]) == 6


def test_export_payload_and_reports_include_new_sections():
    analysis = analyze_text("The quick brown fox jumped over the lazy dog.")
    payload = build_export_payload(analysis, source_label="示例文本")
    text_report = build_text_report(payload, generated_at=datetime(2026, 12, 6, 9, 0, 0))

    assert payload["readability"]["available"] is True
    assert payload["reading_time_tiers"]["speaking_wpm"] == 150
    assert payload["social_limits"][0]["name"]
    assert "Flesch 易读度" in text_report
    assert "阅读时间分档" in text_report
    assert "渠道字数检查" in text_report


def test_readability_report_uses_friendly_fallback_for_chinese():
    payload = build_export_payload(analyze_text("这是一段中文说明文本。"))

    assert payload["readability"]["available"] is False
    assert "仅适用于英文" in build_text_report(payload)


@pytest.mark.parametrize("weird", ["<script>alert(1)</script>", "=cmd|'/c calc'!A1", "a" * 10000])
def test_readability_pipeline_does_not_raise_on_weird_text(weird):
    result = analyze_text(weird)
    payload = build_export_payload(result)
    report = build_text_report(payload)

    assert isinstance(report, str)
    assert "渠道字数检查" in report
