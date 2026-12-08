"""性能语义层：把 k6 / Locust / JMeter 的好用之处落在本地可审计的纯函数里。

取舍：
- 只做确定性的本地计算与文本解析，不新增依赖、不发网络请求、不启动压测；
- 所有输入都有长度、条数与数值上限，避免粘贴大段配置时卡住页面；
- 阈值表达式用手写 token 扫描，不编译用户正则、不用 eval，避免 ReDoS 与代码注入；
- 结果只做「可判定」的解读：能不能给出 Pass/Fail、缺口在哪，不替代真实压测引擎。
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

MAX_STAGES = 32
MAX_THRESHOLDS = 24
MAX_EXPRESSION_CHARS = 120
MAX_DURATION_SECONDS = 86_400.0
MAX_USERS = 100_000
MAX_SAMPLES = 100_000

# k6 风格阈值里可用的指标：既有 summary 字段 + 派生字段。
_THRESHOLD_METRICS: Dict[str, str] = {
    "p50": "p50_ms",
    "p90": "p90_ms",
    "p95": "p95_ms",
    "p99": "p99_ms",
    "avg": "avg_ms",
    "max": "max_ms",
    "error_rate": "error_rate_pct",
    "success_rate": "success_rate",
    "rps": "throughput_rps",
    "wall_rps": "wall_throughput_rps",
}

_METRIC_LABELS: Dict[str, str] = {
    "p50_ms": "P50 耗时(ms)",
    "p90_ms": "P90 耗时(ms)",
    "p95_ms": "P95 耗时(ms)",
    "p99_ms": "P99 耗时(ms)",
    "avg_ms": "平均耗时(ms)",
    "max_ms": "最大耗时(ms)",
    "error_rate_pct": "错误率(%)",
    "success_rate": "成功率(%)",
    "throughput_rps": "吞吐量(RPS)",
    "wall_throughput_rps": "墙钟 RPS",
}

_DURATION_UNITS: Dict[str, float] = {
    "": 1.0,
    "s": 1.0,
    "sec": 1.0,
    "secs": 1.0,
    "second": 1.0,
    "seconds": 1.0,
    "m": 60.0,
    "min": 60.0,
    "mins": 60.0,
    "minute": 60.0,
    "minutes": 60.0,
}


def _strict_number(text: str) -> Optional[float]:
    """把「-12.5」这类纯数字串转成 float；任何多余字符都返回 None。

    手写字符扫描而不是正则：用户输入直接进正则容易被构造成指数级回溯，
    这里每个字符只消费一次，长度上限由调用方保证。
    """
    compact = "".join(str(text).split())
    if not compact:
        return None
    index = 1 if compact[0] in "+-" else 0
    if index >= len(compact):
        return None
    digits = 0
    seen_dot = False
    while index < len(compact):
        char = compact[index]
        if "0" <= char <= "9":
            digits += 1
        elif char == "." and not seen_dot:
            seen_dot = True
        else:
            return None
        index += 1
    if not digits:
        return None
    return float(compact)


def _split_number_unit(text: str) -> Tuple[Optional[float], str]:
    """把「1.5min」拆成 (1.5, \"min\")，数字部分不合法时返回 (None, \"\")。"""
    compact = "".join(str(text).split()).lower()
    index = 0
    seen_dot = False
    while index < len(compact):
        char = compact[index]
        if "0" <= char <= "9":
            index += 1
        elif char == "." and not seen_dot:
            seen_dot = True
            index += 1
        else:
            break
    number_text, unit = compact[:index], compact[index:]
    number = _strict_number(number_text)
    if number is None:
        return None, ""
    return number, unit


def _bounded_number(value: Any, name: str, minimum: float, maximum: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} 必须是数字") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} 必须是有限数字")
    if number < minimum or number > maximum:
        raise ValueError(f"{name} 需在 {minimum:g} ~ {maximum:g} 之间")
    return number


