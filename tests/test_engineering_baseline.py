"""工程化改造的回归锁：依赖分层、CLI 核心不背负 UI 栈、打包入口与 CI 配置。

对应 docs/architecture-review.zh-CN.md 第二节「跟语言无关的，收益反而最大」。
这些断言锁的是文件层面的约定，跑得很快，也不需要真实网络或浏览器。
"""

from __future__ import annotations

import re
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

# 全量 *.py import 扫描确认的 13 个零引用包（含传递依赖约 583 MB）。
UNREFERENCED_PACKAGES = (
    "matplotlib",
    "seaborn",
    "opencv-python",
    "scikit-image",
    "pymupdf",
    "pdf2image",
    "SQLAlchemy",
    "mysql-connector-python",
    "xlrd",
    "xlwt",
    "XlsxWriter",
    "tqdm",
    "psutil",
)

# CLI 执行链不该出现的 UI / 数据栈依赖。
UI_STACK = (
    "streamlit",
    "streamlit-cropper",
    "pyarrow",
    "pandas",
    "numpy",
    "plotly",
    "Pillow",
)


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _without_comments(text: str) -> str:
    """剥掉整行/行内注释，避免「已移除 xxx」这类说明被当成真实依赖或导入。"""
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


def test_full_requirements_drops_unreferenced_packages():
    text = _without_comments(_read("requirements.txt")).lower()
    for package in UNREFERENCED_PACKAGES:
        assert package.lower() not in text, f"{package} 是源码零引用包，不该回到全量清单"


def test_core_requirements_has_no_ui_stack():
    text = _without_comments(_read("requirements-core.txt")).lower()
    for package in UI_STACK:
        assert package.lower() not in text, f"CLI 核心不该依赖 {package}"


def test_requirements_files_are_layered():
    assert "-r requirements-ui.txt" in _read("requirements.txt")
    assert "-r requirements-core.txt" in _read("requirements-ui.txt")
    # 全量清单仍带 pytest，README 里的 `pytest` 命令继续可用
    assert "pytest" in _read("requirements.txt").lower()


def test_api_test_core_has_no_top_level_pandas():
    head = _without_comments("\n".join(_read("src/qa_toolkit/core/api_test_core.py").splitlines()[:30]))
    assert "import pandas as pd" not in head, "顶层 pandas 会把数据栈拖进 CLI 执行链"
    assert "import requests" in head


def test_report_generator_has_no_top_level_streamlit():
    head = _without_comments("\n".join(_read("src/qa_toolkit/reporting/report_generator.py").splitlines()[:20]))
    assert "import streamlit as st" not in head


def _run_isolated(script: str) -> subprocess.CompletedProcess:
    env_script = textwrap.dedent(script)
    return subprocess.run(
        [sys.executable, "-c", env_script],
        capture_output=True,
        text=True,
        timeout=90,
        cwd=str(ROOT),
    )


def test_cli_core_imports_without_ui_stack():
    """子进程里用 import hook 屏蔽 UI/数据栈，验证 CLI 依赖链仍能 import。"""
    script = """
        import sys

        BLOCKED = (
            "pandas", "numpy", "streamlit", "plotly", "pyarrow",
            "matplotlib", "seaborn", "cv2", "skimage", "fitz",
        )

        class _Blocker:
            def find_spec(self, fullname, path=None, target=None):
                for banned in BLOCKED:
                    if fullname == banned or fullname.startswith(banned + "."):
                        raise ImportError("blocked UI dependency: " + fullname)
                return None

        sys.meta_path.insert(0, _Blocker())
        sys.path.insert(0, r"%s")

        from qa_toolkit.cli import main, _build_parser
        from qa_toolkit.core.api_test_core import InterfaceAutoTestCore
        from qa_toolkit.core import api_automation_registry
        from qa_toolkit.reporting import report_viewer
        from qa_toolkit.reporting.report_generator import EnhancedReportGenerator

        obj = InterfaceAutoTestCore.__new__(InterfaceAutoTestCore)
        assert obj._is_empty_value(None) is True
        assert obj._is_empty_value(float("nan")) is True
        assert obj._is_empty_value([]) is False
        assert obj._is_empty_value("") is False
        assert obj._is_empty_value(0) is False

        assert "<html" in report_viewer.render_viewer_html({"total": 0, "test_details": []})
        assert "qa-toolkit" in _build_parser().format_help()
        print("CLI_CORE_IMPORT_OK")
    """ % str(SRC)
    result = _run_isolated(script)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "CLI_CORE_IMPORT_OK" in result.stdout


