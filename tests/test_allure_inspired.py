"""失败归类 / 轻量历史 / 链接模板 / 附件：Allure 对标能力回归。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.core import failure_categories as fail_cats
from qa_toolkit.core import run_history


def test_categorize_assertion_and_timeout():
    rules = fail_cats.DEFAULT_CATEGORY_RULES
    assert fail_cats.categorize_failure({"status": "failed", "error": "期望 200，实际 500", "status_code": 500}, rules)["category_key"] == "http_5xx"
    assert fail_cats.categorize_failure({"status": "failed", "error": "期望 200，实际 404", "status_code": 404}, rules)["category_key"] == "http_4xx"
    assert fail_cats.categorize_failure({"status": "failed", "error": "期望 200，实际 201", "status_code": 201}, rules)["category_key"] == "assertion"
    assert fail_cats.categorize_failure({"status": "error", "error": "Read timed out"}, rules)["category_key"] == "timeout"
    assert fail_cats.categorize_failure({"status": "error", "error": "Connection refused"}, rules)["category_key"] == "connection"
    assert fail_cats.categorize_failure({"status": "error", "error": "目标地址校验失败：内网地址"}, rules)["category_key"] == "ssrf_guard"
    assert fail_cats.categorize_failure({"status": "error", "error": "第 3 行脚本错误: boom"}, rules)["category_key"] == "script_error"
    assert fail_cats.categorize_failure({"status": "error", "error": "其他"}, rules)["category_key"] == "broken"
    assert fail_cats.categorize_failure({"status": "passed", "error": ""}, rules)["category_key"] == ""


def test_script_error_beats_assertion_bucket():
    # 脚本错误虽记为 failed 也优先归 script_error（规则顺序保证 first-match）
    detail = {"status": "failed", "error": "第 1 行脚本错误: bad"}
    assert fail_cats.categorize_failure(detail)["category_key"] == "script_error"


def test_group_failures_by_category_orders_by_count():
    details = [
        {"status": "failed", "error": "timeout", "category_key": "timeout", "category": "连接超时"},
        {"status": "failed", "error": "timeout2", "category_key": "timeout", "category": "连接超时"},
        {"status": "error", "error": "x", "category_key": "connection", "category": "连接/网络错误"},
        {"status": "passed", "error": ""},
    ]
    groups = fail_cats.group_failures_by_category(details)
    assert [g["key"] for g in groups] == ["timeout", "connection"]
    assert groups[0]["count"] == 2


def test_link_template():
    assert fail_cats.build_link("https://jira.example.org/browse/{}", "JIRA-1") == "https://jira.example.org/browse/JIRA-1"
    assert fail_cats.build_link("", "JIRA-1") == ""
    assert fail_cats.build_link("https://x/{}", "") == ""
    assert fail_cats.build_link("no-placeholder", "JIRA-1") == ""
    links = fail_cats.resolve_case_links(
        {"issue": "JIRA-9", "tms": "TC-1"},
        {"issue_url_pattern": "https://jira/{}/", "tms_url_pattern": "https://tms/{}"},
    )
    assert links["issue_url"] == "https://jira/JIRA-9/"
    assert links["tms_url"] == "https://tms/TC-1"


def test_normalize_rules_keeps_fallback():
    rules = fail_cats.normalize_category_rules([{"key": "custom", "label": "自定义", "contains": ["x"]}])
    assert rules[-1]["key"] == "other"
    assert fail_cats.normalize_category_rules(None)[-1]["key"] == "other"


def _results(status_by_case):
    details = [
        {"case_id": cid, "name": cid, "status": st, "response_time": 0.1, "error": "" if st == "passed" else "e"}
        for cid, st in status_by_case.items()
    ]
    passed = sum(1 for d in details if d["status"] == "passed")
    failed = sum(1 for d in details if d["status"] == "failed")
    errors = sum(1 for d in details if d["status"] == "error")
    return {
        "total": len(details),
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "test_details": details,
    }


def test_history_append_trend_and_marks(tmp_path):
    history_file = tmp_path / "history.jsonl"
    run_history.append_run(_results({"c1": "passed", "c2": "passed"}), history_file)
    run_history.append_run(_results({"c1": "passed", "c2": "failed"}), history_file)
    run_history.append_run(_results({"c1": "failed", "c2": "passed"}), history_file)

    trend = run_history.pass_rate_trend(limit=10, history_file=history_file)
    assert len(trend) == 3
    assert trend[0]["pass_rate"] == 100.0
    assert trend[1]["pass_rate"] == 50.0

    marks = run_history.analyze_case_marks(history_file=history_file)
    assert marks["c1"] == "regressed"   # 上次过本次挂
    assert marks["c2"] == "fixed"       # 上次挂本次过


def test_flaky_needs_two_flips(tmp_path):
    history_file = tmp_path / "history.jsonl"
    for status in ("passed", "failed", "passed", "failed"):
        run_history.append_run(_results({"c1": status}), history_file)
    marks = run_history.analyze_case_marks(history_file=history_file)
    assert marks["c1"] == "flaky"


def test_single_failure_is_not_flaky(tmp_path):
    history_file = tmp_path / "history.jsonl"
    for status in ("passed", "passed", "failed"):
        run_history.append_run(_results({"c1": status}), history_file)
    marks = run_history.analyze_case_marks(history_file=history_file)
    assert marks["c1"] == "regressed"


def test_history_trims_to_max(tmp_path):
    history_file = tmp_path / "history.jsonl"
    for i in range(5):
        run_history.append_run(_results({"c1": "passed"}), history_file)
    run_history.trim_history(history_file, max_runs=2)
    assert len(run_history.load_history(limit=0, history_file=history_file)) == 2


def test_generate_config_carries_link_patterns_and_attachment_dir(tmp_path):
    """链接模板与附件目录随环境配置进生成配置（对标 Allure links/attachments）。"""
    from qa_toolkit.core.api_test_core import InterfaceAutoTestCore

    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    interfaces = [
        {
            "name": "登录",
            "method": "POST",
            "path": "/api/login",
            "body": {"user": "a"},
            "expected_status": 200,
            "issue": "JIRA-42",
            "tms": "TC-7",
        }
    ]
    env_config = {
        "active_env": "dev",
        "issue_url_pattern": "https://jira.example.org/browse/{}",
        "tms_url_pattern": "https://tms.example.org/case/{}",
        "environments": {"dev": {"base_url": "https://dev.example.com"}},
    }
    files = core.generate_test_cases(
        interfaces, "pytest", "https://dev.example.com", 10, 0,
        environment_config=env_config,
    )
    import json as _json
    manifest = _json.loads(files["interface_manifest.json"])
    config = manifest["config"]
    assert config["issue_url_pattern"] == "https://jira.example.org/browse/{}"
    assert config["tms_url_pattern"] == "https://tms.example.org/case/{}"
    assert config["attachment_dir"].endswith("attachments")
    case = manifest["cases"][0]
    assert case["issue"] == "JIRA-42"
    assert case["tms"] == "TC-7"


def test_csv_details_exporter_includes_category_and_links():
    from qa_toolkit.core import api_automation_registry as auto_reg

    ctx = {
        "summary_rows": [
            {"接口": "登录", "方法": "POST", "路径": "/api/login", "状态": "failed"}
        ],
        "test_results": {
            "test_details": [
                {
                    "case_id": "case_001",
                    "name": "登录",
                    "method": "POST",
                    "path": "/api/login",
                    "status": "failed",
                    "category": "断言失败（产品缺陷）",
                    "status_code": 500,
                    "response_time": 0.2,
                    "error": "期望 200，实际 500",
                    "url": "https://dev.example.com/api/login",
                    "issue": "JIRA-1",
                    "issue_url": "https://jira/JIRA-1",
                    "attachment_path": "/tmp/a.json",
                }
            ]
        }
    }
    items = auto_reg.get_export_items(ctx)
    csv_items = [i for i in items if i["file_name"].endswith(".csv")]
    assert len(csv_items) >= 2  # 摘要 + 完整明细
    details_csv = next(i for i in csv_items if "details" in i["file_name"])
    text = details_csv["data"].decode("utf-8-sig")
    assert "断言失败" in text and "JIRA-1" in text
