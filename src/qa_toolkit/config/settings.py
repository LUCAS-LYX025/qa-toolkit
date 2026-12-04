"""分层配置：内置默认 + 用户覆盖（对标 MantisBT 的 config_defaults / config_inc）。

设计取舍（见 DESIGN.md 第 42 节）：
- 默认值随代码升级，用户层单独放在可写目录，升级不会被覆盖（MantisBT 的核心约定）；
- 用户层只覆盖已知键，未知键告警而不是静默生效，避免拼错键还以为改了配置；
- 写入走「临时文件 + os.replace」原子替换，已有文件先备份成 ``.bak``，
  对应 MantisBT 升级前必须备份的纪律；权限收紧到仅属主可读。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from qa_toolkit.paths import WORKSPACE_DIR

DEFAULT_SETTINGS: Dict[str, Any] = {
    "tracking": {"max_items": 20000, "default_verify_ssl": True},
    "report": {"table_row_cap": 50, "max_trace_files": 200},
    "health": {"bands": {"elite": 90, "strong": 75, "moderate": 60}},
    "execution": {"default_timeout_seconds": 10, "max_retry_times": 5},
}


def user_settings_path(path: Optional[Any] = None) -> Path:
    return Path(path) if path else WORKSPACE_DIR / "settings.json"


def deep_merge(
    defaults: Dict[str, Any],
    overrides: Dict[str, Any],
    warnings: Optional[list] = None,
    _prefix: str = "",
) -> Dict[str, Any]:
    """深合并：只接受 defaults 里已有的键，未知键记入 warnings。"""
    result = dict(defaults)
    for key, value in (overrides or {}).items():
        full = f"{_prefix}.{key}" if _prefix else str(key)
        if key not in result:
            if warnings is not None:
                warnings.append(f"未知配置项 {full}，已忽略")
            continue
        if isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value, warnings, full)
        else:
            result[key] = value
    return result


def load_settings(path: Optional[Any] = None) -> Tuple[Dict[str, Any], list]:
    """返回 (合并后的配置, 警告列表)。用户层缺失或损坏时退回内置默认。"""
    warnings: list = []
    target = user_settings_path(path)
    if not target.exists():
        return deep_merge(DEFAULT_SETTINGS, {}, warnings), warnings
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        warnings.append(f"用户配置读取失败，已使用内置默认：{exc}")
        return deep_merge(DEFAULT_SETTINGS, {}, warnings), warnings
    if not isinstance(payload, dict):
        warnings.append("用户配置必须是 JSON 对象，已使用内置默认")
        return deep_merge(DEFAULT_SETTINGS, {}, warnings), warnings
    return deep_merge(DEFAULT_SETTINGS, payload, warnings), warnings


def backup_user_settings(path: Optional[Any] = None) -> str:
    """把已有用户配置备份成带时间戳的 .bak，返回备份路径；不存在则不备份。"""
    target = user_settings_path(path)
    if not target.exists():
        return ""
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup = target.with_name(f"{target.name}.{stamp}.bak")
    tmp = backup.with_suffix(".bak.tmp")
    tmp.write_bytes(target.read_bytes())
    os.replace(tmp, backup)
    return str(backup)


def write_user_settings(
    overrides: Dict[str, Any],
    path: Optional[Any] = None,
    *,
    backup: bool = True,
) -> str:
    """原子写用户覆盖层（先备份旧文件），返回写入路径。"""
    target = user_settings_path(path)
    if backup:
        backup_user_settings(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(overrides or {}, ensure_ascii=False, indent=2, sort_keys=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(payload, encoding="utf-8")
    os.replace(tmp, target)
    try:
        target.chmod(0o600)
    except OSError:
        pass
    return str(target)


def init_user_settings(path: Optional[Any] = None) -> str:
    """生成一份用户层模板（只写已知键的当前值），方便管理员按需修改。"""
    target = user_settings_path(path)
    template = {
        "tracking": dict(DEFAULT_SETTINGS["tracking"]),
        "report": dict(DEFAULT_SETTINGS["report"]),
        "health": {"bands": dict(DEFAULT_SETTINGS["health"]["bands"])},
        "execution": dict(DEFAULT_SETTINGS["execution"]),
    }
    return write_user_settings(template, target)