def test_pyproject_declares_entry_point_and_package_data():
    text = _read("pyproject.toml")
    assert 'qa-toolkit = "qa_toolkit.cli:main"' in text
    assert "reporting/viewer/*.html" in text
    assert "config/locales/*.json" in text
    assert "config/prompts/*.yaml" in text
    assert 'where = ["src"]' in text


def test_pyproject_default_deps_match_core_requirements():
    """pyproject 的默认依赖与 requirements-core.txt 保持一致，避免两套口径漂移。"""
    import re

    def normalize(line: str) -> str:
        line = line.strip()
        if not line or line.startswith("#"):
            return ""
        return re.sub(r"\s+", "", line).lower().replace('"', "").replace(",", "")

    pyproject = _read("pyproject.toml")
    block = pyproject.split("dependencies = [", 1)[1].split("]", 1)[0]
    declared = {normalize(line) for line in block.splitlines() if normalize(line)}
    core = {
        normalize(line)
        for line in _read("requirements-core.txt").splitlines()
        if normalize(line)
    }
    assert declared == core, f"pyproject 与 core 清单不一致: {declared ^ core}"


def test_tests_workflow_runs_pytest():
    text = _read(".github/workflows/tests.yml")
    assert "pytest" in text
    assert "pull_request" in text
    assert "qa-toolkit --help" in text
    # 查看器产物校验 + XSS 自检必须进 CI，不能只靠本地手动构建
    assert "build.mjs --check" in text
    assert "node-version" in text


def test_codeql_scans_javascript_typescript():
    text = _read(".github/workflows/codeql.yml")
    assert "javascript-typescript" in text
    assert "matrix" in text


def test_gitattributes_marks_generated_viewer():
    text = _read(".gitattributes")
    assert "linguist-generated" in text
    assert "linguist-detectable" in text


# 2026-12-02 Dependabot 26 条告警的 patched 版本下限。锁住它，防止有人为了
# 「兼容性」把版本降回去又重新引入漏洞。键是 pip 归一化后的包名。
SECURITY_VERSION_FLOORS = {
    "requests": (2, 33, 0),
    "urllib3": (2, 8, 0),
    "cryptography": (48, 0, 1),
    "pycryptodome": (3, 19, 1),
    "streamlit": (1, 54, 0),
    "pyarrow": (23, 0, 1),
    "pymysql": (1, 1, 1),
    "pytest": (9, 0, 3),
}


def _declared_versions():
    """从 core / ui / 全量三层 requirements 收集所有 `pkg==x.y.z` 声明。"""
    versions = {}
    for filename in ("requirements-core.txt", "requirements-ui.txt", "requirements.txt"):
        for line in _without_comments(_read(filename)).splitlines():
            line = line.strip()
            if "==" not in line or line.startswith("-r"):
                continue
            name, _, version = line.partition("==")
            versions[name.strip().lower().replace("_", "-")] = tuple(
                int(part) for part in version.strip().split(".") if part.isdigit()
            )
    return versions


def test_dependencies_meet_security_version_floors():
    declared = _declared_versions()
    for name, floor in SECURITY_VERSION_FLOORS.items():
        assert name in declared, f"{name} 未在任何 requirements 中锁定版本"
        assert declared[name] >= floor, (
            f"{name}=={'.'.join(map(str, declared[name]))} 低于安全下限 "
            f"{'.'.join(map(str, floor))}，会重新引入已修复的漏洞"
        )


