"""CyberChef / Ciphey / VeraCrypt 对标能力的回归锁。"""
import base64
import codecs
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
sys.path.insert(0, str(SRC_DIR))

PAGE_SCRIPT = f"""
import sys
sys.path.insert(0, {str(SRC_DIR)!r})
from qa_toolkit.ui.pages.crypto_tools_page import render_crypto_tools_page
render_crypto_tools_page()
"""

from qa_toolkit.utils.crypto_workbench import (  # noqa: E402
    MAX_AUTO_DECODE_CHARS,
    MAX_KEYFILE_BYTES,
    MAX_RECIPE_STEPS,
    auto_decode,
    combine_keyfile_credentials,
    deserialize_recipe,
    pbkdf2_derive_with_keyfiles,
    pim_to_iterations,
    plaintext_score,
    run_recipe,
    serialize_recipe,
)


def test_auto_decode_unwraps_nested_hex_base64_rot13():
    plain = "hello world this is a test"
    encoded = base64.b64encode(codecs.encode(plain, "rot13").encode()).decode().encode().hex()

    result = auto_decode(encoded)

    assert result.text == plain
    assert result.verdict == "高可信明文候选"
    assert [step.operation for step in result.steps] == [
        "十六进制解码", "Base64 解码", "ROT13",
    ]
    assert result.attempts > 0


def test_auto_decode_detects_chinese_plain_text_without_steps():
    result = auto_decode("你好，世界。这是一段中文测试文本。")

    assert result.text == "你好，世界。这是一段中文测试文本。"
    assert result.steps == ()
    assert "中文" in result.reason


def test_auto_decode_respects_crib_substring():
    encoded = base64.b64encode(b"prefix=QA-TOOLKIT ok").decode()

    matched = auto_decode(encoded, crib="QA-TOOLKIT")
    assert matched.text == "prefix=QA-TOOLKIT ok"
    assert "线索" in matched.reason

    with pytest.raises(ValueError, match="没有找到可信明文"):
        auto_decode(encoded, crib="NOT-PRESENT")


def test_auto_decode_rejects_oversized_input_and_invalid_budget():
    with pytest.raises(ValueError, match="超过"):
        auto_decode("a" * (MAX_AUTO_DECODE_CHARS + 1))
    with pytest.raises(ValueError, match="深度"):
        auto_decode("hello", max_depth=99)
    with pytest.raises(ValueError, match="线索"):
        auto_decode("hello", crib="x" * 201)


def test_plaintext_score_penalizes_control_characters_and_base64_like_text():
    noisy_score, noisy_reason = plaintext_score("hello\x00\x01world")
    base64_score, base64_reason = plaintext_score("QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo=")

    assert noisy_score < 70
    assert "控制字符" in noisy_reason
    assert "Base64" in base64_reason
    assert base64_score < 70


def test_recipe_returns_each_intermediate_result():
    steps = run_recipe("hello", ["Base64 编码", "Base64 解码", "ROT13"])

    assert [step.output for step in steps] == ["aGVsbG8=", "hello", "uryyb"]
    assert all("输入" in step.detail for step in steps)


def test_recipe_rejects_unknown_and_too_many_steps():
    with pytest.raises(ValueError, match="不支持"):
        run_recipe("x", ["不存在的操作"])
    with pytest.raises(ValueError, match="最多"):
        run_recipe("x", ["ROT13"] * (MAX_RECIPE_STEPS + 1))


def test_recipe_json_round_trip_and_validation():
    operations = ["URL 解码", "ROT13"]
    assert deserialize_recipe(serialize_recipe(operations)) == operations

    with pytest.raises(ValueError, match="合法 JSON"):
        deserialize_recipe("{not json")
    with pytest.raises(ValueError, match="不支持的操作"):
        deserialize_recipe('{"operations":["rm -rf"]}')


def test_pim_follows_non_system_volume_formula():
    assert pim_to_iterations(1) == 16_000
    assert pim_to_iterations(10) == 25_000

    with pytest.raises(ValueError, match="PIM"):
        pim_to_iterations(0)
    with pytest.raises(ValueError, match="PIM"):
        pim_to_iterations(10_001)


