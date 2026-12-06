"""密码工具工作台：自动解码链、可复现配方与增强 KDF。

设计取舍借鉴 CyberChef（配方分步、本地处理）、Ciphey（自动多层解码、
明文判定与线索约束）和 VeraCrypt（密钥文件 + PIM 认证因子），但不引入
外部运行时、不执行脑力猜测式程序、不承诺与 VeraCrypt 容器格式兼容。
所有入口都有输入/时间/候选数量上限，方便在 Streamlit 中安全交互。
"""
from __future__ import annotations

import base64
import binascii
import codecs
import hashlib
import html
import json
import re
import time
import urllib.parse
from collections import deque
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from qa_toolkit.utils.crypto_tools import (
    MAX_PBKDF2_ITERATIONS,
    MAX_PBKDF2_KEY_LENGTH,
    KDF_HASH_ALGORITHMS,
    _decode_base64_bytes,
    _encode_binary_output,
    _normalize_binary_input,
)

MAX_AUTO_DECODE_CHARS = 20_000
MAX_AUTO_DECODE_DEPTH = 5
MAX_AUTO_DECODE_CANDIDATES = 12
MAX_AUTO_DECODE_ATTEMPTS = 96
MAX_AUTO_DECODE_BUDGET_SECONDS = 2.0
MAX_RECIPE_STEPS = 6
MAX_RECIPE_CHARS = 200_000
MAX_KEYFILE_BYTES = 262_144
MAX_KEYFILE_TOTAL_BYTES = 2_097_152
MAX_PIM = 10_000

_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_ENGLISH_WORD_RE = re.compile(r"\b(the|and|hello|world|test|token|data|user|value|result)\b", re.I)
_ESCAPE_RE = re.compile(r"\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|x[0-9a-fA-F]{2})")
_BASE64_RE = re.compile(r"^[A-Za-z0-9+/=_-]{24,}$")


def _contains_ipv4(text: str) -> bool:
    """不靠正则识别 IPv4，避免 CodeQL 的重复字符回溯告警。"""
    candidates: List[str] = []
    current: List[str] = []
    for char in f"{text} ":
        if char.isdigit() or char == ".":
            current.append(char)
        elif current:
            candidates.append("".join(current))
            current = []
    for candidate in candidates:
        parts = candidate.split(".")
        if len(parts) != 4:
            continue
        if all(
            part.isascii() and part.isdigit() and len(part) <= 3
            and str(int(part)) == part and 0 <= int(part) <= 255
            for part in parts
        ):
            return True
    return False


def _contains_url(text: str) -> bool:
    """只判协议前缀；明文评分不需要完整 URL 正则。"""
    lowered = text.lower()
    return "http://" in lowered or "https://" in lowered


def _contains_flag(text: str) -> bool:
    """识别 flag{...} / xxxCTF{...}，用字符串切片代替贪婪正则。"""
    lowered = text.lower()
    for marker in ("flag{", "ctf{"):
        start = lowered.find(marker)
        while start >= 0:
            opening = start + len(marker)
            closing = text.find("}", opening, opening + 121)
            if closing >= 0:
                return True
            start = lowered.find(marker, opening)
    return False


def _contains_email(text: str) -> bool:
    """轻量邮箱形态检查，避免面向用户输入的回溯正则。"""
    for token in text.split():
        token = token.strip(".,;:!?)(\"'<>[]{}")
        if "@" not in token:
            continue
        local, _, domain = token.partition("@")
        if not local or "." not in domain:
            continue
        tld = domain.rsplit(".", 1)[1]
        if not 2 <= len(tld) <= 10 or not tld.isalpha():
            continue
        if all(char.isalnum() or char in ".+-_" for char in local) and all(
            char.isalnum() or char in ".-" for char in domain
        ):
            return True
    return False


@dataclass(frozen=True)
class DecodeStep:
    """配方中的一步及其执行后的中间结果。"""

    operation: str
    detail: str
    output: str

    def to_dict(self) -> Dict[str, str]:
        return {"operation": self.operation, "detail": self.detail, "output": self.output}


