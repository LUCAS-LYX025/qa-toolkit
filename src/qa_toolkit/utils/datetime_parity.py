"""时间语义层：对标 dayjs / Joda-Time / date-fns 的可借鉴能力。

现有 ``DateTimeUtils`` 负责“算得对”（时间戳、工作日、SLA、Cron、时区），
本模块补的是三个库最有辨识度的“表达得清楚”那一层：

- dayjs ``relativeTime`` / date-fns ``formatDistance`` → ``humanize_relative_time``
- Joda-Time ``Period`` 与 ``Duration`` 之分 → ``describe_period`` / ``format_period``
- dayjs ``customParseFormat`` 严格模式 → ``parse_strict_datetime``
- date-fns ``isWithinInterval`` / ``eachDayOfInterval`` / ``differenceInCalendar*``
  → ``is_within_interval`` / ``enumerate_interval`` / ``calendar_differences``
- Joda-Time ISO8601 日历 / dayjs ``weekOfYear`` → ``iso_week_info``
- dayjs ``advancedFormat`` → ``format_advanced``

设计约束（与项目其它对标模块一致）：

1. 零新依赖，只用标准库 + 已有的 pytz。
2. 有界：所有循环与用户输入都有上限，避免恶意输入拖垮页面。
3. 不用 ``eval``，不把用户字符串编译成正则——``format_advanced`` 用逐字符扫描。
4. 纯函数，结果可序列化，便于 Streamlit 页面与回归测试共用。
"""

from __future__ import annotations

import calendar
import datetime
import math
from dataclasses import dataclass

import pytz

# 输入与迭代上限
MAX_INPUT_CHARS = 200
MAX_ENUM_ITEMS = 100
MAX_RELATIVE_YEARS = 100_000

WEEKDAY_ZH = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
WEEKDAY_EN = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def _as_datetime(value: datetime.date | datetime.datetime) -> datetime.datetime:
    """把 date / datetime 统一成 datetime；date 取当天零点。"""
    if isinstance(value, datetime.datetime):
        return value
    if isinstance(value, datetime.date):
        return datetime.datetime.combine(value, datetime.time.min)
    raise ValueError(f"需要 date 或 datetime，收到 {type(value).__name__}")


def _ensure_same_naive(a: datetime.datetime, b: datetime.datetime) -> None:
    """naive 与 aware 混算会抛 TypeError，这里提前给出可操作的中文错误。"""
    if (a.tzinfo is None) != (b.tzinfo is None):
        raise ValueError(
            "两个时间必须同时带时区或同时不带时区；"
            "带时区的时间请用 astimezone 统一后再比较"
        )


def _add_months_clamped(source: datetime.datetime, months: int) -> datetime.datetime:
    """按月偏移并钳制到目标月最后一天（闰年 2 月 29 日 → 2 月 28 日）。"""
    total = source.month - 1 + months
    year = source.year + total // 12
    month = total % 12 + 1
    if not 1 <= year <= 9999:
        raise ValueError(f"月份偏移超出可表示日期范围（{source} {months:+d} 个月）")
    last_day = calendar.monthrange(year, month)[1]
    return source.replace(year=year, month=month, day=min(source.day, last_day))


# ---------------------------------------------------------------------------
# 1. 相对时间（dayjs relativeTime / date-fns formatDistance）
# ---------------------------------------------------------------------------

