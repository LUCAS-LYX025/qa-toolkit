"""对标 DevPulse / coverity_metrics / MantisBT 的回归锁。

覆盖三件事：
1. DevPulse 式结果型健康分（KPI 归一、四档分层、偏移护栏）；
2. coverity_metrics 式离线报告回灌（ZIP 反向渲染、匿名化稳定映射、大表格上限）；
3. MantisBT 式分层配置（默认 + 用户覆盖、未知键告警、写入前备份）。
"""
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit import cli
from qa_toolkit.config import settings as app_settings
from qa_toolkit.core import metric_health as mh
from qa_toolkit.core import report_anonymizer as anon
from qa_toolkit.reporting import report_viewer as rv


# ---------- DevPulse：结果型健康分 ----------

class _Row:
    def __init__(self, rate, total, high, count):
        self.timeout_rate, self.total_timeout = rate, total
        self.high_timeout, self.count = high, count


class _Detail:
    def __init__(self, duration, threshold):
        self.duration_hours, self.threshold_hours = duration, threshold


def test_normalize_kpi_clamps_to_elite_and_alert():
    low = mh.KpiSpec("x", "低好", "%", 5, 10, 30)
    high = mh.KpiSpec("x", "高好", "%", 95, 90, 60, lower_is_better=False)
    assert mh.normalize_kpi(low) == 100.0
    assert mh.normalize_kpi(high) == 100.0
    assert mh.normalize_kpi(mh.KpiSpec("x", "低好", "%", 50, 10, 30)) == 0.0
    mid = mh.normalize_kpi(mh.KpiSpec("x", "低好", "%", 20, 10, 30))
    assert 49.0 < mid < 51.0


def test_normalize_kpi_degenerate_thresholds_do_not_divide_by_zero():
    spec = mh.KpiSpec("x", "低好", "%", 5, 10, 10)
    assert mh.normalize_kpi(spec) == 100.0
    assert mh.normalize_kpi(mh.KpiSpec("x", "低好", "%", 11, 10, 10)) == 0.0


def test_band_for_score_boundaries():
    assert mh.band_for_score(95)["code"] == "Elite"
    assert mh.band_for_score(75)["code"] == "Strong"
    assert mh.band_for_score(60)["code"] == "Moderate"
    assert mh.band_for_score(0)["code"] == "Alert"


def test_build_tracking_snapshot_uses_only_outcome_metrics():
    snapshot = mh.build_tracking_snapshot(
        [_Row(5, 0, 0, 10), _Row(15, 1, 1, 10)],
        [_Detail(30, 24)],
        generated_at="2026-12-04 10:00:00",
    )
    assert [k["key"] for k in snapshot["kpis"]] == [
        "timeout_rate", "high_share", "affected_rate", "overrun_ratio",
    ]
    assert snapshot["generated_at"] == "2026-12-04 10:00:00"
    assert 0 <= snapshot["score"] <= 100
    assert snapshot["band"]["code"] in {"Elite", "Strong", "Moderate", "Alert"}


def test_empty_tracking_snapshot_does_not_crash():
    snapshot = mh.build_tracking_snapshot([], [])
    assert snapshot["score"] == 100.0  # 没有超时项，四个 KPI 都在 Elite 侧
    assert snapshot["kpis"][0]["value"] == 0.0


def test_detect_shift_requires_baseline():
    current = {"score": 50, "band": {"code": "Moderate"}}
    assert mh.detect_shift(current, None) == []
    assert mh.detect_shift(current, {}) == []


def test_detect_shift_reports_band_drop_and_big_score_drop():
    current = {
        "score": 50,
        "band": {"code": "Alert", "label": "告警"},
        "kpis": [{"key": "timeout_rate", "label": "超时响应率", "score": 30}],
    }
    baseline = {
        "score": 95,
        "band": {"code": "Elite", "label": "卓越"},
        "kpis": [{"key": "timeout_rate", "label": "超时响应率", "score": 90}],
    }
    shifts = mh.detect_shift(current, baseline)
    assert any("Elite" in s and "Alert" in s for s in shifts)
    assert any("综合健康分下降" in s for s in shifts)
    assert any("超时响应率" in s for s in shifts)


# ---------- coverity_metrics：离线回灌 + 匿名化 ----------

def _bundle(tmp_path, results, traces=()):
    path = tmp_path / "bundle.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("results.json", json.dumps(results, ensure_ascii=False))
        for name, payload in traces:
            archive.writestr(f"attachments/{name}", json.dumps(payload, ensure_ascii=False))
    return path


def test_load_bundle_payload_roundtrip(tmp_path):
    bundle = _bundle(
        tmp_path,
        {"total": 1, "test_details": [{"case_id": "c1", "status": "passed"}]},
        [("c1_trace.json", {"case_id": "c1", "phases": [{"phase": "request"}]})],
    )
    results, traces = rv.load_bundle_payload(bundle)
    assert results["total"] == 1
    assert traces[0]["case_id"] == "c1"


