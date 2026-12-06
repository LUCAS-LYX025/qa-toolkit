from __future__ import annotations

import streamlit as st

from qa_toolkit.core.crypto_registry import (
    get_encoders,
    get_hash_algorithms,
    get_registry_summary,
    get_symmetric_algorithms,
    get_symmetric_modes,
    get_text_encodings,
)
from qa_toolkit.support.documentation import show_doc
from qa_toolkit.ui.components.action_controls import action_download_button, primary_action_button, secondary_action_button
from qa_toolkit.ui.components.status_feedback import (
    render_error_feedback,
    render_info_feedback,
    render_success_feedback,
)
from qa_toolkit.ui.components.tool_page_shell import render_tool_page_hero, render_tool_tips
from qa_toolkit.utils.crypto_tools import (
    MAX_PBKDF2_ITERATIONS,
    build_crypto_signature,
    build_output_filename,
    describe_key_requirements,
    digest_text,
    format_crypto_error,
    generate_random_key_material,
    generate_rsa_keypair,
    hmac_text,
    key_material_status,
    pbkdf2_derive,
    rsa_decrypt_text,
    rsa_encrypt_text,
    rsa_max_plaintext_bytes,
    symmetric_decrypt,
    symmetric_encrypt,
)
from qa_toolkit.utils.crypto_workbench import (
    MAX_AUTO_DECODE_DEPTH,
    MAX_RECIPE_STEPS,
    RECIPE_OPERATIONS,
    auto_decode,
    deserialize_recipe,
    pbkdf2_derive_with_keyfiles,
    pim_to_iterations,
    run_recipe,
    serialize_recipe,
)

DEFAULT_STATE = {
    "crypto_output_text": "",
    "crypto_output_label": "",
    "crypto_output_source": "",
    "crypto_output_signature": "",
    "crypto_rsa_public_key": "",
    "crypto_rsa_private_key": "",
    "crypto_rsa_show_private": False,
    "crypto_sym_mode": "CBC",
    "crypto_auto_bake": False,
    "crypto_auto_direction": "编码",
    "crypto_encoder_search": "",
    "crypto_auto_decode_result": {},
    "crypto_recipe_operations": ["Base64 编码", "ROT13"],
    "crypto_recipe_result": [],
    "crypto_recipe_json": "",
    "crypto_pbkdf2_iteration_mode": "手动迭代次数",
    "crypto_pbkdf2_pim": 10,
}


def _ensure_defaults() -> None:
    for key, value in DEFAULT_STATE.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _codec(key: str) -> str:
    return get_text_encodings().get(st.session_state.get(key), "utf-8")


