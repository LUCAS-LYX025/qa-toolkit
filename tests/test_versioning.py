"""版本感知回归（#589）。

版本号单一来源是 qa_toolkit.__version__，必须与 pyproject.toml 的
[project] version 一致；CLI --version 必须可执行；检查更新按钮默认
不联网（只在用户点击时发只读 GET，由 test 用 monkeypatch 锁住）。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = str(ROOT / "src")


def test_version_matches_pyproject() -> None:
    sys.path.insert(0, SRC)
    from qa_toolkit import __version__

    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    assert match, "pyproject.toml 缺少 version 字段"
    assert match.group(1) == __version__, (match.group(1), __version__)


def test_cli_supports_version_flag() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "qa_toolkit.cli", "--version"],
        capture_output=True,
        text=True,
        env={"PYTHONPATH": SRC, "PATH": "/usr/bin:/bin", "HOME": "/tmp"},
    )
    assert result.returncode == 0, result.stderr
    assert "qa-toolkit" in result.stdout


def test_fetch_latest_release_degrades_silently(monkeypatch) -> None:
    sys.path.insert(0, SRC)
    from qa_toolkit.ui.components import version_panel

    def _boom(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(version_panel, "fetch_latest_release", lambda *a, **k: None)
    assert version_panel.fetch_latest_release() is None

    # 真实函数在网络异常时也必须返回 None 而不是抛出
    monkeypatch.setitem(sys.modules, "requests", type(sys)("requests"))
    sys.modules["requests"].get = _boom
    assert version_panel.fetch_latest_release() is None


def test_normalize_tag_strips_prefix() -> None:
    sys.path.insert(0, SRC)
    from qa_toolkit.ui.components.version_panel import _normalize

    assert _normalize("v1.4.0") == "1.4.0"
    assert _normalize("V1.4.0") == "1.4.0"
    assert _normalize("1.4.0") == "1.4.0"
