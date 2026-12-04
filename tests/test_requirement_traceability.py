"""需求-用例追踪矩阵 + 需求变更 Diff 回归测试（本地规则 + AI 降级）。"""
import sys
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.tools import llm_client
from qa_toolkit.tools.requirement_traceability import (
    RequirementItem,
    build_trace_matrix,
    build_trace_matrix_local,
    diff_requirements,
    diff_requirements_local,
    extract_requirements,
    extract_requirements_local,
)

REQ = """1. 用户可以登录系统
2. 密码长度必须至少8位
3. 管理员可以删除用户
4. 支持导出报表"""

CASES = [
    {"用例ID": "TC001", "用例名称": "正确账号密码登录成功"},
    {"用例ID": "TC002", "用例名称": "密码长度不足8位时提示错误"},
    {"用例ID": "TC003", "用例名称": "管理员删除用户成功"},
]


# --- 提取 ---
def test_本地提取需求条目():
    items = extract_requirements_local(REQ)
    assert len(items) == 4
    assert [i.req_id for i in items] == ["R001", "R002", "R003", "R004"]
    assert all(i.text and i.source.startswith("line:") for i in items)
    assert any(i.type == "业务规则" for i in items)


def test_提取忽略空行与过短行():
    items = extract_requirements_local("\n\n- \nhi\n1. 支持登录功能\n")
    assert len(items) == 1
    assert "登录" in items[0].text


# --- 追踪矩阵 ---
def test_本地映射与覆盖率():
    items = extract_requirements_local(REQ)
    report = build_trace_matrix_local(items, CASES)
    assert 0 < report.coverage_rate <= 1
    assert len(report.links) >= 2
    assert all(link.confidence > 0 for link in report.links)
    stats = report.to_dict()["stats"]
    assert stats["requirements"] == 4 and stats["cases"] == 3
    assert stats["covered"] + stats["uncovered"] == 4


def test_未覆盖用例识别():
    items = extract_requirements_local("1. 登录功能")
    cases = CASES + [{"用例ID": "TC999", "用例名称": "完全无关的内容"}]
    report = build_trace_matrix_local(items, cases)
    assert "TC999" in report.uncovered_case_ids


def test_空输入不崩溃():
    report = build_trace_matrix_local([], [])
    assert report.coverage_rate == 0.0
    assert report.to_dict()["stats"]["uncovered"] == 0


# --- Diff ---
def test_本地diff识别增删改():
    old = extract_requirements_local(REQ)
    new = extract_requirements_local(
        REQ.replace("密码长度必须至少8位", "密码长度必须至少12位")
        + "\n5. 支持批量导入用户"
    )
    report = diff_requirements_local(old, new)
    stats = report.to_dict()["stats"]
    assert stats["added"] == 1
    assert stats["modified"] >= 1
    assert stats["unchanged"] >= 2
    assert any(c.change_type == "modified" and "12位" in c.new_text for c in report.changes)


def test_删除需求():
    old = extract_requirements_local(REQ)
    new = extract_requirements_local(REQ.replace("\n4. 支持导出报表", ""))
    report = diff_requirements_local(old, new)
    assert any(c.change_type == "removed" for c in report.changes)


# --- AI 增强与降级 ---
def test_AI失败时降级到本地提取():
    with mock.patch.object(llm_client, "call_llm_json", side_effect=RuntimeError("网络错误")):
        items = extract_requirements(REQ, platform="openai", api_config={"api_key": "x"})
    assert len(items) == 4
    assert all(i.source.startswith("line:") for i in items)


def test_AI增强提取():
    ai_rows = [{
        "req_id": "R001", "text": "用户登录", "type": "功能点", "priority_hint": "高",
    }, {
        "req_id": "R002", "text": "密码校验", "type": "业务规则", "priority_hint": "高",
    }]
    with mock.patch.object(llm_client, "call_llm_json", return_value=ai_rows):
        items = extract_requirements(REQ, platform="openai", api_config={"api_key": "x"})
    assert len(items) == 2 and all(i.source == "ai" for i in items)


def test_AI增强映射补充覆盖():
    items = extract_requirements_local("1. 用户登录\n2. 导出报表")
    base_cases = [{"用例ID": "TC001", "用例名称": "无关"}]
    ai_links = [{"req_id": "R001", "case_ids": ["TC001"]}, {"req_id": "R002", "case_ids": ["TC001"]}]
    with mock.patch.object(llm_client, "call_llm_json", return_value=ai_links):
        report = build_trace_matrix("用户登录\n导出报表", base_cases,
                                    platform="openai", api_config={"api_key": "x"})
    assert report.coverage_rate == 1.0
    assert len(report.links) >= 2


def test_diff用矩阵标注受影响用例():
    old_text = "1. 密码长度必须至少8位"
    new_text = "1. 密码长度必须至少12位"
    items = extract_requirements_local(old_text)
    cases = [{"用例ID": "TC001", "用例名称": "密码长度校验"}]
    matrix = build_trace_matrix_local(items, cases)
    report = diff_requirements(old_text, new_text, matrix=matrix)
    modified = [c for c in report.changes if c.change_type == "modified"]
    assert modified
    assert "TC001" in modified[0].impacted_case_ids


def test_build_trace_matrix_filters_hallucinated_case_ids():
    """#544: AI 返回的不存在 case_id 必须过滤，覆盖率只基于真实用例。"""
    from unittest.mock import patch
    from qa_toolkit.tools import requirement_traceability as rt

    cases = [{"用例ID": "TC001", "用例名称": "登录密码校验"}]
    with patch.object(rt.llm_client, "call_llm_json",
                      return_value=[{"req_id": "R001", "case_ids": ["GHOST999"]}]):
        rep = rt.build_trace_matrix("用户登录需要校验密码", cases,
                                    platform="openai", api_config={"api_key": "k"})
    linked_ids = {l.case_id for l in rep.links}
    assert "GHOST999" not in linked_ids
    assert "TC001" in linked_ids  # 本地映射仍保留
