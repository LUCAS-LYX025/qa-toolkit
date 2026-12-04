from __future__ import annotations

import html
from typing import Iterable

import streamlit as st

from qa_toolkit.core.i18n import t


def _inject_styles() -> None:
    st.markdown(
        """
        <style>
        .qa-tool-shell-hero {
            position: relative;
            overflow: hidden;
            isolation: isolate;
            border-radius: 24px;
            padding: 24px 24px 20px;
            margin: 10px 0 18px;
            background:
                radial-gradient(circle at top right, color-mix(in srgb, var(--hero-accent) 18%, white 82%), transparent 52%),
                linear-gradient(145deg, rgba(250, 252, 255, 0.99) 0%, rgba(241, 246, 252, 0.99) 56%, rgba(248, 244, 236, 0.99) 100%);
            color: var(--color-ink);
            border: 1px solid rgba(208, 218, 231, 0.96);
            box-shadow:
                inset 0 1px 0 rgba(var(--rgb-white), 0.88),
                0 18px 36px rgba(var(--rgb-ink-shadow), 0.08);
        }
        .qa-tool-shell-hero::before {
            content: "";
            position: absolute;
            inset: 0;
            background:
                linear-gradient(135deg, rgba(var(--rgb-white), 0.22), rgba(var(--rgb-white), 0.02)),
                radial-gradient(circle at bottom left, color-mix(in srgb, var(--hero-accent) 10%, white 90%), rgba(var(--rgb-white), 0) 42%);
            pointer-events: none;
            z-index: 0;
        }
        .qa-tool-shell-hero__content {
            position: relative;
            z-index: 1;
            max-width: 920px;
            padding: 18px 20px 16px;
            border-radius: 18px;
            background: linear-gradient(135deg, rgba(var(--rgb-white), 0.84), rgba(var(--rgb-white), 0.70));
            border: 1px solid rgba(214, 223, 234, 0.92);
            box-shadow:
                inset 0 1px 0 rgba(var(--rgb-white), 0.84),
                0 10px 22px rgba(var(--rgb-ink-shadow), 0.06);
        }
        .qa-tool-shell-hero__content::before {
            content: "";
            position: absolute;
            inset: 0 auto 0 0;
            width: 4px;
            border-radius: 18px 0 0 18px;
            background: linear-gradient(180deg, var(--hero-accent) 0%, color-mix(in srgb, var(--hero-accent) 42%, white 58%) 100%);
            opacity: 0.9;
        }
        .qa-tool-shell-hero__title {
            margin: 0 0 8px;
            font-size: 1.76rem;
            font-weight: 900;
            letter-spacing: 0.01em;
            color: var(--hero-title-color);
            text-shadow:
                0 1px 0 rgba(var(--rgb-white), 0.52),
                0 2px 8px rgba(var(--rgb-ink-shadow), 0.08);
        }
        .qa-tool-shell-hero__desc {
            margin: 0;
            font-size: 1.02rem;
            line-height: 1.72;
            color: var(--hero-desc-color);
            font-weight: 700;
            text-shadow:
                0 1px 0 rgba(var(--rgb-white), 0.42);
        }
        .qa-tool-shell-tags {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            margin-top: 16px;
        }
        .qa-tool-shell-tag {
            padding: 6px 11px;
            border-radius: 999px;
            font-size: 0.82rem;
            font-weight: 700;
            background: color-mix(in srgb, var(--hero-accent) 10%, white 90%);
            border: 1px solid color-mix(in srgb, var(--hero-accent) 22%, white 78%);
            color: var(--color-ink);
            box-shadow: inset 0 1px 0 rgba(var(--rgb-white), 0.72);
        }
        .qa-tool-shell-empty {
            border: 1px dashed rgba(var(--rgb-accent), 0.28);
            border-radius: 18px;
            padding: 20px 18px;
            margin: 14px 0;
            background:
                radial-gradient(circle at top right, rgba(var(--rgb-accent), 0.10), rgba(var(--rgb-accent), 0) 40%),
                linear-gradient(145deg, rgba(247, 249, 253, 0.98), rgba(238, 243, 250, 0.98), rgba(247, 239, 223, 0.98));
            box-shadow:
                inset 0 1px 0 rgba(var(--rgb-white), 0.88),
                0 12px 22px rgba(var(--rgb-ink-deep), 0.06);
        }
        .qa-tool-shell-empty h4 {
            margin: 0 0 8px;
            font-size: 1rem;
            color: var(--color-ink);
        }
        .qa-tool-shell-empty p {
            margin: 0;
            color: var(--color-ink-soft);
            line-height: 1.6;
            font-size: 0.92rem;
        }
        .qa-tool-shell-tips {
            border-radius: 18px;
            padding: 14px 16px;
            margin: 8px 0 18px;
            background:
                radial-gradient(circle at top right, rgba(var(--rgb-accent), 0.10), rgba(var(--rgb-accent), 0) 38%),
                linear-gradient(145deg, rgba(247, 249, 253, 0.98), rgba(238, 243, 250, 0.98), rgba(247, 239, 223, 0.98));
            border: 1px solid rgba(213, 220, 232, 0.96);
            box-shadow:
                inset 0 1px 0 rgba(var(--rgb-white), 0.88),
                0 10px 20px rgba(var(--rgb-ink-deep), 0.06);
        }
        .qa-tool-shell-tips strong {
            display: block;
            margin-bottom: 8px;
            color: var(--color-ink);
        }
        .qa-tool-shell-tips ul {
            margin: 0;
            padding-left: 18px;
            color: var(--color-ink-soft);
        }
        .qa-tool-shell-tips li {
            margin: 4px 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_tool_page_hero(
    icon: str,
    title: str,
    description: str,
    tags: Iterable[str] | None = None,
    accent: str = "var(--color-brand-600)",
    title_color: str = "var(--color-ink)",
    description_color: str = "var(--color-ink-soft)",
) -> None:
    _inject_styles()
    # 所有进入 HTML 的动态内容统一转义，避免污染页面结构（与同类组件保持一致）。
    safe_icon = html.escape(str(icon))
    safe_title = html.escape(t(str(title)))
    safe_description = html.escape(t(str(description)))
    safe_accent = html.escape(str(accent), quote=True)
    safe_title_color = html.escape(str(title_color), quote=True)
    safe_description_color = html.escape(str(description_color), quote=True)
    tag_items = "".join(
        f'<span class="qa-tool-shell-tag">{html.escape(t(str(tag)))}</span>' for tag in (tags or [])
    )
    st.markdown(
        f"""
        <div class="qa-tool-shell-hero" style="--hero-accent: {safe_accent}; --hero-title-color: {safe_title_color}; --hero-desc-color: {safe_description_color};">
            <div class="qa-tool-shell-hero__content">
                <h3 class="qa-tool-shell-hero__title">{safe_icon} {safe_title}</h3>
                <p class="qa-tool-shell-hero__desc">{safe_description}</p>
                <div class="qa-tool-shell-tags">{tag_items}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_tool_tips(title: str, tips: Iterable[str]) -> None:
    _inject_styles()
    safe_title = html.escape(t(str(title)))
    tip_items = "".join(f"<li>{html.escape(t(str(tip)))}</li>" for tip in tips)
    st.markdown(
        f"""
        <div class="qa-tool-shell-tips">
            <strong>{safe_title}</strong>
            <ul>{tip_items}</ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_tool_empty_state(title: str, description: str) -> None:
    _inject_styles()
    safe_title = html.escape(t(str(title)))
    safe_description = html.escape(t(str(description)))
    st.markdown(
        f"""
        <div class="qa-tool-shell-empty">
            <h4>{safe_title}</h4>
            <p>{safe_description}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