def _pyproject_versions():
    """从 pyproject.toml 的 dependencies / optional-dependencies 收集所有 `pkg==x.y.z`。"""
    versions = {}
    for match in re.finditer(r'"([A-Za-z0-9][A-Za-z0-9_.-]*)==([0-9][^"]*)"', _read("pyproject.toml")):
        name = match.group(1).strip().lower().replace("_", "-")
        versions[name] = tuple(int(part) for part in match.group(2).split(".") if part.isdigit())
    return versions


def test_pyproject_matches_requirements_and_security_floors():
    """pyproject 与三层 requirements 必须同版本，且都不低于安全下限。

    这里**不要求「恰好等于下限」**：dependabot 把包升到更高版本是好事，
    只要 requirements 和 pyproject 一起升就行。真正要抓的是两种失误——
    只更新了一边导致两处版本打架，以及降回带漏洞的旧版本。
    """
    declared = _declared_versions()
    pyproject = _pyproject_versions()

    for name, floor in SECURITY_VERSION_FLOORS.items():
        floor_text = ".".join(map(str, floor))
        assert name in pyproject, f"pyproject.toml 缺少 {name} 的版本声明"
        py_text = ".".join(map(str, pyproject[name]))
        assert pyproject[name] >= floor, (
            f"pyproject.toml 里 {name}=={py_text} 低于安全下限 {floor_text}，"
            f"会重新引入已修复的漏洞"
        )

        assert name in declared, f"{name} 未在任何 requirements 中锁定版本"
        declared_text = ".".join(map(str, declared[name]))
        assert pyproject[name] == declared[name], (
            f"{name} 版本不一致：pyproject={py_text} vs requirements={declared_text}"
            f"——dependabot 的 PR 或手改只更新了一边"
        )


def test_dependabot_is_configured():
    """漏洞处理不能只靠这次手改，必须有持续扫描的自动 PR 机制。"""
    text = _read(".github/dependabot.yml")
    assert 'package-ecosystem: "pip"' in text
    assert 'package-ecosystem: "github-actions"' in text


def test_codeql_config_excludes_generated_viewer():
    text = _read(".github/codeql/codeql-config.yml")
    assert "paths-ignore" in text
    assert "report_viewer.html" in text
    assert _read(".github/workflows/codeql.yml").count("config-file") >= 1


def test_dockerfile_has_ui_and_cli_targets():
    text = _read("Dockerfile")
    assert "AS base" in text and "AS deps-core" in text and "AS deps-ui" in text
    assert "AS cli" in text and "AS ui" in text
    # ui 必须是最后一个 stage，保证 `docker build .` 仍产出界面镜像
    assert text.rfind("AS ui") > text.rfind("AS cli")
    # 运行时数据目录指向可写的 /app（修只读 site-packages 的 PermissionError）
    assert "QA_TOOLKIT_ROOT=/app" in text
    # 减层：用 COPY --chown 代替 chown -R 独立层（注释里提到旧写法不算）
    assert "--chown=app:app" in text
    instructions = _without_comments(text)
    assert "chown -R" not in instructions
    # CLI target 不装 apt、不带 assets
    cli_block = text.split("AS cli", 1)[1].split("AS ui", 1)[0]
    assert "apt-get" not in cli_block
    assert "assets/" not in cli_block


def test_dockerignore_excludes_doc_only_assets():
    text = _read(".dockerignore")
    assert "assets/images/screenshots/" in text
    assert "assets/bin/" in text
    assert "!README.md" in text and "!LICENSE" in text


def test_ghcr_workflow_builds_both_targets_with_isolated_cache():
    text = _read(".github/workflows/publish-ghcr.yml")
    assert "target: ${{ matrix.target }}" in text
    assert "target: ui" in text and "target: cli" in text
    assert "scope=${{ matrix.target }}" in text
    assert "-cli" in text
