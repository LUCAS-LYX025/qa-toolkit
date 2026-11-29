"""易用性拓展回归：最近使用工具记录与快速切换。"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP_SRC = ROOT / "src" / "qa_toolkit" / "streamlit_app.py"


def test_remember_recent_tool_is_defined_and_bounded():
    source = APP_SRC.read_text(encoding="utf-8")
    tree = ast.parse(source)
    funcs = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert "remember_recent_tool" in funcs
    # 常量存在且上限为 3
    assigns = {
        t.id: n.value.value
        for n in tree.body if isinstance(n, ast.Assign)
        for t in n.targets if isinstance(t, ast.Name)
        and isinstance(n.value, ast.Constant)
    }
    assert assigns.get("RECENT_TOOLS_LIMIT") == 3


def test_recent_tool_recorded_on_all_switch_entries():
    """三处切换入口（query/hero/卡片）都写入最近使用。"""
    source = APP_SRC.read_text(encoding="utf-8")
    # 统计 remember_recent_tool(...) 调用次数 >= 5（定义除外：3 入口 + 初始 + 最近栏回切）
    assert source.count("remember_recent_tool(") >= 5


def test_recent_tools_dedupe_and_limit(monkeypatch):
    """纯逻辑验证：去重、最新在前、最多 3 个。"""
    import streamlit as st

    monkeypatch.setattr(st, "session_state", {})

    # 从模块源码提取函数体执行，避免依赖 Streamlit 运行时
    source = APP_SRC.read_text(encoding="utf-8")
    tree = ast.parse(source)
    fn_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "remember_recent_tool")
    consts = {
        t.id: n.value.value
        for n in tree.body if isinstance(n, ast.Assign)
        for t in n.targets if isinstance(t, ast.Name)
        and isinstance(n.value, ast.Constant)
        and t.id in ("RECENT_TOOLS_KEY", "RECENT_TOOLS_LIMIT")
    }
    ns = {"st": st, **consts}
    module = ast.Module(body=[fn_node], type_ignores=[])
    exec(compile(module, "<recent_fn>", "exec"), ns)

    for tool in ["数据生成工具", "JSON处理工具", "正则测试工具", "日志分析工具", "JSON处理工具"]:
        ns["remember_recent_tool"](tool)
    recent = st.session_state[consts["RECENT_TOOLS_KEY"]]
    assert recent == ["JSON处理工具", "日志分析工具", "正则测试工具"]
    assert len(recent) <= consts["RECENT_TOOLS_LIMIT"]


@pytest.mark.parametrize("locale,expected", [
    ("en-US", "🕘 Quick switch to recent tools"),
    ("ko-KR", "🕘 최근 도구로 빠르게 전환"),
    ("zh-TW", "🕘 快速切換到最近工具"),
])
def test_recent_label_i18n(locale, expected):
    import json
    data = json.loads((ROOT / "src" / "qa_toolkit" / "config" / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
    assert data["messages"].get("🕘 快速切换到最近工具") == expected
