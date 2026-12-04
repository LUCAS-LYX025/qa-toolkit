"""报告匿名化交付（对标 coverity_metrics 的 --anonymize + 稳定 mapping）。

设计取舍（见 DESIGN.md 第 42 节）：
- 默认关闭，只有显式 ``--anonymize`` 才替换，避免把可读性当默认代价；
- 用例名与 ID 映射为 ``case_NNN``，同一原值跨多次导出保持同一个 ID（稳定映射），
  便于第三方长期对比趋势；
- mapping 单独写 zip 外，绝不进产物包，否则匿名化等于没做；
- 只处理 test_details 里的 test_name/case_id/name 与 trace 的同名键，范围收敛可审计。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union

ANON_KEY = "test_name"
CASE_KEY = "case_id"
_KEYS = (ANON_KEY, CASE_KEY, "name")


def empty_mapping() -> Dict[str, Any]:
    return {"version": 1, "names": {}}


def load_mapping(path: Optional[Union[str, Path]]) -> Dict[str, Any]:
    """读取已有 mapping；不存在或损坏时返回空映射（不静默吞掉有效内容）。"""
    if not path:
        return empty_mapping()
    target = Path(path)
    if not target.exists():
        return empty_mapping()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return empty_mapping()
    if not isinstance(payload, dict) or not isinstance(payload.get("names"), dict):
        return empty_mapping()
    return {"version": 1, "names": {str(k): str(v) for k, v in payload["names"].items()}}


def write_mapping(path: Union[str, Path], mapping: Mapping[str, Any]) -> str:
    """原子写 mapping 到 zip 外，并收紧权限（仅属主可读），返回路径。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {"version": 1, "names": dict(mapping.get("names") or {})},
        ensure_ascii=False, indent=2, sort_keys=True,
    )
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(payload, encoding="utf-8")
    os.replace(tmp, target)
    try:
        target.chmod(0o600)
    except OSError:
        pass
    return str(target)


def anonymize_payloads(
    results: Dict[str, Any],
    traces: Optional[List[Dict[str, Any]]] = None,
    mapping: Optional[Mapping[str, Any]] = None,
    prefix: str = "case_",
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[str, Any]]:
    """把用例名/ID 替换为稳定别名，返回 (匿名 results, 匿名 traces, mapping)。

    原 mapping 会被复用，保证同一原值跨导出得到同一别名；names 只增不改，
    第三方拿到 zip 但拿不到 mapping 时无法反推真实用例名。
    """
    names: Dict[str, str] = {
        str(k): str(v) for k, v in (mapping or {}).get("names", {}).items()
        if isinstance(k, str) and isinstance(v, str)
    }

    def alias(value: Any) -> Any:
        if value is None or isinstance(value, (int, float, bool)):
            return value
        text = str(value)
        if not text:
            return text
        # 已经是别名就原样返回：CLI 会先匿名 results、再连同 trace 匿名一次，
        # 这里必须幂等，否则第二次会把 case_002 又映射成 case_004。
        if text in names.values():
            return text
        if text in names:
            return names[text]
        number = len(names) + 1
        names[text] = f"{prefix}{number:03d}"
        return names[text]

    def scrub(record: Any) -> Any:
        if not isinstance(record, dict):
            return record
        clone = dict(record)
        for key in _KEYS:
            if key in clone:
                clone[key] = alias(clone[key])
        return clone

    safe_results = dict(results or {})
    details = safe_results.get("test_details")
    if isinstance(details, list):
        safe_results["test_details"] = [scrub(d) for d in details]

    safe_traces: List[Dict[str, Any]] = []
    for trace in traces or []:
        if not isinstance(trace, dict):
            continue
        safe_traces.append(scrub(trace))

    return safe_results, safe_traces, {"version": 1, "names": names}
