import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest


ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
sys.path.insert(0, str(SRC_DIR))

from qa_toolkit.ui.components.author_profile import AuthorProfile

AUTHOR_PROFILE_SCRIPT = f"""
import sys
sys.path.insert(0, {str(SRC_DIR)!r})
from qa_toolkit.ui.components.author_profile import AuthorProfile
AuthorProfile().render_sidebar_compact_profile()
"""


def test_sidebar_compact_author_profile_renders_without_exception() -> None:
    app = AppTest.from_string(AUTHOR_PROFILE_SCRIPT, default_timeout=5).run()

    assert not app.exception, [item.value for item in app.exception]
    assert app.expander[0].label == "扫码名片 / 更多资源"


def test_sidebar_compact_author_profile_html_contains_mobile_fallbacks() -> None:
    html = AuthorProfile()._build_sidebar_compact_component_html()

    assert "@media (max-width: 640px)" in html
    assert "@media (max-width: 420px)" in html
    assert 'type: "streamlit:setFrameHeight"' in html
    assert "window.frameElement.style.height" in html


def test_sidebar_compact_author_profile_html_contains_avatar_overlay_fallback() -> None:
    html = AuthorProfile()._build_sidebar_compact_component_html()

    assert 'onerror="this.onerror=null;this.style.display=' in html
    assert "hero-visual-stack" in html
    assert "hero-avatar--base" in html
    assert "hero-luffy--overlay" in html
    # 动图已改为体积更小的 WebP 内联（转换失败时仍是 GIF），确保始终是本地 data URI
    assert "data:image/webp;base64" in html or "data:image/gif;base64" in html
    assert "data:image" in html


def test_sidebar_iframe_height_has_no_positive_feedback_loop() -> None:
    """issue #598：setFrameHeight 曾因观察 documentElement/body + 用 scrollHeight
    形成正反馈，iframe 高度能涨到几万像素，把功能区按钮顶出视口。回归锁断言：
    高度只来自 .cards 内容区、有硬上限、ResizeObserver 只观察 .author-deck。
    """
    html = AuthorProfile()._build_sidebar_compact_component_html()

    assert "MAX_FRAME_HEIGHT" in html
    assert "Math.min(MAX_FRAME_HEIGHT" in html
    assert "document.documentElement.scrollHeight" not in html
    assert "document.body.scrollHeight" not in html
    assert "cards.offsetTop + cards.offsetHeight" in html
    assert "resizeObserver.observe(deckRoot)" in html
    assert "resizeObserver.observe(document.documentElement)" not in html
    assert "resizeObserver.observe(document.body)" not in html
