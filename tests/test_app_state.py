"""#584 会话状态门面的契约测试（不依赖 streamlit 运行时）。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qa_toolkit.ui.state import AppState, SHARED_STATE_KEYS, init_shared_state  # noqa: E402
from qa_toolkit.ui.state import app_state as mod  # noqa: E402


def test_shared_keys_have_defaults():
    """每个跨页共享 key 都必须有明确默认值或工厂（防漂移）。"""
    for key, default in SHARED_STATE_KEYS.items():
        assert isinstance(key, str) and key
        # default 可以是字面值，也可以是工厂（如 list）
        assert default is None or default is list or isinstance(default, (bool, str, int, list))


def test_init_missing_is_idempotent_and_preserves_existing():
    state = {}
    facade = init_shared_state(state)
    for key in SHARED_STATE_KEYS:
        assert key in state
    # 幂等：再次初始化不覆盖
    state["selected_tool"] = "正则测试工具"
    facade.init_missing()
    assert state["selected_tool"] == "正则测试工具"


def test_recent_tools_dedupe_limit_via_facade():
    facade = AppState({})
    for name in ["A", "B", "C", "B"]:
        facade.remember_tool(name, limit=3)
    assert facade.recent_tools == ["B", "C", "A"]


def test_scroll_flag_is_one_shot():
    state = {}
    facade = AppState(state)
    assert facade.consume_scroll_to_workspace() is False
    facade.request_scroll_to_workspace()
    assert facade.consume_scroll_to_workspace() is True
    assert facade.consume_scroll_to_workspace() is False


def test_all_shared_keys_exist_in_app_entry():
    """初始化入口必须调用统一门面（防有人绕过门面新增裸 key）。"""
    src = (ROOT / "src/qa_toolkit/streamlit_app.py").read_text(encoding="utf-8")
    assert "init_shared_state()" in src
    # 核心共享 key 不应再有散落的 if-not-in 初始化
    for key in ("selected_tool", "tool_picker_compact", "hero_expanded", "scroll_to_tool_workspace"):
        assert f"if '{key}' not in st.session_state" not in src, key


def test_fragment_pilot_exists():
    """#584：至少有一个 @st.fragment 试点 demonstrating 局部刷新。"""
    src = (ROOT / "src/qa_toolkit/ui/state/app_state.py").read_text(encoding="utf-8")
    assert "@st.fragment" in src
    assert "def render_state_diagnostics" in src
    assert hasattr(mod, "render_state_diagnostics")
