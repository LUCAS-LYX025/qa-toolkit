"""侧栏版本脚注（#589）。

本地安装用户此前没有任何版本感知：不知道当前版本，也不知道仓库是否已发布
含安全修复的新版本。这里补一个最小实现：

- 默认**不发起任何网络请求**，只展示版本号；
- 「检查更新」按钮由用户主动点击才发一次只读 GET（GitHub Releases latest），
  只取 tag 与链接，不上传任何本地数据、不下载安装包；
- 失败静默降级为「检查失败」，不影响主流程。

与 README「没有埋点、没有自动更新通道」的承诺一致：出站请求仅此一处，
且必须用户显式触发。
"""

from __future__ import annotations

from typing import Optional, Tuple

import streamlit as st

from qa_toolkit import __version__
from qa_toolkit.core.i18n import t

RELEASES_URL = "https://github.com/LUCAS-LYX025/qa-toolkit/releases"
_LATEST_API = "https://api.github.com/repos/LUCAS-LYX025/qa-toolkit/releases/latest"


def fetch_latest_release(timeout: float = 6.0) -> Optional[Tuple[str, str]]:
    """只读 GET 最新 Release。返回 (tag, url)；任何失败返回 None（静默降级）。"""
    try:
        import requests

        response = requests.get(
            _LATEST_API,
            timeout=timeout,
            headers={"Accept": "application/vnd.github+json"},
        )
        response.raise_for_status()
        payload = response.json()
        tag = str(payload.get("tag_name") or "").strip()
        url = str(payload.get("html_url") or RELEASES_URL).strip()
        return (tag, url) if tag else None
    except Exception:
        return None


def _normalize(tag: str) -> str:
    return tag.lstrip("vV").strip()


def render_version_panel() -> None:
    """侧栏底部：版本号 + 手动检查更新。"""
    with st.sidebar:
        st.divider()
        st.caption(f"v{__version__}")
        if st.button(t("检查更新"), key="qa_check_update", use_container_width=True):
            latest = fetch_latest_release()
            if latest is None:
                st.caption(t("检查失败"))
                return
            tag, url = latest
            if _normalize(tag) == _normalize(__version__):
                st.caption(t("已是最新版本"))
            else:
                st.caption(f'{t("发现新版本")}：{tag}')
                st.link_button(t("查看 Release"), url, use_container_width=True)
