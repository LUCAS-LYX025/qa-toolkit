"""报告查看器 XSS 防护 + 只读安装路径兼容的回归锁。

背景：架构审视报告曾把「CodeQL 对 TS 的 innerHTML 告警」列为待 triage 项，
实际核查时该告警并不存在（JS/TS 分析运行过、results_count=0）。与其等告警，
不如把「所有动态值必须转义」变成构建期可验证的约束，并在这里锁住它。
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from qa_toolkit.reporting import report_viewer  # noqa: E402


def test_built_template_keeps_escaping_helpers():
    """产物里的 JS 必须保留 escapeHtml / safeUrl，且 URL 白名单只允许 http(s)。"""
    html = report_viewer._TEMPLATE_PATH.read_text(encoding="utf-8")
    assert "function escapeHtml" in html
    assert "function safeUrl" in html
    assert "&amp;" in html and "&lt;" in html and "&quot;" in html and "&#39;" in html
    # 白名单必须是 /^https?:\/\//i 这种只放行 http(s) 的正则，不能出现
    # 放行 javascript: / data: 的分支。取 safeUrl 函数体做精确断言。
    body = html.split("function safeUrl", 1)[1][:240]
    assert "https?" in body
    assert "javascript:" not in body.lower()
    assert "data:" not in body.lower()
    assert 'rel="noopener noreferrer"' in html


def test_build_script_enforces_xss_self_check():
    """build.mjs 必须执行 XSS 自检，防止有人删掉后悄悄破坏转义。"""
    build = (ROOT / "web" / "report-viewer" / "build.mjs").read_text(encoding="utf-8")
    assert "assertNoUnsafeMarkup" in build
    assert "assertNoUnsafeMarkup(js)" in build
    assert "process.exit(1)" in build
    # 自检必须在写产物之前调用
    assert build.index("assertNoUnsafeMarkup(js)") < build.index("writeFileSync(outputPath")


def test_json_for_html_blocks_script_breakout():
    """内联数据不能提前闭合 <script>，恶意标签只能作为 JSON 字符串存在。"""
    payload = {
        "name": "</script><img src=x onerror=alert(1)>",
        "url": "javascript:alert(2)",
    }
    text = report_viewer._json_for_html(payload)
    assert "</script>" not in text
    assert "<\\/script>" in text


def test_qa_toolkit_root_overrides_project_root():
    """包被装进 site-packages 后，可用 QA_TOOLKIT_ROOT 把运行时数据指向可写目录。"""
    code = (
        "import os, sys;"
        "sys.path.insert(0, %r);"
        "import qa_toolkit.paths as p;"
        "print(p.PROJECT_ROOT);"
        "print(p.WORKSPACE_DIR);"
        "print(p.WORKSPACE_DIR.is_dir())"
    ) % str(SRC)
    with tempfile.TemporaryDirectory(prefix="qa-root-") as target:
        env = dict(os.environ, QA_TOOLKIT_ROOT=target)
        out = subprocess.check_output([sys.executable, "-c", code], env=env, text=True).splitlines()
        # macOS 上 /var 是 /private/var 的符号链接，用 resolve() 归一化后再比。
        assert Path(out[0]) == Path(target).resolve()
        assert Path(out[1]).resolve() == (Path(target) / "workspace").resolve()
        assert out[2] == "True"


def test_paths_import_survives_readonly_root():
    """只读的 QA_TOOLKIT_ROOT 不能让 import qa_toolkit.paths 抛 PermissionError。

    这是本地 docker build 暴露的真实 bug：pip 安装后 PROJECT_ROOT 指向解释器
    目录，非 root 用户 mkdir 失败会让整个 CLI 导入链崩掉。
    """
    code = (
        "import sys;"
        "sys.path.insert(0, %r);"
        "import qa_toolkit.paths as p;"
        "import qa_toolkit.core.api_test_core as core;"
        "print('import ok', p.PROJECT_ROOT)"
    ) % str(SRC)
    # /dev/null 是文件不是目录，任何在其下 mkdir 都会抛 OSError（跨平台稳定），
    # 用来模拟「安装到只读 site-packages」的场景。
    env = dict(os.environ, QA_TOOLKIT_ROOT="/dev/null/qa-toolkit-readonly-probe")
    proc = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    assert "import ok" in proc.stdout
