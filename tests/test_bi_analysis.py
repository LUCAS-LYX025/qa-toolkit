import io
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.tools.bi_analysis import BIAnalyzer


class FakeUploadFile:
    def __init__(self, name: str, data: bytes):
        self.name = name
        self._data = data
        self.size = len(data)

    def getvalue(self) -> bytes:
        return self._data


def build_excel_upload() -> FakeUploadFile:
    summary_df = pd.DataFrame({"name": ["overview"], "count": [1]})
    detail_df = pd.DataFrame({
        " request_time ": ["2026-04-01 10:00:01", "2026-04-01 10:00:03"],
        "status_code": [200, 500],
        "payload": ['{"channel":"ios"}', '{"channel":"web"}'],
    })
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="概览", index=False)
        detail_df.to_excel(writer, sheet_name="明细", index=False)
    buffer.seek(0)
    return FakeUploadFile("bi-report.xlsx", buffer.getvalue())


def test_load_data_reads_selected_excel_sheet_and_normalizes_columns():
    tool = BIAnalyzer()
    uploaded_file = build_excel_upload()

    sheet_names = tool.get_excel_sheet_names(uploaded_file)
    df, message = tool.load_data(uploaded_file, sheet_name="明细")

    assert sheet_names == ["概览", "明细"]
    assert message == "数据加载成功"
    assert df.columns.tolist() == ["request_time", "status_code", "payload"]
    assert df["status_code"].tolist() == [200, 500]


def test_build_analysis_context_detects_datetime_and_json_columns():
    tool = BIAnalyzer()
    df = tool.get_template_dataframe("开发接口日志")

    context = tool.build_analysis_context(df)

    assert "request_time" in context["datetime_columns"]
    assert "payload" in context["json_columns"]
    assert "status_code" in context["numeric_columns"]
    assert context["quality_report"]["summary"]["JSON字段数"] == 1


def test_build_validation_report_flags_common_data_issues():
    tool = BIAnalyzer()
    df = pd.DataFrame({
        "id": [1, 1, 3],
        "amount": [100, -20, 30],
        "event_time": ["2026-04-01 10:00:00", "not-a-date", "2026-04-01 11:00:00"],
        "required_name": ["A", None, "C"],
        "mostly_null": [None, None, "x"],
    })

    report = tool.build_validation_report(
        df,
        required_columns=["required_name"],
        unique_key_columns=["id"],
        non_negative_columns=["amount"],
        datetime_columns=["event_time"],
        null_ratio_threshold=50.0,
    )

    issue_pairs = {(row["规则"], row["字段"]) for _, row in report["issues"].iterrows()}

    assert ("必填字段空值", "required_name") in issue_pairs
    assert ("唯一键重复", "id") in issue_pairs
    assert ("非负数校验", "amount") in issue_pairs
    assert ("时间格式校验", "event_time") in issue_pairs
    assert ("缺失率阈值", "mostly_null") in issue_pairs
    assert report["duplicate_sample"] is not None


def test_expand_json_column_and_apply_quick_filter_support_dev_log_data():
    tool = BIAnalyzer()
    df = tool.get_template_dataframe("开发接口日志")

    expanded_df, stats = tool.expand_json_column(df, "payload", row_limit=3)
    filtered_df = tool.apply_quick_filter(df, "status_code", "大于等于", "500")

    assert stats["成功行数"] == 3
    assert stats["展开字段数"] == 3
    assert "channel" in expanded_df.columns
    assert filtered_df["status_code"].tolist() == [500, 504]


def test_build_scenario_insights_for_testing_dataset():
    tool = BIAnalyzer()
    df = tool.get_template_dataframe("测试执行结果")
    context = tool.build_analysis_context(df)

    insights = tool.build_scenario_insights(df, context)
    card_map = {item["label"]: item["value"] for item in insights["cards"]}
    table_titles = [item["title"] for item in insights["tables"]]

    assert "测试执行" in insights["scenarios"]
    assert card_map["通过率"] == "50.0%"
    assert card_map["缺陷总数"] == "1"
    assert "模块执行概览" in table_titles


def test_build_scenario_insights_for_development_logs():
    tool = BIAnalyzer()
    df = tool.get_template_dataframe("开发接口日志")
    context = tool.build_analysis_context(df)

    insights = tool.build_scenario_insights(df, context)
    card_map = {item["label"]: item["value"] for item in insights["cards"]}
    table_titles = [item["title"] for item in insights["tables"]]

    assert "开发日志" in insights["scenarios"]
    assert card_map["错误率"] == "50.0%"
    assert "状态码分布" in table_titles
    assert "慢接口 / 服务 Top 10" in table_titles


def test_pass_rate_excludes_negative_phrases():
    """#552: 未通过/不通过/失败不得计入通过。"""
    from qa_toolkit.tools.bi_analysis import BIAnalyzer

    analyzer = BIAnalyzer()
    df = pd.DataFrame({"执行结果": ["通过", "未通过", "不通过", "通过", "失败", ""]})
    ctx = analyzer.build_analysis_context(df)
    report = analyzer.build_scenario_insights(df, ctx)
    cards = {c["label"]: c for c in report["cards"]}
    # 5 条有效：2 通过、3 未通过/失败 → 40%
    assert cards["通过率"]["value"] == "40.0%"


