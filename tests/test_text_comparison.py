import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.utils.text_comparison import (
    build_comparison_report,
    compare_line_texts,
    compare_texts,
    compare_token_texts,
    normalize_compare_text,
    render_token_diff_html,
)


def test_normalize_compare_text_applies_explicit_rules():
    result = normalize_compare_text(
        "  Hello  \r\n\r\nWorld\t\t",
        ignore_case=True,
        trim_line_edges=True,
        collapse_inner_spaces=True,
        ignore_blank_lines=True,
    )

    assert result["text"] == "hello\nworld"
    assert result["trimmed_lines"] == 2
    assert result["removed_blank_lines"] == 1
    assert result["case_folded_lines"] == 2
    assert "已统一换行符格式" in result["changes"]


def test_compare_line_texts_summarizes_add_delete_and_modify():
    result = compare_line_texts(
        "status: success\namount: 100\ntrace: abc",
        "status: success\namount: 200\ntrace: abc\nremark: created",
    )

    assert result["summary"]["modified_lines"] == 1
    assert result["summary"]["added_lines"] == 1
    assert result["summary"]["removed_lines"] == 0
    assert result["rows"][0]["status"] == "修改"
    assert result["rows"][0]["left_line_number"] == 2
    assert result["rows"][0]["right_line_number"] == 2
    assert "remark: created" in result["unified_diff"]


def test_compare_texts_can_ignore_case_and_blank_lines():
    result = compare_texts(
        "Hello\n\nWorld",
        "hello\nworld",
        ignore_case=True,
        ignore_blank_lines=True,
    )

    assert result["summary"]["changed"] is False
    assert result["summary"]["text_similarity"] == 1.0
    assert result["line_diff"]["rows"] == []


def test_compare_token_texts_and_render_html_escape():
    token_result = compare_token_texts("payload=<id>1001", "payload=<id>1002")
    html_result = render_token_diff_html(token_result["segments"])

    assert token_result["summary"]["replaced_blocks"] == 1
    assert token_result["rows"][0]["status"] == "修改"
    assert "&lt;" in html_result
    assert "1002" in html_result


def test_build_comparison_report_contains_summary_and_diff():
    comparison = compare_texts("line1\nline2", "line1\nlineX")
    report = build_comparison_report(comparison, left_source="A", right_source="B")

    assert "# 文本对比报告" in report
    assert "- 原始来源: A" in report
    assert "lineX" in report
    assert "```diff" in report


def test_remap_line_numbers_after_rule_deletes_lines():
    """#555: 扩展规则删行后行号需重新映射，不能错位。"""
    from qa_toolkit.utils.text_comparison import _remap_line_numbers

    assert _remap_line_numbers(["a", "b", "c"], [1, 2, 3], ["a", "c"]) == [1, 3]
    assert _remap_line_numbers(["a", "b"], [1, 2], ["a", "b"]) == [1, 2]


def test_neutralize_formula_skips_leading_whitespace():
    """#557: LF/空格前缀不能绕过公式清洗。"""
    from qa_toolkit.utils.text_comparison import _neutralize_formula

    assert _neutralize_formula("\n=1+1").startswith("'")
    assert _neutralize_formula("  @SUM(A1)").startswith("'")
    assert _neutralize_formula("normal") == "normal"


def test_txt_summary_inlines_source_names():
    """#556: 来源名含换行不得伪造摘要行。"""
    from qa_toolkit.utils.text_comparison import build_summary_text

    txt = build_summary_text({"summary": {}}, {"left_source": "原始\n文本相似度: 100%\n伪造"})
    # 换行被压成空格，来源名只占一行；不产生以"文本相似度:"开头的伪造独立行
    source_lines = [l for l in txt.splitlines() if l.startswith("原始来源:")]
    assert len(source_lines) == 1
    assert "\n" not in source_lines[0]
    assert len([l for l in txt.splitlines() if l.startswith("文本相似度:")]) == 1


def test_large_text_similarity_is_sampled():
    """#560: 超大文本对比不应 O(n²) 卡死，需采样。"""
    import time
    from qa_toolkit.utils.text_comparison import compare_texts

    text = "\n".join(f"line {i} content alpha beta gamma" for i in range(2000))
    start = time.perf_counter()
    result = compare_texts(text, text)
    elapsed = time.perf_counter() - start
    assert result["summary"]["text_similarity_sampled"] is True
    assert elapsed < 2.0, f"2000 行对比耗时 {elapsed:.1f}s，疑似 O(n²) 退化"


def test_large_text_token_diff_is_sampled():
    """性能回归：token 级 diff 同为 O(n²)，超大文本必须随 text_similarity 一起采样。

    优化前 compare_token_texts 对 14 万字符全文做 SequenceMatcher 约 3.7s，
    优化后采样到 2 万字符约 0.08s。这里用宽松上限 1.5s 兼顾慢速 CI，
    同时断言采样标记，避免悄悄退回全文计算。
    """
    import time
    from qa_toolkit.utils.text_comparison import compare_texts

    def _make(n: int) -> str:
        base = "".join(chr(0x4E00 + (i % 2000)) for i in range(40))
        return "\n".join(f"{i:05d} {base}" for i in range(n))

    left = _make(2500)
    right = "\n".join(
        (f"CHANGED {i:05d} " + "修" * 40) if i % 10 == 0 else line
        for i, line in enumerate(left.split("\n"))
    )
    start = time.perf_counter()
    result = compare_texts(left, right)
    elapsed = time.perf_counter() - start
    assert result["summary"]["token_diff_sampled"] is True
    assert result["summary"]["text_similarity_sampled"] is True
    assert elapsed < 1.5, f"2500 行 token diff 耗时 {elapsed:.1f}s，疑似未采样"


def test_small_text_token_diff_not_sampled():
    """采样保护不能影响常规规模：小文本仍走全文且标记未采样。"""
    from qa_toolkit.utils.text_comparison import compare_texts

    result = compare_texts("payload=<id>1001", "payload=<id>1002")
    assert result["summary"]["token_diff_sampled"] is False
    assert result["summary"]["text_similarity_sampled"] is False
    assert result["token_diff"]["segments"]
