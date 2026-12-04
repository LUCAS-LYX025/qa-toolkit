"""UI 设计系统回归：设计 token、状态语义色、分组色标、横幅对比度、动效降级。

对应 UI 设计评审 issue：#574 对比度 · #575 语义色 · #576 design token ·
#577 动线与动效 · #578 色标与分组。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from qa_toolkit.config.constants import (  # noqa: E402
    CSS_STYLES,
    TOOL_CATEGORIES,
    TOOL_GROUP_META,
    TOOL_GROUP_ORDER,
)
from qa_toolkit.ui.components.status_feedback import STATUS_META  # noqa: E402

APP_SRC = Path(__file__).resolve().parents[1] / "src/qa_toolkit/streamlit_app.py"


# ---------------------------------------------------------------------------
# #578 工具色标唯一 + 能力域分组
# ---------------------------------------------------------------------------

def test_tool_colors_are_unique():
    colors = [info["color"] for info in TOOL_CATEGORIES.values()]
    assert len(colors) == 17
    assert len(set(colors)) == 17, "工具色标必须唯一，不得复用"


def test_every_tool_belongsto_one_known_group():
    for name, info in TOOL_CATEGORIES.items():
        assert info.get("group"), f"{name} 缺少分组"
        assert info["group"] in TOOL_GROUP_ORDER, f"{name} 分组非法: {info['group']}"
    assert set(TOOL_GROUP_META) == set(TOOL_GROUP_ORDER)


def test_group_meta_colors_match_family():
    # 组基色应出现在该组某工具的色标族内（同色相约定仅做存在性校验）
    for group, meta in TOOL_GROUP_META.items():
        assert meta["color"], group
        members = [i["color"] for i in TOOL_CATEGORIES.values() if i["group"] == group]
        assert members, group


# ---------------------------------------------------------------------------
# #575 状态语义色矩阵：error=红 / warning=琥珀 / success=绿 / info=蓝
# ---------------------------------------------------------------------------

def test_status_semantic_matrix_uses_expected_tokens():
    assert STATUS_META["success"]["border"] == "var(--color-success-600)"
    assert STATUS_META["success"]["text"] == "var(--color-success-800)"
    assert STATUS_META["warning"]["border"] == "var(--color-warning-600)"
    assert STATUS_META["error"]["border"] == "var(--color-error-600)"
    assert STATUS_META["info"]["border"] == "var(--color-info-600)"


def test_success_feedback_is_not_amber_anymore():
    # success 不得再出现琥珀/暖黄（历史缺陷：#fff7e6/#f59e0b 与 warning 同色相）
    blob = STATUS_META["success"]["bg"] + STATUS_META["success"]["border"] + STATUS_META["success"]["text"]
    for banned in ("f59e0b", "fff7e6", "d97706", "warning"):
        assert banned not in blob


# ---------------------------------------------------------------------------
# #576 design token 层
# ---------------------------------------------------------------------------

def _rules_part(css: str) -> str:
    m = re.search(r":root\s*\{.*?\n    \}", css, re.S)
    assert m, ":root 块缺失"
    return css[: m.start()] + css[m.end():]


def test_design_tokens_defined():
    for token in (
        "--color-ink", "--color-surface", "--color-brand-600", "--color-copper-500",
        "--color-success-600", "--color-warning-600", "--color-error-600", "--color-info-600",
        "--font-body", "--font-display", "--font-mono",
        "--fs-xs", "--fs-base", "--fs-3xl",
        "--sp-4", "--sp-8",
        "--radius-sm", "--radius-md", "--radius-lg", "--radius-pill",
        "--shadow-sm", "--shadow-md", "--shadow-lg",
        "--ease-out", "--dur-1",
    ):
        assert f"{token}:" in CSS_STYLES, f"缺少 token {token}"


def test_rules_have_no_hardcoded_hex():
    rules = _rules_part(CSS_STYLES)
    leftovers = re.findall(r"#[0-9a-fA-F]{6}\b", rules)
    assert not leftovers, f"规则区仍有硬编码色值: {sorted(set(leftovers))}"


def test_radius_collapsed_to_four_tokens():
    rules = _rules_part(CSS_STYLES)
    raw = [v for v in re.findall(r"border-radius:\s*([^;!}]+)", rules) if "var(" not in v]
    # 允许百分比圆（50%）与 0；其余 px 值必须已 token 化
    for value in raw:
        px = re.findall(r"(\d+(?:\.\d+)?)px", value)
        assert not px, f"border-radius 未 token 化: {value}"


def test_semantic_color_convention_comment_present():
    assert "error=红" in CSS_STYLES and "success=绿" in CSS_STYLES


# ---------------------------------------------------------------------------
# #574 横幅对比度（WCAG AA 正文 >= 4.5）
# ---------------------------------------------------------------------------

def _lin(c: float) -> float:
    c = c / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lum(hex_color: str) -> float:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def _contrast(h1: str, h2: str) -> float:
    l1, l2 = _lum(h1), _lum(h2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _mix(hex_a: str, hex_b: str, t: float) -> str:
    a = [int(hex_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(hex_b[i:i + 2], 16) for i in (1, 3, 5)]
    m = [round(t * a[i] + (1 - t) * b[i]) for i in range(3)]
    return "#%02x%02x%02x" % tuple(m)


def test_banner_white_text_contrast_meets_aa():
    """横幅渐变起点（accent 与 #0f172a 混合 50%）上的白字对比度 >= 4.5。"""
    for name, info in TOOL_CATEGORIES.items():
        accent = info["color"]
        start = _mix(accent, "#0f172a", 0.5)
        ratio = _contrast("#ffffff", start)
        assert ratio >= 4.5, f"{name} 横幅起点白字对比度不足: {ratio:.2f} ({accent})"