def test_keyfile_credentials_are_length_prefixed_and_bounded():
    first = combine_keyfile_credentials("pw", [b"ab", b"c"])
    second = combine_keyfile_credentials("pw", [b"a", b"bc"])
    with_keyfile = combine_keyfile_credentials("pw", [b"keyfile"])

    assert first != second
    assert first != with_keyfile
    assert len(first) == 32
    with pytest.raises(ValueError, match="超过"):
        combine_keyfile_credentials("pw", [b"x" * (MAX_KEYFILE_BYTES + 1)])


def test_pbkdf2_with_keyfiles_is_stable_and_changes_with_keyfile():
    common = dict(password="secret", salt="salt", iterations=1000, key_length=16,
                  algorithm="SHA256")
    first = pbkdf2_derive_with_keyfiles(**common, keyfile_bytes=[b"alpha"])
    second = pbkdf2_derive_with_keyfiles(**common, keyfile_bytes=[b"alpha"])
    changed = pbkdf2_derive_with_keyfiles(**common, keyfile_bytes=[b"beta"])

    assert first == second
    assert first != changed
    assert len(first) == 32


def test_pbkdf2_with_keyfiles_accepts_hex_salt_and_base64_output():
    derived = pbkdf2_derive_with_keyfiles(
        password="pw", salt="73616c74", iterations=500, key_length=16,
        algorithm="SHA256", output_format="base64", salt_format="hex",
        keyfile_bytes=[b"k"],
    )

    assert len(base64.b64decode(derived)) == 16


def _app() -> AppTest:
    return AppTest.from_string(PAGE_SCRIPT, default_timeout=15).run()


def _caption_text(app: AppTest) -> str:
    return "\n".join(item.value for item in app.caption)


def _code_text(app: AppTest) -> str:
    return "\n".join(item.value for item in app.code)


def test_app_auto_decode_tab_shows_steps_and_verdict():
    app = _app()
    assert not app.exception, [item.value for item in app.exception]
    encoded = base64.b64encode(b"hello world this is a test").decode()

    app.text_area(key="crypto_auto_decode_input").set_value(encoded).run()
    app.button(key="crypto_auto_decode_button").click().run()

    assert not app.exception, [item.value for item in app.exception]
    assert "高可信明文候选" in _caption_text(app)
    assert "Base64 解码" in "\n".join(item.value for item in app.markdown)
    assert "hello world this is a test" in _code_text(app)


def test_app_recipe_tab_keeps_intermediate_results():
    app = _app()
    assert not app.exception, [item.value for item in app.exception]

    app.text_area(key="crypto_recipe_input").set_value("hello").run()
    app.multiselect(key="crypto_recipe_operations").set_value(["Base64 编码", "ROT13"]).run()
    app.button(key="crypto_recipe_run").click().run()

    assert not app.exception, [item.value for item in app.exception]
    assert "aGVsbG8=" in _code_text(app)
    assert "nTIfoT8=" in _code_text(app)


def test_app_encoder_search_filters_operations():
    app = _app()
    assert not app.exception, [item.value for item in app.exception]

    app.text_input(key="crypto_encoder_search").set_value("JWT").run()

    assert not app.exception, [item.value for item in app.exception]
    assert app.session_state.crypto_encoder_tool == "Base64 (URL-safe)"
    assert "1 / 8" in _caption_text(app)


def test_app_auto_bake_refreshes_without_clicking_action_button():
    app = _app()
    assert not app.exception, [item.value for item in app.exception]

    app.checkbox(key="crypto_auto_bake").set_value(True).run()
    app.text_area(key="crypto_encoder_input").set_value("hello").run()

    assert app.session_state.crypto_output_text == "aGVsbG8="
    app.text_area(key="crypto_encoder_input").set_value("world").run()
    assert app.session_state.crypto_output_text == "d29ybGQ="
    assert not app.exception, [item.value for item in app.exception]


def test_app_pim_mode_shows_formula_and_warning():
    app = _app()
    assert not app.exception, [item.value for item in app.exception]

    app.selectbox(key="crypto_pbkdf2_iteration_mode").set_value("PIM 换算").run()

    assert not app.exception, [item.value for item in app.exception]
    assert "15000 + PIM × 1000 = 25000" in _caption_text(app)
    assert "不兼容" in _caption_text(app)