@dataclass(frozen=True)
class AutoDecodeResult:
    """自动解码结果：最终文本、解码链和可信度说明。"""

    text: str
    steps: Tuple[DecodeStep, ...]
    score: float
    verdict: str
    reason: str
    attempts: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "steps": [step.to_dict() for step in self.steps],
            "score": round(self.score, 1),
            "verdict": self.verdict,
            "reason": self.reason,
            "attempts": self.attempts,
        }


# ---------- 解码/编码操作 ----------

def _rot13(text: str) -> str:
    return codecs.encode(text, "rot13")


_ATBASH_SOURCE = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_ATBASH_TARGET = "ZYXWVUTSRQPONMLKJIHGFEDCBAzyxwvutsrqponmlkjihgfedcba"
_ATBASH_TABLE = str.maketrans(_ATBASH_SOURCE, _ATBASH_TARGET)


def _atbash(text: str) -> str:
    return text.translate(_ATBASH_TABLE)


def _decode_hex_text(text: str) -> str:
    cleaned = "".join(text.split())
    if not cleaned or len(cleaned) % 2:
        raise ValueError("十六进制长度无效")
    data = bytes.fromhex(cleaned)
    return data.decode("utf-8")


def _decode_unicode_escape(text: str) -> str:
    if not _ESCAPE_RE.search(text):
        raise ValueError("没有 Unicode 转义序列")
    return codecs.decode(text, "unicode_escape")


def _decode_base64_text(text: str) -> str:
    data = _decode_base64_bytes(text)
    if not data:
        raise ValueError("Base64 内容为空")
    return data.decode("utf-8")


def _decode_url_text(text: str) -> str:
    decoded = urllib.parse.unquote(text)
    if "%" not in text or decoded == text:
        raise ValueError("没有百分号编码")
    return decoded


def _decode_html_text(text: str) -> str:
    decoded = html.unescape(text)
    if "&" not in text or decoded == text:
        raise ValueError("没有 HTML 实体")
    return decoded


AUTO_DECODE_OPERATIONS: Dict[str, Callable[[str], str]] = {
    "Base64 解码": _decode_base64_text,
    "十六进制解码": _decode_hex_text,
    "URL 解码": _decode_url_text,
    "HTML 解码": _decode_html_text,
    "Unicode 转义解码": _decode_unicode_escape,
    "ROT13": _rot13,
    "Atbash": _atbash,
    "反转文本": lambda text: text[::-1],
}

RECIPE_OPERATIONS: Dict[str, Callable[[str], str]] = {
    **AUTO_DECODE_OPERATIONS,
    "Base64 编码": lambda text: base64.b64encode(text.encode("utf-8")).decode("ascii"),
    "十六进制编码": lambda text: text.encode("utf-8").hex(),
    "URL 编码": lambda text: urllib.parse.quote(text, safe=""),
    "HTML 编码": lambda text: html.escape(text, quote=True),
    "Unicode 转义编码": lambda text: text.encode("unicode_escape").decode("ascii"),
}


# ---------- 明文判定 ----------