def _duration_seconds(value: Any, default: float = 0.0) -> float:
    """解析 k6 风格时长：30s / 1m / 90（默认按秒）。"""
    if value is None or str(value).strip() == "":
        return default
    number, unit = _split_number_unit(value)
    if number is None or unit not in _DURATION_UNITS:
        raise ValueError(f"时长「{value}」无法解析，请用 30s / 1m 这样的写法")
    seconds = number * _DURATION_UNITS[unit]
    return _bounded_number(seconds, "时长", 0.0, MAX_DURATION_SECONDS)


def parse_load_stages(text: str) -> List[Dict[str, Any]]:
    """解析 k6 stages 风格的多段负载曲线。

    每行「时长 目标VU」，例如 `30s 10` / `1m 10` / `20s 0`。
    空行与 `#` 注释忽略；上限 32 段，防止粘贴大段配置。
    """
    raw = str(text or "")
    if len(raw) > 20_000:
        raise ValueError(f"负载曲线输入超过 20,000 字符上限")
    stages: List[Dict[str, Any]] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        # 逗号与冒号都当分隔符，兼容「30s,10」「30s：10」这类手写习惯。
        for separator in (",", "，", ":", "："):
            stripped = stripped.replace(separator, " ")
        tokens = stripped.split()
        if len(tokens) > 2:
            raise ValueError(f"无法解析负载阶段「{line.strip()}」，请用「30s 10」这样的写法")
        duration_text, users_text = ("0", tokens[0]) if len(tokens) == 1 else (tokens[0], tokens[1])
        duration_number, duration_unit = _split_number_unit(duration_text)
        if (
            duration_number is None
            or duration_unit not in _DURATION_UNITS
            or not users_text.isascii()
            or not users_text.isdigit()
        ):
            raise ValueError(f"无法解析负载阶段「{line.strip()}」，请用「30s 10」这样的写法")
        duration = _duration_seconds(duration_text, 0.0)
        users = int(users_text)
        if users < 0 or users > MAX_USERS:
            raise ValueError(f"VU 需在 0 ~ {MAX_USERS} 之间")
        stages.append({"duration_seconds": duration, "target_users": users})
        if len(stages) > MAX_STAGES:
            raise ValueError(f"负载阶段最多 {MAX_STAGES} 段")
    if not stages:
        raise ValueError("至少需要一段负载阶段，例如「30s 10」")
    return stages


def plan_load_stages(
    stages: Sequence[Mapping[str, Any]],
    *,
    initial_users: int = 0,
    per_user_rps: float = 1.0,
) -> Dict[str, Any]:
    """把多段负载计划展开成逐段明细与总量预估（Locust 的 load shape 视角）。

    线性爬坡段按梯形积分估算请求数：峰值 VU 与平均 VU 分开给出，
    避免把「爬坡峰值」误当成「全程并发」。
    """
    items = list(stages)
    if not items:
        raise ValueError("至少需要一段负载阶段")
    if len(items) > MAX_STAGES:
        raise ValueError(f"负载阶段最多 {MAX_STAGES} 段")
    start_users = int(_bounded_number(initial_users, "初始 VU", 0, MAX_USERS))
    rate = _bounded_number(per_user_rps, "单 VU RPS", 0.0, 1_000.0)

    rows: List[Dict[str, Any]] = []
    cursor = start_users
    total_seconds = 0.0
    total_requests = 0.0
    for index, stage in enumerate(items, start=1):
        duration = _duration_seconds(stage.get("duration_seconds"), 0.0)
        target = int(_bounded_number(stage.get("target_users", 0), "目标 VU", 0, MAX_USERS))
        if duration <= 0:
            raise ValueError(f"第 {index} 段时长必须大于 0")
        segment_requests = (cursor + target) / 2.0 * duration * rate
        rows.append(
            {
                "阶段": index,
                "起始(s)": round(total_seconds, 2),
                "结束(s)": round(total_seconds + duration, 2),
                "时长(s)": round(duration, 2),
                "起始VU": cursor,
                "目标VU": target,
                "平均VU": round((cursor + target) / 2.0, 2),
                "预估请求": int(round(segment_requests)),
            }
        )
        total_seconds += duration
        total_requests += segment_requests
        cursor = target
    if total_seconds > MAX_DURATION_SECONDS:
        raise ValueError(f"总时长不能超过 {MAX_DURATION_SECONDS:,.0f} 秒")

    peak_users = max([start_users] + [int(row["目标VU"]) for row in rows])
    return {
        "stages": rows,
        "总时长秒": round(total_seconds, 2),
        "峰值VU": peak_users,
        "结束VU": cursor,
        "预估总请求": int(round(total_requests)),
        "单VU_RPS": rate,
        "说明": (
            "爬坡段按线性梯形积分估算请求数；这是容量规划值，不是实测结果。"
            "真实吞吐受响应时间、思考时间与服务端瓶颈影响。"
        ),
    }