def humanize_relative_time(
    target: datetime.date | datetime.datetime,
    base: datetime.date | datetime.datetime | None = None,
    *,
    locale: str = "zh",
) -> str:
    """把两个时间的差说成人话：“3 天前”“in 2 hours”。

    ``base`` 省略时以当前时刻为基准；带时区的 ``target`` 会用同一时区取当前时刻，
    避免“本地时钟 vs 目标时区”的静默错位。月份按 30 天近似，结果里会带“约”。
    """
    if locale not in {"zh", "en"}:
        raise ValueError(f"不支持的语言 {locale!r}，仅支持 zh / en")

    target_dt = _as_datetime(target)
    if base is None:
        base_dt = datetime.datetime.now(tz=target_dt.tzinfo) if target_dt.tzinfo else datetime.datetime.now()
    else:
        base_dt = _as_datetime(base)
    _ensure_same_naive(target_dt, base_dt)

    seconds = (target_dt - base_dt).total_seconds()
    if not math.isfinite(seconds):
        raise ValueError("时间差必须是有限数值")
    if abs(seconds) > MAX_RELATIVE_YEARS * 365 * 86400:
        raise ValueError("时间差超出可表达范围")

    past = seconds < 0
    magnitude = abs(seconds)

    # date-fns formatDistance 的阈值：45 秒内说“刚刚”，其余就近取整。
    if magnitude < 45:
        return "刚刚" if locale == "zh" else "just now"

    if magnitude < 90:
        value, unit_zh, unit_en, approx = 1, "分钟", "minute", False
    elif magnitude < 90 * 60:
        value = max(1, int(round(magnitude / 60)))
        unit_zh, unit_en, approx = "分钟", "minute", False
    elif magnitude < 22 * 3600:
        value = max(1, int(round(magnitude / 3600)))
        unit_zh, unit_en, approx = "小时", "hour", False
    elif magnitude < 35 * 86400:
        value = max(1, int(round(magnitude / 86400)))
        unit_zh, unit_en, approx = "天", "day", False
    elif magnitude < 365 * 86400:
        value = max(1, int(round(magnitude / (30 * 86400))))
        unit_zh, unit_en, approx = "个月", "month", True
    else:
        value = max(1, int(round(magnitude / (365 * 86400))))
        unit_zh, unit_en, approx = "年", "year", True

    if locale == "zh":
        prefix = "约 " if approx else ""
        return f"{prefix}{value} {unit_zh}{'前' if past else '后'}"
    prefix = "about " if approx else ""
    unit = unit_en if value == 1 else f"{unit_en}s"
    return f"{prefix}{value} {unit} ago" if past else f"in {prefix}{value} {unit}"


# ---------------------------------------------------------------------------
# 2. 日历期与精确时长（Joda-Time Period vs Duration）
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PeriodBreakdown:
    """日历期分解：字段是绝对值，``signed`` 单独表示方向。"""

    years: int
    months: int
    days: int
    hours: int
    minutes: int
    seconds: int
    exact_seconds: float
    signed: int

    @property
    def is_negative(self) -> bool:
        return self.signed < 0


def describe_period(
    start: datetime.date | datetime.datetime,
    end: datetime.date | datetime.datetime,
) -> PeriodBreakdown:
    """把区间拆成“年/月/日/时/分/秒”的日历期，同时给出精确秒数。

    Joda-Time 把 ``Period``（日历字段，1 个月长短不固定）与 ``Duration``
    （精确毫秒）分开，本函数一次给出两种口径，避免“30 天 = 1 个月”的误用。
    月偏移按目标月最后一天钳制，2 月 29 日加一年落在 2 月 28 日。
    """
    start_dt = _as_datetime(start)
    end_dt = _as_datetime(end)
    _ensure_same_naive(start_dt, end_dt)

    signed = 1 if end_dt >= start_dt else -1
    lo, hi = (start_dt, end_dt) if signed == 1 else (end_dt, start_dt)
    exact_seconds = (end_dt - start_dt).total_seconds()

    years = hi.year - lo.year
    anchor = _add_months_clamped(lo, years * 12)
    if anchor > hi:
        years -= 1
        anchor = _add_months_clamped(lo, years * 12)

    months = 0
    while months < 12:
        candidate = _add_months_clamped(anchor, 1)
        if candidate > hi:
            break
        anchor = candidate
        months += 1

    remainder = hi - anchor
    days = remainder.days
    hours, seconds_in_day = divmod(remainder.seconds, 3600)
    minutes, seconds = divmod(seconds_in_day, 60)

    return PeriodBreakdown(
        years=years, months=months, days=days,
        hours=hours, minutes=minutes, seconds=seconds,
        exact_seconds=exact_seconds, signed=signed,
    )


def format_period(period: PeriodBreakdown, *, locale: str = "zh") -> str:
    """把日历期说成人话，例如 ``2 年 3 个月 4 天``。"""
    if locale not in {"zh", "en"}:
        raise ValueError(f"不支持的语言 {locale!r}，仅支持 zh / en")
    labels = (
        ("年", "year"), ("个月", "month"), ("天", "day"),
        ("小时", "hour"), ("分钟", "minute"), ("秒", "second"),
    )
    values = (
        period.years, period.months, period.days,
        period.hours, period.minutes, period.seconds,
    )
    parts = []
    for value, (zh, en) in zip(values, labels):
        if not value:
            continue
        if locale == "zh":
            parts.append(f"{value} {zh}")
        else:
            parts.append(f"{value} {en}{'' if value == 1 else 's'}")
    body = " ".join(parts) if parts else ("0 秒" if locale == "zh" else "0 seconds")
    if not period.is_negative:
        return body
    return f"负 {body}" if locale == "zh" else f"-{body}"


