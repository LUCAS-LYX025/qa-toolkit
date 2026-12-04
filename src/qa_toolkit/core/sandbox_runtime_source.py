"""生成脚本沙箱运行时源码（注入生成脚本 / 供 ast 白名单校验）。

原为 script_sandbox.py 中 605 行的 RUNTIME_SOURCE 字符串（#583），
外置为独立模块后静态分析可见。保留 raw 字符串语义以确保字节完全一致。
"""

RUNTIME_SOURCE = r'''
import ast as _sb_ast
import base64 as _sb_base64
import hashlib as _sb_hashlib
import hmac as _sb_hmac
import os as _sb_os
import random as _sb_random
import re as _sb_re
import string as _sb_string
import time as _sb_time
import uuid as _sb_uuid

VARIABLES = {}

_SB_VAR_RE = _sb_re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SB_TOKEN_RE = _sb_re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


class ScriptSandboxError(RuntimeError):
    """脚本语法或表达式越界。"""


def _sb_json_path(obj, path):
    current = obj
    for part in str(path or "").split("."):
        if not part:
            continue
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, (list, tuple)) and str(part).isdigit():
            index = int(part)
            current = current[index] if index < len(current) else None
        else:
            return None
    return current


def _sb_response_json(response):
    if response is None:
        return None
    try:
        return response.json()
    except Exception:
        return None


def _sb_random_str(length=8):
    size = max(1, min(int(length), 64))
    alphabet = _sb_string.ascii_letters + _sb_string.digits
    return "".join(_sb_random.choice(alphabet) for _ in range(size))


def _sb_regex_extract(text, pattern, default=""):
    """从文本提取第一个捕获组；无捕获组则取整个匹配。pattern 超长直接拒绝。"""
    source = str(text or "")
    expression = str(pattern or "")
    if len(expression) > 500 or len(source) > 200000:
        return default
    try:
        match = _sb_re.search(expression, source)
    except _sb_re.error:
        return default
    if not match:
        return default
    try:
        value = match.group(1)
    except IndexError:
        value = match.group(0)
    return "" if value is None else value


def _sb_coalesce(value, default=""):
    return default if value in (None, "") else value


# 受限 jq 子集（对标 Cometa 的 jq 查询）：只支持 .field / [0] / ["key"] 路径
# 与 | length|keys|... 管道函数；纯字符串解析，不执行任何用户代码。
_SB_JQ_PATH_TOKEN = _sb_re.compile(r'\.[A-Za-z_][A-Za-z0-9_]*|\["[^"]{1,80}"\]|\[\d+\]')


def _sb_jq_number(value):
    try:
        if isinstance(value, bool) or value is None:
            return None
        number = float(value)
        return int(number) if number.is_integer() else number
    except (TypeError, ValueError):
        return None


_SB_JQ_FUNCS = {
    "length": lambda v: len(v) if hasattr(v, "__len__") else 0,
    "keys": lambda v: sorted(v.keys()) if isinstance(v, dict) else [],
    "values": lambda v: list(v.values()) if isinstance(v, dict) else [],
    "type": lambda v: "null" if v is None else (
        "object" if isinstance(v, dict) else (
        "array" if isinstance(v, list) else (
        "boolean" if isinstance(v, bool) else (
        "number" if isinstance(v, (int, float)) else "string")))),
    "first": lambda v: v[0] if isinstance(v, (list, tuple, str)) and v else None,
    "last": lambda v: v[-1] if isinstance(v, (list, tuple, str)) and v else None,
    "tostring": lambda v: "" if v is None else str(v),
    "tonumber": _sb_jq_number,
    "sum": lambda v: sum(x for x in v if isinstance(x, (int, float)) and not isinstance(x, bool)) if isinstance(v, list) else 0,
    "min": lambda v: min(v) if isinstance(v, list) and v else None,
    "max": lambda v: max(v) if isinstance(v, list) and v else None,
}


def _sb_jq_query(payload, expression):
    expr = str(expression or "").strip()
    if not expr or len(expr) > 500:
        return None
    parts = expr.split("|")
    if len(parts) > 6:
        return None
    path = parts[0].strip()
    current = payload
    pos = 0
    steps = 0
    while pos < len(path):
        if path[pos].isspace():
            pos += 1
            continue
        match = _SB_JQ_PATH_TOKEN.match(path, pos)
        if not match:
            return None
        token = match.group(0)
        steps += 1
        if steps > 30:
            return None
        if token.startswith("."):
            current = current.get(token[1:]) if isinstance(current, dict) else None
        else:
            inner = token[1:-1]
            if inner.startswith('"'):
                current = current.get(inner[1:-1]) if isinstance(current, dict) else None
            else:
                idx = int(inner)
                current = current[idx] if isinstance(current, (list, tuple)) and idx < len(current) else None
        pos = match.end()
    for name in parts[1:]:
        func = _SB_JQ_FUNCS.get(name.strip())
        if func is None:
            return None
        current = func(current)
    return current


# JSON Schema 契约断言（对标 Bruno 的 jsonSchema 断言）：Schema 本体放 CONFIG.assertion_schemas，
# DSL 行只按 key 引用，避免长 Schema 突破单行 1000 字符上限。
_sb_schema_store = {}


def _sb_minimal_schema_check(instance, schema, path="$"):
    """jsonschema 缺失时的精简兜底：type/required/properties/items/enum/const。"""
    errors = []
    type_map = {"object": dict, "array": list, "string": str, "number": (int, float), "integer": int, "boolean": bool, "null": type(None)}
    stype = schema.get("type")
    if stype in type_map:
        ok = isinstance(instance, type_map[stype])
        if stype in ("integer", "number") and isinstance(instance, bool):
            ok = False
        if not ok:
            errors.append("%s 类型应为 %s" % (path, stype))
    if "enum" in schema and instance not in schema["enum"]:
        errors.append("%s 不在枚举范围内" % path)
    if "const" in schema and instance != schema["const"]:
        errors.append("%s 应等于 %s" % (path, schema["const"]))
    if isinstance(instance, dict):
        for req in schema.get("required") or []:
            if req not in instance:
                errors.append("%s 缺少字段 %s" % (path, req))
        for prop, sub in (schema.get("properties") or {}).items():
            if prop in instance and isinstance(sub, dict):
                errors.extend(_sb_minimal_schema_check(instance[prop], sub, path + "." + str(prop)))
    if isinstance(instance, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(instance[:100]):
            errors.extend(_sb_minimal_schema_check(item, schema["items"], "%s[%d]" % (path, i)))
    return errors


def _sb_json_schema_errors(payload, key):
    """按 key 对响应体做 JSON Schema 契约校验；通过返回 ''，失败返回错误摘要。"""
    schema = _sb_schema_store.get(str(key or ""))
    if not isinstance(schema, dict) or not schema:
        return "schema 未配置: " + str(key)[:40]
    try:
        import jsonschema as _sb_jsonschema
        _sb_jsonschema.validate(instance=payload, schema=schema)
        return ""
    except ImportError:
        errors = _sb_minimal_schema_check(payload, schema)
        return "; ".join(errors[:5])
    except Exception as exc:
        return str(exc)[:300]


_SB_FAKE_PROVIDERS = frozenset([
    "name", "first_name", "last_name", "email", "safe_email", "phone_number",
    "address", "city", "country", "postcode", "company", "job", "user_name",
    "uuid4", "date", "time", "text", "word", "sentence", "paragraph",
    "random_int", "boolean", "ip_address", "url", "file_name", "color_name",
])
_sb_faker_cache = {}


def _sb_fake(kind, locale="en_US"):
    name = str(kind or "").strip()
    if name not in _SB_FAKE_PROVIDERS:
        return ""
    loc = str(locale or "en_US")
    if loc not in ("en_US", "zh_CN"):
        loc = "en_US"
    try:
        from faker import Faker
        if loc not in _sb_faker_cache:
            _sb_faker_cache[loc] = Faker(loc)
        return str(getattr(_sb_faker_cache[loc], name)())
    except Exception:
        # Faker 缺失时给最小回退，保证脚本不中断。
        if name in ("email", "safe_email"):
            return _sb_random_str(8).lower() + "@example.com"
        if name == "phone_number":
            return "1" + "".join(_sb_random.choice("0123456789") for _ in range(10))
        if name == "random_int":
            return str(_sb_random.randint(0, 999999))
        if name == "boolean":
            return str(bool(_sb_random.randint(0, 1)))
        return _sb_random_str(8)


def _sb_expand_char_class(body):
    chars = []
    i = 0
    while i < len(body):
        if i + 2 < len(body) and body[i + 1] == "-":
            low, high = ord(body[i]), ord(body[i + 2])
            if high < low or high - low > 128:
                return ""
            chars.extend(chr(code) for code in range(low, high + 1))
            i += 3
        else:
            chars.append(body[i])
            i += 1
    return "".join(dict.fromkeys(chars))


def _sb_read_repeat(expr, index):
    marker = expr[index]
    if marker == "{":
        end = expr.find("}", index + 1)
        if end < 0:
            return (1, 1), index + 1
        parts = expr[index + 1:end].split(",")
        try:
            low = int(parts[0])
            high = int(parts[1]) if len(parts) > 1 and parts[1] else low
        except ValueError:
            return (1, 1), end + 1
        if low < 0 or high < low or high > 32:
            return (1, 1), end + 1
        return (low, high), end + 1
    if marker == "+":
        return (1, 8), index + 1
    if marker == "*":
        return (0, 8), index + 1
    if marker == "?":
        return (0, 1), index + 1
    return (1, 1), index


def _sb_fake_regex(pattern):
    """按正则「语法」随机生成字符串；不执行正则本身，遇到分组/断言直接拒绝。"""
    expr = str(pattern or "")
    if not expr or len(expr) > 200:
        return ""
    pieces = []
    index = 0
    while index < len(expr):
        char = expr[index]
        if char in "()|^$":
            return ""
        if char == "\\" and index + 1 < len(expr):
            nxt = expr[index + 1]
            if nxt == "d":
                chars = "0123456789"
            elif nxt == "w":
                chars = _sb_string.ascii_letters + _sb_string.digits + "_"
            elif nxt == "s":
                chars = " \t"
            else:
                chars = nxt
            pieces.append((chars, 1, 1))
            index += 2
            continue
        if char == "[":
            end = expr.find("]", index + 1)
            if end < 0 or end - index > 80:
                return ""
            body = expr[index + 1:end]
            if body.startswith("^"):
                body = body[1:]
                chars = _sb_expand_char_class(body)
                chars = "".join(c for c in (_sb_string.ascii_letters + _sb_string.digits) if c not in chars)
            else:
                chars = _sb_expand_char_class(body)
            if not chars:
                return ""
            index = end + 1
            repeat = (1, 1)
            if index < len(expr) and expr[index] in "{+*?":
                repeat, index = _sb_read_repeat(expr, index)
            pieces.append((chars, repeat[0], repeat[1]))
            continue
        chars = _sb_string.ascii_letters + _sb_string.digits if char == "." else char
        index += 1
        repeat = (1, 1)
        if index < len(expr) and expr[index] in "{+*?":
            repeat, index = _sb_read_repeat(expr, index)
        pieces.append((chars, repeat[0], repeat[1]))
        if len(pieces) > 50:
            return ""
    out = []
    for chars, low, high in pieces:
        size = _sb_random.randint(low, min(high, max(low, 32)))
        out.append("".join(_sb_random.choice(chars) for _ in range(size)))
    return "".join(out)[:128]


def _sb_totp(secret, digits=6, step=30):
    """RFC 6238 一次性口令（HMAC-SHA1 + Base32），不引入 pyotp 依赖。"""
    raw = str(secret or "").strip().upper().replace(" ", "")
    if not raw or len(raw) > 128:
        return ""
    try:
        size = max(4, min(int(digits), 8))
        period = max(5, min(int(step), 300))
        key = _sb_base64.b32decode(raw + "=" * ((8 - len(raw) % 8) % 8))
        counter = int(_sb_time.time()) // period
        digest = _sb_hmac.new(key, counter.to_bytes(8, "big"), _sb_hashlib.sha1).digest()
        offset = digest[-1] & 0x0F
        code = (int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF) % 1000000
        return str(code).zfill(size)[-size:]
    except Exception:
        return ""


def _sb_decrypt_secret(value):
    """enc: 前缀的密文用环境变量密钥解密；未配置密钥时原样返回，不中断执行。"""
    text = "" if value is None else str(value)
    if not text.startswith("enc:"):
        return text
    key = _sb_os.environ.get("QA_TOOLKIT_SECRET_KEY", "")
    if not key:
        return text
    try:
        from cryptography.fernet import Fernet
        return Fernet(key.encode()).decrypt(text[4:].encode()).decode()
    except Exception:
        return text


_sb_snapshot_store = {}
_sb_snapshot_ignore = set()


def _sb_diff_values(actual, expected, path, diffs, depth=0):
    if len(diffs) >= 10 or depth > 12:
        return
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(set(expected) | set(actual)):
            if key in _sb_snapshot_ignore:
                continue
            if key not in actual:
                diffs.append("%s 缺少字段 %s" % (path, key))
            elif key not in expected:
                diffs.append("%s 多出字段 %s" % (path, key))
            else:
                _sb_diff_values(actual[key], expected[key], path + "." + str(key), diffs, depth + 1)
        return
    if isinstance(expected, list) and isinstance(actual, list):
        if len(actual) != len(expected):
            diffs.append("%s 长度 %d != %d" % (path, len(actual), len(expected)))
            return
        for i, pair in enumerate(zip(actual, expected)):
            _sb_diff_values(pair[0], pair[1], "%s[%d]" % (path, i), diffs, depth + 1)
        return
    if actual != expected:
        diffs.append("%s 期望 %s 实际 %s" % (path, str(expected)[:80], str(actual)[:80]))


def _sb_snapshot_errors(payload, key, ignore=""):
    expected = _sb_snapshot_store.get(str(key or ""))
    if not isinstance(expected, (dict, list)):
        return "快照未配置: " + str(key)[:40]
    global _sb_snapshot_ignore
    _sb_snapshot_ignore = set(x.strip() for x in str(ignore or "").split(",") if x.strip())
    diffs = []
    _sb_diff_values(payload, expected, "$", diffs)
    return "; ".join(diffs[:10])


def _sb_funcs(response):
    return {
        "json_path": _sb_json_path,
        "header": lambda name: (getattr(response, "headers", {}) or {}).get(str(name), ""),
        "env": lambda name: _sb_os.environ.get(str(name), ""),
        "now": lambda: int(_sb_time.time()),
        "uuid": lambda: str(_sb_uuid.uuid4()),
        "random_str": _sb_random_str,
        "len": lambda value: len(value) if hasattr(value, "__len__") else 0,
        "str": lambda value: "" if value is None else str(value),
        "int": lambda value: int(value),
        "bool": lambda value: bool(value),
        "regex_extract": _sb_regex_extract,
        "coalesce": _sb_coalesce,
        "json_schema_errors": _sb_json_schema_errors,
        "jq_query": _sb_jq_query,
        "fake": _sb_fake,
        "fake_regex": _sb_fake_regex,
        "totp": _sb_totp,
        "decrypt_secret": _sb_decrypt_secret,
        "snapshot_errors": _sb_snapshot_errors,
    }


def _sb_compare(left, op, right):
    if isinstance(op, _sb_ast.Eq):
        return left == right
    if isinstance(op, _sb_ast.NotEq):
        return left != right
    if isinstance(op, _sb_ast.Lt):
        return left < right
    if isinstance(op, _sb_ast.LtE):
        return left <= right
    if isinstance(op, _sb_ast.Gt):
        return left > right
    if isinstance(op, _sb_ast.GtE):
        return left >= right
    if isinstance(op, _sb_ast.In):
        return left in right
    if isinstance(op, _sb_ast.NotIn):
        return left not in right
    raise ScriptSandboxError("不支持的比较运算符: " + type(op).__name__)


def _sb_eval_node(node, context):
    if isinstance(node, _sb_ast.Expression):
        return _sb_eval_node(node.body, context)
    if isinstance(node, _sb_ast.Constant):
        if isinstance(node.value, (dict, list, set, bytes)):
            raise ScriptSandboxError("表达式不支持容器字面量")
        return node.value
    if isinstance(node, _sb_ast.Name):
        name = str(node.id)
        if "__" in name or not _SB_VAR_RE.match(name):
            raise ScriptSandboxError("非法标识符: " + name[:40])
        if name in context:
            return context[name]
        return VARIABLES.get(name, "")
    if isinstance(node, _sb_ast.Subscript):
        target = _sb_eval_node(node.value, context)
        key = _sb_eval_node(node.slice, context)
        try:
            return target[key]
        except Exception:
            return None
    if isinstance(node, _sb_ast.Call):
        if not isinstance(node.func, _sb_ast.Name):
            raise ScriptSandboxError("只允许调用白名单函数")
        name = str(node.func.id)
        if "__" in name or node.keywords:
            raise ScriptSandboxError("非法函数调用: " + name[:40])
        func = context["_functions"].get(name)
        if func is None:
            raise ScriptSandboxError("未授权的函数: " + name[:40])
        args = [_sb_eval_node(arg, context) for arg in node.args]
        return func(*args)
    if isinstance(node, _sb_ast.BinOp) and isinstance(node.op, _sb_ast.Add):
        return _sb_eval_node(node.left, context) + _sb_eval_node(node.right, context)
    if isinstance(node, _sb_ast.UnaryOp) and isinstance(node.op, (_sb_ast.USub, _sb_ast.UAdd)):
        value = _sb_eval_node(node.operand, context)
        return -value if isinstance(node.op, _sb_ast.USub) else +value
    if isinstance(node, _sb_ast.Compare):
        left = _sb_eval_node(node.left, context)
        for op, comparator in zip(node.ops, node.comparators):
            right = _sb_eval_node(comparator, context)
            if not _sb_compare(left, op, right):
                return False
            left = right
        return True
    raise ScriptSandboxError("不支持的表达式语法: " + type(node).__name__)


def _sb_eval(source, context):
    text = str(source or "").strip()
    if not text:
        raise ScriptSandboxError("表达式不能为空")
    if len(text) > 1000:
        raise ScriptSandboxError("表达式过长（上限 1000 字符）")
    try:
        tree = _sb_ast.parse(text, mode="eval")
    except SyntaxError as exc:
        raise ScriptSandboxError("表达式语法错误: " + str(exc.msg)) from exc
    return _sb_eval_node(tree, context)


# 运算符按「长的在前」排列；用字符串扫描而非正则，避免 \\s* 与 .+? 组合造成回溯爆炸。
_SB_EXPECT_OPS = (
    ("==", "=="), ("!=", "!="), (">=", ">="), ("<=", "<="),
    (" not in ", "not in"), (" in ", "in"), (">", ">"), ("<", "<"),
)


def _sb_parse_line(line):
    text = str(line or "").strip()
    if not text or text.startswith("#"):
        return None
    if len(text) > 1000:
        raise ScriptSandboxError("脚本单行过长（上限 1000 字符）")
    if text.startswith("set ") or text.startswith("set\t"):
        rest = text[3:].strip()
        if "=" not in rest:
            raise ScriptSandboxError("set 语句缺少 =: " + text[:80])
        name, expression = rest.split("=", 1)
        name = name.strip()
        if not _SB_VAR_RE.match(name):
            raise ScriptSandboxError("非法变量名: " + name[:40])
        if "__" in name:
            raise ScriptSandboxError("变量名不允许含双下划线: " + name[:40])
        return ("set", name, expression.strip(), None)
    if text.startswith("expect ") or text.startswith("expect\t"):
        body = text[6:].strip()
        for marker, operator in _SB_EXPECT_OPS:
            index = body.rfind(marker)
            if index > 0:
                left = body[:index].strip()
                right = body[index + len(marker):].strip()
                if left and right:
                    return ("expect", left, right, operator)
        return ("expect", body, None, None)
    raise ScriptSandboxError("无法识别的脚本语句: " + text[:80])


def run_script(script, response=None, response_time=None):
    """执行脚本，返回断言失败列表；set 会写入模块级 VARIABLES。

    response_time 单位为秒（毫秒断言请在表达式里换算，如 ``response_time <= 3``）。
    """
    if not script or not str(script).strip():
        return []
    lines = str(script).splitlines()
    if len(lines) > 50:
        raise ScriptSandboxError("脚本行数超过上限 50")
    context = {
        "status": getattr(response, "status_code", None),
        "response_body": _sb_response_json(response),
        "response_text": getattr(response, "text", ""),
        "response_time": response_time,
        "_functions": _sb_funcs(response),
    }
    failures = []
    for index, line in enumerate(lines, start=1):
        parsed = _sb_parse_line(line)
        if parsed is None:
            continue
        kind, first, second, operator = parsed
        try:
            if kind == "set":
                VARIABLES[first] = _sb_eval(second, context)
                continue
            if second is None:
                ok = bool(_sb_eval(first, context))
                label = first.strip()
            else:
                # operator 可能是 "not in"（带空格），直接拼接才是合法 Python 表达式。
                ok = bool(_sb_eval("(" + first + ") " + operator + " (" + second + ")", context))
                label = first.strip() + " " + operator + " " + second.strip()
            if not ok:
                failures.append("第 %d 行断言失败: %s" % (index, label[:160]))
        except (ScriptSandboxError, TypeError, ValueError) as exc:
            failures.append("第 %d 行脚本错误: %s" % (index, str(exc)[:160]))
    return failures


def _sb_secret_value(name, value):
    text = "" if value is None else str(value)
    # secret_ 前缀的变量在注入请求时按需解密；报告侧只输出遮盖形态。
    return _sb_decrypt_secret(text) if str(name).startswith("secret_") else text


def apply_variables(value):
    """把 ``{{name}}`` 替换为变量池中的值（递归处理 dict/list）。"""
    if isinstance(value, str):
        return _SB_TOKEN_RE.sub(lambda m: _sb_secret_value(m.group(1), VARIABLES.get(m.group(1))), value)
    if isinstance(value, dict):
        return {apply_variables(k): apply_variables(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [apply_variables(item) for item in value]
    return value


def reset_variables():
    VARIABLES.clear()
'''
