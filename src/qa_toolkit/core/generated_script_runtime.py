"""生成的测试脚本运行时主体模板。

历史上这段 880+ 行的运行时源码以字符串内嵌在 api_test_core.py 的
``_build_runtime_helpers`` 里，导致静态分析/IDE 跳转对其完全不可见（#583）。
抽取为独立模块后，本文件可被 compileall / ruff 覆盖；生成脚本时读取本常量注入占位符。
注意：本字符串保持普通（非 raw）三引号，反斜杠转义语义与原内嵌版本一致，
确保生成产物逐字节不变（由产物快照哈希锁住）。
"""

RUNTIME_SCRIPT_TEMPLATE = """import json
import os
import re
import time
from copy import deepcopy

import requests

__SCRIPT_RUNTIME_SOURCE__

CONFIG = __CONFIG_JSON_LITERAL__
# 变量池初始值来自生成配置；默认按用例重置，避免跨用例状态泄漏（对标 Cypress testIsolation）。
VARIABLES.clear()
VARIABLES.update(deepcopy(CONFIG.get("variables") or {}))
INITIAL_VARIABLES = deepcopy(VARIABLES)
CARRY_OVER_BAG = {}
REQUEST_LOG = []
_sb_schema_store.update(CONFIG.get("assertion_schemas") or {})
_sb_snapshot_store.update(CONFIG.get("snapshot_store") or {})
CASES = __CASES_JSON_LITERAL__
CASE_INDEX = {case["case_id"]: case for case in CASES}
MAX_RESPONSE_BODY_CHARS = int(CONFIG.get("max_response_body_chars", 200000))
MAX_HEADER_VALUE_CHARS = int(CONFIG.get("max_header_value_chars", 8000))
MAX_RETRY_TIMES = int(CONFIG.get("max_retry_times", 5))
ALLOWED_PROTOCOLS = tuple(CONFIG.get("protocols") or ("http", "https"))
ALLOW_PRIVATE = bool(CONFIG.get("allow_private_targets", False))
TOKEN_CHARS = set("!#$%&'*+.^_`|~0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-")


def clone_value(value):
    return deepcopy(value)


def reset_case_state(case):
    # 默认每个用例从干净的初始变量池开始；iteration_vars 只作用于本用例。
    if CONFIG.get("state_isolation", True):
        VARIABLES.clear()
        VARIABLES.update(deepcopy(INITIAL_VARIABLES))
    VARIABLES.update(deepcopy(case.get("iteration_vars") or {}))
    for name in case.get("carry_over") or []:
        if name in CARRY_OVER_BAG:
            VARIABLES[name] = deepcopy(CARRY_OVER_BAG[name])
    REQUEST_LOG.clear()


def split_retry_script(script):
    # 把带 # @retry:次数,间隔 标记的断言拆成独立重试单元，其余脚本顺序不变。
    lines = str(script or "").splitlines()
    normal = []
    specs = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.startswith("# @retry:"):
            normal.append(line)
            index += 1
            continue
        parts = line.split(":", 1)[1].strip().split(",")
        try:
            attempts = max(2, min(int(parts[0]), 10))
            interval = max(50, min(int(parts[1]), 2000))
        except (IndexError, ValueError):
            normal.append(line)
            index += 1
            continue
        index += 1
        while index < len(lines) and not lines[index].strip():
            index += 1
        comments = []
        while index < len(lines) and lines[index].strip().startswith("#"):
            comments.append(lines[index].strip()[1:].strip())
            index += 1
        if index < len(lines):
            specs.append({
                "script": lines[index],
                "label": " ".join(comments)[:120],
                "max_attempts": attempts,
                "interval_ms": interval,
            })
            index += 1
        else:
            normal.extend(comments)
    return "\\n".join(normal), specs


NORMAL_POST_SCRIPT, RETRY_SPECS = split_retry_script(CONFIG.get("post_script"))


def run_retry_assertions(specs, response, response_time, session, case, url="", headers=None):
    # 可重试断言失败时按间隔重发请求再断言；写操作不重试，避免重复副作用。
    failures = []
    attempts = 0
    current = response
    current_url = url
    current_headers = headers or {}
    method = str(case.get("method") or "GET").upper()
    allowed = method in ("GET", "HEAD", "OPTIONS") or bool(case.get("retry_safe"))
    for spec in specs or []:
        last = []
        budget = int(spec.get("max_attempts", 3))
        for attempt in range(budget):
            last = run_script(spec["script"], response=current, response_time=response_time)
            if not last or not allowed or attempt >= budget - 1:
                break
            attempts += 1
            time.sleep(max(0.05, min(float(spec.get("interval_ms", 200)) / 1000.0, 2.0)))
            current, current_url, _, current_headers = send_request(session, case)
        if last:
            failures.extend(last)
    return failures, attempts, current, current_url, current_headers


def assert_request_log(specs):
    # 断言本次用例实际发出的请求，补齐「只验结果、不验因果」的缺口。
    from fnmatch import fnmatch

    failures = []
    for index, spec in enumerate(specs or [], start=1):
        label = spec.get("description") or str(spec.get("path_glob") or "")
        matched = []
        for entry in REQUEST_LOG:
            if str(spec.get("method") or "GET").upper() != str(entry.get("method") or "").upper():
                continue
            if fnmatch(str(entry.get("path") or ""), spec["path_glob"]) or fnmatch(str(entry.get("url") or ""), spec["path_glob"]):
                matched.append(entry)
        count = len(matched)
        minimum = int(spec.get("count_min", 1))
        maximum = int(spec.get("count_max", 0))
        if count < minimum:
            failures.append("请求断言 %d 失败: %s 调用 %d 次，期望至少 %d 次" % (index, label, count, minimum))
        elif maximum and count > maximum:
            failures.append("请求断言 %d 失败: %s 调用 %d 次，期望至多 %d 次" % (index, label, count, maximum))
        if not matched:
            continue
        for key, expected in (spec.get("query") or {}).items():
            actual = (matched[0].get("query") or {}).get(key)
            if str(actual) != str(expected):
                failures.append("请求断言 %d 失败: %s query.%s 期望 %s，实际 %s" % (
                    index, label, key, str(expected)[:80], str(actual)[:80]))
        if spec.get("body_jq"):
            payload = matched[0].get("body")
            if isinstance(payload, str):
                try:
                    payload = json.loads(payload)
                except ValueError:
                    payload = None
            try:
                value = _sb_jq_query(payload, spec["body_jq"])
            except Exception as exc:
                value = None
                failures.append("请求断言 %d 脚本错误: %s" % (index, str(exc)[:120]))
            if value is None:
                failures.append("请求断言 %d 失败: %s body_jq 未取到值" % (index, label))
    return failures


def load_fixture(name):
    payload = (CONFIG.get("fixtures") or {}).get(name)
    if payload is None:
        raise ValueError("夹具 " + str(name) + " 不存在，请在生成时通过 fixtures 提供")
    return deepcopy(payload)


class StubResponse:
    # 夹具响应的最小接口，满足脚本内的 status_code / text / json() 用法。
    def __init__(self, status_code, payload, headers=None):
        self.status_code = int(status_code)
        self.headers = headers or {}
        self._payload = payload
        self.text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)

    def json(self):
        return json.loads(self._payload) if isinstance(self._payload, str) else self._payload


def match_stub(case, url):
    from fnmatch import fnmatch

    stub = case.get("stub") or {}
    if not stub:
        return None
    for route in stub.get("routes") or []:
        if fnmatch(url, route) or fnmatch(str(case.get("path") or ""), route):
            return stub
    return None


def _valid_header_name(name):
    text = str(name or "")
    return bool(text) and all(ch in TOKEN_CHARS for ch in text)


def _valid_header_value(value):
    text = "" if value is None else str(value)
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return False
    return len(text) <= MAX_HEADER_VALUE_CHARS


def sanitize_headers(headers):
    cleaned = {}
    warnings = []
    for name, value in (headers or {}).items():
        if not _valid_header_name(name):
            warnings.append("已丢弃非法 Header 名 " + repr(str(name)))
            continue
        if not _valid_header_value(value):
            warnings.append("已丢弃非法 Header 值: " + str(name))
            continue
        cleaned[str(name)] = "" if value is None else str(value)
    return cleaned, warnings


def load_credential_headers(config):
    injected = {}
    warnings = []
    for name, env_var in (config.get("credential_env_vars") or {}).items():
        value = os.environ.get(str(env_var))
        if not value:
            warnings.append("凭据环境变量 " + str(env_var) + " 未设置，已跳过 " + str(name))
            continue
        if not _valid_header_name(name) or not _valid_header_value(value):
            warnings.append("凭据头校验失败，已跳过 " + str(name))
            continue
        injected[str(name)] = value
    return injected, warnings


def _is_private_host(host):
    import ipaddress
    text = str(host or "").strip().lower().rstrip(".")
    if not text:
        return True
    if text in {"localhost", "metadata", "metadata.google.internal"} or text.endswith(
        (".localhost", ".internal", ".local")
    ):
        return True
    try:
        addr = ipaddress.ip_address(text.strip("[]"))
    except ValueError:
        return False
    return bool(
        addr.is_private or addr.is_loopback or addr.is_link_local
        or addr.is_reserved or addr.is_multicast or addr.is_unspecified
    )


def validate_target_url(url):
    from urllib.parse import urlsplit
    parsed = urlsplit(str(url or "").strip())
    if (parsed.scheme or "").lower() not in ALLOWED_PROTOCOLS:
        return False, "不支持的协议 " + (parsed.scheme or "(空)") + "，仅允许：" + "/".join(ALLOWED_PROTOCOLS)
    if parsed.username or parsed.password:
        return False, "目标地址包含 userinfo，已拒绝"
    if not parsed.hostname:
        return False, "目标地址缺少主机名"
    try:
        port = parsed.port
    except ValueError:
        return False, "目标地址端口非法"
    if port is not None and not (1 <= port <= 65535):
        return False, "目标地址端口越界"
    if not ALLOW_PRIVATE and _is_private_host(parsed.hostname):
        return False, "内网/回环/链路本地/元数据地址默认被拦截，请显式开启「允许内网/本地目标」"
    return True, ""


def json_safe(value, depth=0):
    import math as _math
    if depth > 12:
        return None
    if isinstance(value, float) and not _math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): json_safe(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(v, depth + 1) for v in value]
    return value


def get_current_env_name():
    env_name = os.environ.get("API_TEST_ENV") or CONFIG.get("active_env") or "custom"
    environments = CONFIG.get("environments", {})
    if env_name in environments:
        return env_name
    if CONFIG.get("active_env") in environments:
        return CONFIG.get("active_env")
    return next(iter(environments.keys()), "custom")


def get_env_config():
    env_name = get_current_env_name()
    env_data = clone_value((CONFIG.get("environments") or {}).get(env_name) or {})
    env_data.setdefault("base_url", CONFIG.get("base_url", ""))
    env_data.setdefault("headers", clone_value(CONFIG.get("default_headers") or {}))
    return env_name, env_data


def build_url(base_url, path, path_params, query_params=None):
    from urllib.parse import quote, urlsplit, urlunsplit, parse_qsl, urlencode
    actual_path = path or "/"
    for key, value in (path_params or {}).items():
        marker = "{" + str(key) + "}"
        raw = "" if value is None else str(value)
        encoded = raw[4:] if raw.startswith("raw:") else quote(raw, safe="")
        actual_path = actual_path.replace(marker, encoded)
    base = urlsplit(str(base_url or ""))
    target = urlsplit(actual_path)
    if target.scheme and target.netloc:
        merged = target
    else:
        merged_path = ((base.path or "").rstrip("/") + "/" + (target.path or "").lstrip("/")) or "/"
        merged_path = re.sub(r"/{2,}", "/", merged_path)
        merged = target._replace(scheme=base.scheme, netloc=base.netloc, path=merged_path)
    pairs = list(parse_qsl(merged.query, keep_blank_values=True))
    if base.scheme and base.netloc and base.query:
        pairs = list(parse_qsl(base.query, keep_blank_values=True)) + pairs
    for key, value in (query_params or {}).items():
        values = value if isinstance(value, (list, tuple)) else [value]
        for item in values:
            pairs.append((str(key), "" if item is None else str(item)))
    return urlunsplit(merged._replace(query=urlencode(pairs, doseq=True)))


def merge_request_parts(case):
    path = case.get("path", "")
    path_params = clone_value(case.get("path_params") or {})
    query_params = clone_value(case.get("query_params") or {})
    body = clone_value(case.get("body"))
    placeholders = set(re.findall(r"\\{([^}]+)\\}", path or ""))
    for name in placeholders:
        if name not in path_params:
            if isinstance(query_params, dict) and name in query_params:
                path_params[name] = query_params.pop(name)
            elif isinstance(body, dict) and name in body:
                path_params[name] = body.pop(name)
    return path_params, query_params, body


def resolve_request_format(case, headers, body):
    override = CONFIG.get("request_format", "auto")
    if override and override != "auto":
        return override
    case_format = case.get("request_format", "auto")
    if case_format and case_format != "auto":
        return case_format
    content_type = str(headers.get("Content-Type") or headers.get("content-type") or "").lower()
    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        return "form"
    if "application/json" in content_type:
        return "json"
    if isinstance(body, (dict, list)):
        return "json"
    if isinstance(body, str):
        return "raw"
    return "auto"


def response_json(response):
    try:
        return response.json()
    except ValueError:
        return None


def compare_response(expected, actual, strategy, prefix="response"):
    # 递归结构化比对，输出点号/索引路径，带深度与字段数上限。
    # smoke 跳过响应体；standard 只校验期望中出现的字段；
    # strict 额外要求键集合与数组长度一致。
    if strategy == "smoke":
        return []
    max_depth = 12
    max_paths = 500
    failures = []
    counter = [0]

    def walk(exp, act, path, depth, strict):
        # 噪声字段哨兵：字段本身仍要存在，但取值不参与比对。
        if exp == "__QA_TOOLKIT_NOISE__":
            return
        counter[0] += 1
        if counter[0] > max_paths:
            if not failures:
                failures.append("比对字段数超过上限 " + str(max_paths) + "，结果已截断")
            return
        if depth > max_depth:
            failures.append(path + " 超过最大递归深度，已跳过")
            return
        if isinstance(exp, dict):
            if not isinstance(act, dict):
                failures.append(path + " 应为对象，实际为 " + type(act).__name__)
                return
            for key, value in exp.items():
                child = path + "." + str(key)
                if key not in act:
                    failures.append(child + " 缺少字段")
                    continue
                numeric_pair = (
                    isinstance(value, (int, float)) and isinstance(act[key], (int, float))
                    and not isinstance(value, bool) and not isinstance(act[key], bool)
                )
                if type(value) is not type(act[key]) and not numeric_pair:
                    failures.append(child + " 类型变化: " + type(value).__name__ + " -> " + type(act[key]).__name__)
                    continue
                walk(value, act[key], child, depth + 1, strict)
            if strict:
                for key in act:
                    if key not in exp:
                        failures.append(path + "." + str(key) + " 为多余字段（严格模板）")
            return
        if isinstance(exp, list):
            if not isinstance(act, list):
                failures.append(path + " 应为数组，实际为 " + type(act).__name__)
                return
            if exp and all(isinstance(item, str) for item in exp):
                target = act[0] if act and isinstance(act[0], dict) else None
                if isinstance(target, dict):
                    for key in exp:
                        if key not in target:
                            failures.append(path + "[0] 缺少字段 " + str(key))
                    return
            if len(act) < len(exp):
                failures.append(path + " 长度不足，期望至少 " + str(len(exp)) + "，实际 " + str(len(act)))
            if strict and len(act) != len(exp):
                failures.append(path + " 长度不一致（严格模板）")
            for index, value in enumerate(exp):
                if index >= len(act):
                    break
                walk(value, act[index], path + "[" + str(index) + "]", depth + 1, strict)
            return
        if isinstance(exp, str) and not isinstance(act, str):
            if exp not in str(act):
                failures.append(path + " 未包含期望文本 " + repr(exp))
            return
        if exp != act or type(exp) is not type(act):
            failures.append(path + " 期望 " + repr(exp) + "，实际 " + repr(act))

    walk(expected, actual, prefix, 0, strategy == "strict")
    return failures


def compare_standard(expected, actual, prefix):
    # 兼容旧入口：标准 = 递归校验期望中出现的字段。
    return compare_response(expected, actual, "standard", prefix)


def compare_strict(expected, actual, prefix):
    # 兼容旧入口：严格 = 递归校验且要求键集合/数组长度一致。
    return compare_response(expected, actual, "strict", prefix)


def evaluate_poll(case, response):
    # 对用例的 poll.expression 求值，复用沙箱白名单（模板内禁用三引号 docstring）。
    config = case.get("poll") or {}
    expression = str(config.get("expression") or "")
    if not expression:
        return True
    context = {
        "status": getattr(response, "status_code", None),
        "response_body": _sb_response_json(response),
        "response_text": getattr(response, "text", ""),
        "response_time": 0,
        "_functions": _sb_funcs(response),
    }
    try:
        return bool(_sb_eval(expression, context))
    except Exception:
        return False


def build_assertions(case, response):
    assertions = []
    failures = []
    expected_status = int(case.get("expected_status", 200))
    status_ok = response.status_code == expected_status
    status_message = f"期望 {expected_status}，实际 {response.status_code}"
    assertions.append({
        "description": f"状态码应为 {expected_status}",
        "passed": status_ok,
        "message": status_message,
    })
    if not status_ok:
        failures.append(status_message)

    expected_response = case.get("expected_response")
    style = str(CONFIG.get("template_style") or "standard")
    strategy = "smoke" if style in ("smoke", "冒烟模板") else "strict" if style in ("strict", "严格模板") else "standard"
    if expected_response in (None, "", {}, []) or strategy == "smoke":
        return assertions, failures

    actual_payload = response_json(response)
    actual_value = actual_payload if actual_payload is not None else response.text[:MAX_RESPONSE_BODY_CHARS]
    payload_failures = compare_response(expected_response, actual_value, strategy, "response")

    assertions.append({
        "description": "响应内容断言",
        "passed": not payload_failures,
        "message": "通过" if not payload_failures else "; ".join(payload_failures),
    })
    failures.extend(payload_failures)
    return assertions, failures


def secret_values():
    # secret_ 前缀变量在注入请求时解密；这里收集解密后的明文，供报告/附件遮盖。
    result = []
    for name, raw in VARIABLES.items():
        if str(name).startswith("secret_"):
            decrypted = _sb_decrypt_secret(raw)
            if decrypted != raw and len(decrypted) >= 4:
                result.append(decrypted)
    return result


def mask_secrets(value):
    secrets = secret_values()
    if not secrets:
        return value
    if isinstance(value, str):
        text = value
        for secret in secrets:
            text = text.replace(secret, "***")
        return text
    if isinstance(value, dict):
        return {key: mask_secrets(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask_secrets(item) for item in value]
    return value


def write_trace_attachment(case, phases, status):
    # 执行过程留痕（接口版 Trace）：分阶段记录耗时/摘要/断言结果，敏感值遮盖。
    attachment_dir = CONFIG.get("attachment_dir") or ""
    if not attachment_dir:
        return "", []
    try:
        os.makedirs(attachment_dir, exist_ok=True)
        safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(case.get("case_id") or "case"))[:80]
        file_path = os.path.join(attachment_dir, f"{safe_id}_trace.json")
        safe_phases = mask_secrets(phases)
        payload = {
            "case_id": case.get("case_id"),
            "test_name": case.get("test_name"),
            "status": status,
            "phases": safe_phases,
        }
        with open(file_path, "w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, allow_nan=False, default=str)
        return file_path, safe_phases
    except Exception:
        return "", []


def build_detail(case, status, response, response_time, url, error, assertions, env_name, headers):
    return {
        "case_id": case.get("case_id"),
        "test_name": case.get("test_name"),
        "name": case.get("name"),
        "method": case.get("method"),
        "path": case.get("path"),
        "status": status,
        "status_code": response.status_code if response is not None else 0,
        "response_time": round(response_time, 4),
        "headers": mask_secrets(headers or case.get("headers") or {}),
        "parameters": mask_secrets(case.get("parameters")),
        "response_body": mask_secrets(response.text[:MAX_RESPONSE_BODY_CHARS] if response is not None else ""),
        "error": mask_secrets(error or ""),
        "assertions": mask_secrets(assertions or []),
        "url": mask_secrets(url),
        "environment": env_name,
        "issue": case.get("issue") or case.get("issue_id") or "",
        "tms": case.get("tms") or case.get("tms_id") or "",
        "tags": case.get("tags") or [],
        "xfail": bool(case.get("xfail", False)),
        "poll_attempts": 0,
        "trace_path": "",
        "trace_phases": [],
        "attachment_path": "",
    }


def write_attachment(detail, case, response, error):
    # 失败时把完整请求/响应落盘为附件（对标 Allure attachments），返回文件路径。
    # 注意：本函数位于生成脚本模板字符串内，禁止使用三引号 docstring（会截断模板）。
    attachment_dir = CONFIG.get("attachment_dir") or ""
    if not attachment_dir or detail.get("status") == "passed":
        return ""
    try:
        os.makedirs(attachment_dir, exist_ok=True)
        case_id = str(case.get("case_id") or "case")
        safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", case_id)[:80]
        file_path = os.path.join(attachment_dir, f"{safe_id}_attachment.json")
        payload = {
            "case_id": case.get("case_id"),
            "name": case.get("name"),
            "method": case.get("method"),
            "url": mask_secrets(detail.get("url")),
            "request_headers": mask_secrets(detail.get("headers")),
            "parameters": mask_secrets(case.get("parameters")),
            "body": mask_secrets(case.get("body")),
            "status": detail.get("status"),
            "status_code": detail.get("status_code"),
            "response_headers": mask_secrets(dict(getattr(response, "headers", {}) or {})) if response is not None else {},
            "response_body": mask_secrets((getattr(response, "text", "") or "")[:500000]) if response is not None else "",
            "error": mask_secrets(error or ""),
            "assertions": detail.get("assertions"),
        }
        with open(file_path, "w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, allow_nan=False, default=str)
        return file_path
    except Exception:
        return ""




def emit_case_result(detail):
    print("CASE_RESULT::" + json.dumps(json_safe(detail), ensure_ascii=False, allow_nan=False))


def send_request(session, case):
    # 变量池替换：path / headers / query / body 里的 {{name}} 用运行时变量填充。
    # 先替换 path 再交给 merge_request_parts，避免 {{name}} 被误判为 path 占位符。
    effective_case = dict(case)
    effective_case["path"] = apply_variables(case.get("path", ""))
    request_path = effective_case["path"]
    path_params, query_params, body = merge_request_parts(effective_case)
    path_params = apply_variables(path_params)
    query_params = apply_variables(query_params)
    body = apply_variables(body)
    env_name, env_config = get_env_config()
    headers = clone_value(env_config.get("headers") or {})
    headers.update(clone_value(case.get("headers") or {}))
    headers.update(load_credential_headers(CONFIG)[0])
    headers = apply_variables(headers)
    headers, header_warnings = sanitize_headers(headers)
    for warning in header_warnings:
        print("HEADER_WARNING::" + warning)
    method = str(case.get("method", "GET")).upper()
    request_format = resolve_request_format(case, headers, body)
    if method == "GET" and isinstance(body, dict) and body and not query_params:
        query_params = dict(body)
    base_url = apply_variables(env_config.get("base_url") or CONFIG.get("base_url", ""))
    url = build_url(base_url, request_path, path_params, query_params)
    ok, reason = validate_target_url(url)
    if not ok:
        raise ValueError("目标地址校验失败：" + reason)
    stub = match_stub(case, url)
    if stub:
        from urllib.parse import parse_qsl, urlsplit
        payload = load_fixture(stub.get("fixture"))
        REQUEST_LOG.append({
            "method": method, "url": url, "path": request_path,
            "query": dict(parse_qsl(urlsplit(url).query, keep_blank_values=True)),
            "body": json_safe(body), "headers": mask_secrets(headers),
            "status": int(stub.get("status_code", 200)), "stubbed": True,
        })
        return StubResponse(stub.get("status_code", 200), payload), url, env_name, headers
    request_kwargs = {
        "method": method,
        "url": url,
        "headers": headers,
        "timeout": int(case.get("timeout") or CONFIG.get("timeout", 30)),
        "verify": bool(CONFIG.get("verify_ssl", True)),
    }

    if method != "GET" and body is not None:
        if request_format == "data_json":
            headers.setdefault("Content-Type", "application/json")
            request_kwargs["data"] = json.dumps(json_safe(body), ensure_ascii=False, allow_nan=False)
        elif request_format == "form":
            request_kwargs["data"] = json_safe(body)
        elif request_format == "raw":
            request_kwargs["data"] = body if isinstance(body, str) else json.dumps(json_safe(body), ensure_ascii=False, allow_nan=False)
        else:
            request_kwargs["json"] = json_safe(body)

    retry_times = min(int(CONFIG.get("retry_times", 0)), MAX_RETRY_TIMES)
    last_error = None
    for attempt in range(retry_times + 1):
        try:
            result = session.request(**request_kwargs)
            from urllib.parse import parse_qsl, urlsplit
            REQUEST_LOG.append({
                "method": method, "url": url, "path": request_path,
                "query": dict(parse_qsl(urlsplit(url).query, keep_blank_values=True)),
                "body": json_safe(body), "headers": mask_secrets(headers),
                "status": getattr(result, "status_code", 0), "stubbed": False,
            })
            return result, url, env_name, headers
        except requests.exceptions.RequestException as exc:
            last_error = exc
            if attempt >= retry_times:
                raise
            time.sleep(1)
    raise last_error or RuntimeError("请求失败")


def execute_case(session, case):
    # 默认按用例新建会话，只有显式 reuse_session（或关闭隔离）才共享传入的会话。
    isolated = bool(CONFIG.get("state_isolation", True)) and not case.get("reuse_session")
    active_session = requests.Session() if isolated else session
    try:
        return _execute_case_with_session(active_session, case)
    finally:
        if isolated:
            active_session.close()


def _execute_case_with_session(session, case):
    reset_case_state(case)
    # 声明式跳过（对标 Cometa 的条件步骤）：表达式走同一套 ast 白名单。
    skip_expression = str(case.get("skip_if") or "")
    if skip_expression:
        try:
            skip_context = {
                "status": None, "response_body": None, "response_text": "",
                "response_time": 0, "_functions": _sb_funcs(None),
            }
            should_skip = bool(_sb_eval(skip_expression, skip_context))
        except Exception:
            should_skip = False
        if should_skip:
            detail = build_detail(case, "skipped", None, 0.0, "", "skip_if 条件命中，已跳过", [], "", {})
            emit_case_result(detail)
            return detail
    started_at = time.time()
    response = None
    url = ""
    env_name = ""
    headers = clone_value(case.get("headers") or {})
    assertions = []
    phases = []
    poll_attempts = 0
    retry_attempts = 0
    request_failures = []
    auth_checks = 0
    final_status = "error"
    final_error = ""
    try:
        phase_start = time.time()
        pre_failures = run_script(CONFIG.get("pre_script"), response=None)
        pre_script_errors = [f for f in pre_failures if "脚本错误" in f]
        pre_assert_failures = [f for f in pre_failures if "脚本错误" not in f]
        auth_expr = str(CONFIG.get("auth_validate") or "").strip()
        if auth_expr and not pre_failures:
            auth_budget = int(CONFIG.get("auth_retry", 0))
            auth_ok = False
            for attempt in range(auth_budget + 1):
                auth_context = {
                    "status": VARIABLES.get("auth_status", VARIABLES.get("status")),
                    "response_body": None, "response_text": "", "response_time": 0,
                    "_functions": _sb_funcs(None),
                }
                auth_context.update(VARIABLES)
                try:
                    auth_ok = bool(_sb_eval(auth_expr, auth_context))
                except Exception:
                    auth_ok = False
                if auth_ok:
                    break
                if attempt < auth_budget:
                    auth_checks += 1
                    pre_failures = run_script(CONFIG.get("pre_script"), response=None)
                    pre_script_errors = [f for f in pre_failures if "脚本错误" in f]
                    pre_assert_failures = [f for f in pre_failures if "脚本错误" not in f]
            if not auth_ok:
                pre_assert_failures.append("认证态校验失败：" + auth_expr[:120])
        phases.append({
            "phase": "setup",
            "duration_ms": round((time.time() - phase_start) * 1000, 2),
            "summary": "前置脚本执行完成" if not pre_failures else "; ".join(pre_failures)[:500],
            "variables": {k: v for k, v in VARIABLES.items() if not str(k).startswith("secret_")},
            "auth_checks": auth_checks,
        })
        if pre_script_errors:
            raise RuntimeError("前置" + "; ".join(pre_script_errors))
        if pre_assert_failures:
            raise AssertionError("; ".join(pre_assert_failures))

        phase_start = time.time()
        response, url, env_name, headers = send_request(session, case)
        # 轮询断言（接口版 expect.poll）：条件不满足时按间隔重发请求，直到满足/超时/次数用尽。
        # 默认关闭（poll 为空），一次请求一次断言的确定性不变。
        poll_config = case.get("poll") or {}
        if poll_config and not evaluate_poll(case, response):
            interval = max(0.1, min(float(poll_config.get("interval_ms", 500)) / 1000.0, 5.0))
            max_attempts = max(1, min(int(poll_config.get("max_attempts", 10)), 30))
            timeout = max(1.0, min(float(poll_config.get("timeout_ms", 10000)) / 1000.0, 60.0))
            poll_started = time.time()
            while poll_attempts < max_attempts - 1 and (time.time() - poll_started) + interval <= timeout:
                time.sleep(interval)
                poll_attempts += 1
                response, url, env_name, headers = send_request(session, case)
                if evaluate_poll(case, response):
                    break
        phases.append({
            "phase": "request",
            "duration_ms": round((time.time() - phase_start) * 1000, 2),
            "summary": "%s %s -> %s" % (case.get("method", "GET"), url[:200], getattr(response, "status_code", 0)),
            "request": {"method": case.get("method"), "path": case.get("path"), "headers": headers},
            "poll_attempts": poll_attempts,
        })

        phase_start = time.time()
        response_time = time.time() - started_at
        # poll 已接管整条用例的节奏时，断言级 retry 降级为「只评估一次」，不叠加重试预算。
        effective_retry_specs = [
            dict(spec, max_attempts=1) if case.get("poll") else spec
            for spec in RETRY_SPECS
        ]
        retry_failures, retry_attempts, response, url, headers = run_retry_assertions(
            effective_retry_specs, response, response_time, session, case, url, headers
        )
        assertions, failures = build_assertions(case, response)
        post_failures = run_script(
            NORMAL_POST_SCRIPT, response=response, response_time=response_time
        )
        request_failures = assert_request_log(case.get("assert_requests") or [])
        post_script_errors = [f for f in post_failures if "脚本错误" in f] + [
            f for f in retry_failures if "脚本错误" in f
        ]
        script_errors = pre_script_errors + post_script_errors
        assertion_failures = (
            list(failures)
            + [f for f in post_failures if "脚本错误" not in f]
            + [f for f in retry_failures if "脚本错误" not in f]
            + request_failures
        )
        phases.append({
            "phase": "assertion",
            "duration_ms": round((time.time() - phase_start) * 1000, 2),
            "assertions": assertions,
            "failures": assertion_failures,
            "retry_attempts": retry_attempts,
            "retry_suppressed_by_poll": bool(case.get("poll") and RETRY_SPECS),
            "request_assertions": request_failures,
            "request_log": [
                {"method": item.get("method"), "path": str(item.get("path") or "")[:200],
                 "status": item.get("status"), "stubbed": bool(item.get("stubbed"))}
                for item in REQUEST_LOG[:50]
            ],
        })
        if script_errors:
            # 脚本运行时错误属于测试自身问题（Allure 语义的 broken），不记作断言失败
            raise RuntimeError("; ".join(script_errors))
        if assertion_failures:
            raise AssertionError("; ".join(assertion_failures))
        final_status = "passed"
    except AssertionError as exc:
        final_status = "failed"
        final_error = str(exc)
    except Exception as exc:
        final_status = "error"
        final_error = str(exc)

    phases.append({
        "phase": "teardown",
        "duration_ms": round((time.time() - started_at) * 1000, 2),
        "summary": final_status + ((" - " + final_error[:300]) if final_error else ""),
    })
    # xfail：标记为预期失败的用例，失败时不算真实失败（对标 Playwright test.fail）。
    if case.get("xfail") and final_status in ("failed", "error"):
        final_status = "skipped"
        final_error = "xfail 预期失败: " + final_error[:200]

    detail = build_detail(
        case, final_status, response, time.time() - started_at, url, final_error,
        assertions, env_name, headers,
    )
    detail["poll_attempts"] = poll_attempts
    detail["retry_attempts"] = retry_attempts
    detail["request_assertions"] = request_failures
    detail["auth_checks"] = auth_checks
    for name in case.get("carry_over") or []:
        if name in VARIABLES:
            CARRY_OVER_BAG[name] = deepcopy(VARIABLES[name])
    trace_path, safe_phases = write_trace_attachment(case, phases, final_status)
    detail["trace_path"] = trace_path
    detail["trace_phases"] = safe_phases
    if final_status in ("failed", "error"):
        detail["attachment_path"] = write_attachment(detail, case, response, final_error)
    emit_case_result(detail)
    if final_status in ("failed", "error"):
        raise AssertionError(final_error) if final_status == "failed" else RuntimeError(final_error)
    return detail
"""
