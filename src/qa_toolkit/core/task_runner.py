from __future__ import annotations

import datetime
import hashlib
import inspect
import json
import re
import traceback
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from qa_toolkit.paths import REPORTS_DIR

RUN_STATUS_QUEUED = "queued"
RUN_STATUS_RUNNING = "running"
RUN_STATUS_SUCCESS = "success"
RUN_STATUS_FAILED = "failed"
RUN_STATUS_CANCELED = "canceled"

TERMINAL_RUN_STATUSES = {
    RUN_STATUS_SUCCESS,
    RUN_STATUS_FAILED,
    RUN_STATUS_CANCELED,
}


class TaskRunCanceled(RuntimeError):
    """在任务执行过程中收到取消请求时抛出。"""


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _local_now_label() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S")


def _stable_payload_text(payload: Any) -> str:
    try:
        return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        return repr(payload)


def compute_signoff_fingerprint(
    result: Any,
    verification: Optional[Dict[str, Any]] = None,
    input_payload: Any = None,
) -> str:
    """签字内容指纹：完整结果 + 验收报告 + 输入，稳定序列化后 SHA-256。

    与 result_digest / artifact_digest 不同，这里刻意不截断，避免产物尾部变更
    被漏检（对标 MeterSphere 的「重新提审」：内容一变，签字即失效）。
    """
    payload = {
        "result": result,
        "verification": verification or {},
        "input": input_payload,
    }
    return hashlib.sha256(_stable_payload_text(payload).encode("utf-8")).hexdigest()


def _summarize_result(result: Any, max_length: int = 320) -> str:
    if result is None:
        return "任务执行完成，无返回数据。"
    if isinstance(result, dict):
        summary = result.get("summary")
        if isinstance(summary, dict):
            keys = [key for key in ["total", "passed", "failed", "errors", "finding_count", "request_count"] if key in summary]
            if keys:
                metrics = ", ".join(f"{key}={summary.get(key)}" for key in keys)
                return f"summary: {metrics}"
    text = _stable_payload_text(result)
    return text if len(text) <= max_length else f"{text[:max_length]}..."


def _sanitize_namespace(namespace: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(namespace or "").strip())
    return safe or "default"