def _current_signature(source: str) -> str:
    """根据当前输入计算签名，用于判定展示的结果是否已经过期。"""
    state = st.session_state
    if source == "encoder":
        payload = {
            "source": source,
            "tool": state.get("crypto_encoder_tool"),
            "text": state.get("crypto_encoder_input"),
            "encoding": state.get("crypto_encoder_encoding"),
            "direction": state.get("crypto_auto_direction"),
        }
    elif source == "digest":
        payload = {
            "source": source,
            "text": state.get("crypto_digest_input"),
            "algorithm": state.get("crypto_digest_algorithm"),
            "encoding": state.get("crypto_digest_encoding"),
        }
    elif source == "hmac":
        payload = {
            "source": source,
            "text": state.get("crypto_hmac_input"),
            "secret": state.get("crypto_hmac_key"),
            "algorithm": state.get("crypto_hmac_algorithm"),
            "encoding": state.get("crypto_hmac_encoding"),
        }
    elif source == "pbkdf2":
        payload = {
            "source": source,
            "password": state.get("crypto_pbkdf2_password"),
            "salt": state.get("crypto_pbkdf2_salt"),
            "salt_format": state.get("crypto_pbkdf2_salt_format"),
            "iterations": state.get("crypto_pbkdf2_iterations"),
            "iteration_mode": state.get("crypto_pbkdf2_iteration_mode"),
            "pim": state.get("crypto_pbkdf2_pim"),
            "length": state.get("crypto_pbkdf2_length"),
            "algorithm": state.get("crypto_pbkdf2_algorithm"),
            "output": state.get("crypto_pbkdf2_output"),
            "keyfiles": [
                (getattr(item, "name", ""), getattr(item, "size", 0))
                for item in (state.get("crypto_pbkdf2_keyfiles") or [])
            ],
        }
    elif source == "symmetric":
        payload = {
            "source": source,
            "text": state.get("crypto_sym_input"),
            "algorithm": state.get("crypto_sym_algorithm"),
            "mode": state.get("crypto_sym_mode"),
            "key": state.get("crypto_sym_key"),
            "key_format": state.get("crypto_sym_key_format"),
            "iv": state.get("crypto_sym_iv"),
            "iv_format": state.get("crypto_sym_iv_format"),
            "output": state.get("crypto_sym_output_format"),
        }
    elif source == "rsa":
        payload = {
            "source": source,
            "text": state.get("crypto_rsa_input"),
            "public": state.get("crypto_rsa_public_key"),
            "private": state.get("crypto_rsa_private_key"),
            "passphrase": state.get("crypto_rsa_passphrase"),
            "format": state.get("crypto_rsa_format"),
        }
    elif source == "recipe":
        payload = {
            "source": source,
            "input": state.get("crypto_recipe_input"),
            "operations": state.get("crypto_recipe_operations"),
        }
    else:
        payload = {"source": source}
    return build_crypto_signature(payload)


def _set_output(source: str, label: str, content: str) -> None:
    st.session_state.crypto_output_source = source
    st.session_state.crypto_output_label = label
    st.session_state.crypto_output_text = content
    st.session_state.crypto_output_signature = _current_signature(source)


def _render_output_panel(source: str) -> None:
    if st.session_state.crypto_output_source != source:
        return

    signature = st.session_state.crypto_output_signature
    if signature and signature != _current_signature(source):
        render_info_feedback("输入已变更，请重新点击对应的操作按钮。", title="结果已过期")
        return

    output_text = st.session_state.crypto_output_text
    label = st.session_state.crypto_output_label
    st.markdown("### 输出结果")
    if label:
        st.caption(label)
    if output_text:
        st.code(output_text)
    else:
        render_info_feedback("本次操作成功，但输出为空字符串。", title="输出为空")

    action_download_button(
        "导出结果",
        data=output_text.encode("utf-8"),
        file_name=build_output_filename(source, label),
        mime="text/plain",
    )


def _maybe_auto_run(source: str, label: str, runner) -> None:
    """借鉴 CyberChef 的 Auto Bake：开启后输入变化即刷新结果。"""
    if not st.session_state.get("crypto_auto_bake"):
        return
    if (
        st.session_state.crypto_output_source == source
        and st.session_state.crypto_output_signature == _current_signature(source)
    ):
        return
    runner(label)


def _encoder_result(tool_name: str, direction: str, text: str, encoding: str) -> str:
    encoder = get_encoders()[tool_name]
    if direction == "编码":
        return encoder.encode(text, encoding)
    return encoder.decode(text, encoding)


