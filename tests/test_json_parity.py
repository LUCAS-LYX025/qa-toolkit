"""JSON 工具对标 json_repair / json-formatter / JSONify 的回归锁。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qa_toolkit.utils.json_repair import (  # noqa: E402
    MAX_REPAIR_CHARS,
    RepairError,
    repair_json_text,
)
from qa_toolkit.utils.json_utils import (  # noqa: E402
    MAX_SEARCH_RESULTS,
    compare_json_values,
    search_json_values,
)


def _markdown_text(app: AppTest) -> str:
    return "\n".join(item.value for item in app.markdown)


def _open_json_page(mode: str = "JSON解析与格式化") -> AppTest:
    app = AppTest.from_file(str(ROOT / "src" / "qa_toolkit" / "streamlit_app.py"), default_timeout=30)
    app.session_state.selected_tool = "JSON处理工具"
    app.run()
    if mode != "JSON解析与格式化":
        app.radio[0].set_value(mode).run()
    assert len(app.exception) == 0
    return app


# ---------------------------------------------------------------------------
# json_repair：严格优先 + 有界启发式修复
# ---------------------------------------------------------------------------
def test_repair_fixes_common_llm_json_mistakes_with_audit_steps():
    result = repair_json_text("{name: 'Tom', age: 28, active: True, tag: None,}")
    assert result.value == {"name": "Tom", "age": 28, "active": True, "tag": None}
    assert any("未加引号" in step for step in result.steps)
    assert any("单引号" in step for step in result.steps)
    assert any("Python 风格" in step for step in result.steps)
    assert any("尾随逗号" in step for step in result.steps)
    assert result.text.startswith("{\n")


def test_repair_removes_comments_and_closes_truncated_containers():
    result = repair_json_text('Here is the payload: {"a": [1, 2 // keep this\n}')
    assert result.value == {"a": [1, 2]}
    assert any("描述文字" in step for step in result.steps)
    assert any("注释" in step for step in result.steps)
    assert any("括号" in step for step in result.steps)


def test_repair_keeps_valid_json_on_fast_path():
    result = repair_json_text('{"a": "https://x.example/a//b"}')
    assert result.value == {"a": "https://x.example/a//b"}
    assert result.steps == []
    assert "修复动作" not in result.text


def test_repair_rejects_oversized_and_unrepairable_input():
    with pytest.raises(RepairError, match="上限"):
        repair_json_text("{" + "a" * (MAX_REPAIR_CHARS + 1))
    with pytest.raises(RepairError):
        repair_json_text("this is not json at all")


# ---------------------------------------------------------------------------
# JSONify：可选比较维度
# ---------------------------------------------------------------------------
def test_comparison_options_ignore_whitespace_case_and_array_order():
    assert compare_json_values({"a": " Qa "}, {"a": "qa"})[0]
    assert compare_json_values(
        {"a": " Qa "}, {"a": "qa"},
        ignore_string_whitespace=True, ignore_case=True,
    )[0] == []

    assert compare_json_values({"a": [1, 2]}, {"a": [2, 1]})[0]
    assert compare_json_values({"a": [1, 2]}, {"a": [2, 1]}, ignore_array_order=True)[0] == []
    assert compare_json_values({"a": [1, 1, 2]}, {"a": [1, 2, 2]}, ignore_array_order=True)[0]

    diffs, stats = compare_json_values({"a": [1]}, {"a": [1, 2]}, ignore_array_order=True)
    assert any("数组长度不同" in item for item in diffs)
    assert stats.differences_count >= 1


def test_structure_only_ignores_scalar_values_but_not_shape():
    assert compare_json_values({"a": 1}, {"a": "different"})[0]
    assert compare_json_values({"a": 1}, {"a": "different"}, structure_only=True)[0] == []
    assert compare_json_values({"a": 1}, {"a": {"b": 1}}, structure_only=True)[0]


# ---------------------------------------------------------------------------
# json-formatter：统计与搜索
# ---------------------------------------------------------------------------
def test_search_returns_paths_and_respects_result_limit():
    value = {"user": {"name": "Tom", "tags": ["qa", "Tom-author"]}, "note": "tom"}
    hits, truncated = search_json_values(value, "tom")
    assert {hit.path for hit in hits} >= {"$.user.name", "$.user.tags[1]", "$.note"}
    key_hits, _ = search_json_values(value, "user")
    assert any(hit.matched_in == "key" for hit in key_hits)
    assert truncated is False

    large = {f"k{i}": "tom" for i in range(MAX_SEARCH_RESULTS + 20)}
    hits, truncated = search_json_values(large, "tom")
    assert len(hits) == MAX_SEARCH_RESULTS
    assert truncated is True
    assert search_json_values(large, "  ") == ([], False)


# ---------------------------------------------------------------------------
# 页面行为（AppTest）
# ---------------------------------------------------------------------------
def test_page_repair_shows_actions_and_updates_input():
    app = _open_json_page()
    app.text_area(key="json_parser_input_0").set_value("{a: 1,}").run()
    app.button(key="json_repair").click().run()
    next_key = f"json_parser_input_{app.session_state.json_parser_version}"

    assert app.text_area(key=next_key).value == '{\n  "a": 1\n}'
    assert "尾随逗号" in "\n".join(item.value for item in app.warning)


def test_page_comparison_options_change_diff_and_filter():
    app = _open_json_page("JSON数据对比")
    app.text_area(key="json_compare_left_0").set_value('{"a": ["x", "y"]}').run()
    app.text_area(key="json_compare_right_0").set_value('{"a": ["y", "x"]}').run()
    app.button(key="json_compare").click().run()
    assert "值不同" in "\n".join(item.value for item in app.code)

    app.checkbox(key="json_ignore_array_order").set_value(True).run()
    app.button(key="json_compare").click().run()
    code = "\n".join(item.value for item in app.code)
    assert "两个 JSON 对象完全相同" in code

    app.text_area(key="json_compare_left_0").set_value('{"a": 1, "b": 2}').run()
    app.text_area(key="json_compare_right_0").set_value('{"a": 1}').run()
    app.button(key="json_compare").click().run()
    assert "键缺失于 JSON2: b" in "\n".join(item.value for item in app.code)


def test_page_live_jsonpath_query_runs_without_button():
    app = _open_json_page("JSONPath查询")
    app.checkbox(key="json_query_live").set_value(True).run()
    app.text_area(key="json_query_input_0").set_value('{"a": 1}').run()
    app.text_input(key="json_query_expr_0").set_value("$.a").run()
    assert any("找到 1 个匹配项" in item.value for item in app.success)
    assert app.session_state.json_query_result is not None

    app.text_input(key="json_query_expr_0").set_value("$.b").run()
    assert len(app.exception) == 0
    assert any("找到 0 个匹配项" in item.value for item in app.success)
