"""Cypress 对标：错误面板「修复建议」链接 + bundle-report 产物保留策略。"""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit import cli
from qa_toolkit.core import failure_categories as fail_cats
from qa_toolkit.reporting.report_generator import EnhancedReportGenerator

EXPECTED_KEYS = {
    "timeout", "connection", "ssrf_guard", "script_error", "http_5xx",
    "http_4xx", "assertion", "broken", "other",
}
HELP_BASE = "https://github.com/LUCAS-LYX025/qa-toolkit/blob/master/"


def test_category_help_covers_all_default_rules():
    keys = [rule["key"] for rule in fail_cats.DEFAULT_CATEGORY_RULES]
    assert set(keys) == EXPECTED_KEYS
    assert set(fail_cats.CATEGORY_HELP) == EXPECTED_KEYS
    for key in keys:
        entry = fail_cats.CATEGORY_HELP[key]
        assert entry["hint"].strip()
        assert entry["url"].startswith(HELP_BASE)
        assert fail_cats.build_failure_help(key) == {
            "help_url": entry["url"],
            "help_hint": entry["hint"],
        }
    # 未知归类回退到 other
    assert fail_cats.build_failure_help("does-not-exist") == fail_cats.build_failure_help("other")


def test_apply_categories_writes_help_fields_and_keeps_passed_empty():
    details = [
        {"status": "failed", "error": "Read timed out"},
        {"status": "error", "error": "Connection refused"},
        {"status": "passed", "error": ""},
    ]
    fail_cats.apply_categories(details)
    assert details[0]["category_key"] == "timeout"
    assert details[0]["help_hint"] == fail_cats.CATEGORY_HELP["timeout"]["hint"]
    assert details[0]["help_url"] == fail_cats.CATEGORY_HELP["timeout"]["url"]
    assert details[1]["category_key"] == "connection"
    assert details[1]["help_hint"] == fail_cats.CATEGORY_HELP["connection"]["hint"]
    assert details[2]["help_url"] == "" and details[2]["help_hint"] == ""

    # categorize_failure 的既有两字段返回结构保持不变
    assert set(fail_cats.categorize_failure({"status": "failed", "error": "x"})) == {
        "category_key", "category",
    }


def test_report_renders_help_link_and_escapes_html():
    detail = {
        "case_id": "case_001",
        "name": "登录",
        "status": "failed",
        "status_code": 500,
        "response_time": 0.1,
        "error": "boom <bad>",
        "category_key": "http_5xx",
        "category": "HTTP 5xx 服务端错误",
        "help_hint": '检查 <script>alert(1)</script> 服务端 "提示"',
        "help_url": HELP_BASE + 'MANUAL.md#" onclick="alert(1)',
    }
    html = EnhancedReportGenerator()._generate_error_details([detail])
    assert "修复建议" in html
    assert "检查 &lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>" not in html
    assert "&quot; onclick=&quot;alert(1)" in html
    assert 'onclick="alert(1)"' not in html


def test_report_help_fields_degrade_gracefully():
    base = {"name": "x", "status": "failed", "error": "e"}
    assert "修复建议" not in EnhancedReportGenerator()._generate_error_details([base])

    hint_only = dict(base, help_hint="只看提示")
    hint_html = EnhancedReportGenerator()._generate_error_details([hint_only])
    assert "修复建议:" in hint_html and "只看提示" in hint_html

    unsafe = dict(base, help_hint="提示", help_url="javascript:alert(1)")
    assert "javascript:" not in EnhancedReportGenerator()._generate_error_details([unsafe])


def _write_bundle_inputs(tmp_path: Path):
    attach_dir = tmp_path / "attachments"
    attach_dir.mkdir()
    names = [
        "case_001_trace.json", "case_001_attachment.json",  # passed → failed 策略应跳过
        "case_002_trace.json", "case_002_attachment.json",  # failed → 保留
        "case_003_trace.json",                              # error → 保留
        "case_004_trace.json",                              # flaky → 保留
        "case_005_trace.json",                              # 重试 → 保留
        "orphan_trace.json",                                # 无法关联 → 保守保留
    ]
    for name in names:
        (attach_dir / name).write_text("{}", encoding="utf-8")

    def detail(case_id, status, **extra):
        item = {
            "case_id": case_id,
            "name": case_id,
            "status": status,
            "status_code": 500 if status in ("failed", "error") else 200,
            "response_time": 0.1,
            "error": "boom" if status in ("failed", "error") else "",
            "trace_path": str(attach_dir / f"{case_id}_trace.json"),
            "attachment_path": "",
        }
        item.update(extra)
        return item

    results = {
        "total": 5,
        "passed": 3,
        "failed": 1,
        "errors": 1,
        "success": False,
        "test_details": [
            detail("case_001", "passed"),
            detail("case_002", "failed", attachment_path=str(attach_dir / "case_002_attachment.json")),
            detail("case_003", "error"),
            detail("case_004", "passed", flaky=True),
            detail("case_005", "passed", poll_attempts=2),
        ],
    }
    results_path = tmp_path / "results.json"
    results_path.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    return results_path, attach_dir, len(names)


def test_bundle_report_trace_policies(tmp_path: Path, capsys):
    results_path, attach_dir, total_attachments = _write_bundle_inputs(tmp_path)
    for policy, expected in (("all", total_attachments), ("failed", 6), ("none", 0)):
        out = tmp_path / f"report-{policy}.zip"
        code = cli.main([
            "bundle-report", str(results_path), "--output", str(out),
            "--attachments", str(attach_dir), "--trace-policy", policy,
        ])
        assert code == 0
        with zipfile.ZipFile(out) as zf:
            names = zf.namelist()
            assert sum(1 for n in names if n.startswith("attachments/")) == expected
            assert "results.json" in names
            assert "api_automation_results.junit.xml" in names
        printed = capsys.readouterr().out
        assert f"保留 {expected} 个" in printed
        assert "附件保留策略" in printed


def test_bundle_report_default_policy_keeps_all(tmp_path: Path):
    results_path, attach_dir, total_attachments = _write_bundle_inputs(tmp_path)
    out = tmp_path / "default.zip"
    assert cli.main([
        "bundle-report", str(results_path), "--output", str(out),
        "--attachments", str(attach_dir),
    ]) == 0
    with zipfile.ZipFile(out) as zf:
        assert sum(1 for n in zf.namelist() if n.startswith("attachments/")) == total_attachments
