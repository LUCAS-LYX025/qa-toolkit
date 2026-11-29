"""窄屏响应式布局回归：高列数降级、上传提示换行、底部悬浮留白。

这些断言守护 UI 审查中修复的三类视觉缺陷，避免样式被后续改动误删。
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONSTANTS = ROOT / "src" / "qa_toolkit" / "config" / "constants.py"
LOCALE_DETECTOR = ROOT / "src" / "qa_toolkit" / "core" / "locale_detector.py"


def test_high_column_blocks_degrade_on_narrow_screen():
    """≥3 列的 stHorizontalBlock 在窄屏必须换行，避免按钮/指标卡被压扁。"""
    css = CONSTANTS.read_text(encoding="utf-8")
    assert "@media (max-width: 900px)" in css
    assert ':has(> div[data-testid="stColumn"]:nth-child(3))' in css
    assert "min-width: 30% !important" in css


def test_upload_hint_wraps_instead_of_truncating():
    """上传限制提示默认 nowrap，需覆盖为允许换行。"""
    css = CONSTANTS.read_text(encoding="utf-8")
    assert 'div[data-testid="stFileUploaderDropzoneInstructions"] span' in css
    assert "white-space: normal !important" in css


def test_bottom_padding_reserves_space_for_floating_button():
    """主内容底部留白需容纳右下角悬浮快捷操作按钮。"""
    css = CONSTANTS.read_text(encoding="utf-8")
    assert "padding-bottom: 6.5rem" in css


def test_locale_bootstrap_prefers_navigator_over_ip_fetch():
    """浏览器语言优先判定，避免中/英/韩用户触发跨域 IP 请求产生 CORS 报错。"""
    src = LOCALE_DETECTOR.read_text(encoding="utf-8")
    nav_call = src.index("const navLocale = fromNavigator()")
    fetch_pos = src.index("fetch(", nav_call)
    assert nav_call < fetch_pos, "navigator 判定必须早于 fetch"
    assert "if (navLocale)" in src
    # 仍保留 IP 兜底与浏览器语言兜底，不丢失能力
    assert "ipapi.co" in src
    assert "navigator.language" in src