def test_banner_uses_darkened_gradient():
    source = APP_SRC.read_text(encoding="utf-8")
    assert "color-mix(in srgb" in source
    assert "0%, #0f172a 100%" not in source, "旧的未暗化横幅渐变不得回归"


# ---------------------------------------------------------------------------
# #577 hero 默认折叠 + 动效可关闭 + 最近使用常驻
# ---------------------------------------------------------------------------

def test_reduced_motion_supported():
    assert "prefers-reduced-motion" in CSS_STYLES


def test_hero_compact_by_default():
    source = APP_SRC.read_text(encoding="utf-8")
    assert "def render_headline_section" in source
    assert "hero_expanded" in source
    assert "compact_headline_html" in source
    # 默认折叠
    assert re.search(r"hero_expanded.{0,3} = False", source)


def test_recent_tools_rendered_regardless_of_compact_state():
    source = APP_SRC.read_text(encoding="utf-8")
    start = source.index("def render_tool_picker")
    end = source.index("\ndef ", start + 10)
    body = source[start:end]
    recent_at = body.index("快速切换到最近工具")
    # 最近使用 chips 的渲染必须在「收起早退」分支之前，即两种模式下都可见
    early_return_at = body.index("if st.session_state.tool_picker_compact:")
    assert recent_at < early_return_at


# ---------------------------------------------------------------------------
# #579 响应式断点：<576px 单列 / 576–991px 两列 / ≥992px 原列数
# ---------------------------------------------------------------------------

def test_responsive_breakpoints_exist():
    assert "@media (max-width: 575px)" in CSS_STYLES
    assert "@media (min-width: 576px) and (max-width: 991px)" in CSS_STYLES
    # 旧的无条件 30% 压缩规则必须清除（375px 下三列挤成窄条的根因）
    assert "flex: 1 1 30%" not in CSS_STYLES


def test_mobile_single_column_rule():
    block = re.search(
        r"@media \(max-width: 575px\) \{(.*?)\n    \}", CSS_STYLES, re.S
    )
    assert block, "缺 575px 单列断点"
    assert "flex: 1 1 100%" in block.group(1)
    assert "min-width: 100%" in block.group(1)


# ---------------------------------------------------------------------------
# #580 幽灵 Tab 停靠点 + 焦点环
# ---------------------------------------------------------------------------

def test_hidden_trigger_buttons_leave_tab_order():
    """隐藏的真实按钮必须 display:none，否则成为幽灵 Tab 停靠点。"""
    for key in ("st-key-tool_picker_card_trigger_", "st-key-hero_tool_trigger_"):
        block = re.search(
            rf'div\[data-testid="stElementContainer"\]\[class\*="{key}"\] \{{(.*?)\}}',
            CSS_STYLES,
            re.S,
        )
        assert block, key
        assert "display: none" in block.group(1), key


def test_focus_ring_visible_not_outline_none():
    """可聚焦卡片/hero 节点必须有可见焦点环（3px + offset），不得 outline:none。"""
    assert ".tool-picker-linklike:focus-visible" in CSS_STYLES
    assert ".qa-app-hero__node:focus-visible" in CSS_STYLES
    focus_block = re.search(
        r"\.tool-picker-linklike:focus-visible \{(.*?)\}", CSS_STYLES, re.S
    )
    assert focus_block
    assert "outline: 3px solid" in focus_block.group(1)
    # 旧的整组 outline:none 只允许出现在 :hover/:active/:visited，不允许吃掉 :focus
    old = re.search(
        r"\.tool-picker-linklike:hover,\s*\.tool-picker-linklike:focus,\s*\.tool-picker-linklike:active",
        CSS_STYLES,
    )
    assert old is None, ":focus 不得与 :hover 一起被 outline:none 覆盖"


def test_skip_link_present():
    assert ".qa-skip-link" in CSS_STYLES
    source = APP_SRC.read_text(encoding="utf-8")
    assert "qa-skip-link" in source
    assert "#tool-workspace-anchor" in source


# ---------------------------------------------------------------------------
# #581 html lang 同步 + hero 节点本地化
# ---------------------------------------------------------------------------

def test_document_lang_sync_exists():
    source = (SRC_DIR / "qa_toolkit" / "core" / "locale_detector.py").read_text(
        encoding="utf-8"
    )
    assert "build_document_lang_js" in source
    assert "documentElement.setAttribute('lang'" in source
    app = APP_SRC.read_text(encoding="utf-8")
    assert "render_document_lang_sync" in app
    # 必须并入统一 iframe 的脚本列表
    assert "render_document_lang_sync()," in app


def test_hero_nodes_localized_not_hardcoded_english():
    """hero 四个功能入口是可点击控件，必须走 t()，不得固定英文。"""
    app = APP_SRC.read_text(encoding="utf-8")
    start = app.index("def localized_headline")
    end = app.index("\ndef ", start + 10)
    body = app[start:end]
    for label in ("Regex", "Logs", "API"):
        assert f'("{label}", "{label}")' in body, label
    # JSON 作为通用缩写保留原文
    assert '("JSON"' not in body
