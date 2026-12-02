"""架构优化：TypeScript 单文件交互式报告查看器（零 npm 依赖、离线可用）。"""
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit import cli
from qa_toolkit.reporting import report_viewer

TEMPLATE = report_viewer._TEMPLATE_PATH


def _sample_results(**overrides):
    data = {
        "total": 3,
        "passed": 1,
        "failed": 1,
        "errors": 1,
        "skipped": 0,
        "success": False,
        "duration": 1.25,
        "environment": "dev",
        "test_details": [
            {
                "case_id": "case_001", "test_name": "登录", "method": "POST",
                "path": "/api/login", "status": "passed", "status_code": 200,
                "response_time": 0.12, "tags": ["smoke"],
            },
            {
                "case_id": "case_002", "test_name": "下单", "method": "POST",
                "path": "/api/orders", "status": "failed", "status_code": 500,
                "error": "期望 200，实际 500", "category": "http_5xx",
                "help_hint": "检查服务端日志", "help_url": "https://example.com/help",
                "assertions": [{"description": "状态码", "passed": False, "message": "500 != 200"}],
            },
            {
                "case_id": "case_003", "test_name": "查询", "method": "GET",
                "path": "/api/items", "status": "error", "error": "连接超时",
                "xfail": True,
            },
        ],
    }
    data.update(overrides)
    return data


def test_built_template_is_self_contained():
    assert TEMPLATE.is_file(), "构建产物缺失，请跑 node web/report-viewer/build.mjs"
    html = TEMPLATE.read_text(encoding="utf-8")
    assert "__QA_RESULTS_JSON__" in html
    assert "__QA_TRACES_JSON__" in html
    assert "__QA_VIEWER_JS__" not in html
    assert "function renderPhases" in html, "产物里的 JS 与 viewer.ts 不一致，需重新构建"
    # 零外链：无外置 script / stylesheet / 主动网络请求
    assert "<script src" not in html
    assert "<link " not in html
    assert "fetch(" not in html
    assert "XMLHttpRequest" not in html
    assert "cdn." not in html


def test_json_for_html_escapes_and_sanitizes():
    payload = {"text": "</script><img src=x>", "nan": float("nan"), "inf": float("inf")}
    text = report_viewer._json_for_html(payload)
    assert "</script>" not in text
    assert "<\\/script>" in text
    parsed = json.loads(text)
    assert parsed["text"] == "</script><img src=x>"
    assert parsed["nan"] is None
    assert parsed["inf"] is None


def test_render_injects_results_and_traces():
    html = report_viewer.render_viewer_html(
        _sample_results(),
        traces=[{"case_id": "case_002", "phases": [{"phase": "request", "duration_ms": 12.5}]}],
    )
    assert html
    assert "__QA_RESULTS_JSON__" not in html
    assert "__QA_TRACES_JSON__" not in html
    results_raw = re.search(
        r'<script id="qa-results" type="application/json">(.*?)</script>', html, re.S
    ).group(1)
    traces_raw = re.search(
        r'<script id="qa-traces" type="application/json">(.*?)</script>', html, re.S
    ).group(1)
    assert json.loads(results_raw)["total"] == 3
    assert json.loads(traces_raw)[0]["phases"][0]["phase"] == "request"


def test_render_degrades_when_template_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(report_viewer, "_TEMPLATE_PATH", tmp_path / "missing.html")
    assert report_viewer.render_viewer_html(_sample_results()) == ""
    assert report_viewer.write_viewer_html(tmp_path / "out.html", _sample_results()) == ""


def test_load_trace_files(tmp_path):
    (tmp_path / "case_001_trace.json").write_text(
        json.dumps({"case_id": "case_001", "phases": [{"phase": "setup"}]}), encoding="utf-8"
    )
    (tmp_path / "case_002_trace.json").write_text(
        json.dumps({"case_id": "case_002", "phases": [{"phase": "request"}]}), encoding="utf-8"
    )
    (tmp_path / "broken_trace.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "case_003_attachment.json").write_text("{}", encoding="utf-8")
    traces = report_viewer.load_trace_files(tmp_path)
    assert {t["case_id"] for t in traces} == {"case_001", "case_002"}
    assert report_viewer.load_trace_files(None) == []


def test_cli_report_viewer_writes_html(tmp_path, capsys):
    results_path = tmp_path / "results.json"
    results_path.write_text(json.dumps(_sample_results(), ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "viewer.html"
    assert cli.main(["report-viewer", str(results_path), "--output", str(out)]) == 0
    assert out.is_file()
    html = out.read_text(encoding="utf-8")
    assert "登录" in html and "case_002" in html
    assert "交互式报告查看器" in capsys.readouterr().out
    assert cli.main(["report-viewer", str(tmp_path / "nope.json")]) == 2


def _bundle_inputs(tmp_path):
    results_path = tmp_path / "results.json"
    attach = tmp_path / "attachments"
    attach.mkdir()
    results_path.write_text(json.dumps(_sample_results(), ensure_ascii=False), encoding="utf-8")
    for case_id in ("case_001", "case_002", "case_003"):
        (attach / f"{case_id}_trace.json").write_text(
            json.dumps({"case_id": case_id, "phases": [{"phase": "request"}]}), encoding="utf-8"
        )
    return results_path, attach


def test_bundle_report_includes_viewer_and_respects_policy(tmp_path, capsys):
    results_path, attach = _bundle_inputs(tmp_path)
    # failed 策略保留失败 + 错误两条用例的 trace（case_002 / case_003）
    for policy, expected_traces in (("all", 3), ("failed", 2), ("none", 0)):
        out = tmp_path / f"report-{policy}.zip"
        assert cli.main([
            "bundle-report", str(results_path), "--output", str(out),
            "--attachments", str(attach), "--trace-policy", policy,
        ]) == 0
        with zipfile.ZipFile(out) as zf:
            names = zf.namelist()
            assert "report_viewer.html" in names
            assert "results.json" in names
            html = zf.read("report_viewer.html").decode("utf-8")
        traces_raw = re.search(
            r'<script id="qa-traces" type="application/json">(.*?)</script>', html, re.S
        ).group(1)
        assert len(json.loads(traces_raw)) == expected_traces
        assert "交互式查看器" in capsys.readouterr().out