def to_iso_period(period: PeriodBreakdown) -> str:
    """输出 ISO-8601 周期串（Joda-Time ``Period.toString`` 风格）。

    精确秒数与日历字段分开表达：本串只描述日历期，精确的 ``Duration``
    请用 ``period.exact_seconds`` 读取。
    """
    chunks = ["P"]
    for value, suffix in (
        (period.years, "Y"), (period.months, "M"), (period.days, "D"),
    ):
        if value:
            chunks.append(f"{value}{suffix}")
    time_chunks = []
    for value, suffix in (
        (period.hours, "H"), (period.minutes, "M"), (period.seconds, "S"),
    ):
        if value:
            time_chunks.append(f"{value}{suffix}")
    if time_chunks:
        chunks.append("T" + "".join(time_chunks))
    if len(chunks) == 1:
        return "P0D"
    text = "".join(chunks)
    return f"-{text}" if period.is_negative else text


# ---------------------------------------------------------------------------
# 3. 严格格式解析（dayjs customParseFormat / Joda-Time 严格解析）
# ---------------------------------------------------------------------------

def parse_strict_datetime(
    text: str,
    fmt: str,
    *,
    timezone_name: str | None = None,
) -> dict:
    """按指定 ``strptime`` 格式严格解析，并做格式化往返校验。

    普通 ``strptime`` 会接受非补零写法（``%Y-%m-%d`` 吃下 ``2026-4-6``），
    这里要求 ``parsed.strftime(fmt) == 原文本``，与 dayjs customParseFormat
    的严格模式一致；失败时给出可操作的中文错误，而不是静默猜一个日期。
    """
    raw = str(text or "").strip()
    pattern = str(fmt or "").strip()
    if not raw:
        raise ValueError("请输入待解析的时间文本")
    if not pattern:
        raise ValueError("请输入解析格式，例如 %Y-%m-%d %H:%M:%S")
    if len(raw) > MAX_INPUT_CHARS or len(pattern) > MAX_INPUT_CHARS:
        raise ValueError(f"输入或格式过长，单次上限 {MAX_INPUT_CHARS} 字符")

    try:
        parsed = datetime.datetime.strptime(raw, pattern)
    except ValueError as exc:
        raise ValueError(
            f"按格式 {pattern!r} 无法解析 {raw!r}: {exc}。"
            "格式用 strptime 写法，例如 %Y-%m-%d %H:%M:%S。"
        ) from exc

    if parsed.strftime(pattern) != raw:
        raise ValueError(
            f"格式 {pattern!r} 与 {raw!r} 不是严格匹配（例如少写了补零）。"
            "严格模式要求文本与格式化结果逐字一致；如需宽松解析请用“时间戳转换”页。"
        )

    if timezone_name:
        try:
            zone = pytz.timezone(timezone_name)
        except Exception as exc:
            raise ValueError(f"无效的时区 {timezone_name!r}: {exc}") from exc
        try:
            parsed = zone.localize(parsed, is_dst=None)
        except pytz.NonExistentTimeError as exc:
            raise ValueError(f"该本地时间在 {timezone_name} 不存在（夏令时切换）: {exc}") from exc
        except pytz.AmbiguousTimeError as exc:
            raise ValueError(f"该本地时间在 {timezone_name} 有歧义（夏令时回拨）: {exc}") from exc

    timestamp = parsed.timestamp()
    return {
        "raw": raw,
        "format": pattern,
        "datetime": parsed,
        "display": parsed.strftime("%Y-%m-%d %H:%M:%S %Z%z").strip(),
        "isoformat": parsed.isoformat(),
        "timestamp_seconds": int(timestamp),
        "timestamp_milliseconds": int(timestamp * 1000),
        "weekday": parsed.strftime("%A"),
        "weekday_zh": WEEKDAY_ZH[parsed.weekday()],
        "roundtrip_ok": True,
    }


# ---------------------------------------------------------------------------
# 4. 区间工具（date-fns isWithinInterval / eachDayOfInterval / differenceInCalendar*）
# ---------------------------------------------------------------------------

