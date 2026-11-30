"""首屏传输体积守护：防止大图内联 / 多 iframe 回退。

背景：侧栏组件曾把 1170x1797 头像和 374KB GIF 按原分辨率内联成
data URI，单个 iframe 约 754KB，且 Streamlit 每次 rerun 都要重传一遍；
CSS 也有 85KB 行级空白。这些是"卡"在代码侧的主要来源。
"""
from __future__ import annotations

import base64
import io
import re
from pathlib import Path

from PIL import Image

from qa_toolkit.config.constants import CSS_STYLES
from qa_toolkit.core.css_utils import compact_css
from qa_toolkit.ui.components.author_profile import (
    AuthorProfile,
    _encoded_animated_data_uri,
    _encoded_image_data_uri,
)

ROOT = Path(__file__).resolve().parents[1]
APP_SRC = ROOT / "src" / "qa_toolkit" / "streamlit_app.py"


def test_sidebar_component_html_stays_compact() -> None:
    """侧栏 iframe 必须保持轻量，且动态头像仍是本地内联资源。"""
    html = AuthorProfile()._build_sidebar_compact_component_html()
    assert len(html) < 260_000
    assert "data:image/webp;base64" in html or "data:image/gif;base64" in html
    assert 'onerror="this.onerror=null;this.style.display=' in html


def test_inline_images_are_scaled_down() -> None:
    uri = _encoded_image_data_uri("csdn_profile.jpg", 480, 82)
    assert uri.startswith("data:image/jpeg;base64,")
    assert len(uri) < 40_000  # 原实现约 195 KB
    raw = base64.b64decode(uri.split(",", 1)[1])
    with Image.open(io.BytesIO(raw)) as image:
        assert max(image.size) <= 480


def test_image_encoding_is_cached() -> None:
    """同一图片在进程内只编码一次，避免每个 rerun 重复做 PIL 工作。"""
    _encoded_image_data_uri("csdn_profile.jpg", 480, 82)
    before = _encoded_image_data_uri.cache_info().hits
    _encoded_image_data_uri("csdn_profile.jpg", 480, 82)
    assert _encoded_image_data_uri.cache_info().hits == before + 1


def test_animated_avatar_uses_webp_and_is_bounded() -> None:
    mime, encoded = _encoded_animated_data_uri("luffy_jump.gif", 320, 68)
    assert mime == "image/webp"
    assert 0 < len(encoded) < 170_000  # 原 GIF 内联约 510 KB


def test_compact_css_only_strips_whitespace() -> None:
    out = compact_css(CSS_STYLES)
    assert len(out) < len(CSS_STYLES) * 0.9
    for token in (":root", "@media", ".tool-picker-card", ".qa-app-hero", "--qa-btn-primary-start"):
        assert token in out
    # 只删空白 => 去掉所有空白后与原文完全一致
    normalize = lambda text: re.sub(r"\s+", "", text)  # noqa: E731
    assert normalize(out) == normalize(CSS_STYLES)


def test_client_scripts_share_single_iframe() -> None:
    """三段常驻客户端脚本合并进一个 iframe，且功能标记都还在。"""
    source = APP_SRC.read_text(encoding="utf-8")
    assert "def render_client_scripts" in source
    assert source.count("components.html(") == 1
    assert "__qaToolkitToolCardBridgeInstalled" in source
    assert "updateFloatingActions" in source
    assert "tool-workspace-anchor" in source