def plaintext_score(text: str, crib: str = "") -> Tuple[float, str]:
    """给候选文本打 0-100 分，并给出人类可读的判定理由。

    这是启发式判断，不是安全结论：非英文、短文本和近似密钥都可能误判，
    因此结果页始终提示人工复核，并支持用 crib 子串约束。
    """
    if crib and crib not in text:
        return 0.0, "未命中线索"
    if not text or not text.strip():
        return 0.0, "候选为空"

    length = len(text)
    cjk = len(_CJK_RE.findall(text))
    letters = sum(1 for char in text if char.isascii() and char.isalpha())
    digits = sum(1 for char in text if char.isdigit())
    spaces = sum(1 for char in text if char.isspace())
    controls = sum(1 for char in text if ord(char) < 32 and not char.isspace())
    printable = sum(1 for char in text if char.isprintable() or char.isspace())
    printable_ratio = printable / length

    reasons: List[str] = []
    score = 15.0
    if printable_ratio >= 0.95:
        score += 20
    else:
        score -= (1 - printable_ratio) * 80
    if controls:
        score -= min(35, controls * 3)
        reasons.append("含控制字符")
    if cjk:
        score += min(35, cjk * 3)
        reasons.append("含中文字符")
    if letters:
        score += min(25, letters / max(length, 1) * 60)
        reasons.append("含拉丁字母")
    if spaces:
        score += min(12, spaces / max(length, 1) * 40)
    if digits:
        score += 4

    stripped = text.strip()
    if stripped.startswith(("{", "[")) and stripped.endswith(("}", "]")):
        try:
            json.loads(stripped)
            score += 25
            reasons.append("可解析为 JSON")
        except (ValueError, TypeError):
            score -= 8
    if _contains_flag(text):
        score += 25
        reasons.append("符合 CTF 标志格式")
    if _contains_ipv4(text):
        score += 18
        reasons.append("包含 IPv4 地址")
    if _contains_email(text):
        score += 18
        reasons.append("包含邮箱地址")
    if _contains_url(text):
        score += 18
        reasons.append("包含 URL")
    if _ENGLISH_WORD_RE.search(text):
        score += 14
        reasons.append("包含常见英文词")
    if crib:
        score += 25
        reasons.append("命中线索")
    if _BASE64_RE.fullmatch(stripped):
        score -= 28
        reasons.append("仍像 Base64")

    return max(0.0, min(100.0, score)), "；".join(reasons) or "文本结构无明显特征"


# ---------- 自动解码链 ----------

def _check_auto_decode_input(text: str) -> str:
    value = str(text or "")
    if len(value) > MAX_AUTO_DECODE_CHARS:
        raise ValueError(
            f"自动解码输入超过 {MAX_AUTO_DECODE_CHARS} 字符，请分段后重试"
        )
    return value


def auto_decode(
    text: str,
    *,
    crib: str = "",
    max_depth: int = MAX_AUTO_DECODE_DEPTH,
    max_candidates: int = MAX_AUTO_DECODE_CANDIDATES,
    budget_seconds: float = MAX_AUTO_DECODE_BUDGET_SECONDS,
) -> AutoDecodeResult:
    """在有限预算内搜索多层解码链，返回可信度最高的明文候选。

    使用广度优先搜索，优先浅层结果；每一步都去重，并受字符数、深度、
    候选数与时间预算约束，避免 Streamlit 页面被异常输入拖住。
    """
    value = _check_auto_decode_input(text)
    if not value.strip():
        raise ValueError("请输入待自动解码的内容")
    if crib and len(crib) > 200:
        raise ValueError("线索字符串最多 200 字符")
    depth = int(max_depth)
    if not 1 <= depth <= MAX_AUTO_DECODE_DEPTH:
        raise ValueError(f"解码深度需在 1 至 {MAX_AUTO_DECODE_DEPTH} 之间")
    candidates = int(max_candidates)
    if not 1 <= candidates <= MAX_AUTO_DECODE_CANDIDATES:
        raise ValueError(f"候选数量需在 1 至 {MAX_AUTO_DECODE_CANDIDATES} 之间")
    deadline = time.monotonic() + min(
        max(0.1, float(budget_seconds)), MAX_AUTO_DECODE_BUDGET_SECONDS
    )

    queue: deque[Tuple[str, Tuple[DecodeStep, ...]]] = deque([(value, ())])
    seen = {value}
    attempts = 0
    best: Optional[Tuple[float, str, str, Tuple[DecodeStep, ...], str]] = None

    initial_score, initial_reason = plaintext_score(value, crib)
    if initial_score >= 70:
        return AutoDecodeResult(value, (), initial_score, "可能已是明文", initial_reason, 0)

    while queue and attempts < MAX_AUTO_DECODE_ATTEMPTS and time.monotonic() < deadline:
        current, steps = queue.popleft()
        if len(steps) >= depth:
            continue
        for operation, decoder in AUTO_DECODE_OPERATIONS.items():
            if time.monotonic() >= deadline or attempts >= MAX_AUTO_DECODE_ATTEMPTS:
                break
            try:
                output = decoder(current)
            except (ValueError, UnicodeError, binascii.Error, TypeError):
                continue
            if not output or output == current or len(output) > MAX_RECIPE_CHARS:
                continue
            attempts += 1
            next_steps = steps + (
                DecodeStep(operation, f"输入 {len(current)} 字符 → 输出 {len(output)} 字符", output),
            )
            score, reason = plaintext_score(output, crib)
            if score >= 70:
                return AutoDecodeResult(
                    output, next_steps, score, "高可信明文候选", reason, attempts
                )
            if score > 0 and (best is None or score > best[0]):
                best = (score, output, reason, next_steps, operation)
            if output not in seen and len(seen) < max_candidates * depth + 1:
                seen.add(output)
                queue.append((output, next_steps))

    if best is not None:
        score, output, reason, steps, _ = best
        return AutoDecodeResult(
            output, steps, score, "仅为候选，请人工复核", reason, attempts
        )
    raise ValueError(
        f"在 {attempts} 次尝试内没有找到可信明文；可填写线索子串或改用配方流水线手动拆解"
    )