def test_safe_to_datetime_handles_mixed_timezones():
    """#553: 混合时区时间戳统一为 naive，避免 min/max TypeError。"""
    from qa_toolkit.tools.bi_analysis import BIAnalyzer

    analyzer = BIAnalyzer()
    series = pd.Series([
        "2026-01-05T09:00:00+08:00", "2026-01-05 10:00:00", "2026-01-05T11:00:00Z",
    ])
    parsed = analyzer.safe_to_datetime(series)
    assert min(parsed) < max(parsed)  # 不再抛 TypeError
    assert all(getattr(v, "tzinfo", None) is None for v in parsed)


def test_sanitize_excel_frame_neutralizes_formulas():
    """#554: Excel 导出前公式前缀加单引号。"""
    from qa_toolkit.tools.bi_analysis import sanitize_excel_frame

    cleaned = sanitize_excel_frame(pd.DataFrame({"a": ["=1+1", "@SUM(A1)", "normal"]}))
    assert cleaned["a"].tolist() == ["'=1+1", "'@SUM(A1)", "normal"]


# 对标 Superset / Metabase / Redash 的平台能力
def test_dashboard_filters_combine_conditions_and_report_stats():
    """Superset 仪表盘全局过滤：多条件 AND，且记录每一步命中数。"""
    from qa_toolkit.tools.bi_analysis import apply_dashboard_filters

    df = pd.DataFrame({"模块": ["登录", "支付", "登录"], "状态": ["通过", "失败", "失败"]})
    filters = [
        {"column": "模块", "operator": "包含", "value": "登录"},
        {"column": "状态", "operator": "包含", "value": "失败"},
        {"column": "不存在", "operator": "包含", "value": "x"},
    ]
    filtered, stats = apply_dashboard_filters(df, filters)

    assert filtered["状态"].tolist() == ["失败"]
    assert [(item["before"], item["after"]) for item in stats] == [(3, 2), (2, 1)]


def test_metric_expression_is_ast_whitelisted_and_divide_safe():
    """语义层计算指标只走 AST 白名单，不求值任意代码，除零记 NaN。"""
    import pytest

    from qa_toolkit.tools.bi_analysis import evaluate_metric_expression, parse_metric_expression

    df = pd.DataFrame({"销售额": [100, 200], "订单数": [2, 0], "名称": ["a", "b"]})
    metric = evaluate_metric_expression(df, "销售额 / 订单数")
    assert metric.iloc[0] == 50
    assert pd.isna(metric.iloc[1])
    assert (evaluate_metric_expression(df, "销售额 * 2 - 订单数") == [198, 400]).all()

    for hostile in (
        "__import__('os').system('echo pwned')",
        "销售额.__class__",
        "销售额 if 订单数 else 0",
        "[x for x in 销售额]",
    ):
        with pytest.raises(ValueError):
            parse_metric_expression(hostile, df.columns)
    with pytest.raises(ValueError):
        evaluate_metric_expression(df, "名称 + 1")


def test_field_xray_summary_recommends_chart_type():
    """Metabase X-ray：按字段类型与基数给出画像和图表建议。"""
    from qa_toolkit.tools.bi_analysis import build_field_xray

    df = pd.DataFrame({"产品": ["A", "A", "B", None], "销售额": [1, 2, 3, 4]})
    category = build_field_xray(df, "产品")
    numeric = build_field_xray(df, "销售额")

    assert category["唯一值数"] == 2
    assert category["缺失率(%)"] == 25.0
    assert category["Top值"][0] == {"value": "A", "count": 2}
    assert category["推荐图表"] == "柱状图"
    assert numeric["推荐图表"] == "柱状图"


def test_metric_alerts_respect_thresholds():
    """Redash alerts：阈值 0 关闭，超限给出可读提示。"""
    from qa_toolkit.tools.bi_analysis import evaluate_metric_alerts

    assert evaluate_metric_alerts([10, 20]) == []
    assert evaluate_metric_alerts([10, 20], lower=20)[0].startswith("均值 15.00 低于下限")
    assert evaluate_metric_alerts([10, 20], upper=10)[0].startswith("均值 15.00 超过上限")


def test_chart_preset_round_trip_and_cap():
    """保存的图表配置可覆盖、删除，且有上限防止会话膨胀。"""
    from qa_toolkit.tools.bi_analysis import MAX_CHART_PRESETS, delete_chart_preset, save_chart_preset

    state = {}
    save_chart_preset(state, "支付分析", {"chart_type": "柱状图", "x_axis": "模块"})
    save_chart_preset(state, "支付分析", {"chart_type": "折线图", "x_axis": "日期"})
    assert state["bi_chart_presets"]["支付分析"]["chart_type"] == "折线图"

    for index in range(MAX_CHART_PRESETS - 1):
        save_chart_preset(state, f"预设{index}", {"x_axis": "模块"})
    import pytest

    with pytest.raises(ValueError):
        save_chart_preset(state, "再多一个", {"x_axis": "模块"})
    delete_chart_preset(state, "支付分析")
    assert "支付分析" not in state["bi_chart_presets"]