@dataclass
class RunRecord:
    run_id: str
    tool: str
    action: str
    status: str
    created_at: str
    started_at: str = ""
    finished_at: str = ""
    input_digest: str = ""
    input_preview: str = ""
    retry_of: str = ""
    attempt: int = 1
    summary: str = ""
    error: str = ""
    cancel_requested: bool = False
    logs: List[str] = field(default_factory=list)
    # 验收驱动工作流：结果为证据，verification 为独立校验报告，签名为人工确认。
    result_digest: str = ""
    result_preview: str = ""
    verification: Dict[str, Any] = field(default_factory=dict)
    signed_off_at: str = ""
    signed_off_by: str = ""
    sign_off_note: str = ""
    # 签字时固化的产物指纹：用于「内容已变更，需重新验收」检测。
    signed_content_fingerprint: str = ""
    signed_verification_fingerprint: str = ""
    # run 时计算的完整结果指纹（不截断），用于签字后检测产物是否被改动。
    result_full_fingerprint: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class TaskRunCenter:
    """统一维护页面任务运行记录，支持状态追踪和重试。"""

    def __init__(self, history_file: Optional[Path] = None, max_records: int = 200, max_logs: int = 200):
        self.history_file = Path(history_file) if history_file else None
        self.max_records = max(20, int(max_records))
        self.max_logs = max(20, int(max_logs))
        self._records: Dict[str, RunRecord] = {}
        self._order: List[str] = []
        if self.history_file:
            self.history_file.parent.mkdir(parents=True, exist_ok=True)

    def _build_run_id(self) -> str:
        ts = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        suffix = uuid.uuid4().hex[:8]
        return f"run_{ts}_{suffix}"

    def _trim_records(self) -> None:
        while len(self._order) > self.max_records:
            oldest = self._order.pop(0)
            self._records.pop(oldest, None)

    def _persist_event(self, event: str, record: RunRecord) -> None:
        if not self.history_file:
            return
        payload = {
            "event": event,
            "event_time": _utc_now_iso(),
            "record": record.to_dict(),
        }
        try:
            with self.history_file.open("a", encoding="utf-8") as file:
                file.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
        except Exception:
            pass

    def _get_record(self, run_id: str) -> RunRecord:
        record = self._records.get(run_id)
        if not record:
            raise KeyError(f"任务 {run_id} 不存在")
        return record

    def create_run(self, tool: str, action: str, payload: Any = None, retry_of: str = "") -> str:
        payload_text = _stable_payload_text(payload or {})
        digest = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()[:16]
        preview = payload_text if len(payload_text) <= 1000 else f"{payload_text[:1000]}..."

        attempt = 1
        if retry_of and retry_of in self._records:
            attempt = max(1, int(self._records[retry_of].attempt) + 1)

        run_id = self._build_run_id()
        record = RunRecord(
            run_id=run_id,
            tool=str(tool or "").strip() or "未知工具",
            action=str(action or "").strip() or "未命名动作",
            status=RUN_STATUS_QUEUED,
            created_at=_utc_now_iso(),
            input_digest=digest,
            input_preview=preview,
            retry_of=retry_of,
            attempt=attempt,
        )
        record.logs.append(f"[{_local_now_label()}] 任务已创建，等待执行。")
        self._records[run_id] = record
        self._order.append(run_id)
        self._trim_records()
        self._persist_event("created", record)
        return run_id

    def append_log(self, run_id: str, message: str) -> None:
        record = self._get_record(run_id)
        line = f"[{_local_now_label()}] {str(message)}"
        record.logs.append(line)
        if len(record.logs) > self.max_logs:
            record.logs = record.logs[-self.max_logs :]
        self._persist_event("log", record)

    def mark_running(self, run_id: str) -> None:
        record = self._get_record(run_id)
        if record.status in TERMINAL_RUN_STATUSES:
            return
        record.status = RUN_STATUS_RUNNING
        record.started_at = _utc_now_iso()
        self.append_log(run_id, "任务开始执行。")
        self._persist_event("running", record)

    def mark_success(self, run_id: str, summary: str = "") -> None:
        record = self._get_record(run_id)
        record.status = RUN_STATUS_SUCCESS
        record.finished_at = _utc_now_iso()
        record.summary = summary
        record.error = ""
        self.append_log(run_id, "任务执行完成。")
        self._persist_event("success", record)

    def mark_failed(self, run_id: str, error: str) -> None:
        record = self._get_record(run_id)
        record.status = RUN_STATUS_FAILED
        record.finished_at = _utc_now_iso()
        record.error = str(error or "未知错误")
        self.append_log(run_id, f"任务执行失败: {record.error}")
        self._persist_event("failed", record)

    def mark_canceled(self, run_id: str, reason: str = "用户取消任务") -> None:
        record = self._get_record(run_id)
        if record.status in TERMINAL_RUN_STATUSES:
            return
        record.status = RUN_STATUS_CANCELED
        record.finished_at = _utc_now_iso()
        record.cancel_requested = True
        self.append_log(run_id, reason)
        self._persist_event("canceled", record)

    def cancel(self, run_id: str, reason: str = "用户取消任务") -> bool:
        try:
            record = self._get_record(run_id)
        except KeyError:
            return False
        if record.status in TERMINAL_RUN_STATUSES:
            return False
        record.cancel_requested = True
        if record.status == RUN_STATUS_QUEUED:
            self.mark_canceled(run_id, reason)
        else:
            self.append_log(run_id, f"收到取消请求: {reason}")
        return True

    def ensure_not_canceled(self, run_id: str) -> None:
        record = self._get_record(run_id)
        if record.cancel_requested:
            raise TaskRunCanceled("任务已取消")

    def _invoke_executor(self, executor: Callable[..., Any], logger: Callable[[str], None]) -> Any:
        try:
            signature = inspect.signature(executor)
            positional = [
                p for p in signature.parameters.values()
                if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
            ]
            # 只有恰好接受 1 个必填位置参数的 executor 才注入 logger；
            # 0 参数 / 仅 **kwargs / 多参数 都按无参调用，避免 TypeError。
            required = [p for p in positional if p.default is p.empty]
            accepts_one = len(required) == 1 and len(positional) >= 1
            if accepts_one:
                try:
                    return executor(logger)
                except TypeError:
                    return executor()
            return executor()
        except (ValueError, TypeError):
            return executor()

    def run(self, run_id: str, executor: Callable[..., Any]) -> Any:
        self.ensure_not_canceled(run_id)
        self.mark_running(run_id)
        try:
            result = self._invoke_executor(executor, lambda message: self.append_log(run_id, message))
            result_text = _stable_payload_text(result)
            record = self._get_record(run_id)
            record.result_digest = hashlib.sha256(result_text.encode("utf-8")).hexdigest()[:16]
            record.result_full_fingerprint = hashlib.sha256(result_text.encode("utf-8")).hexdigest()
            record.result_preview = result_text if len(result_text) <= 2000 else f"{result_text[:2000]}..."
            if record.cancel_requested:
                self.mark_canceled(run_id, "任务在执行过程中收到取消请求。")
                return result
            self.mark_success(run_id, _summarize_result(result))
            return result
        except TaskRunCanceled as exc:
            self.mark_canceled(run_id, str(exc))
            return None
        except Exception as exc:
            self.mark_failed(run_id, str(exc))
            self.append_log(run_id, traceback.format_exc(limit=6))
            raise

    def submit(
        self,
        tool: str,
        action: str,
        payload: Any,
        executor: Callable[..., Any],
        retry_of: str = "",
    ) -> Dict[str, Any]:
        run_id = self.create_run(tool=tool, action=action, payload=payload, retry_of=retry_of)
        result = self.run(run_id, executor)
        return {"run_id": run_id, "status": self._get_record(run_id).status, "result": result}

    def retry(self, run_id: str, payload: Any, executor: Callable[..., Any]) -> Dict[str, Any]:
        record = self._get_record(run_id)
        return self.submit(
            tool=record.tool,
            action=record.action,
            payload=payload,
            executor=executor,
            retry_of=record.run_id,
        )

    def attach_verification(self, run_id: str, report: Dict[str, Any]) -> None:
        """把一次独立校验报告附到运行记录，并写入审计日志。"""
        record = self._get_record(run_id)
        record.verification = dict(report or {})
        passed = bool(record.verification.get("automated_passed", False))
        self.append_log(run_id, f"验收校验完成：{'通过' if passed else '未通过'}")
        self._persist_event("verification", record)

    def sign_off(self, run_id: str, *, by: str = "", note: str = "") -> bool:
        """人工签字确认交付。

        门槛：任务成功 + 附了验收报告 + 机器可判定项全部通过。
        语义类（manual）项目不阻止签字，由签字人明确承担确认责任。
        """
        record = self._get_record(run_id)
        if record.status != RUN_STATUS_SUCCESS:
            return False
        verification = record.verification or {}
        if not verification or not verification.get("automated_passed", False):
            return False
        record.signed_off_at = _utc_now_iso()
        record.signed_off_by = str(by or "本机用户").strip() or "本机用户"
        record.sign_off_note = str(note or "")[:500]
        # 固化签字时的产物与验收报告指纹；内容后续变更即可判定「需重验」。
        record.signed_content_fingerprint = record.result_full_fingerprint or record.result_digest
        record.signed_verification_fingerprint = hashlib.sha256(
            _stable_payload_text(verification).encode("utf-8")
        ).hexdigest()
        self.append_log(run_id, f"验收签字：{record.signed_off_by} 确认交付")
        self._persist_event("sign_off", record)
        return True

    def revoke_sign_off(self, run_id: str) -> bool:
        """撤销签字；撤销后仍保留审计事件与验收报告。"""
        record = self._get_record(run_id)
        if not record.signed_off_at:
            return False
        record.signed_off_at = ""
        record.signed_off_by = ""
        record.sign_off_note = ""
        record.signed_content_fingerprint = ""
        record.signed_verification_fingerprint = ""
        self.append_log(run_id, "验收签字已撤销。")
        self._persist_event("sign_off_revoked", record)
        return True

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        record = self._records.get(run_id)
        return record.to_dict() if record else None

    def list_runs(self, tool: str = "", limit: int = 20) -> List[Dict[str, Any]]:
        try:
            limit = max(1, int(limit))
        except (TypeError, ValueError, OverflowError):
            limit = 20
        rows: List[Dict[str, Any]] = []
        for run_id in reversed(self._order):
            record = self._records.get(run_id)
            if not record:
                continue
            if tool and record.tool != tool:
                continue
            rows.append(record.to_dict())
            if len(rows) >= limit:
                break
        return rows


def get_session_task_runner(namespace: str = "default") -> TaskRunCenter:
    import streamlit as st

    safe_namespace = _sanitize_namespace(namespace)
    session_key = f"_task_run_center_{safe_namespace}"
    if session_key not in st.session_state:
        history_file = REPORTS_DIR / "task_runs" / f"{safe_namespace}.jsonl"
        st.session_state[session_key] = TaskRunCenter(history_file=history_file)
    return st.session_state[session_key]