def _render_encoder_tab() -> None:
    st.markdown("### 编码 / 解码")
    encoders = get_encoders()
    search = st.text_input("搜索编码操作", key="crypto_encoder_search",
                           placeholder="输入名称或用途关键字，例如 Base64、JWT")
    keyword = str(search or "").strip().lower()
    options = [
        name for name, spec in encoders.items()
        if not keyword or keyword in name.lower() or keyword in spec.description.lower()
    ]
    if not options:
        render_info_feedback("没有匹配的编码操作，请换个关键字。", title="无匹配结果")
        return
    if st.session_state.get("crypto_encoder_tool") not in options:
        st.session_state.crypto_encoder_tool = options[0]

    tool_col, direction_col, encoding_col = st.columns(3)
    with tool_col:
        tool_name = st.selectbox("选择工具", options, key="crypto_encoder_tool")
    with direction_col:
        direction = st.selectbox("自动运行方向", ["编码", "解码"], key="crypto_auto_direction")
    with encoding_col:
        st.selectbox("字符编码", list(get_text_encodings().keys()), key="crypto_encoder_encoding")

    input_text = st.text_area("输入内容", height=180, key="crypto_encoder_input")
    st.checkbox(
        "自动运行（借鉴 CyberChef Auto Bake，输入变化后刷新结果）",
        key="crypto_auto_bake",
    )

    def run(label: str, *, allow_empty: bool = False) -> None:
        if not input_text and not allow_empty:
            return
        try:
            result = _encoder_result(tool_name, direction, input_text, _codec("crypto_encoder_encoding"))
            _set_output("encoder", label, result)
        except Exception as exc:
            render_error_feedback(format_crypto_error(exc, label))

    col1, col2 = st.columns(2)
    with col1:
        if primary_action_button("开始编码", key="crypto_encode"):
            run(f"{tool_name} 编码结果", allow_empty=True)
    with col2:
        if secondary_action_button("开始解码", key="crypto_decode"):
            run(f"{tool_name} 解码结果", allow_empty=True)

    _maybe_auto_run(
        "encoder",
        f"{tool_name} {direction}结果",
        run,
    )
    st.caption(
        f"Base64 解码兼容换行与 URL-safe 字符；URL 解码会把 `+` 还原为空格。"
        f"当前匹配编码器：{len(options)} / {len(encoders)} 种；"
        "自动运行只用于编码/解码与摘要/HMAC，RSA 和密钥派生仍需手动触发。"
    )
    _render_output_panel("encoder")