def is_within_interval(
    value: datetime.date | datetime.datetime,
    start: datetime.date | datetime.datetime,
    end: datetime.date | datetime.datetime,
    *,
    left_closed: bool = True,
    right_closed: bool = False,
) -> bool:
    """判断时间点是否落在区间内，默认是左闭右开 ``[start, end)``。

    左闭右开让相邻区间不重叠（``[9:00,12:00)`` 与 ``[12:00,18:00)``），
    这是 date-fns / Joda-Time ``Interval`` 的通用约定。
    """
    value_dt = _as_datetime(value)
    start_dt = _as_datetime(start)
    end_dt = _as_datetime(end)
    if start_dt.tzinfo is not None or end_dt.tzinfo is not None or value_dt.tzinfo is not None:
        _ensure_same_naive(start_dt, end_dt)
        _ensure_same_naive(start_dt, value_dt)
    if start_dt > end_dt:
        raise ValueError("区间起点不能晚于终点")
    if value_dt < start_dt or value_dt > end_dt:
        return False
    if value_dt == start_dt and not left_closed:
        return False
    if value_dt == end_dt and not right_closed:
        return False
    return True


def enumerate_interval(
    start: datetime.date | datetime.datetime,
    end: datetime.date | datetime.datetime,
    *,
    step_days: int = 1,
    max_items: int = MAX_ENUM_ITEMS,
) -> list:
    """枚举区间内的日期（含首尾），类似 date-fns ``eachDayOfInterval``。

    有界：``step_days`` 至少为 1，结果条数不超过 ``max_items``，
    否则抛错而不是生成几十万行拖垮页面。
    """
    if not isinstance(step_days, int) or isinstance(step_days, bool) or step_days < 1:
        raise ValueError("步长必须是大于等于 1 的整数天")
    if not isinstance(max_items, int) or isinstance(max_items, bool) or max_items < 1:
        raise ValueError("结果上限必须是正整数")
    start_dt = _as_datetime(start)
    end_dt = _as_datetime(end)
    _ensure_same_naive(start_dt, end_dt)
    if start_dt > end_dt:
        raise ValueError("区间起点不能晚于终点")
    span_days = (end_dt.date() - start_dt.date()).days
    count = span_days // step_days + 1
    if count > max_items:
        raise ValueError(
            f"区间共 {count} 天，超过单次上限 {max_items} 天；请缩小范围或增大步长"
        )
    keep_datetime = isinstance(start, datetime.datetime) or isinstance(end, datetime.datetime)
    if keep_datetime:
        return [start_dt + datetime.timedelta(days=index * step_days) for index in range(count)]
    return [start_dt.date() + datetime.timedelta(days=index * step_days) for index in range(count)]


def calendar_differences(
    start: datetime.date | datetime.datetime,
    end: datetime.date | datetime.datetime,
) -> dict:
    """按日历边界给出多口径差值，对应 date-fns ``differenceInCalendar*``。

    ``calendar_days`` 只数跨过的日期边界，不看时分秒——即
    ``23:59 → 次日 00:01`` 也是 1 个日历日，但精确秒数只有 2 分钟。
    """
    start_dt = _as_datetime(start)
    end_dt = _as_datetime(end)
    _ensure_same_naive(start_dt, end_dt)
    period = describe_period(start_dt, end_dt)
    signed = 1 if end_dt >= start_dt else -1
    calendar_days = ((end_dt.date() - start_dt.date()).days) * signed
    return {
        "calendar_days": calendar_days,
        "calendar_weeks": math.trunc(calendar_days / 7),
        "calendar_months": signed * (period.years * 12 + period.months),
        "calendar_years": signed * period.years,
        "exact_seconds": period.exact_seconds,
        "signed": signed,
    }


# ---------------------------------------------------------------------------
# 5. ISO 周日历（Joda-Time ISO8601 / dayjs weekOfYear）
# ---------------------------------------------------------------------------

def iso_week_info(value: datetime.date | datetime.datetime) -> dict:
    """返回 ISO 周历年、周序号、周几与周一/周日，解决跨年周归属问题。

    例如 2024-12-30 属于 2025 年第 1 周——``strftime('%Y')`` 会给 2024，
    ISO 周历年却是 2025，做按周统计时这两种口径不能混用。
    """
    value_dt = _as_datetime(value)
    iso = value_dt.isocalendar()
    monday = value_dt.date() - datetime.timedelta(days=iso.weekday - 1)
    sunday = monday + datetime.timedelta(days=6)
    return {
        "date": value_dt.date(),
        "iso_year": iso.year,
        "iso_week": iso.week,
        "iso_weekday": iso.weekday,
        "weekday_zh": WEEKDAY_ZH[iso.weekday - 1],
        "monday": monday,
        "sunday": sunday,
        "week_label": f"{iso.year}-W{iso.week:02d}",
        "crosses_year": iso.year != value_dt.year,
    }


