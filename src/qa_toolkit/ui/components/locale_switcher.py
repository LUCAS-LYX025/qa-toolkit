"""侧边栏语言切换器：手动选择优先，首访自动按 IP / 浏览器定位。"""

from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components

from qa_toolkit.core.i18n import DEFAULT_LOCALE, get_locales, normalize_locale, resolve_locale, t
from qa_toolkit.core.locale_detector import (
    build_browser_locale_bootstrap,
    build_locale_persistence_script,
    locale_from_accept_language,
)

LANG_QUERY_KEY = "lang"


def _query_locale() -> str | None:
    try:
        value = st.query_params.get(LANG_QUERY_KEY, "")
    except Exception:
        return None
    if isinstance(value, list):
        value = value[0] if value else ""
    return normalize_locale(value)


def locale_from_headers(headers: object) -> str | None:
    """从请求头映射中判定语言（纯函数，便于测试）。

    请求头不可用或缺少 ``Accept-Language`` 时返回 ``None``，交由浏览器探测
    脚本兜底。服务端读取能绕开 srcdoc iframe 因 sandbox 缺少
    ``allow-top-navigation`` 而无法导航的限制。
    """
    if not headers:
        return None
    value = None
    try:
        for key, header_value in headers.items():  # type: ignore[union-attr]
            if str(key).lower() == "accept-language":
                value = header_value
                break
    except Exception:
        return None
    return locale_from_accept_language(value)


def _header_locale() -> str | None:
    try:
        headers = st.context.headers  # type: ignore[attr-defined]
    except Exception:
        return None
    return locale_from_headers(headers)


def _write_query_locale(locale: str) -> None:
    try:
        st.query_params[LANG_QUERY_KEY] = locale
    except Exception:
        # 某些嵌入环境禁止改写 URL，此时 session_state 仍然生效。
        pass


def _on_locale_change() -> None:
    code = normalize_locale(st.session_state.get("ui_locale_select"))
    if not code:
        return
    st.session_state["ui_locale"] = code
    st.session_state["ui_locale_manual"] = True
    _write_query_locale(code)


def render_locale_switcher() -> str:
    """渲染语言选择组件，返回当前生效的语言代码。"""
    explicit = _query_locale()
    if "ui_locale" not in st.session_state:
        # 首访：服务端请求头优先判定，避免依赖 iframe 的 top 导航权限。
        detected = _header_locale() if not explicit else None
        st.session_state["ui_locale"] = resolve_locale(
            explicit=explicit, detected=detected
        )
    elif explicit and explicit != st.session_state.get("ui_locale"):
        st.session_state["ui_locale"] = explicit

    current = normalize_locale(st.session_state.get("ui_locale")) or DEFAULT_LOCALE
    # 服务端从请求头判定出的语言写回查询参数，让界面当次即生效；页面已带
    # lang 参数时，浏览器探测脚本会直接返回，不再尝试被拦截的 iframe 导航。
    if (
        not explicit
        and not st.session_state.get("ui_locale_manual")
        and current != DEFAULT_LOCALE
    ):
        _write_query_locale(current)
    locales = get_locales()
    codes = list(locales.keys())
    labels = {code: spec.label for code, spec in locales.items()}

    with st.sidebar:
        st.selectbox(
            t("界面语言"),
            codes,
            index=codes.index(current),
            format_func=lambda code: labels.get(code, code),
            key="ui_locale_select",
            on_change=_on_locale_change,
        )
        manual = st.session_state.get("ui_locale_manual")
        if explicit and manual:
            st.caption(t("手动切换后，本次访问会以你的选择为准。"))
            components.html(build_locale_persistence_script(current), height=0)
        else:
            st.caption(t("自动定位（按 IP / 浏览器）"))
            # 仅在完全没有 lang 参数时注入浏览器探测脚本；服务端已按请求头
            # 判定并写回 lang 的情况无需再探测，避免 iframe 导航被拦截报错。
            if not explicit:
                components.html(build_browser_locale_bootstrap(DEFAULT_LOCALE), height=0)

    return current
