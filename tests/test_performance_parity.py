"""性能语义层回归：k6 stages/thresholds + Locust load shape + JMeter 报告视角。"""
from __future__ import annotations

import pytest

from qa_toolkit.utils.performance_parity import (
    compare_load_shapes,
    diagnose_report,
    estimate_ramp_plan,
    evaluate_thresholds,
    parse_load_stages,
    parse_threshold,
    plan_load_stages,
)


SAMPLE_SUMMARY = {
    "total_requests": 100,
    "failed_requests": 2,
    "success_rate": 98.0,
    "avg_ms": 100.0,
    "p50_ms": 80.0,
    "p90_ms": 300.0,
    "p95_ms": 420.0,
    "p99_ms": 800.0,
    "max_ms": 1500.0,
    "throughput_rps": 12.0,
    "wall_throughput_rps": 10.0,
}


def test_parse_load_stages_supports_k6_duration_units():
    stages = parse_load_stages("# 注释\n30s 10\n1m 20\n20s 0")
    assert [s["duration_seconds"] for s in stages] == [30.0, 60.0, 20.0]
    assert [s["target_users"] for s in stages] == [10, 20, 0]


def test_parse_load_stages_rejects_garbage_and_too_many():
    with pytest.raises(ValueError):
        parse_load_stages("abc 10")
    with pytest.raises(ValueError):
        parse_load_stages("30s 100001")
    with pytest.raises(ValueError):
        parse_load_stages("\n".join("1s 1" for _ in range(33)))


def test_plan_load_stages_uses_trapezoid_area():
    plan = plan_load_stages(parse_load_stages("30s 10\n1m 20\n20s 0"), per_user_rps=0.5)
    assert plan["总时长秒"] == 110.0
    assert plan["峰值VU"] == 20
    assert [row["平均VU"] for row in plan["stages"]] == [5.0, 15.0, 10.0]
    assert plan["预估总请求"] == 625


def test_plan_load_stages_rejects_zero_duration_and_huge_total():
    with pytest.raises(ValueError):
        plan_load_stages([{"duration_seconds": 0, "target_users": 10}])
    with pytest.raises(ValueError):
        plan_load_stages([{"duration_seconds": 90_000, "target_users": 10}])


def test_compare_load_shapes_marks_difference():
    comparison = compare_load_shapes(
        parse_load_stages("30s 10\n1m 20"), parse_load_stages("30s 10\n30s 5")
    )
    assert comparison["same_total"] is False
    assert comparison["same_peak"] is False
    assert len(comparison["rows"]) == 2
    same = compare_load_shapes(parse_load_stages("30s 10"), parse_load_stages("30s 10"))
    assert same["same_total"] is True and same["same_peak"] is True


def test_parse_threshold_whitelist_rejects_code_injection():
    for expression in ("__import__('os') < 1", "p95;system('id') < 5", "foo < 1", "p95 < 1; DROP"):
        with pytest.raises(ValueError):
            parse_threshold(expression)


def test_parse_threshold_percent_and_ratio_semantics():
    assert parse_threshold("error_rate < 1%")["目标值"] == 1.0
    assert parse_threshold("error_rate < 0.01")["目标值"] == 1.0
    with pytest.raises(ValueError):
        parse_threshold("p95 < 1%")


def test_evaluate_thresholds_gives_pass_fail_and_gate():
    report = evaluate_thresholds(SAMPLE_SUMMARY, ["p95 < 500", "error_rate < 1%", "rps > 10"])
    assert [row["结果"] for row in report["rows"]] == ["Pass", "Fail", "Pass"]
    assert report["passed"] == 2
    assert report["failed"] == 1
    assert report["gate"] == "Fail"


def test_evaluate_thresholds_all_pass_and_empty():
    assert evaluate_thresholds(SAMPLE_SUMMARY, ["p95 < 500", "rps > 10"])["gate"] == "Pass"
    assert evaluate_thresholds(SAMPLE_SUMMARY, [])["gate"] == "未设置阈值"


