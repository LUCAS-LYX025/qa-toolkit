"""跨页共享会话状态门面（#584）。

设计取舍（"先立边界，不重写"）：
- 只收敛**跨页共享**的少数 key（当前工具 / 最近工具 / 语言 / 工作区锚点 /
  工具列表紧凑态 / hero 展开态），不试图包装 1500 处全部访问——页面私有
  key 留在页面自身，避免把耦合从"字符串"变成"跨文件门面调用"。
- 门面读写的是**原有 key 名**，因此现有直接访问 session_state 的代码零改动
  继续生效；新代码通过门面访问获得类型提示与统一初始化。
- 不依赖 streamlit：所有方法通过注入的 state 映射操作，便于 CLI/单测复用。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

# 跨页共享 key 的单一来源：契约测试据此断言初始化完整性。
SHARED_STATE_KEYS: Dict[str, Any] = {
    "selected_tool": "数据生成工具",
    "qa_recent_tools": list,          # 工厂：空列表
    "ui_locale": None,                # 由 locale_switcher 解析后填入
    "tool_picker_compact": False,
    "hero_expanded": False,
    "scroll_to_tool_workspace": False,
}

RECENT_TOOLS_LIMIT = 3


def _default(key: str) -> Any:
    factory = SHARED_STATE_KEYS[key]
    return factory() if factory is list else factory


class AppState:
    """session_state 的 typed 门面。

    参数 ``state`` 是任何支持 ``__getitem__`` / ``__setitem__`` / ``get`` / ``__contains__``
    的映射——生产环境传 ``st.session_state``，测试可传普通 dict。
    """

    def __init__(self, state: Any) -> None:
        self._state = state

    # --- 当前工具 ---------------------------------------------------------
    @property
    def selected_tool(self) -> str:
        return str(self._state.get("selected_tool", _default("selected_tool")))

    @selected_tool.setter
    def selected_tool(self, value: str) -> None:
        self._state["selected_tool"] = value

    # --- 最近工具 ---------------------------------------------------------
    @property
    def recent_tools(self) -> List[str]:
        return list(self._state.get("qa_recent_tools", []))

    def remember_tool(self, tool_name: str, limit: int = RECENT_TOOLS_LIMIT) -> None:
        """记入最近使用（去重、最新在前、限长）。"""
        recent = [name for name in self.recent_tools if name != tool_name]
        recent.insert(0, tool_name)
        self._state["qa_recent_tools"] = recent[:limit]

    # --- 语言 -------------------------------------------------------------
    @property
    def locale(self) -> Optional[str]:
        return self._state.get("ui_locale")

    @locale.setter
    def locale(self, value: str) -> None:
        self._state["ui_locale"] = value

    # --- 布局开关 ---------------------------------------------------------
    @property
    def tool_picker_compact(self) -> bool:
        return bool(self._state.get("tool_picker_compact", False))

    @tool_picker_compact.setter
    def tool_picker_compact(self, value: bool) -> None:
        self._state["tool_picker_compact"] = bool(value)

    @property
    def hero_expanded(self) -> bool:
        return bool(self._state.get("hero_expanded", False))

    @hero_expanded.setter
    def hero_expanded(self, value: bool) -> None:
        self._state["hero_expanded"] = bool(value)

    def request_scroll_to_workspace(self) -> None:
        self._state["scroll_to_tool_workspace"] = True

    def consume_scroll_to_workspace(self) -> bool:
        """读取并清除一次性滚动标记。"""
        value = bool(self._state.get("scroll_to_tool_workspace", False))
        if value:
            self._state["scroll_to_tool_workspace"] = False
        return value

    # --- 初始化 -----------------------------------------------------------
    def init_missing(self) -> None:
        """为缺失的共享 key 填入默认值（幂等，不覆盖已存在的值）。"""
        for key in SHARED_STATE_KEYS:
            if key not in self._state:
                self._state[key] = _default(key)


def get_app_state() -> AppState:
    """生产入口：绑定 st.session_state 的门面实例。"""
    import streamlit as st

    return AppState(st.session_state)


def init_shared_state(state: Any = None) -> AppState:
    """初始化共享状态并返回门面；未传 state 时绑定 st.session_state。"""
    facade = get_app_state() if state is None else AppState(state)
    facade.init_missing()
    return facade


def render_state_diagnostics() -> None:
    """Fragment 试点（#584）：局部渲染共享状态诊断，不与整页导航耦合。

    Streamlit 的 @st.fragment 让此区域的 widget/刷新只在自身范围内重跑，
    避免触发整页脚本重跑。此函数纯展示、无副作用，可作为后续工具页
    局部化的参考实现；碎片内只读共享状态，写操作仍由门面方法负责。
    """
    import streamlit as st

    @st.fragment
    def _fragment() -> None:
        state = AppState(st.session_state)
        st.caption(f"当前工具: {state.selected_tool}")
        st.caption(f"最近使用: {', '.join(state.recent_tools) or '（无）'}")
        st.caption(f"界面语言: {state.locale or '自动'}")

    _fragment()
