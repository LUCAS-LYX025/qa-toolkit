"""#583 生成脚本运行时源码外置的结构与字节兼容回归。"""
import ast
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qa_toolkit.core import generated_script_runtime as gsr  # noqa: E402
from qa_toolkit.core import script_sandbox as sb  # noqa: E402
from qa_toolkit.core import sandbox_runtime_source  # noqa: E402
from qa_toolkit.core.api_test_core import InterfaceAutoTestCore  # noqa: E402


CORE_SRC = (ROOT / "src/qa_toolkit/core/api_test_core.py").read_text(encoding="utf-8")
TEMPLATE_FILE = ROOT / "src/qa_toolkit/core/generated_script_runtime.py"


def test_runtime_template_is_a_real_module_not_inlined_string():
    """运行时模板不再是 api_test_core.py 里的 880 行内嵌字符串。"""
    assert 'template = """' not in CORE_SRC
    assert "generated_script_runtime.RUNTIME_SCRIPT_TEMPLATE" in CORE_SRC
    assert "__SCRIPT_RUNTIME_SOURCE__" in gsr.RUNTIME_SCRIPT_TEMPLATE
    # 新模块本身可被静态解析（IDE 跳转 / ruff / compileall 可见）
    tree = ast.parse(TEMPLATE_FILE.read_text(encoding="utf-8"))
    assigns = {
        target.id
        for node in tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    assert "RUNTIME_SCRIPT_TEMPLATE" in assigns


def test_extracted_template_is_statically_parseable():
    """外置的运行时源码本身必须是合法 Python（原内嵌字符串无法被静态检查）。"""
    # 注入占位符替换为合法字面量后应能解析
    source = (
        gsr.RUNTIME_SCRIPT_TEMPLATE.replace("__SCRIPT_RUNTIME_SOURCE__", "pass")
        .replace("__CONFIG_JSON_LITERAL__", "{}")
        .replace("__CASES_JSON_LITERAL__", "[]")
    )
    ast.parse(source)


def test_generated_script_byte_for_byte_stable():
    """拆分前后生成脚本的模板段逐字节一致（产物快照哈希锁）。"""
    core = InterfaceAutoTestCore()
    for attr in ("test_dir", "report_dir", "upload_dir"):
        path = Path(tempfile.mkdtemp()) / attr
        path.mkdir()
        setattr(core, attr, str(path))
    iface = {"name": "登录", "method": "POST", "path": "/login",
             "expected_status": 200, "expected_response": {}}
    files = core.generate_test_cases(
        [iface], framework="requests脚本", base_url="https://api.example.com",
        timeout=30, retry_times=0, verify_ssl=None,
    )
    manifest = json.loads(files["interface_manifest.json"])
    helpers = core._build_runtime_helpers(manifest["config"], manifest["cases"])
    # 模板段 = 注入 RUNTIME_SOURCE 后、CONFIG 赋值之前的部分。
    # CONFIG 段含随机临时目录路径，故只锁模板段（与临时路径无关，可跨环境比较）。
    expected = (
        gsr.RUNTIME_SCRIPT_TEMPLATE.replace("__SCRIPT_RUNTIME_SOURCE__", sb.RUNTIME_SOURCE)
        .split("CONFIG =", 1)[0]
    )
    actual = helpers.split("CONFIG = json.loads", 1)[0]
    assert hashlib.sha256(actual.encode()).hexdigest() == hashlib.sha256(expected.encode()).hexdigest()


def test_core_method_signatures_unchanged():
    """facade 公共方法签名不变（拆分不能破坏 8 个消费模块）。"""
    source = ast.parse(CORE_SRC)
    cls = next(n for n in source.body if isinstance(n, ast.ClassDef)
               and n.name == "InterfaceAutoTestCore")
    methods = {n.name for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for required in ("generate_test_cases", "save_test_files", "run_tests",
                     "generate_html_report", "_build_runtime_helpers", "_run_command"):
        assert required in methods


def test_sandbox_runtime_source_is_externalized():
    """#583：script_sandbox 的 605 行运行时源码同样外置为真实模块。"""
    sandbox_src = (ROOT / "src/qa_toolkit/core/script_sandbox.py").read_text(encoding="utf-8")
    runtime_file = ROOT / "src/qa_toolkit/core/sandbox_runtime_source.py"
    assert "RUNTIME_SOURCE = r'''" not in sandbox_src
    assert "from qa_toolkit.core.sandbox_runtime_source import RUNTIME_SOURCE" in sandbox_src
    assert runtime_file.exists()
    # 外置模块本身可被静态解析
    ast.parse(runtime_file.read_text(encoding="utf-8"))
    assert sb.RUNTIME_SOURCE == sandbox_runtime_source.RUNTIME_SOURCE