def compare_load_shapes(left: Sequence[Mapping[str, Any]], right: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """并列两个负载计划（如 k6 stages 与 Locust load shape），给出差异而不判优劣。"""
    a = plan_load_stages(left)
    b = plan_load_stages(right)
    rows: List[Dict[str, Any]] = []
    for index in range(max(len(a["stages"]), len(b["stages"]))):
        first = a["stages"][index] if index < len(a["stages"]) else None
        second = b["stages"][index] if index < len(b["stages"]) else None
        rows.append(
            {
                "阶段": index + 1,
                "方案A目标VU": first["目标VU"] if first else "—",
                "方案B目标VU": second["目标VU"] if second else "—",
                "方案A时长(s)": first["时长(s)"] if first else "—",
                "方案B时长(s)": second["时长(s)"] if second else "—",
            }
        )
    return {
        "rows": rows,
        "left": a,
        "right": b,
        "same_total": math.isclose(a["总时长秒"], b["总时长秒"], abs_tol=0.01),
        "same_peak": a["峰值VU"] == b["峰值VU"],
    }


def normalize_summary(summary: Mapping[str, Any]) -> Dict[str, Any]:
    """把工具既有 summary 归一为阈值可用的指标字典，派生错误率与分位。"""
    if not isinstance(summary, Mapping):
        raise ValueError("汇总数据必须是键值结构")
    total = int(_bounded_number(summary.get("total_requests", 0), "总请求数", 0, MAX_SAMPLES))
    failed = int(_bounded_number(summary.get("failed_requests", 0), "失败数", 0, MAX_SAMPLES))
    if failed > total:
        raise ValueError("失败数不能大于总请求数")
    success_rate = float(summary.get("success_rate", 0.0) or 0.0)
    if total and not success_rate:
        success_rate = (total - failed) / total * 100.0

    values: Dict[str, Any] = {
        "error_rate_pct": (failed / total * 100.0) if total else 0.0,
        "success_rate": _bounded_number(success_rate, "成功率", 0.0, 100.0),
        "avg_ms": float(summary.get("avg_ms", 0.0) or 0.0),
        "max_ms": float(summary.get("max_ms", 0.0) or 0.0),
        "throughput_rps": float(summary.get("throughput_rps", 0.0) or 0.0),
        "wall_throughput_rps": float(summary.get("wall_throughput_rps", 0.0) or 0.0),
        "total_requests": total,
        "failed_requests": failed,
    }
    for name, key in _THRESHOLD_METRICS.items():
        if name.startswith("p") and name[1:].isdigit():
            values[key] = float(summary.get(key, 0.0) or 0.0)
    return values


def parse_threshold(text: str) -> Dict[str, Any]:
    """解析 k6 风格单条阈值，例如 `p95 < 500`、`error_rate < 1%`。

    用固定正则白名单限死指标与运算符，绝不 eval 用户输入；百分号只影响错误率。
    """
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("阈值表达式不能为空")
    if len(raw) > MAX_EXPRESSION_CHARS:
        raise ValueError(f"阈值表达式最多 {MAX_EXPRESSION_CHARS} 字符")
    invalid = ValueError(
        "阈值格式应为「指标 运算符 数值」，例如 p95 < 500 或 error_rate < 1%；"
        "支持指标：p50/p90/p95/p99/avg/max/error_rate/success_rate/rps/wall_rps"
    )
    # 手写分割而不是正则：避免用户输入把正则拖进指数级回溯。
    operator_index = next((i for i, char in enumerate(raw) if char in "<>="), -1)
    if operator_index <= 0:
        raise invalid
    metric = raw[:operator_index].strip().lower()
    operator = raw[operator_index]
    if operator in "<>" and raw[operator_index + 1 : operator_index + 2] == "=":
        operator += "="
    if metric not in _THRESHOLD_METRICS:
        raise invalid
    number_text = raw[operator_index + len(operator) :].strip()
    percent = number_text.endswith("%")
    if percent:
        number_text = number_text[:-1].strip()
    number = _strict_number(number_text)
    if number is None:
        raise invalid
    key = _THRESHOLD_METRICS[metric]
    if percent:
        if key not in ("error_rate_pct", "success_rate"):
            raise ValueError("只有 error_rate / success_rate 支持百分号")
    elif key in ("error_rate_pct", "success_rate"):
        # k6 风格 error_rate<0.01 常表示比例，这里统一按百分比口径解释，避免歧义。
        number *= 100.0
    return {
        "表达式": raw,
        "指标": key,
        "指标名": _METRIC_LABELS[key],
        "运算符": operator,
        "目标值": number,
        "百分比输入": bool(percent),
    }


def evaluate_thresholds(summary: Mapping[str, Any], expressions: Sequence[str]) -> Dict[str, Any]:
    """对旧版 summary 执行 k6 风格阈值门禁，逐条给出实测值、目标值与 Pass/Fail。"""
    values = normalize_summary(summary)
    items = list(expressions)
    if len(items) > MAX_THRESHOLDS:
        raise ValueError(f"阈值最多 {MAX_THRESHOLDS} 条")
    rows: List[Dict[str, Any]] = []
    for expression in items:
        spec = parse_threshold(expression)
        actual = float(values.get(spec["指标"], 0.0) or 0.0)
        target = spec["目标值"]
        operator = spec["运算符"]
        passed = {
            "<": actual < target,
            "<=": actual <= target,
            ">": actual > target,
            ">=": actual >= target,
            "=": math.isclose(actual, target, abs_tol=1e-9),
        }[operator]
        rows.append(
            {
                "表达式": spec["表达式"],
                "指标": spec["指标名"],
                "实测值": round(actual, 3),
                "目标值": round(target, 3),
                "结果": "Pass" if passed else "Fail",
            }
        )
    failed = [row for row in rows if row["结果"] == "Fail"]
    return {
        "rows": rows,
        "passed": len(rows) - len(failed),
        "failed": len(failed),
        "gate": "Pass" if rows and not failed else ("Fail" if failed else "未设置阈值"),
        "说明": (
            "阈值门禁只看结果数据，不重新发请求；error_rate 统一按百分比口径，"
            "「error_rate < 0.01」表示 0.01%，不是 1%。"
        ),
    }


def diagnose_report(summary: Mapping[str, Any]) -> Dict[str, Any]:
    """JMeter Aggregate + Locust 统计视角的报告体检：只看已有数字，给出可行动提示。"""
    values = normalize_summary(summary)
    total = values["total_requests"]
    p95 = values["p95_ms"]
    avg = values["avg_ms"]
    max_ms = values["max_ms"]
    error_rate = values["error_rate_pct"]
    findings: List[Dict[str, str]] = []

    if total == 0:
        findings.append({"级别": "错误", "发现": "0 样本", "建议": "检查 Ramp-Up 是否超过 Duration、Sampler 是否选中、目标地址是否可达。"})
    elif total < 30:
        findings.append({"级别": "提醒", "发现": f"仅 {total} 个样本", "建议": "分位数样本太少，先放大并发或延长时长再下结论。"})
    if avg > 0 and p95 / avg >= 3:
        findings.append(
            {
                "级别": "提醒",
                "发现": f"P95/均值 = {p95 / avg:.1f}",
                "建议": "长尾明显：看最大值与错误样本，优先排查慢请求而不是平均耗时。",
            }
        )
    if p95 > 0 and max_ms / p95 >= 5:
        findings.append(
            {
                "级别": "提醒",
                "发现": f"最大值/P95 = {max_ms / p95:.1f}",
                "建议": "少数极端慢请求拉高最大值，确认是否为超时重试或冷启动。",
            }
        )
    if error_rate >= 5:
        findings.append({"级别": "错误", "发现": f"错误率 {error_rate:.1f}%", "建议": "先看断言失败还是 HTTP 错误，错误率高于 5% 时吞吐数字不可用于容量结论。"})
    elif error_rate > 0:
        findings.append({"级别": "提醒", "发现": f"错误率 {error_rate:.1f}%", "建议": "打开 Results Tree 只看错误样本，确认是否集中在某个 Sampler。"})
    if not findings:
        findings.append({"级别": "正常", "发现": "未触发体检规则", "建议": "仍要结合阈值门禁与业务 SLO 判断，体检只覆盖常见误判。"})

    return {
        "rows": findings,
        "summary": values,
        "健康度": "需关注" if any(row["级别"] != "正常" for row in findings) else "正常",
        "说明": "报告体检只解读已有结果，不重新执行压测；规则是启发式提示，不是性能结论。",
    }


def estimate_ramp_plan(
    users: int,
    ramp_up_seconds: float,
    loops: int,
    *,
    think_time_ms: float = 0.0,
    jitter_ms: float = 0.0,
    strategy: str = "constant_jitter",
) -> Dict[str, Any]:
    """根据线程组参数估算每秒新增 VU、迭代总量与思考时间影响。

    只做算术预估，不发起请求；用于发现「Ramp-Up 超过 Duration」这类配置问题。
    """
    total_users = int(_bounded_number(users, "并发用户", 1, MAX_USERS))
    ramp = _bounded_number(ramp_up_seconds, "Ramp-Up", 0.0, MAX_DURATION_SECONDS)
    loop_count = int(_bounded_number(loops, "循环次数", 1, 1_000_000))
    think = _bounded_number(think_time_ms, "思考时间", 0.0, 600_000.0)
    jitter = _bounded_number(jitter_ms, "随机抖动", 0.0, 600_000.0)
    if strategy not in ("constant", "constant_jitter", "uniform", "gaussian"):
        raise ValueError("定时器策略仅支持 constant / constant_jitter / uniform / gaussian")

    # constant_jitter 取区间中点；gaussian 用抖动的一半作为上界估计。
    jitter_factor = 0.0
    if strategy == "constant_jitter":
        jitter_factor = jitter / 2.0
    elif strategy == "uniform":
        jitter_factor = jitter
    elif strategy == "gaussian":
        jitter_factor = jitter / 2.0
    delay_ms = think + jitter_factor
    rate = total_users / ramp if ramp > 0 else float(total_users)

    notes: List[str] = []
    if ramp == 0:
        notes.append("Ramp-Up 为 0 表示所有用户同时启动，容易把客户端自身当成瓶颈。")
    if delay_ms > 0:
        notes.append(f"每轮迭代约增加 {delay_ms:.0f}ms 思考时间，实际 RPS 会低于无等待场景。")
    return {
        "并发用户": total_users,
        "Ramp-Up(s)": round(ramp, 2),
        "每秒新增VU": round(rate, 2),
        "循环次数": loop_count,
        "预估迭代总数": total_users * loop_count,
        "每轮等待(ms)": round(delay_ms, 2),
        "定时器策略": strategy,
        "说明": "容量规划估算，不是实测结果；真实 RPS 还取决于服务端响应时间。",
        "提醒": notes,
    }
