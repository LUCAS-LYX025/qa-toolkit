"""轻量执行历史（对标 Allure 的 history 目录 + 趋势/回归/Flaky 标记）。

设计取舍（见 DESIGN.md）：
- 纯 JSONL 文件（`workspace/reports/case_history.jsonl`），零数据库，append-only；
- 每次执行写一行 run 记录（含用例级状态），按 max_runs 滚动保留，单机可控；
- 回归/修复/Flaky 只做「与上一次对比」和「状态翻转计数」，规则与 Allure 对齐：
  翻转 ≥2 次才算 Flaky，一次失败不算。
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from qa_toolkit.paths import REPORTS_DIR

HISTORY_FILE = REPORTS_DIR / "case_history.jsonl"
MAX_RUNS = 50
TREND_LIMIT = 10


def _now_iso() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def append_run(test_results: Dict[str, Any], history_file: Optional[Path] = None) -> Dict[str, Any]:
    """把一次执行结果追加进历史，返回本次写入的 run 记录。"""
    path = Path(history_file) if history_file else HISTORY_FILE
    path.parent.mkdir(parents=True, exist_ok=True)

    details = [d for d in (test_results.get("test_details") or []) if isinstance(d, dict)]
    cases = []
    for detail in details:
        cases.append({
            "case_id": str(detail.get("case_id") or detail.get("name") or ""),
            "name": str(detail.get("name") or detail.get("test_name") or ""),
            "status": str(detail.get("status") or "unknown"),
            "response_time": round(float(detail.get("response_time") or 0.0), 4),
            "error": str(detail.get("error") or "")[:300],
        })
    total = _safe_int(test_results.get("total"), len(cases))
    passed = _safe_int(test_results.get("passed"))
    failed = _safe_int(test_results.get("failed"))
    errors = _safe_int(test_results.get("errors"))
    if total == 0 and cases:
        total = len(cases)
    if passed == 0 and failed == 0 and errors == 0 and cases:
        passed = sum(1 for c in cases if c["status"] == "passed")
        failed = sum(1 for c in cases if c["status"] == "failed")
        errors = sum(1 for c in cases if c["status"] == "error")

    record = {
        "timestamp": _now_iso(),
        "total": total,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "pass_rate": round(passed / total * 100, 1) if total else 0.0,
        "cases": cases,
    }
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
    trim_history(path)
    return record


def trim_history(history_file: Optional[Path] = None, max_runs: int = MAX_RUNS) -> None:
    """只保留最近 max_runs 次执行，防文件无限膨胀。"""
    path = Path(history_file) if history_file else HISTORY_FILE
    if not path.exists():
        return
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(lines) <= max_runs:
        return
    path.write_text("\n".join(lines[-max_runs:]) + "\n", encoding="utf-8")


def load_history(limit: int = TREND_LIMIT, history_file: Optional[Path] = None) -> List[Dict[str, Any]]:
    """读取最近 limit 次执行记录（时间正序）。"""
    path = Path(history_file) if history_file else HISTORY_FILE
    if not path.exists():
        return []
    runs: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            runs.append(item)
    return runs[-limit:] if limit > 0 else runs


def pass_rate_trend(limit: int = TREND_LIMIT, history_file: Optional[Path] = None) -> List[Dict[str, Any]]:
    """返回 [{timestamp, pass_rate, total, passed, failed, errors}]，时间正序。"""
    return [
        {
            "timestamp": run.get("timestamp", ""),
            "pass_rate": float(run.get("pass_rate") or 0.0),
            "total": _safe_int(run.get("total")),
            "passed": _safe_int(run.get("passed")),
            "failed": _safe_int(run.get("failed")),
            "errors": _safe_int(run.get("errors")),
        }
        for run in load_history(limit, history_file)
    ]


def analyze_case_marks(history_file: Optional[Path] = None, max_lookback: int = 10) -> Dict[str, str]:
    """基于历史给每个用例打标。

    返回 {case_id: mark}，mark 取值：
    - "regressed"：上一次非失败、本次失败（回归）
    - "fixed"：上一次失败、本次通过（修复）
    - "flaky"：近 N 次中状态翻转 ≥2 次
    - "always_fail"：近 N 次一直失败
    - ""：无标记
    规则与 Allure 对齐：单次状态变化不算 Flaky。
    """
    runs = load_history(max_lookback, history_file)
    if not runs:
        return {}
    latest = runs[-1]
    previous = runs[-2] if len(runs) >= 2 else None

    prev_status: Dict[str, str] = {}
    if previous:
        for case in previous.get("cases") or []:
            if isinstance(case, dict) and case.get("case_id"):
                prev_status[str(case["case_id"])] = str(case.get("status") or "")

    # 收集每个用例的状态序列（时间正序）
    sequences: Dict[str, List[str]] = {}
    for run in runs:
        for case in run.get("cases") or []:
            if not isinstance(case, dict):
                continue
            case_id = str(case.get("case_id") or "")
            if not case_id:
                continue
            sequences.setdefault(case_id, []).append(str(case.get("status") or ""))

    marks: Dict[str, str] = {}
    for case in latest.get("cases") or []:
        if not isinstance(case, dict):
            continue
        case_id = str(case.get("case_id") or "")
        if not case_id:
            continue
        status = str(case.get("status") or "")
        prev = prev_status.get(case_id, "")
        mark = ""
        seq = sequences.get(case_id) or []
        # 翻转计数：相邻两次状态不同且双方都属于 P/F/E 三态
        meaningful = [s for s in seq if s in ("passed", "failed", "error")]
        flips = sum(1 for a, b in zip(meaningful, meaningful[1:]) if a != b)
        # Flaky 优先（与 Allure 对齐）：状态来回翻转 ≥2 次，即使本次相对上次是回归
        if flips >= 2 and status in ("failed", "error"):
            mark = "flaky"
        elif status == "passed" and prev in ("failed", "error"):
            mark = "fixed"
        elif status in ("failed", "error") and prev and prev not in ("failed", "error"):
            mark = "regressed"
        elif meaningful and all(s in ("failed", "error") for s in meaningful[-min(3, len(meaningful)):]):
            mark = "always_fail"
        marks[case_id] = mark
    return marks