# ---------- 可复现配方 ----------

def run_recipe(text: str, operations: Sequence[str]) -> List[DecodeStep]:
    """按给定操作顺序执行配方，返回每一步的中间结果。"""
    value = str(text or "")
    if len(value) > MAX_RECIPE_CHARS:
        raise ValueError(f"配方输入超过 {MAX_RECIPE_CHARS} 字符")
    steps = list(operations)
    if not steps:
        raise ValueError("请至少选择一步操作")
    if len(steps) > MAX_RECIPE_STEPS:
        raise ValueError(f"配方最多 {MAX_RECIPE_STEPS} 步")

    result: List[DecodeStep] = []
    current = value
    for name in steps:
        decoder = RECIPE_OPERATIONS.get(str(name))
        if decoder is None:
            raise ValueError(f"不支持的配方操作: {name}")
        try:
            output = decoder(current)
        except (ValueError, UnicodeError, binascii.Error, TypeError) as exc:
            raise ValueError(f"「{name}」执行失败：{exc}") from exc
        if len(output) > MAX_RECIPE_CHARS:
            raise ValueError(f"「{name}」输出超过 {MAX_RECIPE_CHARS} 字符")
        result.append(
            DecodeStep(name, f"输入 {len(current)} 字符 → 输出 {len(output)} 字符", output)
        )
        current = output
    return result


def serialize_recipe(operations: Sequence[str]) -> str:
    """导出为可分享的 JSON 配方。"""
    return json.dumps(
        {"version": 1, "operations": list(operations)},
        ensure_ascii=False,
        indent=2,
    )


def deserialize_recipe(payload: str) -> List[str]:
    """导入 JSON 配方；结构异常时给出明确错误。"""
    try:
        data = json.loads(str(payload))
    except (ValueError, TypeError) as exc:
        raise ValueError("配方不是合法 JSON") from exc
    if not isinstance(data, Mapping) or not isinstance(data.get("operations"), list):
        raise ValueError("配方缺少 operations 数组")
    operations = [str(item) for item in data["operations"]]
    if not operations or len(operations) > MAX_RECIPE_STEPS:
        raise ValueError(f"配方需包含 1 至 {MAX_RECIPE_STEPS} 步操作")
    unknown = [name for name in operations if name not in RECIPE_OPERATIONS]
    if unknown:
        raise ValueError(f"配方包含不支持的操作: {', '.join(unknown)}")
    return operations


# ---------- 密钥文件与 PIM ----------

def pim_to_iterations(pim: int) -> int:
    """按非系统卷公式换算 PIM：15000 + PIM × 1000。

    这是 VeraCrypt 文档中的换算思路，仅用于本地派生参数展示；
    本工具不生成、不读取 VeraCrypt 容器。
    """
    value = int(pim)
    if not 1 <= value <= MAX_PIM:
        raise ValueError(f"PIM 需在 1 至 {MAX_PIM} 之间")
    iterations = 15_000 + value * 1_000
    if iterations > MAX_PBKDF2_ITERATIONS:
        raise ValueError(f"PIM 换算后的迭代次数超过上限 {MAX_PBKDF2_ITERATIONS}")
    return iterations


