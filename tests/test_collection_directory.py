"""「集合即目录」导出/导入（对标 Bruno）：YAML 目录 ZIP 往返。"""
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.core.api_test_core import InterfaceAutoTestCore

INTERFACES = [
    {
        "name": "登录",
        "method": "POST",
        "path": "/api/login",
        "body": {"user": "a"},
        "expected_status": 200,
        "issue": "JIRA-1",
    },
    {
        "name": "用户列表",
        "method": "GET",
        "path": "/api/users",
        "expected_status": 200,
    },
]


def test_export_directory_zip_layout(tmp_path: Path) -> None:
    core = InterfaceAutoTestCore()
    blob = core.export_collection_directory(INTERFACES, name="回归集合", base_url="https://example.com")
    zpath = tmp_path / "collection.zip"
    zpath.write_bytes(blob)
    with zipfile.ZipFile(zpath) as archive:
        names = archive.namelist()
        assert "README.md" in names
        assert "collection.yaml" in names
        yaml_files = [n for n in names if n.startswith("interfaces/") and n.endswith(".yaml")]
        assert len(yaml_files) == 2
        readme = archive.read("README.md").decode("utf-8")
        assert "回归集合" in readme and "登录" in readme
        first = archive.read(yaml_files[0]).decode("utf-8")
        assert "login" in first and "JIRA-1" in first


def test_directory_zip_round_trip(tmp_path: Path) -> None:
    core = InterfaceAutoTestCore()
    blob = core.export_collection_directory(INTERFACES, name="往返", base_url="https://example.com")
    zpath = tmp_path / "collection.zip"
    zpath.write_bytes(blob)
    parsed = core.parse_collection_zip(str(zpath))
    assert [p["path"] for p in parsed] == ["/api/login", "/api/users"]
    assert parsed[0]["issue"] == "JIRA-1"
    assert parsed[0]["name"] == "登录"


def test_yaml_collection_import_via_parse_document(tmp_path: Path) -> None:
    import yaml

    core = InterfaceAutoTestCore()
    ypath = tmp_path / "collection.yaml"
    ypath.write_text(
        yaml.safe_dump(
            {
                "schema": "qa-toolkit/collection-v1",
                "name": "yaml 集合",
                "base_url": "https://example.com",
                "interfaces": INTERFACES,
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    parsed = core.parse_document(str(ypath))
    assert len(parsed) == 2
    assert parsed[1]["path"] == "/api/users"


def test_looks_like_collection() -> None:
    core = InterfaceAutoTestCore()
    assert core._looks_like_collection({"schema": "qa-toolkit/collection-v1", "interfaces": []})
    assert core._looks_like_collection({"interfaces": [{"path": "/x"}]})
    assert not core._looks_like_collection({"openapi": "3.0.0", "paths": {}})


def test_data_driven_expansion(tmp_path: Path) -> None:
    """CSV 数据驱动：每行一组变量，用例按行展开并携带迭代变量。"""
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    rows = [
        {"username": "alice", "password": "p1"},
        {"username": "bob", "password": "p2"},
    ]
    files = core.generate_test_cases(
        INTERFACES, "requests_script", "https://example.com", 10, 0,
        csv_rows=rows,
    )
    import json as _json
    manifest = _json.loads(files["interface_manifest.json"])
    cases = manifest["cases"]
    assert len(cases) == 4  # 2 接口 × 2 行
    assert cases[0]["iteration"] == 1
    assert cases[0]["iteration_vars"]["username"] == "alice"
    assert cases[2]["iteration"] == 2
    assert cases[2]["iteration_vars"]["username"] == "bob"
    assert cases[0]["case_id"] != cases[2]["case_id"]


def test_data_driven_row_cap(tmp_path: Path) -> None:
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    rows = [{"i": str(i)} for i in range(60)]
    core.generate_test_cases(
        INTERFACES[:1], "requests_script", "https://example.com", 10, 0,
        csv_rows=rows,
    )
    assert any("已截断" in w or "数据驱动" in w for w in core.warnings)


def test_script_snippet_expansion(tmp_path: Path) -> None:
    """include 片段名 在生成期展开成共享脚本（对标 Bruno 脚本模块化）。"""
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    files = core.generate_test_cases(
        INTERFACES[:1], "requests_script", "https://example.com", 10, 0,
        pre_script="include login_flow",
        script_snippets={"login_flow": 'set ts = now()\nexpect status == 200'},
    )
    script = files["run_interfaces.py"]
    import json as _json
    manifest = _json.loads(files["interface_manifest.json"])
    # 片段已展开进 config 的前置脚本（运行时模板用的就是这份）
    assert "set ts = now()" in manifest["config"]["pre_script"]
    assert "expect status == 200" in manifest["config"]["pre_script"]
    # 展开后只保留注释形态的 include 标记，不存在未解析的 include 指令行
    live_includes = [
        line for line in manifest["config"]["pre_script"].splitlines()
        if line.strip().startswith("include ")
    ]
    assert live_includes == []


def test_script_snippet_missing_name_rejected(tmp_path: Path) -> None:
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    try:
        core.generate_test_cases(
            INTERFACES[:1], "requests_script", "https://example.com", 10, 0,
            pre_script="include nope",
            script_snippets={"login_flow": "set ts = now()"},
        )
    except ValueError as exc:
        assert "未定义的脚本片段" in str(exc)
    else:
        raise AssertionError("未定义片段应报错")


def test_docs_and_response_example_flow(tmp_path: Path) -> None:
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    interfaces = [
        {
            "name": "登录",
            "method": "POST",
            "path": "/api/login",
            "expected_status": 200,
            "docs": "登录接口，成功返回 token",
            "response_example": {"token": "abc"},
        }
    ]
    files = core.generate_test_cases(
        interfaces, "requests_script", "https://example.com", 10, 0,
    )
    import json as _json
    manifest = _json.loads(files["interface_manifest.json"])
    case = manifest["cases"][0]
    assert case["docs"] == "登录接口，成功返回 token"
    assert case["response_example"] == {"token": "abc"}


def test_stop_on_failure_config(tmp_path: Path) -> None:
    core = InterfaceAutoTestCore()
    core.test_dir = str(tmp_path)
    files = core.generate_test_cases(
        INTERFACES, "requests_script", "https://example.com", 10, 0,
        stop_on_failure=True,
    )
    import json as _json
    manifest = _json.loads(files["interface_manifest.json"])
    assert manifest["config"]["stop_on_failure"] is True
    assert "stop_on_failure" in files["run_interfaces.py"]
