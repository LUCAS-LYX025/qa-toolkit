"""文本对比对标 delta / difftastic / WinMerge 的回归测试。"""
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qa_toolkit.utils.archive_comparison import (  # noqa: E402
    MAX_FILE_BYTES,
    compare_archives,
    read_zip_texts,
)
from qa_toolkit.utils.structural_diff import compare_json_structures  # noqa: E402
from qa_toolkit.utils.text_comparison import (  # noqa: E402
    build_side_by_side_rows,
    render_inline_diff_html,
    render_side_by_side_html,
)


def _make_zip(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


# --- difftastic: 结构化 JSON 对比 ---

def test_json_structure_ignores_key_order_and_whitespace():
    left = '{"a":1,"b":{"x":true}}'
    right = '{\n  "b": { "x": true },\n  "a": 1\n}'

    result = compare_json_structures(left, right)

    assert result["available"] is True
    assert result["summary"]["semantic_equal"] is True
    assert result["rows"] == []


def test_json_structure_reports_added_removed_and_type_changes():
    left = '{"a":1,"list":[1,2],"old":"x"}'
    right = '{"a":"1","list":[1,2,3],"new":"y"}'

    result = compare_json_structures(left, right)
    rows = result["rows"]
    lookup = {(row["path"], row["status"]): row for row in rows}

    assert result["summary"]["semantic_equal"] is False
    assert ("$.list[2]", "新增") in lookup
    assert ("$.old", "删除") in lookup
    assert ("$.new", "新增") in lookup
    assert any(row["path"] == "$.a" and row["status"] == "修改" for row in rows)
    assert lookup[("$.a", "修改")]["right_type"] == "str"


def test_json_structure_array_order_is_significant():
    result = compare_json_structures("[1,2]", "[2,1]")

    assert result["summary"]["semantic_equal"] is False
    assert len(result["rows"]) == 2
    assert all(row["path"].startswith("$[") for row in result["rows"])


def test_json_structure_falls_back_on_invalid_and_oversize_input():
    invalid = compare_json_structures("not json", '{"a":1}')
    oversize = compare_json_structures('{"a":"' + "x" * 200_001 + '"}', '{"a":"y"}')

    assert invalid["available"] is False
    assert "JSON 解析失败" in invalid["reason"]
    assert oversize["available"] is False
    assert "字符" in oversize["reason"]
    assert invalid["summary"]["strategy"] == "fallback"


def test_json_structure_truncates_large_row_set():
    left = json.dumps({f"key_{i}": 0 for i in range(250)})
    right = json.dumps({f"key_{i}": 1 for i in range(250)})

    result = compare_json_structures(left, right)

    assert result["available"] is True
    assert result["summary"]["truncated"] is True
    assert result["summary"]["row_count"] == 200


# --- delta: 并排差异、行内词级高亮与差异组导航 ---

def test_side_by_side_rows_support_context_and_group_filter():
    left = "keep\nbefore\nold\nafter\ntail"
    right = "keep\nbefore\nnew\nafter\ntail"

    full = build_side_by_side_rows(left, right, include_context=True, context_lines=1)
    grouped = build_side_by_side_rows(left, right, group_filter=1)

    assert full["group_count"] == 1
    assert any(row["kind"] == "context" for row in full["rows"])
    assert any(row["kind"] == "change" and row["status"] == "修改" for row in full["rows"])
    assert grouped["rows"]
    assert all(row["kind"] == "change" and row["group"] == 1 for row in grouped["rows"])


def test_side_by_side_rows_respect_source_line_mapping():
    result = build_side_by_side_rows(
        "A\n\nX", "A\nX",
        left_line_numbers=[1, 3],
        right_line_numbers=[1, 2],
    )

    removed = [row for row in result["rows"] if row["status"] == "删除"]
    assert len(removed) == 1
    assert removed[0]["left_line_number"] == 3


def test_inline_html_escapes_script_and_marks_word_changes():
    left_html, right_html = render_inline_diff_html(
        "<script>alert(1)</script>", "<script>alert(2)</script>"
    )

    assert "<script>" not in left_html + right_html
    assert "&lt;script&gt;" in left_html + right_html
    assert "tc-del" in left_html
    assert "tc-ins" in right_html


def test_side_by_side_html_escapes_all_dynamic_text():
    rows = [{
        "kind": "change", "group": 1,
        "left_line_number": 1, "right_line_number": 1,
        "left_text": "<img src=x onerror=alert(1)>",
        "right_text": "<b>ok</b>",
        "status": "修改",
    }]

    rendered = render_side_by_side_html(rows)

    assert "<img" not in rendered
    assert "&lt;img" in rendered
    assert "&lt;b&gt;" in rendered
    assert "tc-change" in rendered


# --- WinMerge: ZIP 文件对比与安全边界 ---

def test_archive_compare_lists_only_sides_and_common_changes():
    left = _make_zip({"a.txt": "same\nold\n", "only-left.txt": "x"})
    right = _make_zip({"a.txt": "same\nnew\n", "only-right.txt": "y"})

    result = compare_archives(left, right)

    statuses = {row["file"]: row["status"] for row in result["rows"]}
    assert result["available"] is True
    assert statuses["a.txt"] == "共同"
    assert statuses["only-left.txt"] == "仅左侧"
    assert statuses["only-right.txt"] == "仅右侧"
    a_row = next(row for row in result["rows"] if row["file"] == "a.txt")
    assert a_row["modified_lines"] == 1


def test_archive_glob_filters_file_list():
    left = _make_zip({"keep.log": "a", "skip.tmp": "b"})
    right = _make_zip({"keep.log": "a", "skip.tmp": "c"})

    result = compare_archives(left, right, pattern="*.log")

    assert [row["file"] for row in result["rows"]] == ["keep.log"]
    assert result["rows"][0]["status"] == "相同"
    assert result["summary"]["left_file_count"] == 1
    assert result["summary"]["right_file_count"] == 1


def test_archive_rejects_unsafe_paths_and_oversized_members():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("../escape.txt", "bad")
        archive.writestr("big.txt", "x" * (MAX_FILE_BYTES + 1))
        archive.writestr("safe.txt", "ok")
    result = read_zip_texts(buffer.getvalue())

    assert result["ok"] is True
    assert list(result["files"]) == ["safe.txt"]
    assert any("路径不安全" in message for message in result["errors"])
    assert any("单文件超过" in message for message in result["errors"])


def test_archive_reports_bad_zip_without_raising():
    result = read_zip_texts(b"not a zip")

    assert result["ok"] is False
    assert "ZIP 解析失败" in result["errors"][0]


def test_archive_rejects_oversized_glob_pattern():
    result = compare_archives(_make_zip({"a.txt": "x"}), _make_zip({"a.txt": "y"}), pattern="*" * 201)

    assert result["available"] is False
    assert "过滤模式超过" in result["errors"][0]


# --- 页面装配：新增 Tab 与控件必须真实存在 ---

def test_page_registers_all_six_tabs_and_new_controls():
    source = (ROOT / "src/qa_toolkit/ui/pages/text_comparison_page.py").read_text(encoding="utf-8")
    for needle in (
        "结构差异", "文件对比", "跳转到差异组", "行内词级高亮",
        "并排显示上下文", "语法高亮", "开始文件对比",
    ):
        assert needle in source, f"页面缺少控件或 Tab：{needle}"
    assert '["概览", "行级差异", "词级高亮", "结构差异", "文件对比", "导出"]' in source


def test_app_test_renders_text_comparison_page_without_exception():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    app.session_state["selected_tool"] = "文本对比工具"
    app.session_state["text_comparison_left_text"] = "status: success\namount: 100\n"
    app.session_state["text_comparison_right_text"] = "status: success\namount: 200\n"
    app.run()

    assert not [exc.value for exc in app.exception]
    labels = [tab.label for tab in app.tabs]
    assert labels == ["概览", "行级差异", "词级高亮", "结构差异", "文件对比", "导出"]
    checkbox_labels = [checkbox.label for checkbox in app.checkbox]
    assert "行内词级高亮" in checkbox_labels
    assert "并排显示上下文" in checkbox_labels


def test_next_group_button_updates_bound_selectbox_state():
    """E2E 发现过：无 key 的 selectbox 会吞掉「下一组」按钮写入的状态。"""
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    app.session_state["selected_tool"] = "文本对比工具"
    app.session_state["text_comparison_left_text"] = "a\nold\nkeep\nold2\nkeep2\nold3\n"
    app.session_state["text_comparison_right_text"] = "a\nnew\nkeep\nnew2\nkeep2\nnew3\n"
    app.run()

    assert app.session_state["text_comparison_active_group"] == 0
    for _ in range(2):
        next_button = next(button for button in app.button if button.label == "下一组")
        next_button.click().run()

    assert app.session_state["text_comparison_active_group"] == 2
    assert not [exc.value for exc in app.exception]
