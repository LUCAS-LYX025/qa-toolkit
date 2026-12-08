"""时间语义层对标回归（dayjs / Joda-Time / date-fns）。

覆盖：相对时间、Period/Duration 区分、严格格式解析、区间语义、
ISO 周历、dayjs 高级格式 token，以及页面接入锁。
"""
from __future__ import annotations

import datetime
import sys
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))

from qa_toolkit.utils import datetime_parity as parity  # noqa: E402
from qa_toolkit.utils.datetime_tools import DateTimeUtils  # noqa: E402

PAGE_SCRIPT = """
import sys; sys.path.insert(0, "src")
from qa_toolkit.ui.pages.time_processor_page import render_time_processor_page
render_time_processor_page()
"""


class TestRelativeTime:
    BASE = datetime.datetime(2026, 1, 1, 9, 0)

    def test_past_and_future_chinese(self):
        assert parity.humanize_relative_time(self.BASE - datetime.timedelta(days=3), self.BASE) == "3 天前"
        assert parity.humanize_relative_time(self.BASE + datetime.timedelta(hours=2), self.BASE) == "2 小时后"

    def test_just_now_threshold(self):
        assert parity.humanize_relative_time(self.BASE + datetime.timedelta(seconds=10), self.BASE) == "刚刚"
        assert parity.humanize_relative_time(self.BASE + datetime.timedelta(seconds=60), self.BASE) == "1 分钟后"

    def test_english_output(self):
        assert parity.humanize_relative_time(self.BASE - datetime.timedelta(hours=3), self.BASE, locale="en") == "3 hours ago"
        assert parity.humanize_relative_time(self.BASE + datetime.timedelta(days=2), self.BASE, locale="en") == "in 2 days"

    def test_approximate_months_and_years(self):
        assert "约" in parity.humanize_relative_time(self.BASE + datetime.timedelta(days=65), self.BASE)
        assert "约" in parity.humanize_relative_time(self.BASE - datetime.timedelta(days=400), self.BASE)

    def test_naive_aware_mismatch_rejected(self):
        aware = datetime.datetime(2026, 1, 1, 9, 0, tzinfo=datetime.timezone.utc)
        with pytest.raises(ValueError, match="同时带时区"):
            parity.humanize_relative_time(aware, self.BASE)

    def test_invalid_locale(self):
        with pytest.raises(ValueError, match="不支持的语言"):
            parity.humanize_relative_time(self.BASE, self.BASE, locale="fr")


class TestPeriod:
    def test_calendar_fields_and_exact_seconds_separated(self):
        period = parity.describe_period(
            datetime.datetime(2025, 1, 31), datetime.datetime(2026, 3, 2, 5, 6, 7))
        assert (period.years, period.months, period.days) == (1, 1, 2)
        assert (period.hours, period.minutes, period.seconds) == (5, 6, 7)
        assert period.exact_seconds > 0
        assert not period.is_negative

    def test_month_end_clamping(self):
        period = parity.describe_period(datetime.date(2024, 1, 31), datetime.date(2024, 2, 29))
        # 1 月 31 日加 1 个月钳制到 2 月 29 日，因此是整 1 个月而不是 29 天。
        assert period.months == 1
        assert period.days == 0

    def test_negative_period(self):
        period = parity.describe_period(datetime.date(2026, 3, 1), datetime.date(2026, 1, 1))
        assert period.is_negative
        assert period.exact_seconds < 0
        assert parity.format_period(period).startswith("负 ")
        assert parity.to_iso_period(period).startswith("-P")

    def test_iso_period_string(self):
        period = parity.describe_period(
            datetime.datetime(2026, 1, 1, 9), datetime.datetime(2026, 1, 2, 10, 30))
        assert parity.to_iso_period(period) == "P1DT1H30M"

    def test_zero_period(self):
        period = parity.describe_period(datetime.date(2026, 1, 1), datetime.date(2026, 1, 1))
        assert parity.to_iso_period(period) == "P0D"


class TestStrictParse:
    def test_valid(self):
        result = parity.parse_strict_datetime("2026-04-06 09:30:00", "%Y-%m-%d %H:%M:%S", timezone_name="Asia/Shanghai")
        assert result["roundtrip_ok"] is True
        assert result["timestamp_seconds"] > 0
        assert result["weekday_zh"] in parity.WEEKDAY_ZH

    def test_rejects_non_padded(self):
        with pytest.raises(ValueError, match="不是严格匹配"):
            parity.parse_strict_datetime("2026-4-6", "%Y-%m-%d")

    def test_rejects_wrong_format(self):
        with pytest.raises(ValueError, match="无法解析"):
            parity.parse_strict_datetime("not-a-date", "%Y-%m-%d")

    def test_bounded_input(self):
        with pytest.raises(ValueError, match="过长"):
            parity.parse_strict_datetime("x" * 1000, "%Y")

    def test_invalid_timezone(self):
        with pytest.raises(ValueError, match="无效的时区"):
            parity.parse_strict_datetime("2026-04-06", "%Y-%m-%d", timezone_name="Bad/Zone")