def _render_hash_tab() -> None:
    digest_subtab, hmac_subtab, pbkdf2_subtab = st.tabs(["摘要", "HMAC", "PBKDF2"])

    with digest_subtab:
        input_text = st.text_area("摘要输入", height=160, key="crypto_digest_input")
        algorithm = st.selectbox("摘要算法", list(get_hash_algorithms().keys()), key="crypto_digest_algorithm")
        encoding = st.selectbox("字符编码", list(get_text_encodings().keys()), key="crypto_digest_encoding")
        if algorithm in {"MD5", "SHA1"}:
            render_info_feedback(
                f"{algorithm} 仅适合兼容性校验或文件指纹，不可用于口令存储与安全签名；"
                "安全场景请选择 SHA256 及以上，或使用 PBKDF2 派生。",
                title="算法安全性提示",
            )
        def run_digest(label: str, *, allow_empty: bool = False) -> None:
            if not input_text and not allow_empty:
                return
            try:
                digest_value = digest_text(
                    input_text, algorithm, encoding=_codec("crypto_digest_encoding")
                )
                if algorithm == "MD5":
                    middle_16 = digest_value[8:24]
                    _set_output(
                        "digest",
                        "MD5 摘要结果",
                        "\n".join(
                            [
                                f"32位小写: {digest_value}",
                                f"32位大写: {digest_value.upper()}",
                                f"16位小写: {middle_16}",
                                f"16位大写: {middle_16.upper()}",
                            ]
                        ),
                    )
                else:
                    _set_output("digest", label, digest_value)
            except Exception as exc:
                render_error_feedback(format_crypto_error(exc, f"{algorithm} 摘要生成"))

        if primary_action_button("生成摘要", key="crypto_digest_button"):
            run_digest(f"{algorithm} 摘要结果", allow_empty=True)
        _maybe_auto_run("digest", f"{algorithm} 摘要结果", run_digest)
        _render_output_panel("digest")

    with hmac_subtab:
        input_text = st.text_area("消息内容", height=140, key="crypto_hmac_input")
        key_text = st.text_input("HMAC 密钥", key="crypto_hmac_key", type="password")
        algorithm = st.selectbox("HMAC 算法", list(get_hash_algorithms().keys()), key="crypto_hmac_algorithm")
        encoding = st.selectbox("字符编码", list(get_text_encodings().keys()), key="crypto_hmac_encoding")
        def run_hmac(label: str, *, allow_empty: bool = False) -> None:
            if not input_text and not allow_empty:
                return
            try:
                result = hmac_text(
                    input_text, key_text, algorithm,
                    encoding=_codec("crypto_hmac_encoding"),
                )
                _set_output("hmac", label, result)
            except Exception as exc:
                render_error_feedback(format_crypto_error(exc, "HMAC 生成"))

        if primary_action_button("生成 HMAC", key="crypto_hmac_button"):
            run_hmac(f"HMAC-{algorithm} 结果", allow_empty=True)
        _maybe_auto_run("hmac", f"HMAC-{algorithm} 结果", run_hmac)
        _render_output_panel("hmac")

    with pbkdf2_subtab:
        col1, col2 = st.columns(2)
        with col1:
            password = st.text_input("口令", key="crypto_pbkdf2_password", type="password")
            salt = st.text_input("盐值", key="crypto_pbkdf2_salt")
            salt_format = st.selectbox(
                "盐值格式", ["text", "hex", "base64"], key="crypto_pbkdf2_salt_format"
            )
            iteration_mode = st.selectbox(
                "迭代方式", ["手动迭代次数", "PIM 换算"],
                key="crypto_pbkdf2_iteration_mode",
            )
            if iteration_mode == "PIM 换算":
                pim = st.number_input(
                    "PIM（个人迭代乘数）", min_value=1, max_value=10_000,
                    value=10, key="crypto_pbkdf2_pim",
                )
                iterations = pim_to_iterations(pim)
                st.caption(
                    f"按非系统卷公式换算：15000 + PIM × 1000 = {iterations} 次。"
                    "PIM 忘了等同于密码丢失，请与口令一起保管。"
                )
            else:
                iterations = st.number_input(
                    "迭代次数", min_value=1, max_value=MAX_PBKDF2_ITERATIONS,
                    value=10000, key="crypto_pbkdf2_iterations",
                )
        with col2:
            key_length = st.number_input(
                "导出长度(字节)", min_value=16, max_value=128, value=32,
                key="crypto_pbkdf2_length",
            )
            algorithm = st.selectbox("KDF 算法", ["SHA1", "SHA256", "SHA384", "SHA512"], key="crypto_pbkdf2_algorithm")
            output_format = st.selectbox("输出格式", ["hex", "base64"], key="crypto_pbkdf2_output")
            keyfiles = st.file_uploader(
                "密钥文件（可选，最多 3 个）", accept_multiple_files=True,
                key="crypto_pbkdf2_keyfiles",
            )
            if keyfiles:
                if len(keyfiles) > 3:
                    render_error_feedback("密钥文件最多 3 个，请重新选择。")
                else:
                    st.caption(
                        "已选密钥文件：" + "、".join(
                            f"{item.name}（{item.size} 字节）" for item in keyfiles
                        )
                    )
        st.caption(
            f"迭代次数上限 {MAX_PBKDF2_ITERATIONS}。密钥文件与 PIM 借鉴 VeraCrypt 的认证因子思路，"
            "仅用于本地派生测试，不兼容、不生成也不读取 VeraCrypt 容器。"
        )
        if primary_action_button("生成派生密钥", key="crypto_pbkdf2_button"):
            try:
                if keyfiles and len(keyfiles) > 3:
                    raise ValueError("密钥文件最多 3 个")
                keyfile_bytes = []
                for item in keyfiles or []:
                    item.seek(0)
                    keyfile_bytes.append(item.read())
                if keyfile_bytes:
                    result = pbkdf2_derive_with_keyfiles(
                        password, salt, iterations, key_length, algorithm, output_format,
                        salt_format=salt_format, keyfile_bytes=keyfile_bytes,
                    )
                else:
                    result = pbkdf2_derive(
                        password, salt, iterations, key_length, algorithm, output_format,
                        salt_format=salt_format,
                    )
                label = (
                    f"PBKDF2 派生结果（{algorithm} / 盐格式 {salt_format} / "
                    f"{iterations} 次 / {key_length} 字节 / 密钥文件 {len(keyfile_bytes)} 个）"
                )
                _set_output("pbkdf2", label, result)
            except Exception as exc:
                render_error_feedback(format_crypto_error(exc, "PBKDF2 派生"))
        _render_output_panel("pbkdf2")


