"""交互式报告查看器（TypeScript 前端，单文件离线产物）的 Python 侧装配。

设计边界：Python 只负责把 results.json 与 trace 附件内联进已经构建好的
HTML 模板，渲染逻辑全部在 web/report-viewer/viewer.ts 里。模板是随包发布的
静态资源，使用者不需要 Node / npm，也不需要联网。

旧通道 report_generator.py 的静态 HTML 报告保持并行，不替换、不改动。
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Union

_TEMPLATE_PATH = Path(__file__).parent / "viewer" / "report_viewer.html"
_RESULTS_MARKER = "__QA_RESULTS_JSON__"
_TRACES_MARKER = "__QA_TRACES_JSON__"


def _json_safe(value: Any) -> Any:
    """递归清掉 JSON.parse 不接受的值（NaN/Inf、非字符串 key、不可序列化对象）。"""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return str(value)


def _json_for_html(value: Any) -> str:
    """序列化并防止 </script> 提前闭合；JSON 里 \\/ 是合法转义，不影响解析。"""
    text = json.dumps(_json_safe(value), ensure_ascii=False, default=str)
    return (
        text.replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def load_trace_files(
    attachment_dir: Union[str, Path, None], max_files: int = 200, max_bytes: int = 8 * 1024 * 1024
) -> List[Dict[str, Any]]:
    """从附件目录读 {case_id}_trace.json，失败静默跳过；带数量/体积上限。"""
    if not attachment_dir:
        return []
    directory = Path(attachment_dir)
    if not directory.is_dir():
        return []

    traces: List[Dict[str, Any]] = []
    total = 0
    for path in sorted(directory.rglob("*_trace.json")):
        if len(traces) >= max_files or total >= max_bytes:
            break
        if not path.is_file():
            continue
        try:
            size = path.stat().st_size
            if size > max_bytes or total + size > max_bytes:
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        phases = payload.get("phases")
        if not isinstance(phases, list):
            continue
        total += size
        traces.append(
            {
                "case_id": str(payload.get("case_id") or ""),
                "test_name": str(payload.get("test_name") or ""),
                "status": str(payload.get("status") or ""),
                "phases": phases,
            }
        )
    return traces


def render_viewer_html(
    results: Dict[str, Any],
    traces: Optional[Iterable[Dict[str, Any]]] = None,
    attachment_dir: Union[str, Path, None] = None,
) -> str:
    """返回内联合部数据的单文件 HTML；模板缺失或损坏时返回空串（优雅降级）。"""
    try:
        template = _TEMPLATE_PATH.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    if _RESULTS_MARKER not in template or _TRACES_MARKER not in template:
        return ""

    trace_items = list(traces) if traces is not None else load_trace_files(attachment_dir)
    html = template.replace(_RESULTS_MARKER, _json_for_html(results or {}))
    html = html.replace(_TRACES_MARKER, _json_for_html(trace_items))
    return html


def write_viewer_html(
    output_path: Union[str, Path],
    results: Dict[str, Any],
    attachment_dir: Union[str, Path, None] = None,
) -> str:
    """写出查看器 HTML，返回路径；模板不可用时返回空串，由调用方决定是否降级。"""
    html = render_viewer_html(results, attachment_dir=attachment_dir)
    if not html:
        return ""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    return str(target)
