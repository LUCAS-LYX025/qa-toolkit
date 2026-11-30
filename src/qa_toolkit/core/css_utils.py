"""CSS 传输体积优化（不改变任何规则）。

``CSS_STYLES`` 有 85 KB / 2386 行，其中约 14.5 KB 纯粹是行首缩进和空行。
Streamlit 每个 rerun 都会把整段 ``st.markdown`` 重新下发给前端，这些空白
每次都要跟着传一遍。这里只做无损的行级压缩：去掉行首尾空白与空行，
不改选择器、属性、字符串或媒体查询，视觉完全一致。
"""
from __future__ import annotations

from functools import lru_cache


@lru_cache(maxsize=8)
def compact_css(css: str) -> str:
    """去掉行首尾空白与空行，返回语义不变的紧凑 CSS。

    保留换行（等价于 CSS 空白），因此不会把 ``color: red`` 和下一行声明
    意外粘连；同一结果按内容缓存，避免每个 rerun 重复处理大字符串。
    """
    lines = [line.strip() for line in css.splitlines()]
    return "\n".join(line for line in lines if line)