def _render_symmetric_tab() -> None:
    st.markdown("### 对称加解密")
    algorithms = get_symmetric_algorithms()
    modes = get_symmetric_modes()
    col1, col2, col3 = st.columns(3)
    with col1:
        algorithm = st.selectbox("算法", list(algorithms.keys()), key="crypto_sym_algorithm")
    with col2:
        mode = st.selectbox("模式", list(modes.keys()), key="crypto_sym_mode")
    with col3:
        output_format = st.selectbox("密文格式", ["base64", "hex"], key="crypto_sym_output_format")

    st.caption(describe_key_requirements(algorithm, mode))
    if not modes[mode].secure:
        render_info_feedback(
            f"{mode} 会让相同明文块产生相同密文块，仅建议用于兼容旧系统；新业务请选择 CBC。",
            title="安全提示",
        )
    if algorithms[algorithm].deprecated:
        render_info_feedback(
            f"{algorithm} 已被现代标准废弃，仅用于复现旧系统问题，不建议在新业务中使用。",
            title="算法兼容性提示",
        )

    field_col1, field_col2 = st.columns(2)
    with field_col1:
        key_text = st.text_area("密钥", height=100, key="crypto_sym_key")
        key_format = st.selectbox("密钥格式", ["text", "base64", "hex"], key="crypto_sym_key_format")
    with field_col2:
        iv_disabled = not modes[mode].requires_iv
        iv_text = st.text_area("IV / 偏移量", height=100, key="crypto_sym_iv", disabled=iv_disabled)
        iv_format = st.selectbox("IV 格式", ["text", "base64", "hex"], key="crypto_sym_iv_format", disabled=iv_disabled)

    status = key_material_status(algorithm, mode, key_text, key_format, iv_text, iv_format)
    key_current = status["key_current"] if status["key_current"] is not None else "解析失败"
    st.caption(
        f"密钥长度：当前 {key_current} 字节 / 支持 {status['key_expected']} 字节 — "
        f"{'符合' if status['key_ok'] else '不符合'}"
    )
    if modes[mode].requires_iv:
        iv_current = status["iv_current"] if status["iv_current"] is not None else "解析失败"
        st.caption(
            f"IV 长度：当前 {iv_current} 字节 / 需要 {status['iv_expected']} 字节 — "
            f"{'符合' if status['iv_ok'] else '不符合'}"
        )
    if secondary_action_button("生成随机密钥与 IV", key="crypto_sym_generate"):
        material = generate_random_key_material(algorithm, mode, key_format, iv_format)
        st.session_state.crypto_sym_key = material["key"]
        st.session_state.crypto_sym_iv = material["iv"]
        st.rerun()

    input_text = st.text_area("输入内容", height=180, key="crypto_sym_input")
    action_col1, action_col2 = st.columns(2)
    with action_col1:
        if primary_action_button("开始加密", key="crypto_sym_encrypt"):
            try:
                result = symmetric_encrypt(
                    plaintext=input_text,
                    algorithm=algorithm,
                    mode=mode,
                    key=key_text,
                    key_format=key_format,
                    iv=iv_text,
                    iv_format=iv_format,
                    output_format=output_format,
                )
                _set_output("symmetric", f"{algorithm}-{mode} 加密结果", result)
            except Exception as exc:
                render_error_feedback(format_crypto_error(exc, f"{algorithm}-{mode} 加密"))
    with action_col2:
        if secondary_action_button("开始解密", key="crypto_sym_decrypt"):
            try:
                result = symmetric_decrypt(
                    ciphertext=input_text,
                    algorithm=algorithm,
                    mode=mode,
                    key=key_text,
                    key_format=key_format,
                    iv=iv_text,
                    iv_format=iv_format,
                    input_format=output_format,
                )
                _set_output("symmetric", f"{algorithm}-{mode} 解密结果", result)
            except Exception as exc:
                render_error_feedback(format_crypto_error(exc, f"{algorithm}-{mode} 解密"))

    _render_output_panel("symmetric")


