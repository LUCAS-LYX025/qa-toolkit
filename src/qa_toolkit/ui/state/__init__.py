"""UI 会话状态门面（#584）。

跨页共享的 session_state key 收敛到 typed store，页面通过门面读写，
避免 key 字符串散落导致的隐式顺序依赖。门面保持旧 key 名不变，
因此现有直接访问 session_state 的代码继续可用（渐进迁移期）。
"""
from qa_toolkit.ui.state.app_state import (
    AppState,
    SHARED_STATE_KEYS,
    get_app_state,
    init_shared_state,
)

__all__ = ["AppState", "SHARED_STATE_KEYS", "get_app_state", "init_shared_state"]