class TestInterval:
    def test_half_open_default(self):
        assert parity.is_within_interval(datetime.datetime(2026, 1, 1, 10), datetime.datetime(2026, 1, 1, 9), datetime.datetime(2026, 1, 1, 12))
        assert not parity.is_within_interval(datetime.datetime(2026, 1, 1, 12), datetime.datetime(2026, 1, 1, 9), datetime.datetime(2026, 1, 1, 12))

    def test_left_open(self):
        assert not parity.is_within_interval(datetime.datetime(2026, 1, 1, 9), datetime.datetime(2026, 1, 1, 9), datetime.datetime(2026, 1, 1, 12), left_closed=False)

    def test_both_closed(self):
        assert parity.is_within_interval(datetime.datetime(2026, 1, 1, 12), datetime.datetime(2026, 1, 1, 9), datetime.datetime(2026, 1, 1, 12), right_closed=True)

    def test_inverted_interval(self):
        with pytest.raises(ValueError, match="不能晚于"):
            parity.is_within_interval(datetime.date(2026, 1, 1), datetime.date(2026, 1, 2), datetime.date(2026, 1, 1))

    def test_enumerate_inclusive_with_step(self):
        days = parity.enumerate_interval(datetime.date(2026, 1, 1), datetime.date(2026, 1, 5), step_days=2)
        assert days == [datetime.date(2026, 1, 1), datetime.date(2026, 1, 3), datetime.date(2026, 1, 5)]

    def test_enumerate_bounded(self):
        with pytest.raises(ValueError, match="超过单次上限"):
            parity.enumerate_interval(datetime.date(2026, 1, 1), datetime.date(2026, 12, 31))
        with pytest.raises(ValueError, match="大于等于 1"):
            parity.enumerate_interval(datetime.date(2026, 1, 1), datetime.date(2026, 1, 2), step_days=0)

    def test_calendar_vs_exact(self):
        diffs = parity.calendar_differences(
            datetime.datetime(2026, 1, 1, 23, 59), datetime.datetime(2026, 1, 2, 0, 1))
        assert diffs["calendar_days"] == 1
        assert diffs["exact_seconds"] == 120


class TestIsoWeek:
    def test_cross_year_week(self):
        info = parity.iso_week_info(datetime.date(2024, 12, 30))
        assert info["iso_year"] == 2025
        assert info["iso_week"] == 1
        assert info["crosses_year"] is True
        assert info["week_label"] == "2025-W01"

    def test_week_bounds(self):
        info = parity.iso_week_info(datetime.date(2026, 4, 8))
        assert info["monday"] == datetime.date(2026, 4, 6)
        assert info["sunday"] == datetime.date(2026, 4, 12)
        assert not info["crosses_year"]


class TestAdvancedFormat:
    def test_dayjs_tokens(self):
        text = parity.format_advanced(datetime.datetime(2026, 4, 6, 15, 5), "YYYY-MM-DD [Q]Q dddd", locale="en")
        assert text == "2026-04-06 Q2 Monday"

    def test_ordinal_and_literal(self):
        assert parity.format_advanced(datetime.datetime(2026, 4, 6, 9), "Do [日]", locale="en") == "6th 日"

    def test_unix_tokens(self):
        dt = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
        assert parity.format_advanced(dt, "X") == str(int(dt.timestamp()))
        assert parity.format_advanced(dt, "x") == str(int(dt.timestamp() * 1000))

    def test_long_token_first(self):
        assert parity.format_advanced(datetime.datetime(2026, 4, 6), "DDDD") == "周一"
        assert parity.format_advanced(datetime.datetime(2026, 4, 6), "DDD") == "96"

    def test_bounded_pattern(self):
        with pytest.raises(ValueError, match="过长"):
            parity.format_advanced(datetime.date(2026, 1, 1), "Y" * 1000)


class TestFacadeAndPage:
    def test_datetime_utils_facade(self):
        assert DateTimeUtils.humanize_relative_time(
            datetime.datetime(2026, 1, 4), datetime.datetime(2026, 1, 1)) == "3 天后"
        assert DateTimeUtils.format_advanced(datetime.date(2026, 4, 6), "Q") == "2"
        assert "iso_year" in DateTimeUtils.iso_week_info(datetime.date(2026, 4, 6))

    def test_page_exposes_semantics_tab(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string(PAGE_SCRIPT, default_timeout=90)
        app.run()
        assert not app.exception, [e.value for e in app.exception]
        labels = [tab.label for tab in app.tabs]
        assert "语义时间" in labels
        markdown = "\n".join(item.value for item in app.markdown)
        for needle in (
            "相对时间", "日历期与精确时长", "严格格式解析",
            "区间判断与枚举", "ISO 周日历", "高级格式 token",
        ):
            assert needle in markdown, f"页面缺少 {needle}"