def _render_rsa_tab() -> None:
    key_col1, key_col2 = st.columns([1, 2])
    with key_col1:
        key_size = st.selectbox("密钥长度", [2048, 3072, 4096], key="crypto_rsa_key_size")
        passphrase = st.text_input("私钥口令（可选）", key="crypto_rsa_passphrase", type="password")
        has_keys = bool(
            st.session_state.crypto_rsa_public_key and st.session_state.crypto_rsa_private_key
        )
        st.checkbox("允许覆盖已有密钥", key="crypto_rsa_allow_overwrite", value=False)
        if primary_action_button("生成 RSA 密钥对", key="crypto_rsa_generate"):
            if has_keys and not st.session_state.crypto_rsa_allow_overwrite:
                render_error_feedback("已有公钥/私钥，请先勾选“允许覆盖已有密钥”再生成。")
            else:
                try:
                    keypair = generate_rsa_keypair(key_size=key_size, passphrase=passphrase)
                    st.session_state.crypto_rsa_public_key = keypair["public_key"]
                    st.session_state.crypto_rsa_private_key = keypair["private_key"]
                    render_success_feedback("RSA 密钥对已生成，公钥和私钥已经回填到下方文本框。")
                except Exception as exc:
                    render_error_feedback(format_crypto_error(exc, "RSA 密钥生成"))
    with key_col2:
        st.text_area("公钥", height=160, key="crypto_rsa_public_key")
        if st.session_state.crypto_rsa_show_private:
            st.text_area("私钥", height=200, key="crypto_rsa_private_key")
            if secondary_action_button("隐藏私钥", key="crypto_rsa_hide_private"):
                st.session_state.crypto_rsa_show_private = False
                st.rerun()
        else:
            st.text_input(
                "私钥（已隐藏）", value=st.session_state.crypto_rsa_private_key,
                key="crypto_rsa_private_key_masked", type="password", disabled=True,
            )
            if secondary_action_button("显示私钥", key="crypto_rsa_show_private_button"):
                st.session_state.crypto_rsa_show_private = True
                st.rerun()
        st.caption("私钥默认隐藏，避免共享屏幕或录屏时泄露。")
        col_pub, col_priv = st.columns(2)
        with col_pub:
            action_download_button(
                "下载公钥", data=st.session_state.crypto_rsa_public_key.encode("utf-8"),
                file_name="crypto_rsa_public.pem", mime="application/x-pem-file",
            )
        with col_priv:
            action_download_button(
                "下载私钥", data=st.session_state.crypto_rsa_private_key.encode("utf-8"),
                file_name="crypto_rsa_private.pem", mime="application/x-pem-file",
            )

    input_text = st.text_area("待处理内容", height=160, key="crypto_rsa_input")
    cipher_format = st.selectbox("密文格式", ["base64", "hex"], key="crypto_rsa_format")
    public_key = st.session_state.crypto_rsa_public_key
    if public_key:
        try:
            st.caption(
                f"当前公钥单次可加密上限：{rsa_max_plaintext_bytes(public_key)} 字节"
                "（OAEP / MGF1-SHA256）。"
            )
        except Exception:
            st.caption("当前公钥内容无法解析，请检查 PEM 是否完整。")

    action_col1, action_col2 = st.columns(2)
    with action_col1:
        if primary_action_button("开始公钥加密", key="crypto_rsa_encrypt"):
            try:
                result = rsa_encrypt_text(
                    input_text, public_key, cipher_format
                )
                _set_output("rsa", "RSA 加密结果", result)
            except Exception as exc:
                render_error_feedback(format_crypto_error(exc, "RSA 公钥加密"))
    with action_col2:
        if secondary_action_button("开始私钥解密", key="crypto_rsa_decrypt"):
            try:
                result = rsa_decrypt_text(
                    input_text,
                    st.session_state.crypto_rsa_private_key,
                    passphrase=passphrase,
                    input_format=cipher_format,
                )
                _set_output("rsa", "RSA 解密结果", result)
            except Exception as exc:
                render_error_feedback(format_crypto_error(exc, "RSA 私钥解密"))

    st.caption("RSA 更适合短文本、密钥交换和签名场景。超长内容建议先做对称加密，再用 RSA 保护对称密钥。")
    _render_output_panel("rsa")


