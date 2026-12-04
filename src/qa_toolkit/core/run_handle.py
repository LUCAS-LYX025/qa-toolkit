"""可取消、流式读取的子进程执行句柄（#585）。

设计取舍：
- 不碰既有的 ``InterfaceAutoTestCore._run_command``（subprocess.run，8 个消费模块
  依赖其同步语义与返回结构），而是提供独立的 ``RunHandle`` 供长任务场景使用。
- stdout 逐行读取：识别 ``CASE_RESULT::`` 行协议，回调推送进度；非协议行只保留
  末尾 N 行（有界内存），避免 ``capture_output=True`` 的全量缓冲。
- 取消采用 ``terminate()`` → 宽限期后 ``kill()`` → ``wait()`` 回收，杜绝僵尸进程。
- 两级超时：全局预算 deadline + 单用例空闲看门狗（距上一条结果的最长等待）。
"""
from __future__ import annotations

import subprocess
import threading
import time
from collections import deque
from typing import Any, Callable, Deque, Dict, List, Optional

CASE_RESULT_MARKER = "CASE_RESULT::"


class RunHandle:
    """一次子进程执行的可取消句柄。

    参数:
        command:  argv 列表。
        cwd:       工作目录。
        on_case:   每解析出一条 ``CASE_RESULT::`` 时回调（进度展示用，不承载正确性）。
        on_line:   每一行输出的可选回调。
        tail_limit: 非结果行保留的最大条数（有界缓冲）。
        grace_seconds: terminate 后等待自愿退出的秒数，超时才 kill。
    """

    def __init__(
        self,
        command: List[str],
        cwd: Optional[str] = None,
        *,
        on_case: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_line: Optional[Callable[[str], None]] = None,
        tail_limit: int = 100,
        grace_seconds: float = 5.0,
    ) -> None:
        self.command = command
        self.cwd = cwd
        self.on_case = on_case
        self.on_line = on_line
        self.tail_limit = max(1, tail_limit)
        self.grace_seconds = grace_seconds

        self._process: Optional[subprocess.Popen] = None
        self._cancelled = threading.Event()
        self._cases: List[Dict[str, Any]] = []
        self._tail: Deque[str] = deque(maxlen=self.tail_limit)
        self._lock = threading.Lock()
        self._reader: Optional[threading.Thread] = None
        self._last_case_id: Optional[str] = None
        self._last_progress_at = time.monotonic()
        self.started_at: float = 0.0

    # --- 生命周期 ---------------------------------------------------------
    def start(self) -> None:
        """启动子进程（非阻塞）。"""
        if self._process is not None:
            raise RuntimeError("RunHandle 已经启动")
        self._process = subprocess.Popen(
            self.command,
            cwd=self.cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,  # 合并 stderr，单管道避免双管道读取死锁
            text=True,
            bufsize=1,
        )
        self.started_at = time.time()
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _read_loop(self) -> None:
        """逐行读取并解析结果协议；运行在后台线程。"""
        assert self._process is not None and self._process.stdout is not None
        for line in self._process.stdout:
            line = line.rstrip("\n")
            if self.on_line:
                self.on_line(line)
            if CASE_RESULT_MARKER in line:
                raw = line.split(CASE_RESULT_MARKER, 1)[1].strip()
                try:
                    import json

                    payload = json.loads(raw)
                except Exception:
                    self._append_tail(line)
                    continue
                case_id = payload.get("case_id")
                with self._lock:
                    self._cases.append(payload)
                    if case_id:
                        self._last_case_id = case_id
                    self._last_progress_at = time.monotonic()
                if self.on_case:
                    self.on_case(payload)
            else:
                self._append_tail(line)

    def _append_tail(self, line: str) -> None:
        with self._lock:
            self._tail.append(line)

    def wait(
        self,
        timeout: Optional[float] = None,
        idle_timeout: Optional[float] = None,
    ) -> str:
        """等待进程结束。

        返回状态：``completed`` / ``cancelled`` / ``timeout`` / ``idle_timeout``。
        ``timeout`` 为全局预算；``idle_timeout`` 为距上一条 CASE_RESULT 的最长等待。
        """
        if self._process is None:
            raise RuntimeError("RunHandle 尚未启动")
        deadline = time.monotonic() + timeout if timeout else None
        while True:
            if self._cancelled.is_set():
                self._terminate_and_reap()
                return "cancelled"
            rc = self._process.poll()
            if rc is not None:
                if self._reader:
                    self._reader.join(timeout=2)
                return "completed"
            now = time.monotonic()
            if deadline and now >= deadline:
                self._terminate_and_reap()
                return "timeout"
            if idle_timeout:
                with self._lock:
                    last = self._last_progress_at
                if now - last >= idle_timeout:
                    self._terminate_and_reap()
                    return "idle_timeout"
            time.sleep(0.05)

    def cancel(self) -> bool:
        """请求取消；返回 True 表示确实终止了一个正在运行的进程。"""
        if self._process is None or self._process.poll() is not None:
            return False
        self._cancelled.set()
        self._terminate_and_reap()
        return True

    def _terminate_and_reap(self) -> None:
        """terminate → 宽限期 → kill → wait 回收，避免僵尸进程。"""
        proc = self._process
        if proc is None:
            return
        if proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
            try:
                proc.wait(timeout=self.grace_seconds)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
        if self._reader:
            self._reader.join(timeout=2)

    # --- 结果读取 ---------------------------------------------------------
    @property
    def cases(self) -> List[Dict[str, Any]]:
        """已完成（收到 CASE_RESULT）的用例结果快照。"""
        with self._lock:
            return list(self._cases)

    @property
    def output_tail(self) -> str:
        """有界保留的非结果输出。"""
        with self._lock:
            return "\n".join(self._tail)

    @property
    def last_case_id(self) -> Optional[str]:
        """最后一条结果的 case_id（用于超时/取消错误定位）。"""
        with self._lock:
            return self._last_case_id

    @property
    def returncode(self) -> Optional[int]:
        return self._process.returncode if self._process else None

    @property
    def is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None