def test_load_bundle_payload_rejects_corrupt_zip(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_text("not a zip", encoding="utf-8")
    assert rv.load_bundle_payload(bad) == ({}, [])


def test_load_bundle_payload_has_size_guardrail(tmp_path):
    huge = tmp_path / "huge.zip"
    with zipfile.ZipFile(huge, "w") as archive:
        archive.writestr("results.json", "x" * (1024 * 1024))
    assert rv.load_bundle_payload(huge, max_results_bytes=1000) == ({}, [])


def test_report_from_zip_cli_restores_html(tmp_path, capsys):
    bundle = _bundle(
        tmp_path,
        {"total": 2, "passed": 1, "failed": 1, "test_details": [
            {"case_id": "c1", "status": "passed"}, {"case_id": "c2", "status": "failed"},
        ]},
        [("c2_trace.json", {"case_id": "c2", "phases": [{"phase": "assertion"}]})],
    )
    output = tmp_path / "restored.html"
    code = cli.main(["report-from-zip", str(bundle), "--output", str(output)])
    assert code == 0
    html = output.read_text(encoding="utf-8")
    assert "接口测试报告" in html
    assert '"case_id": "c2"' in html


def test_report_from_zip_missing_bundle_returns_2(tmp_path):
    assert cli.main(["report-from-zip", str(tmp_path / "none.zip")]) == 2


def test_anonymize_mapping_is_stable_and_idempotent():
    payload = {"test_details": [{"case_id": "真实ID", "test_name": "登录用例"}]}
    traces = [{"case_id": "真实ID", "test_name": "登录用例", "phases": []}]
    first, first_traces, mapping = anon.anonymize_payloads(payload, traces)
    again, again_traces, mapping2 = anon.anonymize_payloads(first, first_traces, mapping)
    assert first["test_details"][0]["case_id"] == again["test_details"][0]["case_id"]
    assert again_traces[0]["test_name"] == first_traces[0]["test_name"]
    assert mapping2 == mapping
    assert "真实ID" not in json.dumps(again, ensure_ascii=False)


def test_anonymize_bundle_mapping_outside_zip(tmp_path, capsys):
    results = tmp_path / "results.json"
    results.write_text(json.dumps({
        "total": 1, "test_details": [{"case_id": "真实ID", "test_name": "登录用例", "status": "passed"}],
    }, ensure_ascii=False), encoding="utf-8")
    attach = tmp_path / "attach"
    attach.mkdir()
    (attach / "真实ID_trace.json").write_text(json.dumps({
        "case_id": "真实ID", "test_name": "登录用例", "phases": [{"phase": "request"}],
    }, ensure_ascii=False), encoding="utf-8")
    mapping_file = tmp_path / "mapping.json"
    out = tmp_path / "anon.zip"
    code = cli.main([
        "bundle-report", str(results), "--output", str(out),
        "--anonymize", "--mapping-file", str(mapping_file),
        "--attachments", str(attach),
    ])
    assert code == 0
    assert mapping_file.is_file()
    names = json.loads(mapping_file.read_text(encoding="utf-8"))["names"]
    assert "真实ID" in names and "登录用例" in names
    with zipfile.ZipFile(out) as archive:
        names_in_zip = archive.namelist()
        assert "mapping.json" not in names_in_zip
        assert "report_viewer.html" in names_in_zip
        # 原始附件不进包（附件 JSON 会绕过脱敏）
        assert not any(n.startswith("attachments/") for n in names_in_zip)
        packed = archive.read("results.json").decode("utf-8")
        assert "真实ID" not in packed


def test_bundle_report_defaults_to_no_anonymization(tmp_path):
    results = tmp_path / "results.json"
    results.write_text(json.dumps({
        "total": 1, "test_details": [{"case_id": "真实ID", "test_name": "登录用例"}],
    }, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "plain.zip"
    assert cli.main(["bundle-report", str(results), "--output", str(out)]) == 0
    with zipfile.ZipFile(out) as archive:
        assert "真实ID" in archive.read("results.json").decode("utf-8")
    assert not (tmp_path / "plain.zip.mapping.json").exists()


def test_viewer_has_table_row_cap_and_toggle():
    html = rv._TEMPLATE_PATH.read_text(encoding="utf-8")
    assert "TABLE_ROW_CAP = 50" in html
    assert "qa-cap-toggle" in html


# ---------- MantisBT：分层配置 ----------

def test_deep_merge_ignores_unknown_keys_with_warning():
    warnings = []
    merged = app_settings.deep_merge(
        {"a": {"b": 1, "c": 2}}, {"a": {"b": 9, "typo": 3}, "ghost": 1}, warnings,
    )
    assert merged == {"a": {"b": 9, "c": 2}}
    assert any("a.typo" in w for w in warnings)
    assert any("ghost" in w for w in warnings)


def test_load_settings_falls_back_on_corrupt_user_file(tmp_path):
    user = tmp_path / "settings.json"
    user.write_text("{not json", encoding="utf-8")
    merged, warnings = app_settings.load_settings(user)
    assert merged["tracking"]["max_items"] == app_settings.DEFAULT_SETTINGS["tracking"]["max_items"]
    assert warnings


def test_write_user_settings_backs_up_existing_file(tmp_path):
    user = tmp_path / "settings.json"
    user.write_text('{"tracking": {"max_items": 1}}', encoding="utf-8")
    written = app_settings.write_user_settings({"tracking": {"max_items": 2}}, user)
    assert Path(written).read_text(encoding="utf-8").find("2") > 0
    backups = list(tmp_path.glob("settings.json.*.bak"))
    assert len(backups) == 1


def test_settings_cli_show_and_init(tmp_path, capsys):
    user = tmp_path / "settings.json"
    assert cli.main(["settings", "--user", str(user), "--action", "show"]) == 0
    shown = capsys.readouterr().out
    assert '"max_items"' in shown
    assert cli.main(["settings", "--user", str(user), "--action", "init"]) == 0
    assert user.is_file()
    assert cli.main(["settings", "--user", str(user), "--action", "backup"]) == 0
    assert list(tmp_path.glob("settings.json.*.bak"))