def _render_auto_decode_tab() -> None:
    st.markdown("### 智能解码（Magic / 自动链路）")
    st.caption(
        "借鉴 CyberChef Magic 的自动识别与 Ciphey 的明文判定：不知道套了几层编码时，"
        "自动尝试 Base64 / Hex / URL / HTML / Unicode / ROT13 / Atbash / 反转的组合。"
    )
    input_text = st.text_area("待自动解码内容", height=170, key="crypto_auto_decode_input")
    crib = st.text_input(
        "线索子串（可选）", key="crypto_auto_decode_crib",
        placeholder="例如 flag{ 或 QA-TOOLKIT，命中后才接受候选",
    )
    depth = st.number_input(
        "最大解码深度", min_value=1, max_value=MAX_AUTO_DECODE_DEPTH,
        value=3, key="crypto_auto_decode_depth",
    )
    if primary_action_button("自动识别并解码", key="crypto_auto_decode_button"):
        try:
            result = auto_decode(input_text, crib=crib, max_depth=depth)
            payload = result.to_dict()
            payload["signature"] = build_crypto_signature({
                "input": input_text, "crib": crib, "depth": depth,
            })
            st.session_state.crypto_auto_decode_result = payload
        except Exception as exc:
            st.session_state.crypto_auto_decode_result = {}
            render_error_feedback(format_crypto_error(exc, "自动解码"))

    result = st.session_state.get("crypto_auto_decode_result") or {}
    if not result:
        return
    expected = build_crypto_signature({"input": input_text, "crib": crib, "depth": depth})
    if result.get("signature") != expected:
        render_info_feedback("输入已变更，请重新点击「自动识别并解码」。", title="结果已过期")
        return

    st.markdown("#### 解码结果")
    st.caption(
        f"判定：{result['verdict']} · 可信度 {result['score']}/100 · "
        f"尝试 {result['attempts']} 次 · {result['reason']}"
    )
    st.code(result["text"])
    action_download_button(
        "导出自动解码结果",
        data=result["text"].encode("utf-8"),
        file_name=build_output_filename("auto_decode", result["verdict"]),
        mime="text/plain",
    )
    if result["steps"]:
        st.markdown("#### 解码链")
        for index, step in enumerate(result["steps"], 1):
            st.markdown(f"**第 {index} 步：{step['operation']}**")
            st.caption(step["detail"])
            st.code(step["output"])
    st.caption(
        "明文判定是启发式规则，短文本、非英文和近似密钥都可能误判；"
        "结果请人工复核，不要当作安全证明。"
    )