def test_evaluate_thresholds_operators():
    report = evaluate_thresholds(SAMPLE_SUMMARY, ["p95 <= 420", "max >= 1500", "avg = 100"])
    assert all(row["结果"] == "Pass" for row in report["rows"])


def test_diagnose_report_flags_long_tail_and_errors():
    report = diagnose_report(SAMPLE_SUMMARY)
    findings = [row["发现"] for row in report["rows"]]
    assert report["健康度"] == "需关注"
    assert any("P95/均值" in item for item in findings)
    assert any("错误率" in item for item in findings)


def test_diagnose_report_zero_samples_and_healthy():
    empty = diagnose_report({"total_requests": 0, "failed_requests": 0})
    assert "0 样本" in empty["rows"][0]["发现"]
    healthy = diagnose_report(
        {
            **SAMPLE_SUMMARY,
            "failed_requests": 0,
            "success_rate": 100.0,
            "avg_ms": 100.0,
            "p95_ms": 150.0,
            "max_ms": 400.0,
        }
    )
    assert healthy["rows"][0]["级别"] == "正常"


def test_diagnose_report_rejects_failed_greater_than_total():
    with pytest.raises(ValueError):
        diagnose_report({"total_requests": 10, "failed_requests": 11})


def test_estimate_ramp_plan_constants_and_jitter():
    plan = estimate_ramp_plan(10, 5, 2)
    assert plan["每秒新增VU"] == 2.0
    assert plan["预估迭代总数"] == 20
    jittered = estimate_ramp_plan(10, 5, 2, think_time_ms=100, jitter_ms=100, strategy="constant_jitter")
    assert jittered["每轮等待(ms)"] == 150.0
    with pytest.raises(ValueError):
        estimate_ramp_plan(10, 5, 2, strategy="eval")


def test_estimate_ramp_plan_warns_on_zero_ramp():
    plan = estimate_ramp_plan(10, 0, 1)
    assert any("同时启动" in note for note in plan["提醒"])


def test_parse_load_stages_accepts_comma_and_colon_separators():
    stages = parse_load_stages("30s,10\n1m：20\n5")
    assert [s["duration_seconds"] for s in stages] == [30.0, 60.0, 0.0]
    assert [s["target_users"] for s in stages] == [10, 20, 5]


def test_parse_load_stages_rejects_extra_tokens_and_bad_duration():
    with pytest.raises(ValueError):
        parse_load_stages("30s 10 20")
    with pytest.raises(ValueError):
        parse_load_stages("30x 10")


def test_parse_threshold_handles_all_operators_and_spacing():
    assert parse_threshold("p95 < 500")["目标值"] == 500.0
    assert parse_threshold("p95<=500")["运算符"] == "<="
    assert parse_threshold("  rps  >=  10  ")["目标值"] == 10.0
    assert parse_threshold("avg = 120.5")["目标值"] == 120.5


def test_parse_threshold_percent_only_for_rate_metrics():
    spec = parse_threshold("error_rate < 1%")
    assert spec["百分比输入"] is True
    assert spec["目标值"] == 1.0
    with pytest.raises(ValueError):
        parse_threshold("p95 < 5%")


def test_threshold_parsing_rejects_junk_without_backtracking():
    for junk in ("p95", "< 500", "p101 < 5", "p95 < abc", "p95 < ", "p95 < 1.2.3"):
        with pytest.raises(ValueError):
            parse_threshold(junk)


def test_parsers_are_linear_on_hostile_input():
    """CodeQL 曾报多项式回溯：用重复空白/小数点做负向验证，必须快速报错。"""
    import time

    started = time.perf_counter()
    assert parse_threshold("p50<0" + " " * 100)["目标值"] == 0.0
    with pytest.raises(ValueError):
        parse_threshold("p50" + " " * 5_000)
    with pytest.raises(ValueError):
        parse_threshold("p95 < " + "." * 5_000)
    with pytest.raises(ValueError):
        parse_load_stages("1" * 5_000 + " x")
    elapsed = time.perf_counter() - started
    assert elapsed < 1.0, f"解析耗时 {elapsed:.3f}s，疑似正则回溯"