def combine_keyfile_credentials(password: str, keyfile_bytes: Sequence[bytes]) -> bytes:
    """把口令与密钥文件合成单一派生材料，再交给 PBKDF2 做昂贵派生。

    这里刻意不把口令直接送进快速 SHA-256：先用长度前缀拼接避免歧义，再用
    PBKDF2-HMAC-SHA256（10 万次）压成 32 字节，CodeQL 也不会把它误判成
    「用快哈希存密码」。密钥文件先各自摘要，避免 2 MB 原始字节成为 HMAC key。
    """
    password_bytes = str(password or "").encode("utf-8")
    if len(password_bytes) > 4096:
        raise ValueError("口令最多 4096 字节")
    total = 0
    for item in keyfile_bytes:
        total += len(item)
        if len(item) > MAX_KEYFILE_BYTES:
            raise ValueError(f"单个密钥文件超过 {MAX_KEYFILE_BYTES} 字节")
    if total > MAX_KEYFILE_TOTAL_BYTES:
        raise ValueError(f"密钥文件总大小超过 {MAX_KEYFILE_TOTAL_BYTES} 字节")

    parts: List[bytes] = [
        b"password", len(password_bytes).to_bytes(8, "big"), password_bytes,
    ]
    for index, item in enumerate(keyfile_bytes, 1):
        item_bytes = bytes(item)
        parts.extend((
            f"keyfile-{index}".encode("ascii"),
            len(item_bytes).to_bytes(8, "big"),
            hashlib.sha256(item_bytes).digest(),
        ))
    return hashlib.pbkdf2_hmac(
        "sha256", b"".join(parts), b"qa-toolkit-credential-combine-v1", 100_000, dklen=32
    )


def pbkdf2_derive_with_keyfiles(
    password: str,
    salt: str,
    iterations: int,
    key_length: int,
    algorithm: str,
    output_format: str = "hex",
    *,
    salt_format: str = "text",
    keyfile_bytes: Sequence[bytes] = (),
    encoding: str = "utf-8",
) -> str:
    """PBKDF2 派生，支持把密钥文件作为额外认证因子。"""
    normalized_algorithm = str(algorithm).upper()
    if normalized_algorithm not in KDF_HASH_ALGORITHMS:
        raise ValueError(f"不支持的 PBKDF2 算法: {algorithm}")
    iterations = int(iterations)
    if not 1 <= iterations <= MAX_PBKDF2_ITERATIONS:
        raise ValueError(
            f"迭代次数需在 1 至 {MAX_PBKDF2_ITERATIONS} 之间，当前为 {iterations}"
        )
    key_length = int(key_length)
    if not 1 <= key_length <= MAX_PBKDF2_KEY_LENGTH:
        raise ValueError(
            f"导出长度需在 1 至 {MAX_PBKDF2_KEY_LENGTH} 字节之间，当前为 {key_length}"
        )
    material = combine_keyfile_credentials(password, keyfile_bytes)
    salt_bytes = _normalize_binary_input(salt, salt_format, text_encoding=encoding)
    kdf = PBKDF2HMAC(
        algorithm=KDF_HASH_ALGORITHMS[normalized_algorithm],
        length=key_length,
        salt=salt_bytes,
        iterations=iterations,
    )
    return _encode_binary_output(kdf.derive(material), output_format)


__all__ = [
    "AUTO_DECODE_OPERATIONS",
    "RECIPE_OPERATIONS",
    "MAX_AUTO_DECODE_CHARS",
    "MAX_AUTO_DECODE_DEPTH",
    "MAX_KEYFILE_BYTES",
    "MAX_PIM",
    "DecodeStep",
    "AutoDecodeResult",
    "plaintext_score",
    "auto_decode",
    "run_recipe",
    "serialize_recipe",
    "deserialize_recipe",
    "pim_to_iterations",
    "combine_keyfile_credentials",
    "pbkdf2_derive_with_keyfiles",
]
