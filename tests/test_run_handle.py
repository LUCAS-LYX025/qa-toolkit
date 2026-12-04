"""#585 可取消 / 流式子进程执行句柄回归测试。"""
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qa_toolkit.core.run_handle import RunHandle  # noqa: E402


def _emitter_script(n: int, delay: float = 0.0) -> list:
    """生成一个逐条打印 CASE_RESULT 的子进程命令。"""
    code = f"""
import json, time, sys
for i in range({n}):
    print('CASE_RESULT::' + json.dumps({{'case_id': f'c{{i}}', 'status': 'passed'}}), flush=True)
    if {delay}: time.sleep({delay})
"""
    return [sys.executable, "-c", code]


def test_streaming_receives_cases_as_they_are_emitted():
    seen = []
    handle = RunHandle(_emitter_script(5, delay=0.05), on_case=lambda c: seen.append(c["case_id"]))
    handle.start()
    status = handle.wait(timeout=10)
    assert status == "completed"
    assert handle.returncode == 0
    assert seen == ["c0", "c1", "c2", "c3", "c4"]
    assert [c["case_id"] for c in handle.cases] == seen


def test_cancel_terminates_process_and_keeps_partial_results():
    # 20 条、每条 0.3s：取消时只应完成前几条
    handle = RunHandle(_emitter_script(20, delay=0.3))
    handle.start()
    time.sleep(0.8)
    assert handle.is_running
    assert handle.cancel() is True
    assert handle.is_running is False
    partial = handle.cases
    assert 1 <= len(partial) < 20, f"取消时应保留部分结果，实际 {len(partial)}"
    assert handle.wait(timeout=5) == "cancelled"
    # 僵尸进程检查：进程已回收
    assert handle._process.poll() is not None


def test_cancel_on_finished_process_returns_false():
    handle = RunHandle(_emitter_script(1))
    handle.start()
    assert handle.wait(timeout=10) == "completed"
    assert handle.cancel() is False


def test_global_timeout_terminates_long_run():
    handle = RunHandle(_emitter_script(100, delay=0.5))
    handle.start()
    assert handle.wait(timeout=1.0) == "timeout"
    assert handle.is_running is False
    assert len(handle.cases) < 100


def test_idle_timeout_stops_silent_process():
    # 先出一条结果，然后长时间静默
    code = """
import json, time
print('CASE_RESULT::' + json.dumps({'case_id':'first','status':'passed'}), flush=True)
time.sleep(30)
"""
    handle = RunHandle([sys.executable, "-c", code])
    handle.start()
    assert handle.wait(timeout=20, idle_timeout=1.0) == "idle_timeout"
    assert handle.last_case_id == "first"
    assert handle.is_running is False


def test_output_tail_is_bounded():
    code = "\n".join(f"print('noise line {i}', flush=True)" for i in range(500))
    handle = RunHandle([sys.executable, "-c", code], tail_limit=10)
    handle.start()
    assert handle.wait(timeout=10) == "completed"
    tail_lines = handle.output_tail.splitlines()
    assert len(tail_lines) <= 10
    assert "noise line 499" in tail_lines[-1]


def test_unparsable_case_line_goes_to_tail_not_cases():
    code = """
print('CASE_RESULT::not-json', flush=True)
print('CASE_RESULT::' + '{"case_id":"ok","status":"passed"}', flush=True)
"""
    handle = RunHandle([sys.executable, "-c", code])
    handle.start()
    assert handle.wait(timeout=10) == "completed"
    assert [c["case_id"] for c in handle.cases] == ["ok"]
    assert "CASE_RESULT::not-json" in handle.output_tail


def test_start_twice_is_rejected():
    handle = RunHandle(_emitter_script(1))
    handle.start()
    with pytest.raises(RuntimeError):
        handle.start()
    handle.cancel()


def test_finish_run_reuses_existing_parser_and_preserves_partial_on_cancel():
    """finish_run 与既有 _parse_execution_output 协议一致，取消时保留已完成用例。"""
    sys.path.insert(0, str(ROOT / "src"))
    from qa_toolkit.core.api_test_core import InterfaceAutoTestCore

    core = InterfaceAutoTestCore()
    import tempfile

    core.test_dir = tempfile.mkdtemp()
    # 写一份 manifest 让解析器能 merge case 元信息
    manifest = {
        "cases": [
            {"case_id": f"c{i}", "test_name": f"case {i}", "name": f"case {i}"}
            for i in range(10)
        ]
    }
    Path(core.test_dir, "interface_manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    handle = core.start_run(_emitter_script(10, delay=0.3))
    time.sleep(0.7)
    handle.cancel()
    result = core.finish_run(handle, "requests脚本")
    assert result["cancelled"] is True
    assert result["success"] is False
    assert "已取消" in result["error_message"]
    # 保留已完成的部分用例，未完成的用 missing 结构补齐（total 仍等于 manifest 用例数）
    assert result["total"] == 10
    assert result["passed"] >= 1
    assert result["passed"] < 10
    assert "最后完成" in result["error_message"]