# ---------------------------------------------------------------------------
# 6. 高级格式 token（dayjs advancedFormat）
# ---------------------------------------------------------------------------

def _ordinal(day: int, *, locale: str) -> str:
    if locale == "zh":
        return f"{day}日"
    if 10 <= day % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def format_advanced(
    value: datetime.date | datetime.datetime,
    pattern: str,
    *,
    locale: str = "zh",
) -> str:
    """按 dayjs 风格 token 格式化，方括号 ``[]`` 内按字面量输出。

    支持的 token：``YYYY YY MM M DD D Do DDD DDDD/dddd ddd HH H hh mm ss SSS
    Q A a X x W WW GGGG gggg d``。其中 ``DDD`` 是年内第几天、``dddd/DDDD``
    是星期全称、``d`` 是 ISO 周几（1=周一）。用逐字符扫描实现，不把用户模式串
    编译成正则，因此不存在灾难性回溯风险。
    """
    if locale not in {"zh", "en"}:
        raise ValueError(f"不支持的语言 {locale!r}，仅支持 zh / en")
    pattern = str(pattern or "")
    if len(pattern) > MAX_INPUT_CHARS:
        raise ValueError(f"格式串过长，单次上限 {MAX_INPUT_CHARS} 字符")

    value_dt = _as_datetime(value)
    iso = value_dt.isocalendar()
    quarter = (value_dt.month - 1) // 3 + 1
    is_pm = value_dt.hour >= 12
    hour12 = value_dt.hour % 12 or 12
    if locale == "zh":
        marker_a, marker_lower = ("下午", "下午") if is_pm else ("上午", "上午")
    else:
        marker_a, marker_lower = ("PM", "pm") if is_pm else ("AM", "am")

    tokens = {
        "YYYY": f"{value_dt.year:04d}",
        "YY": f"{value_dt.year % 100:02d}",
        "MM": f"{value_dt.month:02d}",
        "M": str(value_dt.month),
        "DDDD": WEEKDAY_ZH[value_dt.weekday()] if locale == "zh" else WEEKDAY_EN[value_dt.isoweekday() % 7],
        "dddd": WEEKDAY_ZH[value_dt.weekday()] if locale == "zh" else WEEKDAY_EN[value_dt.isoweekday() % 7],
        "ddd": WEEKDAY_ZH[value_dt.weekday()] if locale == "zh" else WEEKDAY_EN[value_dt.isoweekday() % 7][:3],
        "DDD": str(value_dt.timetuple().tm_yday),
        "DD": f"{value_dt.day:02d}",
        "D": str(value_dt.day),
        "Do": _ordinal(value_dt.day, locale=locale),
        "HH": f"{value_dt.hour:02d}",
        "H": str(value_dt.hour),
        "hh": f"{hour12:02d}",
        "h": str(hour12),
        "mm": f"{value_dt.minute:02d}",
        "m": str(value_dt.minute),
        "ss": f"{value_dt.second:02d}",
        "s": str(value_dt.second),
        "SSS": f"{value_dt.microsecond // 1000:03d}",
        "Q": str(quarter),
        "A": marker_a,
        "a": marker_lower,
        "X": str(int(value_dt.timestamp())),
        "x": str(int(value_dt.timestamp() * 1000)),
        "WW": f"{iso.week:02d}",
        "W": str(iso.week),
        "GGGG": f"{iso.year:04d}",
        "gggg": f"{iso.year:04d}",
        "d": str(iso.weekday),
    }
    # 长 token 优先，避免 DD 被 D 抢先匹配。
    ordered = sorted(tokens, key=len, reverse=True)
    output = []
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if char == "[":
            end = pattern.find("]", index + 1)
            if end == -1:
                output.append(char)
                index += 1
                continue
            output.append(pattern[index + 1:end])
            index = end + 1
            continue
        matched = next((token for token in ordered if pattern.startswith(token, index)), None)
        if matched:
            output.append(tokens[matched])
            index += len(matched)
        else:
            output.append(char)
            index += 1
    return "".join(output)