def _render_recipe_tab() -> None:
    st.markdown("### 配方流水线（CyberChef 风格）")
    st.caption("按顺序串起多步操作，每一步的中间结果都会保留，便于定位是哪一层出错。")
    input_text = st.text_area("配方输入", height=140, key="crypto_recipe_input")
    operations = st.multiselect(
        "配方步骤（按顺序执行）", list(RECIPE_OPERATIONS.keys()),
        key="crypto_recipe_operations",
    )
    run_col, export_col, import_col = st.columns(3)
    with run_col:
        if primary_action_button("运行配方", key="crypto_recipe_run"):
            try:
                steps = run_recipe(input_text, operations)
                st.session_state.crypto_recipe_result = [step.to_dict() for step in steps]
                _set_output(
                    "recipe",
                    f"配方结果（{' → '.join(operations)}）",
                    steps[-1].output,
                )
            except Exception as exc:
                render_error_feedback(format_crypto_error(exc, "配方运行"))
    with export_col:
        if secondary_action_button("导出配方 JSON", key="crypto_recipe_export"):
            try:
                st.session_state.crypto_recipe_json = serialize_recipe(operations)
            except Exception as exc:
                render_error_feedback(format_crypto_error(exc, "配方导出"))
    with import_col:
        if secondary_action_button("导入配方", key="crypto_recipe_import"):
            try:
                st.session_state.crypto_recipe_operations = deserialize_recipe(
                    st.session_state.get("crypto_recipe_json", "")
                )
                st.rerun()
            except Exception as exc:
                render_error_feedback(format_crypto_error(exc, "配方导入"))

    st.text_area(
        "配方 JSON（可复制分享，也可粘贴后点导入）", height=120,
        key="crypto_recipe_json",
    )
    st.caption(f"最多 {MAX_RECIPE_STEPS} 步；所有计算都在本机完成，不上传配方或输入。")

    steps = st.session_state.get("crypto_recipe_result") or []
    if not steps:
        return
    signature = _current_signature("recipe")
    if (
        st.session_state.crypto_output_source != "recipe"
        or st.session_state.crypto_output_signature != signature
    ):
        render_info_feedback("输入或配方已变更，请重新点击「运行配方」。", title="结果已过期")
        return
    st.markdown("#### 中间结果")
    for index, step in enumerate(steps, 1):
        st.markdown(f"**第 {index} 步：{step['operation']}**")
        st.caption(step["detail"])
        st.code(step["output"])
    _render_output_panel("recipe")


def render_crypto_tools_page() -> None:
    _ensure_defaults()

    show_doc("crypto_tools")
    render_tool_page_hero(
        "🔐",
        "加密 / 解密工具集",
        "统一处理编码转换、自动解码链、摘要派生、对称加解密和 RSA 密钥操作，适合接口联调、签名排查和测试数据加工；全部在本机计算。",
        tags=["自动解码", "配方流水线", "PIM + 密钥文件", "AES / DES / 3DES", "RSA"],
        accent="#b45309",
    )
    render_tool_tips(
        "使用建议",
        [
            "不知道套了几层编码时先用「智能解码」；有固定步骤时用「配方流水线」留存中间结果。",
            "摘要和编码工具适合做签名校验、回调验签和接口参数排查，可开启自动运行。",
            "对称加解密优先确认密钥长度、模式和 IV 格式，错误大多出在这三个参数。",
            "PBKDF2 的 PIM 与密钥文件只是认证因子组合，不兼容 VeraCrypt 容器；PIM 忘了等同于密码丢失。",
            "RSA 更适合短文本和密钥封装，长文本建议先做对称加密。",
        ],
    )

    encoder_tab, auto_decode_tab, recipe_tab, hash_tab, symmetric_tab, rsa_tab = st.tabs(
        ["编码转换", "智能解码", "配方流水线", "摘要与派生", "对称加解密", "RSA 工具"]
    )

    with encoder_tab:
        _render_encoder_tab()
    with auto_decode_tab:
        _render_auto_decode_tab()
    with recipe_tab:
        _render_recipe_tab()
    with hash_tab:
        _render_hash_tab()
    with symmetric_tab:
        _render_symmetric_tab()
    with rsa_tab:
        _render_rsa_tab()

    summary = get_registry_summary()
    st.caption(
        f"当前扩展点：编码器 {summary['encoders']} 种 / 摘要算法 {summary['hashes']} 种 / "
        f"对称算法 {summary['symmetric']} 种 / 加密模式 {summary['modes']} 种 / "
        f"字符编码 {summary['encodings']} 种。"
    )
