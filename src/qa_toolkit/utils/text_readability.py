"""英文可读性与发布渠道字数检查。

借鉴 DaveChild/Text-Statistics 的可读性评分与 sen-ltd/text-count 的渠道上限，
只做本地、可解释的估算：不引入词表依赖，不做形态学还原，也不把中文套进英文公式。

三条明确边界：
- 可读性公式依赖英文音节与句长，中文/日文文本直接返回 available=False；
- 音节是规则估算，同音异义词（如 read / moped）无法按上下文区分；
- 渠道上限按 Unicode 字符数粗算，X/SMS 对 CJK 实际按更重的权重计费，
  所以这里的「未超限」不代表平台一定接受。
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Sequence

# 与 text-count 对齐的渠道上限；顺序即界面展示顺序。
SOCIAL_LIMITS: Sequence[tuple[str, str, int]] = (
    ("twitter", "X / Twitter 推文", 280),
    ("sms", "短信 SMS", 160),
    ("instagram_bio", "Instagram 简介", 150),
    ("instagram_caption", "Instagram 正文", 2200),
    ("linkedin_post", "LinkedIn 帖子", 3000),
    ("facebook_post", "Facebook 帖子", 63206),
)

READING_SPEAKING_WPM = 150
READING_FAST_WPM = 400
MAX_SYLLABLE_WORD_CHARS = 64

_VOWEL_GROUP_RE = re.compile(r"[aeiouy]+")
_LATIN_ONLY_RE = re.compile(r"[^a-z]")


def clamp_score(value: float, low: float, high: float) -> float:
    """把评分收进可读区间，避免极短文本算出负分或超上限。"""
    return max(low, min(high, value))


def count_syllables(word: str) -> int:
    """估算英文单词音节数。

    规则：小写化 → 只保留 ASCII a-z → 数连续元音组 → 去掉词尾静音 e（-le 除外）。
    带重音字母按基字母估算（café 计 1 个音节），这是刻意的轻量取舍；
    超长 token 截断到 64 字符，避免异常输入放大扫描成本；返回至少 1。
    """
    cleaned = _LATIN_ONLY_RE.sub("", (word or "").lower())[:MAX_SYLLABLE_WORD_CHARS]
    if not cleaned:
        return 0
    if len(cleaned) <= 3:
        return 1
    core = cleaned[:-1] if cleaned.endswith("e") and not cleaned.endswith("le") else cleaned
    return max(1, len(_VOWEL_GROUP_RE.findall(core)))


def readability_scores(latin_words: Sequence[str], sentences: Sequence[str]) -> Dict[str, Any]:
    """按 Text-Statistics 的系数计算三项可读性指标。

    只有英文词数 >= 2 且句数 >= 1 才给分；中文为主时明确不可用，
    避免把「每个汉字算一个词」的口径硬塞进英文公式得出误导性结论。
    """
    word_count = len(latin_words)
    sentence_count = len(sentences)
    if word_count < 2 or sentence_count < 1:
        return {
            "available": False,
            "reason": "英文词不足 2 个或没有句子；可读性评分仅适用于英文文本。",
            "word_count": word_count,
            "sentence_count": sentence_count,
        }

    syllable_counts = [count_syllables(word) for word in latin_words]
    total_syllables = sum(syllable_counts)
    words_per_sentence = word_count / sentence_count
    syllables_per_word = total_syllables / word_count
    complex_words = sum(1 for count in syllable_counts if count >= 3)

    ease = 206.835 - 1.015 * words_per_sentence - 84.6 * syllables_per_word
    grade = 0.39 * words_per_sentence + 11.8 * syllables_per_word - 15.59
    fog = 0.4 * (words_per_sentence + (complex_words / word_count) * 100)

    if ease >= 80:
        level = "很易读"
    elif ease >= 60:
        level = "较易读"
    elif ease >= 40:
        level = "中等难度"
    elif ease >= 30:
        level = "偏难"
    else:
        level = "很难"

    return {
        "available": True,
        "reason": "",
        "word_count": word_count,
        "sentence_count": sentence_count,
        "total_syllables": total_syllables,
        "avg_words_per_sentence": round(words_per_sentence, 2),
        "avg_syllables_per_word": round(syllables_per_word, 2),
        "complex_words": complex_words,
        "flesch_reading_ease": round(clamp_score(ease, 0, 100), 1),
        "flesch_kincaid_grade": round(clamp_score(grade, 0, 12), 1),
        "gunning_fog": round(clamp_score(fog, 0, 19), 1),
        "level": level,
    }


def reading_time_tiers(reading_units: int, normal_wpm: int) -> Dict[str, Any]:
    """同一文本的三档耗时：朗读、常规阅读、快速浏览。"""
    speed = normal_wpm if normal_wpm > 0 else 220
    return {
        "speaking_wpm": READING_SPEAKING_WPM,
        "normal_wpm": speed,
        "fast_wpm": READING_FAST_WPM,
        "speaking_minutes": round(reading_units / READING_SPEAKING_WPM, 2) if reading_units else 0.0,
        "normal_minutes": round(reading_units / speed, 2) if reading_units else 0.0,
        "fast_minutes": round(reading_units / READING_FAST_WPM, 2) if reading_units else 0.0,
    }


def social_limit_checks(total_chars: int) -> List[Dict[str, Any]]:
    """按字符数给出六个渠道的余量与是否超限。"""
    checks: List[Dict[str, Any]] = []
    for key, name, maximum in SOCIAL_LIMITS:
        checks.append(
            {
                "key": key,
                "name": name,
                "current": total_chars,
                "max": maximum,
                "remaining": max(0, maximum - total_chars),
                "ok": total_chars <= maximum,
            }
        )
    return checks
