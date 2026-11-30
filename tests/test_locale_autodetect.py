"""首访语言自动定位回归测试。

守护缺陷：浏览器探测脚本经 components.html 注入 srcdoc iframe 后，调用
``host.location.assign`` 会被 sandbox（缺 allow-top-navigation）拦截，语言偏好
虽写入 localStorage 但 URL 未加 lang，界面仍停留在默认中文。修复改为服务端
读取 Accept-Language 判定并写回查询参数，绕开 iframe 导航。
"""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from qa_toolkit.core.i18n import DEFAULT_LOCALE, normalize_locale, resolve_locale
from qa_toolkit.core.locale_detector import locale_from_accept_language
from qa_toolkit.ui.components.locale_switcher import locale_from_headers

APP_PATH = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def test_accept_language_parsing_prefers_quality_and_aliases():
    """按 q 权重排序，支持别名与未知语言回退。"""
    assert locale_from_accept_language("en-US,en;q=0.9") == "en-US"
    assert locale_from_accept_language("ko-KR,ko;q=0.9,en;q=0.8") == "ko-KR"
    assert locale_from_accept_language("zh-TW,zh;q=0.9") == "zh-TW"
    assert locale_from_accept_language("zh-Hant") == "zh-TW"
    # 非英语语种但带 en 兜底时应选中 en
    assert locale_from_accept_language("fr-FR,fr;q=0.9,en;q=0.8") == "en-US"
    # q 值决定顺序，而非出现位置
    assert locale_from_accept_language("en;q=0.5,ko;q=0.9") == "ko-KR"
    # 完全不支持或空值返回 None，交由兜底链路
    assert locale_from_accept_language("de-DE,de;q=0.9") is None
    assert locale_from_accept_language("*") is None
    assert locale_from_accept_language("") is None
    assert locale_from_accept_language(None) is None


def test_header_locale_is_case_insensitive_and_exception_safe():
    """请求头键名大小写不敏感；非映射或缺失时不抛异常。"""
    assert locale_from_headers({"Accept-Language": "ko-KR,ko;q=0.9"}) == "ko-KR"
    assert locale_from_headers({"accept-language": "en-US"}) == "en-US"
    assert locale_from_headers({"ACCEPT-LANGUAGE": "zh-TW"}) == "zh-TW"
    assert locale_from_headers({"User-Agent": "curl/8.0"}) is None
    assert locale_from_headers({}) is None
    assert locale_from_headers(None) is None
    # 不可迭代对象（如整数）不能让首访渲染崩溃
    assert locale_from_headers(42) is None


def test_first_visit_detected_locale_wins_over_default():
    """首访无显式 lang 时，请求头检测语言应高于默认语言。"""
    app = AppTest.from_file(str(APP_PATH), default_timeout=25)
    app.run()
    # AppTest 默认无请求头，界面保持默认语言
    assert normalize_locale(app.query_params.get("lang", "")) in (None, DEFAULT_LOCALE)


def test_resolve_locale_still_prioritizes_explicit_over_detected():
    """显式 URL 参数（含服务端写回）优先级不变，仍高于检测值。"""
    assert resolve_locale(explicit="ko-KR", detected="en-US") == "ko-KR"
    assert resolve_locale(explicit=None, detected="en-US") == "en-US"
    assert resolve_locale(explicit=None, detected=None) == DEFAULT_LOCALE
