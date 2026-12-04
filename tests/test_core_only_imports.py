"""core-only 导入边界回归（#582）。

禅道适配器位于 integrations/ 层，被 tracking 适配器与 UI 页面共同引用。
此前顶层 `import streamlit / pandas / pymysql`，导致 core-only 与 CLI 环境
一旦导入适配器就 ImportError。本文件用导入拦截器模拟「这三个包不存在」
的环境，验证适配器链路可导入，且错误上报在非 UI 环境降级为日志。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")

CORE_ONLY_PROBE = """
import sys

class _Blocker:
    blocked = {"streamlit", "pandas", "pymysql"}
    def find_module(self, name, path=None):
        if name.split(".")[0] in self.blocked:
            raise ImportError("blocked for core-only test: " + name)
        return None

sys.meta_path.insert(0, _Blocker())

import qa_toolkit.integrations.zentao_exporter as ze
import qa_toolkit.integrations.zentao_proxy_client as zp
import qa_toolkit.integrations.tracking.adapters.zentao_db
import qa_toolkit.integrations.tracking.adapters.zentao_proxy

# 错误上报桥接：非 UI 环境必须降级为日志，不得抛异常
ze._report_error("core-only probe")
zp._report_error("core-only probe")
print("CORE_ONLY_OK")
"""


def test_zentao_adapters_import_without_ui_stack() -> None:
    """屏蔽 streamlit/pandas/pymysql 后，适配器链路仍可导入。"""
    result = subprocess.run(
        [sys.executable, "-c", CORE_ONLY_PROBE],
        capture_output=True,
        text=True,
        env={"PYTHONPATH": SRC, "PATH": "/usr/bin:/bin", "HOME": "/tmp"},
    )
    assert result.returncode == 0, result.stderr
    assert "CORE_ONLY_OK" in result.stdout


def test_adapters_have_no_toplevel_ui_or_datastack_imports() -> None:
    """静态兜底：适配器源码顶层不得再出现 streamlit/pandas/pymysql 导入。"""
    targets = [
        "src/qa_toolkit/integrations/zentao_exporter.py",
        "src/qa_toolkit/integrations/zentao_proxy_client.py",
    ]
    for rel in targets:
        source = Path(rel).read_text(encoding="utf-8")
        # 去掉 docstring/注释后逐行检查顶层 import（缩进为 0）
        offenders = []
        for line in source.splitlines():
            stripped = line.strip()
            if line[:1].isspace():
                continue
            if stripped.startswith(("import streamlit", "import pandas", "import pymysql")):
                offenders.append(stripped)
        assert not offenders, (rel, offenders)
