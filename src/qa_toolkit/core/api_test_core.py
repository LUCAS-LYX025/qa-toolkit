import io
import html
import importlib.util
import json
import os
import re
import shlex
import base64
import subprocess
import sys
import time
import uuid
from copy import deepcopy
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse

# 不在这里 import pandas：数据栈约 130 MB，而 CLI 执行链只是发请求 + 判断言。
# Excel 导入 / 模板下载是可选功能，pandas 在对应函数里按需懒加载。
import requests

from qa_toolkit.paths import API_CASES_DIR, REPORTS_DIR, UPLOADS_DIR
from qa_toolkit.core import api_automation_registry as auto_reg
from qa_toolkit.core import script_sandbox as script_sb
from qa_toolkit.core import assertion_rules as assertion_rule_sb
from qa_toolkit.core import failure_categories
from qa_toolkit.core import notification
from qa_toolkit.core import run_history
from qa_toolkit.core import noise_fields as noise_fields_sb


SUBPROCESS_TIMEOUT_SECONDS = 300  # 兼容旧引用；实际超时由 auto_reg.AutomationLimits 提供


class InterfaceAutoTestCore:
    """接口自动化测试核心类。

    HTTP 方法、请求格式、执行模式、鉴权方式、模板风格、状态码分桶与运行上限
    不再硬编码，统一由 ``api_automation_registry`` 提供注册式扩展点。下面的
    类属性仅作兼容快照，实际逻辑一律查询注册表。
    """

    @property
    def HTTP_METHODS(self):
        return set(auto_reg.get_http_methods())

    @property
    def REQUEST_FORMAT_MAP(self):
        return {spec.label: key for key, spec in auto_reg.get_request_formats().items()}

    @property
    def EXECUTION_MODE_MAP(self):
        return {spec.label: key for key, spec in auto_reg.get_execution_modes().items()}

    def __init__(self):
        self.base_dir = str(API_CASES_DIR.parent)
        self.upload_dir = str(UPLOADS_DIR)
        self.test_dir = str(API_CASES_DIR)
        self.report_dir = str(REPORTS_DIR)
        self.last_parse_meta = {
            "source_type": "",
            "source_name": "",
            "detected_base_url": "",
            "interface_count": 0,
        }
        # parse_content 支持「贴一个 Swagger URL」自动拉取，这属于服务端发起请求，
        # 默认拒绝内网/回环/链路本地/元数据地址；页面可显式开启。
        self.allow_private_targets = False
        self.warnings: List[str] = []
        self.last_truncation: Dict[str, Any] = {}
        self.setup_directories()

    def _warn(self, message: Any) -> None:
        """收集告警（支持单条或列表），去重后供页面 / 导出件展示。"""
        items = message if isinstance(message, (list, tuple)) else [message]
        for item in items:
            text = str(item or "").strip()
            if text and text not in self.warnings:
                self.warnings.append(text)

    def get_warnings(self) -> List[str]:
        return list(self.warnings)

    def set_allow_private_targets(self, flag: bool) -> None:
        """是否允许从内网/本地地址拉取远程接口文档（默认关闭）。

        同步更新注册式目标策略，让「导入时」与「执行时」使用同一套护栏。
        """
        self.allow_private_targets = bool(flag)
        auto_reg.configure_automation_limits(allow_private_targets=bool(flag))

    def setup_directories(self):
        """创建必要的目录"""
        for directory in [self.upload_dir, self.test_dir, self.report_dir]:
            os.makedirs(directory, exist_ok=True)

    def parse_document(self, file_path: str, source_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """解析接口文档"""
        self._reset_parse_meta()
        file_ext = os.path.splitext(file_path)[1].lower().lstrip(".")

        if file_ext in {"xlsx", "xls"}:
            interfaces = self.parse_excel(file_path)
            return self._finalize_interfaces(interfaces, "excel", os.path.basename(file_path))

        if file_ext == "zip":
            interfaces = self.parse_collection_zip(file_path)
            return self._finalize_interfaces(interfaces, "collection_zip", os.path.basename(file_path))

        with open(file_path, "r", encoding="utf-8") as file:
            content = file.read()

        effective_type = source_type or {
            "json": "auto",
            "txt": "text",
            "md": "text",
            "bru": "bruno",
            "yaml": "swagger",
            "yml": "swagger",
        }.get(file_ext, "auto")

        return self.parse_content(content, source_type=effective_type, source_name=os.path.basename(file_path))

    def parse_content(
        self,
        content: str,
        source_type: str = "auto",
        source_name: str = "inline",
    ) -> List[Dict[str, Any]]:
        """解析原始文本内容"""
        self._reset_parse_meta()
        text = (content or "").strip()
        if not text:
            raise ValueError("导入内容不能为空")

        effective_type = (source_type or "auto").lower()
        effective_name = source_name
        if self._looks_like_url(text):
            text = self._fetch_remote_content(text)
            effective_name = source_name if source_name != "inline" else "remote-spec"
            if effective_type == "text":
                effective_type = "auto"

        structured = None
        if effective_type in {"auto", "json", "swagger", "openapi"}:
            structured = self._load_structured_content(text)
            if structured is not None:
                # qa-toolkit 集合（JSON 或 YAML 皆可）优先识别，YAML 集合不再被误判成 Swagger。
                if self._looks_like_collection(structured):
                    interfaces = self.parse_json_data(structured)
                    return self._finalize_interfaces(interfaces, "json", effective_name)
                if self._looks_like_openapi(structured):
                    interfaces = self.parse_openapi_data(structured)
                    return self._finalize_interfaces(interfaces, "swagger", effective_name)
                if effective_type in {"auto", "json"}:
                    interfaces = self.parse_json_data(structured)
                    return self._finalize_interfaces(interfaces, "json", effective_name)

        if effective_type in {"auto", "bruno", "text"} and (
            effective_type == "bruno" or self._looks_like_bruno_text(text)
        ):
            interfaces = self.parse_bruno_content(text)
            return self._finalize_interfaces(interfaces, "bruno", effective_name)

        if effective_type in {"auto", "text"}:
            interfaces = self.parse_text_content(text)
            return self._finalize_interfaces(interfaces, "text", effective_name)

        if effective_type in {"json", "swagger", "openapi"} and structured is None:
            raise ValueError("未能解析结构化内容，请检查 JSON/Swagger 格式是否正确")

        raise ValueError(f"不支持的导入方式: {source_type}")

    def parse_excel(self, file_path: str) -> List[Dict[str, Any]]:
        """解析 Excel 文件（pandas / openpyxl 按需加载，不进 CLI 核心依赖）"""
        interfaces: List[Dict[str, Any]] = []
        try:
            import pandas as pd
            dataframe = pd.read_excel(file_path)
        except Exception as exc:
            raise ValueError(f"解析 Excel 文件失败: {exc}") from exc

        for _, row in dataframe.iterrows():
            name = self._clean_text(row.get("接口名称"))
            path = self._clean_text(row.get("接口路径"))
            if not name and not path:
                continue

            raw_interface = {
                "name": name,
                "method": self._clean_text(row.get("请求方法")) or "GET",
                "path": path,
                "description": self._clean_text(row.get("接口描述")),
                "headers": self.parse_json_field(row.get("请求头")),
                "parameters": self.parse_json_field(row.get("请求参数")),
                "expected_status": self._coerce_int(row.get("期望状态码"), 200),
                "expected_response": self.parse_json_field(row.get("期望响应")),
            }
            interfaces.append(self._normalize_interface(raw_interface))

        return interfaces

    def parse_json(self, file_path: str) -> List[Dict[str, Any]]:
        """兼容旧接口"""
        return self.parse_document(file_path, source_type="json")

    def parse_json_data(self, data: Any) -> List[Dict[str, Any]]:
        """解析 JSON 数据"""
        if isinstance(data, list):
            return [self._normalize_interface(item) for item in data if isinstance(item, dict)]

        if not isinstance(data, dict):
            raise ValueError("JSON 内容必须是对象或数组")

        if "interfaces" in data and isinstance(data["interfaces"], list):
            self.last_parse_meta["detected_base_url"] = self._clean_text(data.get("base_url"))
            return [self._normalize_interface(item) for item in data["interfaces"] if isinstance(item, dict)]

        if self._looks_like_openapi(data):
            return self.parse_openapi_data(data)

        if self._looks_like_postman_collection(data):
            return self.parse_postman_collection(data)

        if self._looks_like_har(data):
            return self.parse_har_data(data)

        if self._looks_like_insomnia_export(data):
            return self.parse_insomnia_export(data)

        if "path" in data or "url" in data:
            self.last_parse_meta["detected_base_url"] = self._clean_text(data.get("base_url"))
            return [self._normalize_interface(data)]

        raise ValueError("不支持的 JSON 接口文档格式")

    def parse_text_content(self, content: str) -> List[Dict[str, Any]]:
        """解析文本格式接口定义"""
        text = (content or "").strip()
        if not text:
            return []

        if text.lower().startswith("curl "):
            blocks = re.split(r"\n(?=curl\s)", text, flags=re.IGNORECASE)
        else:
            blocks = re.split(r"\n[ \t]*---+[ \t]*\n", text)
            if len(blocks) == 1 and len(re.findall(r"(?im)^(?:接口名称|name)\s*:", text)) > 1:
                blocks = [block for block in re.split(r"(?im)(?=^(?:接口名称|name)\s*:)", text) if block.strip()]

        interfaces: List[Dict[str, Any]] = []
        for raw_block in blocks:
            block = raw_block.strip()
            if not block:
                continue
            if block.lower().startswith("curl "):
                interfaces.append(self._parse_curl_block(block))
            else:
                interfaces.append(self._parse_structured_text_block(block))

        if not interfaces:
            raise ValueError("未能从文本中解析出任何接口定义")
        return interfaces

    def parse_openapi_data(self, spec: Dict[str, Any]) -> List[Dict[str, Any]]:
        """解析 Swagger / OpenAPI 数据"""
        interfaces: List[Dict[str, Any]] = []
        detected_base_url = self._detect_openapi_base_url(spec)
        if detected_base_url:
            self.last_parse_meta["detected_base_url"] = detected_base_url

        paths = spec.get("paths", {})
        if not isinstance(paths, dict):
            raise ValueError("Swagger/OpenAPI 文档缺少 paths 定义")

        for raw_path, path_item in paths.items():
            if not isinstance(path_item, dict):
                continue

            path_level_params = path_item.get("parameters", [])
            for method, operation in path_item.items():
                method_upper = str(method).upper()
                if method_upper not in self.HTTP_METHODS or not isinstance(operation, dict):
                    continue

                merged_params = self._merge_openapi_parameters(path_level_params, operation.get("parameters", []))
                path_params: Dict[str, Any] = {}
                query_params: Dict[str, Any] = {}
                headers: Dict[str, Any] = {}

                for parameter in merged_params:
                    if not isinstance(parameter, dict):
                        continue
                    location = parameter.get("in")
                    value = self._extract_openapi_parameter_value(parameter, spec)
                    name = parameter.get("name")
                    if not name:
                        continue
                    if location == "path":
                        path_params[name] = value
                    elif location == "query":
                        query_params[name] = value
                    elif location == "header":
                        headers[name] = value

                body, request_format, body_headers = self._extract_openapi_request_body(spec, operation, merged_params)
                headers.update(body_headers)

                expected_status, expected_response = self._extract_openapi_expected_response(spec, operation)

                raw_interface = {
                    "name": self._clean_text(operation.get("summary"))
                    or self._clean_text(operation.get("operationId"))
                    or f"{method_upper} {raw_path}",
                    "method": method_upper,
                    "path": raw_path,
                    "description": self._clean_text(operation.get("description"))
                    or self._clean_text(operation.get("summary")),
                    "headers": headers,
                    "path_params": path_params,
                    "query_params": query_params,
                    "body": body,
                    "expected_status": expected_status,
                    "expected_response": expected_response,
                    "request_format": request_format,
                    "tags": operation.get("tags", []),
                    "source": "swagger",
                }
                interfaces.append(self._normalize_interface(raw_interface))

        if not interfaces:
            raise ValueError("Swagger/OpenAPI 文档中未解析到可执行接口")
        return interfaces

    def parse_postman_collection(self, collection: Dict[str, Any]) -> List[Dict[str, Any]]:
        """解析 Postman Collection"""
        variables = self._extract_postman_variables(collection)
        detected_base_url = self._extract_postman_base_url(collection, variables)
        if detected_base_url:
            self.last_parse_meta["detected_base_url"] = detected_base_url

        interfaces: List[Dict[str, Any]] = []

        def walk_items(items: Any, parents: List[str]):
            for item in items or []:
                if not isinstance(item, dict):
                    continue

                item_name = self._clean_text(item.get("name"))
                if isinstance(item.get("item"), list) and "request" not in item:
                    walk_items(item.get("item"), parents + ([item_name] if item_name else []))
                    continue

                request = item.get("request")
                if not isinstance(request, dict):
                    continue

                interface = self._postman_item_to_interface(item, request, parents, variables)
                if interface:
                    interfaces.append(interface)

        walk_items(collection.get("item", []), [])

        if not interfaces:
            raise ValueError("Postman Collection 中未解析到可执行请求")
        return interfaces

    def parse_har_data(self, har_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """解析 HAR 内容"""
        if not isinstance(har_data, dict):
            raise ValueError("HAR 内容必须是对象")
        log_data = har_data.get("log", {})
        # #558: log 非 dict 时直接 .get 会抛未捕获 AttributeError，导致页面 500。
        if not isinstance(log_data, dict):
            raise ValueError("HAR 文件缺少合法的 log 对象")
        entries = log_data.get("entries", [])
        if not isinstance(entries, list):
            raise ValueError("HAR 文件缺少 log.entries")

        interfaces: List[Dict[str, Any]] = []
        for index, entry in enumerate(entries, start=1):
            if not isinstance(entry, dict):
                continue

            request = entry.get("request", {})
            response = entry.get("response", {})
            if not isinstance(request, dict):
                continue
            # #558: response 非 dict（str/None/int/list 等畸形 HAR 常见）时
            # 后续 response.get 会抛 AttributeError；跳过畸形条目并继续解析其余请求。
            if not isinstance(response, dict):
                response = {}

            method = self._clean_text(request.get("method")) or "GET"
            raw_url = self._clean_text(request.get("url"))
            if not raw_url:
                continue

            base_url, path, query_params = self._split_url_parts(raw_url)
            if base_url and not self.last_parse_meta.get("detected_base_url"):
                self.last_parse_meta["detected_base_url"] = base_url
            elif self.last_parse_meta.get("detected_base_url") and base_url and base_url != self.last_parse_meta["detected_base_url"]:
                path = raw_url

            headers = self._headers_list_to_dict(request.get("headers"))
            if not query_params:
                query_params = self._name_value_list_to_dict(request.get("queryString"))

            body, request_format = self._extract_har_request_body(request, headers)
            expected_status = self._coerce_int(response.get("status"), 200)
            expected_response = self._extract_har_response_example(response)

            raw_interface = {
                "name": self._clean_text(entry.get("comment"))
                or self._clean_text(request.get("comment"))
                or f"{method.upper()} {path or raw_url}",
                "method": method.upper(),
                "path": path or raw_url,
                "description": self._clean_text(entry.get("_resourceType")) or self._clean_text(response.get("statusText")),
                "headers": headers,
                "query_params": query_params,
                "body": body,
                "expected_status": expected_status,
                "expected_response": expected_response,
                "request_format": request_format,
                "source": "har",
            }
            interfaces.append(self._normalize_interface(raw_interface))

        if not interfaces:
            raise ValueError("HAR 文件中未解析到可执行请求")
        return interfaces

    def parse_insomnia_export(self, export_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """解析 Insomnia 导出 JSON"""
        resources = export_data.get("resources", [])
        if not isinstance(resources, list):
            raise ValueError("Insomnia 导出内容缺少 resources")

        environment_values = self._extract_insomnia_environment_values(resources)
        request_examples = self._extract_insomnia_response_examples(resources)
        if environment_values.get("base_url") and not self.last_parse_meta.get("detected_base_url"):
            self.last_parse_meta["detected_base_url"] = self._normalize_base_url(environment_values["base_url"])

        interfaces: List[Dict[str, Any]] = []
        for resource in resources:
            if not isinstance(resource, dict) or resource.get("_type") != "request":
                continue

            method = self._clean_text(resource.get("method")) or "GET"
            raw_url = self._replace_insomnia_variables(self._clean_text(resource.get("url")), environment_values)
            if not raw_url:
                continue

            base_url, path, query_params = self._split_url_parts(raw_url)
            if base_url and not self.last_parse_meta.get("detected_base_url"):
                self.last_parse_meta["detected_base_url"] = base_url
            elif self.last_parse_meta.get("detected_base_url") and base_url and base_url != self.last_parse_meta["detected_base_url"]:
                path = raw_url

            headers = self._insomnia_headers_to_dict(resource.get("headers"), environment_values)
            body, request_format = self._extract_insomnia_request_body(resource.get("body"), headers, environment_values)
            example_response = request_examples.get(resource.get("_id"), {})
            raw_interface = {
                "name": self._clean_text(resource.get("name")) or f"{method.upper()} {path}",
                "method": method.upper(),
                "path": path or raw_url,
                "description": self._clean_text(resource.get("description")),
                "headers": headers,
                "query_params": query_params,
                "body": body,
                "expected_status": self._coerce_int(example_response.get("statusCode"), 200),
                "expected_response": example_response.get("body", {}),
                "request_format": request_format,
                "source": "insomnia",
            }
            interfaces.append(self._normalize_interface(raw_interface))

        if not interfaces:
            raise ValueError("Insomnia 导出内容中未解析到可执行请求")
        return interfaces

    def parse_bruno_content(self, content: str) -> List[Dict[str, Any]]:
        """解析 Bruno .bru 文本"""
        text = (content or "").strip()
        if not text:
            return []

        documents = [block.strip() for block in re.split(r"(?m)^(?=\s*meta\s*\{)", text) if block.strip()]
        if not documents:
            documents = [text]

        interfaces: List[Dict[str, Any]] = []
        for document in documents:
            interface = self._parse_bruno_document(document)
            if interface:
                interfaces.append(interface)

        if not interfaces:
            raise ValueError("Bruno 文本中未解析到可执行请求")
        return interfaces

    def parse_json_field(self, field: Any) -> Any:
        """解析 JSON 样式字段"""
        if field is None:
            return {}
        if isinstance(field, (dict, list)):
            return field
        if self._is_empty_value(field):
            return {}

        text = str(field).strip()
        if not text or text.lower() == "nan":
            return {}

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def generate_test_cases(
        self,
        interfaces: List[Dict[str, Any]],
        framework: str,
        base_url: str,
        timeout: int,
        retry_times: int,
        verify_ssl: Optional[bool] = None,
        request_format: str = "自动检测",
        template_style: str = "标准模板",
        environment_config: Optional[Dict[str, Any]] = None,
        auth_config: Optional[Dict[str, Any]] = None,
        include_credentials: Optional[bool] = None,
        variables: Optional[Dict[str, Any]] = None,
        pre_script: Optional[str] = None,
        post_script: Optional[str] = None,
        assertion_rules: Optional[List[Dict[str, Any]]] = None,
        extractors: Optional[List[Dict[str, Any]]] = None,
        csv_rows: Optional[List[Dict[str, Any]]] = None,
        script_snippets: Optional[Dict[str, Any]] = None,
        stop_on_failure: bool = False,
        notify_webhook: str = "",
        fixtures: Optional[Dict[str, Any]] = None,
        auth_validate: Optional[str] = None,
        auth_retry: int = 1,
        state_isolation: bool = True,
        noise_fields: Any = None,
    ) -> Dict[str, str]:
        """生成测试文件（上限、安全默认值、鉴权与凭据脱敏全部走注册式扩展点）。"""
        self.warnings = []
        self.last_truncation = {}
        limits = auto_reg.get_automation_limits()  # AutomationLimits

        mode, mode_warning = auto_reg.normalize_execution_mode(framework)
        self._warn(mode_warning)

        raw_count = len(interfaces or [])
        effective_interfaces = list(interfaces or [])[: limits.max_interfaces]
        if raw_count > limits.max_interfaces:
            self._warn(f"接口数量 {raw_count} 超过上限 {limits.max_interfaces}，已截断")
            self.last_truncation["interfaces"] = {"total": raw_count, "kept": len(effective_interfaces)}
        cases = self._prepare_cases(effective_interfaces)
        cases = self._expand_data_iterations(cases, csv_rows)

        # 回放噪声字段（对标 Keploy noisy field）：把时间戳/随机 ID 这类路径
        # 替换成哨兵，生成脚本比对时只校验字段存在、不校验取值。
        noise_paths = noise_fields_sb.normalize_noise_paths(noise_fields)
        matched_noise_paths = set()
        for case in cases:
            masked_response, matched, _ = noise_fields_sb.apply_noise_paths(
                case.get("expected_response"), noise_paths
            )
            case["expected_response"] = masked_response
            matched_noise_paths.update(matched)
        if noise_paths and not matched_noise_paths:
            self._warn("噪声字段未在任何用例的期望响应中命中，请检查路径写法")
        elif len(matched_noise_paths) < len(noise_paths):
            unmatched = [p for p in noise_paths if p not in matched_noise_paths]
            self._warn("噪声字段部分用例未命中: " + ", ".join(unmatched))

        safe_timeout = auto_reg.clamp_int(
            timeout, limits.default_timeout_seconds, limits.min_timeout_seconds, limits.max_timeout_seconds
        )
        if safe_timeout != auto_reg.to_int(timeout, safe_timeout):
            self._warn(f"超时时间已钳制到 {safe_timeout} 秒（上限 {limits.max_timeout_seconds}）")
        safe_retry = auto_reg.clamp_int(retry_times, 0, 0, limits.max_retry_times)
        if safe_retry != auto_reg.to_int(retry_times, safe_retry):
            self._warn(f"重试次数已钳制到 {safe_retry}（上限 {limits.max_retry_times}）")
        if verify_ssl is None:
            verify_ssl = limits.default_verify_ssl
        if not bool(verify_ssl):
            self._warn("已显式关闭 SSL 证书校验：HTTPS 存在中间人风险，请仅在可信网络下使用")

        req_format, fmt_warning = auto_reg.normalize_request_format(request_format)
        self._warn(fmt_warning)
        style_key, style_warning = auto_reg.resolve_template_style(template_style)
        self._warn(style_warning)

        if str(base_url or "").strip():
            ok, reason = auto_reg.validate_target_url(base_url)
            if not ok:
                self._warn(f"基础 URL 校验提示: {reason}")

        env_config = self._normalize_environment_config(environment_config, base_url)
        normalized_auth = auto_reg.normalize_auth_config(auth_config)
        self._warn(normalized_auth.get("mode_warning"))
        auth_headers, auth_warnings = auto_reg.build_auth_headers(normalized_auth)
        self._warn(auth_warnings)

        include = (
            limits.allow_credentials_in_artifacts if include_credentials is None else bool(include_credentials)
        )
        if include:
            self._warn("已显式开启「产物中保留凭据」：token/密码会写入生成脚本与下载件，仅限本地调试")
            for env_item in env_config.get("environments", {}).values():
                merged_headers = dict(env_item.get("headers", {}))
                merged_headers.update(auth_headers)
                env_item["headers"] = merged_headers

        redacted_auth, credential_env_vars, credential_warnings = auto_reg.redact_auth_config(
            normalized_auth, include_credentials=include
        )
        self._warn(credential_warnings)

        active_env = env_config.get("active_env", "custom")
        active_env_config = env_config.get("environments", {}).get(active_env, {})

        # 三层变量作用域（对标 MeterSphere）：环境级 < 集合级 < 临时（脚本 set）。
        # 集合级变量后放入并覆盖同名环境级变量；临时变量在运行时由 set 写入。
        env_variables = dict(active_env_config.get("variables") or {})
        merged_variables = dict(env_variables)
        merged_variables.update(variables or {})

        # 变量池与前后置脚本：在生成前静态校验，非法语法直接拒绝，绝不写进产物。
        # 脚本运行时走 ast 白名单（见 script_sandbox.RUNTIME_SOURCE），不使用 eval/exec。
        clean_variables, var_warnings = script_sb.normalize_variables(merged_variables)
        for warning in var_warnings:
            self._warn(warning)
        # 共享脚本片段（对标 Bruno 的脚本模块化）：include 片段名 在生成期展开后再校验。
        pre_script = self._expand_script_snippets(pre_script, script_snippets, "前置脚本")
        post_script = self._expand_script_snippets(post_script, script_snippets, "后置脚本")
        try:
            env_pre_lines = script_sb.validate_script(
                active_env_config.get("pre_script"), field="环境前置脚本"
            )
            env_post_lines = script_sb.validate_script(
                active_env_config.get("post_script"), field="环境后置脚本"
            )
            pre_lines = script_sb.validate_script(pre_script, field="前置脚本")
            post_lines = script_sb.validate_script(post_script, field="后置脚本")
        except script_sb.ScriptValidationError as exc:
            raise ValueError(f"脚本校验失败: {exc}") from exc
        # 执行顺序：环境前置 → 集合前置 → 请求 → 断言/提取 → 环境后置 → 集合后置。
        # 集合级脚本最后执行，保证「集合级覆盖环境级」的优先级语义。
        if env_pre_lines:
            pre_lines = ["# 环境级前置"] + env_pre_lines + pre_lines
        env_post_block = (["# 环境级后置"] + env_post_lines) if env_post_lines else []
        if env_post_block:
            post_lines = env_post_block + post_lines
        if clean_variables:
            self._warn("变量池的值会写入生成脚本与下载件（interface_manifest.json），请勿填入长期凭据")

        # 响应夹具与认证态自愈（对标 Cypress fixture / cy.session validate）。
        fixture_payloads = self._normalize_fixtures(fixtures)
        cases = self._resolve_fixture_references(cases, fixture_payloads)
        for case in cases:
            stub = case.get("stub") or {}
            if stub and stub.get("fixture") not in fixture_payloads:
                self._warn(f"用例 {case.get('case_id')} 的 stub 夹具 {stub.get('fixture')} 未随本次生成提供")
        auth_validate_expr = str(auth_validate or "").strip()[:500]
        if auth_validate_expr:
            try:
                script_sb.validate_script("expect " + auth_validate_expr, field="auth_validate")
            except script_sb.ScriptValidationError as exc:
                raise ValueError(f"auth_validate 表达式非法: {exc}") from exc
        safe_auth_retry = auto_reg.clamp_int(auth_retry, 1, 0, 3)

        # 结构化断言 / 提取参数：编译成受限 DSL 行，复用同一套 ast 白名单校验。
        # 提取行放在前置脚本之后（可拿到请求前变量），断言行放在后置脚本之前
        # （这样后置脚本能读到提取出的变量）。
        try:
            segments = assertion_rule_sb.build_script_segments(assertion_rules, extractors)
        except script_sb.ScriptValidationError as exc:
            raise ValueError(f"断言/提取规则校验失败: {exc}") from exc
        extract_script = segments["extract_script"]
        assert_script = segments["assert_script"]
        if extract_script:
            pre_lines = pre_lines + ["# 结构化提取参数"] + extract_script.splitlines()
        if assert_script:
            # 断言行放在环境后置之后、集合后置之前。
            if env_post_block:
                post_lines = env_post_block + assert_script.splitlines() + post_lines[len(env_post_block):]
            else:
                post_lines = assert_script.splitlines() + post_lines

        # 严格 JSON 会把 NaN/Infinity 静默清洗成 null：先把清洗动作变成可观测告警，
        # 再一并写进 config / manifest / 页面，绝不静默改写用户的期望响应（#417/R3-05）。
        # 非有限浮点只可能来自用户的接口数据（expected_response / headers），config 内均为规整值。
        for json_warn in auto_reg.json_warnings(cases):
            self._warn(json_warn)
        config = {
            "base_url": active_env_config.get("base_url") or self._normalize_base_url(base_url),
            "timeout": safe_timeout,
            "retry_times": safe_retry,
            "verify_ssl": bool(verify_ssl),
            "request_format": req_format,
            "template_style": style_key,
            "active_env": active_env,
            "environments": env_config.get("environments", {}),
            "default_headers": active_env_config.get("headers", {}),
            "auth": redacted_auth,
            "credential_env_vars": credential_env_vars,
            "allow_private_targets": limits.allow_private_targets,
            "max_response_body_chars": limits.max_response_body_chars,
            "max_header_value_chars": limits.max_header_value_chars,
            "max_retry_times": limits.max_retry_times,
            "protocols": list(auto_reg.get_protocols()),
            "variables": clean_variables,
            "variable_scope": {
                "environment": env_variables,
                "collection": {k: v for k, v in (variables or {}).items()},
                "priority": "临时(set) > 集合 > 环境",
            },
            "state_isolation": bool(state_isolation),
            "noise_fields": noise_paths,
            "noise_placeholder": noise_fields_sb.NOISE_PLACEHOLDER,
            "fixtures": fixture_payloads,
            "auth_validate": auth_validate_expr,
            "auth_retry": safe_auth_retry,
            "assertion_retry_rules": assertion_rule_sb.normalize_retry_rules_for_config(assertion_rules),
            "pre_script": "\n".join(pre_lines),
            "post_script": "\n".join(post_lines),
            "assertion_rules": assertion_rule_sb.normalize_rules_for_config(assertion_rules),
            "assertion_schemas": assertion_rule_sb.collect_schema_store(assertion_rules),
            "snapshot_store": assertion_rule_sb.collect_snapshot_store(assertion_rules),
            "extractors": assertion_rule_sb.normalize_extractors_for_config(extractors),
            "issue_url_pattern": env_config.get("issue_url_pattern", ""),
            "tms_url_pattern": env_config.get("tms_url_pattern", ""),
            "attachment_dir": os.path.join(self.test_dir, "attachments"),
            "stop_on_failure": bool(stop_on_failure),
            "notify_webhook": notification.validate_webhook(notify_webhook),
            "warnings": list(self.warnings),
            "truncation": deepcopy(self.last_truncation),
        }

        manifest = {
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "mode": mode,
            "config": config,
            "cases": cases,
            "input_signature": auto_reg.compute_signature(
                {"interfaces": effective_interfaces, "config": config}
            ),
            "config_snapshot": deepcopy(config),
            "registry_summary": auto_reg.get_registry_summary(),
            "warnings": list(self.warnings),
            "truncation": deepcopy(self.last_truncation),
        }

        files = {
            "interface_manifest.json": auto_reg.strict_json_dumps(manifest, indent=2),
        }
        for fixture_name, fixture_payload in fixture_payloads.items():
            files["fixtures/" + fixture_name] = (
                fixture_payload if isinstance(fixture_payload, str)
                else json.dumps(fixture_payload, ensure_ascii=False, indent=2)
            )

        spec = auto_reg.get_execution_modes().get(mode)
        renderer = auto_reg.get_framework_renderer(mode)
        if renderer:
            files[spec.target_file] = renderer(cases, config)
        elif mode == "pytest":
            files["test_interfaces.py"] = self._render_pytest_file(cases, config)
        elif mode == "unittest":
            files["test_interfaces.py"] = self._render_unittest_file(cases, config)
        elif mode == "requests_script":
            files["run_interfaces.py"] = self._render_requests_script(cases, config)
        else:
            raise ValueError(f"不支持的执行模式: {framework}")

        return files

    def save_test_files(self, test_files: Dict[str, str]) -> Dict[str, str]:
        """保存生成的测试文件"""
        known_generated_files = set(auto_reg.get_known_generated_files())

        for stale_name in known_generated_files - set(test_files.keys()):
            stale_path = os.path.join(self.test_dir, stale_name)
            if os.path.exists(stale_path):
                os.remove(stale_path)

        saved_files: Dict[str, str] = {}
        for filename, content in test_files.items():
            file_path = os.path.join(self.test_dir, filename)
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as file:
                file.write(content)
            saved_files[filename] = file_path

        return saved_files

    def run_tests(self, framework: str) -> Dict[str, Any]:
        """运行测试用例"""
        mode = self._normalize_execution_mode(framework)
        requested_mode = mode
        runner_note = ""

        if mode == "unittest":
            command = [sys.executable, "-m", "unittest", "test_interfaces", "-v"]
        elif mode == "pytest":
            if self._is_runtime_module_available("pytest"):
                command = [sys.executable, "-m", "pytest", "test_interfaces.py", "-q", "-s"]
            else:
                fallback_error = self._prepare_requests_script_fallback()
                if fallback_error:
                    return self._build_runner_error(fallback_error)
                mode = "requests_script"
                runner_note = "当前环境缺少 pytest，已自动降级为 requests脚本 执行。"
                command = [sys.executable, "run_interfaces.py"]
        elif mode == "requests_script":
            command = [sys.executable, "run_interfaces.py"]
        else:
            return self._build_runner_error(f"不支持的执行模式: {framework}")

        results = self._run_command(command, mode)
        results["requested_mode"] = requested_mode
        results["executed_mode"] = mode
        if runner_note:
            results["runner_note"] = runner_note
            output = results.get("output") or ""
            results["output"] = f"{runner_note}\n{output}".strip()
        self._enrich_results(results)
        return results

    def _enrich_results(self, results: Dict[str, Any]) -> Dict[str, Any]:
        """补失败归类、链接渲染、执行历史（对标 Allure 的 Categories/Links/History）。"""
        details = [d for d in (results.get("test_details") or []) if isinstance(d, dict)]
        failure_categories.apply_categories(details)
        manifest = self._load_manifest()
        config = manifest.get("config") or {}
        link_config = {
            "issue_url_pattern": config.get("issue_url_pattern", ""),
            "tms_url_pattern": config.get("tms_url_pattern", ""),
        }
        for detail in details:
            detail.update(failure_categories.resolve_case_links(detail, link_config))
        try:
            run_history.append_run(results)
        except Exception:
            # 历史记录失败不影响执行结果本身
            pass
        try:
            webhook = str(config.get("notify_webhook") or "")
            if webhook:
                notification.send_webhook(webhook, notification.build_summary(results))
        except Exception:
            # 通知失败同样不影响执行结果
            pass
        return results

    @staticmethod
    def _is_runtime_module_available(module_name: str) -> bool:
        """检查运行环境是否存在指定模块。"""
        return importlib.util.find_spec(module_name) is not None

    def _prepare_requests_script_fallback(self) -> str:
        """在缺少 pytest 时，基于 manifest 补生成 requests 脚本用于执行。"""
        manifest = self._load_manifest()
        cases = manifest.get("cases")
        config = manifest.get("config")
        if not isinstance(cases, list) or not cases:
            return "当前环境缺少 pytest，且未找到可降级执行的用例清单，请先重新生成测试用例。"
        if not isinstance(config, dict):
            return "当前环境缺少 pytest，且未找到可降级执行的配置清单，请先重新生成测试用例。"

        fallback_path = os.path.join(self.test_dir, "run_interfaces.py")
        try:
            with open(fallback_path, "w", encoding="utf-8") as file:
                file.write(self._render_requests_script(cases, config))
        except Exception as exc:
            return f"当前环境缺少 pytest，生成降级执行脚本失败: {exc}"
        return ""

    def generate_html_report(self, test_results: Dict[str, Any], framework: str) -> str:
        """生成简单 HTML 测试报告"""
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        total = test_results.get("total", 0)
        passed = test_results.get("passed", 0)
        failed = test_results.get("failed", 0)
        errors = test_results.get("errors", 0)
        success_rate = (passed / total * 100) if total else 0
        framework_escaped = html.escape(str(framework))

        html_content = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>接口自动化测试报告</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 24px; background: #f3f5f7; }}
        .container {{ max-width: 1100px; margin: 0 auto; background: #fff; border-radius: 12px; padding: 24px; }}
        .metrics {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 24px 0; }}
        .card {{ background: #fafbfc; border-radius: 10px; padding: 16px; border-left: 4px solid #1f77b4; }}
        .value {{ font-size: 28px; font-weight: bold; margin-top: 8px; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 24px; }}
        th, td {{ padding: 12px; border-bottom: 1px solid #eee; text-align: left; }}
        th {{ background: #fafbfc; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>接口自动化测试报告</h1>
        <p>执行模式: {framework_escaped} | 生成时间: {timestamp}</p>
        <p>成功率: {success_rate:.1f}%</p>
        <div class="metrics">
            <div class="card"><div>总用例</div><div class="value">{total}</div></div>
            <div class="card"><div>通过</div><div class="value">{passed}</div></div>
            <div class="card"><div>失败</div><div class="value">{failed}</div></div>
            <div class="card"><div>错误</div><div class="value">{errors}</div></div>
        </div>
        <table>
            <tr><th>接口</th><th>方法</th><th>路径</th><th>状态</th><th>状态码</th><th>响应时间</th></tr>
            {self._generate_report_rows(test_results.get("test_details", []))}
        </table>
    </div>
</body>
</html>
"""
        report_path = os.path.join(
            self.report_dir, f"test_report_{int(time.time())}_{uuid.uuid4().hex[:8]}.html"
        )
        with open(report_path, "w", encoding="utf-8") as file:
            file.write(html_content)
        return report_path

    def build_excel_template_bytes(self) -> bytes:
        """构建 Excel 模板（pandas 按需加载，仅界面侧调用）"""
        import pandas as pd

        example_data = pd.DataFrame(
            [
                {
                    "接口名称": "用户登录",
                    "请求方法": "POST",
                    "接口路径": "/api/login",
                    "接口描述": "用户登录接口",
                    "请求头": '{"Content-Type": "application/json"}',
                    "请求参数": '{"username": "test", "password": "123456"}',
                    "期望状态码": 200,
                    "期望响应": '{"code": 0, "message": "success"}',
                },
                {
                    "接口名称": "获取用户信息",
                    "请求方法": "GET",
                    "接口路径": "/api/user/{id}",
                    "接口描述": "获取用户信息",
                    "请求头": '{"Authorization": "Bearer token"}',
                    "请求参数": '{"id": 1}',
                    "期望状态码": 200,
                    "期望响应": '{"id": 1, "name": "test"}',
                },
            ]
        )
        buffer = io.BytesIO()
        example_data.to_excel(buffer, index=False, engine="openpyxl")
        return buffer.getvalue()

    def build_json_template(self) -> str:
        """构建 JSON 模板"""
        example = {
            "base_url": "https://example.com",
            "interfaces": [
                {
                    "name": "用户登录",
                    "method": "POST",
                    "path": "/api/login",
                    "description": "用户登录接口",
                    "headers": {"Content-Type": "application/json"},
                    "body": {"username": "test", "password": "123456"},
                    "expected_status": 200,
                    "expected_response": {"code": 0, "message": "success"},
                }
            ],
        }
        return json.dumps(example, ensure_ascii=False, indent=2)

    def build_text_template(self) -> str:
        """构建文本模板"""
        return """接口名称: 用户登录
请求方法: POST
接口路径: /api/login
接口描述: 用户登录接口
请求头: {"Content-Type": "application/json"}
请求参数: {"username": "test", "password": "123456"}
期望状态码: 200
期望响应: {"code": 0, "message": "success"}
---
接口名称: 获取用户信息
请求方法: GET
接口路径: /api/user/{id}
接口描述: 获取用户信息
请求参数: {"id": 1}
期望状态码: 200
期望响应: {"id": 1, "name": "test"}"""

    def build_openapi_template(self) -> str:
        """构建 OpenAPI JSON 模板"""
        example = self._build_openapi_example()
        return json.dumps(example, ensure_ascii=False, indent=2)

    def build_openapi_yaml_template(self) -> str:
        """构建 OpenAPI YAML 模板"""
        example = self._build_openapi_example()
        try:
            import yaml  # type: ignore
        except ImportError:
            return json.dumps(example, ensure_ascii=False, indent=2)
        return yaml.safe_dump(example, allow_unicode=True, sort_keys=False)

    def build_curl_template(self) -> str:
        """构建 curl 导入模板"""
        return """curl -X POST 'https://example.com/api/login' \\
  -H 'Content-Type: application/json' \\
  -H 'Authorization: Bearer your-token' \\
  -d '{"username":"test","password":"123456"}'

curl -X GET 'https://example.com/api/user/1?verbose=true' \\
  -H 'Accept: application/json'"""

    def build_postman_template(self) -> str:
        """构建 Postman Collection 模板"""
        return json.dumps(self._build_postman_example(), ensure_ascii=False, indent=2)

    def build_har_template(self) -> str:
        """构建 HAR 模板"""
        return json.dumps(self._build_har_example(), ensure_ascii=False, indent=2)

    def build_apifox_template(self) -> str:
        """构建 Apifox 模板"""
        return json.dumps(self._build_apifox_example(), ensure_ascii=False, indent=2)

    def build_bruno_template(self) -> str:
        """构建 Bruno .bru 模板"""
        return """meta {
  name: 用户登录
  type: http
  seq: 1
}

post {
  url: https://example.com/api/login
  body: json
  auth: none
}

headers {
  Content-Type: application/json
  Authorization: Bearer your-token
}

body:json {
  {
    "username": "test",
    "password": "123456"
  }
}

tests {
  status: 200
}"""

    def build_insomnia_template(self) -> str:
        """构建 Insomnia 导出模板"""
        return json.dumps(self._build_insomnia_example(), ensure_ascii=False, indent=2)

    def build_environment_template(self) -> str:
        """构建多环境模板"""
        example = {
            "active_env": "dev",
            "issue_url_pattern": "https://jira.example.org/browse/{}",
            "tms_url_pattern": "https://tms.example.org/case/{}",
            "environments": {
                "dev": {
                    "base_url": "https://dev.example.com",
                    "headers": {
                        "X-Env": "dev"
                    }
                },
                "staging": {
                    "base_url": "https://staging.example.com",
                    "headers": {
                        "X-Env": "staging"
                    }
                },
                "prod": {
                    "base_url": "https://example.com",
                    "headers": {
                        "X-Env": "prod"
                    }
                }
            }
        }
        return json.dumps(example, ensure_ascii=False, indent=2)

    def build_auth_template(self) -> str:
        """构建鉴权模板"""
        example = {
            "enabled": True,
            "type": "bearer",
            "header_name": "Authorization",
            "prefix": "Bearer ",
            "token": "your-token",
            "api_key_name": "X-API-Key",
            "api_key_value": "your-api-key",
            "username": "tester",
            "password": "123456",
            "custom_header_name": "X-Custom-Auth",
            "custom_header_value": "custom-auth-value"
        }
        return json.dumps(example, ensure_ascii=False, indent=2)

    def export_collection(
        self,
        interfaces: List[Dict[str, Any]],
        *,
        name: str = "qa-toolkit-collection",
        base_url: str = "",
        config: Optional[Dict[str, Any]] = None,
    ) -> str:
        """把当前接口清单导出为可复用的本地集合 JSON。

        产物带 ``interfaces`` 节点，可直接通过现有「JSON / Apifox / Postman」导入入口
        重新加载；可选携带配置快照，方便下次回归时还原执行参数。
        """
        payload: Dict[str, Any] = {
            "schema": "qa-toolkit/collection-v1",
            "name": str(name or "qa-toolkit-collection")[:200],
            "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "base_url": str(base_url or ""),
            "interfaces": list(interfaces or []),
        }
        if config:
            payload["config"] = deepcopy(config)
        return auto_reg.strict_json_dumps(payload, indent=2)

    def export_collection_directory(
        self,
        interfaces: List[Dict[str, Any]],
        *,
        name: str = "qa-toolkit-collection",
        base_url: str = "",
        config: Optional[Dict[str, Any]] = None,
    ) -> bytes:
        """把接口清单导出为「集合即目录」ZIP（对标 Bruno 的集合即文件夹）。

        每个接口一个可读 YAML（`interfaces/NNN-名称.yaml`）+ `README.md` 索引 +
        `collection.yaml` 元数据。YAML 可 diff、可直接进 Git 评审；
        解压后既可整包从「ZIP」入口重导，也可只改单个 YAML 再合并。
        """
        import io
        import zipfile

        import yaml

        items = [dict(item or {}) for item in (interfaces or [])]
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        index_lines = [
            f"# {name}",
            "",
            f"- base_url: {base_url or '（未设置）'}",
            f"- 导出时间: {stamp}",
            f"- 接口数: {len(items)}",
            "",
            "| # | 名称 | 方法 | 路径 | 文件 |",
            "| --- | --- | --- | --- | --- |",
        ]
        file_refs: List[str] = []
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for index, item in enumerate(items, start=1):
                slug = self._clean_text(item.get("name") or "") or f"interface-{index}"
                slug = re.sub(r"[^0-9A-Za-z一-龥_-]+", "-", slug)[:40].strip("-") or f"interface-{index}"
                file_name = f"interfaces/{index:03d}-{slug}.yaml"
                file_refs.append(file_name)
                body = yaml.safe_dump(
                    item, allow_unicode=True, sort_keys=False, default_flow_style=False
                )
                archive.writestr(file_name, body)
                index_lines.append(
                    f"| {index} | {item.get('name', '')} | {item.get('method', 'GET')} "
                    f"| {item.get('path', '')} | `{file_name}` |"
                )
            meta: Dict[str, Any] = {
                "schema": "qa-toolkit/collection-dir-v1",
                "name": str(name or "qa-toolkit-collection")[:200],
                "base_url": str(base_url or ""),
                "exported_at": stamp,
                "interfaces": file_refs,
            }
            if config:
                meta["config"] = deepcopy(config)
            archive.writestr(
                "collection.yaml",
                yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, default_flow_style=False),
            )
            archive.writestr("README.md", "\n".join(index_lines) + "\n")
        return buffer.getvalue()

    def parse_collection_zip(self, file_path: str) -> List[Dict[str, Any]]:
        """读取「集合即目录」ZIP：优先按 collection.yaml 的文件清单，否则扫 interfaces/ 目录。"""
        import zipfile

        import yaml

        items: List[Dict[str, Any]] = []
        with zipfile.ZipFile(file_path) as archive:
            names = set(archive.namelist())
            refs: List[str] = []
            if "collection.yaml" in names:
                try:
                    meta = yaml.safe_load(archive.read("collection.yaml").decode("utf-8")) or {}
                except Exception:
                    meta = {}
                raw_refs = meta.get("interfaces")
                if isinstance(raw_refs, list):
                    refs = [str(r) for r in raw_refs if str(r) in names]
                if isinstance(meta.get("interfaces"), list) and not refs:
                    # 兼容「interfaces 直接内联对象列表」的写法
                    inline = [x for x in meta["interfaces"] if isinstance(x, dict)]
                    if inline:
                        return [self._normalize_interface(item) for item in inline]
                if meta.get("base_url"):
                    self.last_parse_meta["detected_base_url"] = self._clean_text(meta.get("base_url"))
            if not refs:
                refs = sorted(
                    n for n in names
                    if n.startswith("interfaces/") and n.endswith((".yaml", ".yml"))
                )
            for ref in refs:
                try:
                    data = yaml.safe_load(archive.read(ref).decode("utf-8"))
                except Exception:
                    continue
                if isinstance(data, dict):
                    items.append(self._normalize_interface(data))
        return items

    def build_script_template(self) -> Dict[str, str]:
        """前后置脚本示例模板（受限 DSL，非完整 Python）。"""
        return {
            "variables": '{\n  "tenant": "demo",\n  "page_size": 20\n}',
            "pre_script": (
                "# 每个用例发送前执行，set 写入变量池\n"
                "set ts = now()\n"
                "set nonce = random_str(12)\n"
            ),
            "post_script": (
                "# 每个用例收到响应后执行，expect 作为断言\n"
                "expect status == 200\n"
                "# set token = json_path(response_body, \"data.token\")\n"
            ),
        }

    def _build_openapi_example(self) -> Dict[str, Any]:
        """构建 OpenAPI 示例对象"""
        return {
            "openapi": "3.0.0",
            "info": {"title": "Sample API", "version": "1.0.0"},
            "servers": [{"url": "https://example.com"}],
            "paths": {
                "/api/login": {
                    "post": {
                        "summary": "用户登录",
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "required": ["username", "password"],
                                        "properties": {
                                            "username": {"type": "string", "example": "test"},
                                            "password": {"type": "string", "example": "123456"},
                                        },
                                    }
                                }
                            },
                        },
                        "responses": {
                            "200": {
                                "description": "success",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "code": {"type": "integer", "example": 0},
                                                "message": {"type": "string", "example": "success"},
                                            },
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            },
        }

    def _build_postman_example(self) -> Dict[str, Any]:
        """构建 Postman Collection 示例对象"""
        return {
            "info": {
                "name": "接口自动化测试示例集合",
                "_postman_id": "sample-collection-id",
                "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
            },
            "variable": [
                {"key": "baseUrl", "value": "https://example.com"},
                {"key": "token", "value": "your-token"},
            ],
            "item": [
                {
                    "name": "用户登录",
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Content-Type", "value": "application/json"},
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": '{\n  "username": "test",\n  "password": "123456"\n}',
                            "options": {"raw": {"language": "json"}},
                        },
                        "url": {
                            "raw": "{{baseUrl}}/api/login",
                            "host": ["{{baseUrl}}"],
                            "path": ["api", "login"],
                        },
                        "description": "用户登录接口",
                    },
                    "response": [
                        {
                            "name": "success",
                            "status": "OK",
                            "code": 200,
                            "body": '{\n  "code": 0,\n  "message": "success"\n}',
                        }
                    ],
                },
                {
                    "name": "获取用户信息",
                    "request": {
                        "method": "GET",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token}}"},
                        ],
                        "url": {
                            "raw": "{{baseUrl}}/api/user/1?verbose=true",
                            "host": ["{{baseUrl}}"],
                            "path": ["api", "user", "1"],
                            "query": [
                                {"key": "verbose", "value": "true"},
                            ],
                        },
                        "description": "获取用户信息接口",
                    },
                },
            ],
        }

    def _build_har_example(self) -> Dict[str, Any]:
        """构建 HAR 示例对象"""
        return {
            "log": {
                "version": "1.2",
                "creator": {"name": "Codex", "version": "1.0"},
                "entries": [
                    {
                        "startedDateTime": "2026-04-03T09:00:00.000Z",
                        "time": 120,
                        "request": {
                            "method": "POST",
                            "url": "https://example.com/api/login",
                            "httpVersion": "HTTP/1.1",
                            "headers": [
                                {"name": "Content-Type", "value": "application/json"},
                            ],
                            "queryString": [],
                            "postData": {
                                "mimeType": "application/json",
                                "text": '{"username":"test","password":"123456"}',
                            },
                        },
                        "response": {
                            "status": 200,
                            "statusText": "OK",
                            "httpVersion": "HTTP/1.1",
                            "headers": [
                                {"name": "Content-Type", "value": "application/json"},
                            ],
                            "content": {
                                "size": 36,
                                "mimeType": "application/json",
                                "text": '{"code":0,"message":"success"}',
                            },
                        },
                        "comment": "用户登录",
                    },
                    {
                        "startedDateTime": "2026-04-03T09:00:02.000Z",
                        "time": 80,
                        "request": {
                            "method": "GET",
                            "url": "https://example.com/api/user/1?verbose=true",
                            "httpVersion": "HTTP/1.1",
                            "headers": [
                                {"name": "Accept", "value": "application/json"},
                            ],
                            "queryString": [
                                {"name": "verbose", "value": "true"},
                            ],
                        },
                        "response": {
                            "status": 200,
                            "statusText": "OK",
                            "httpVersion": "HTTP/1.1",
                            "headers": [
                                {"name": "Content-Type", "value": "application/json"},
                            ],
                            "content": {
                                "size": 28,
                                "mimeType": "application/json",
                                "text": '{"id":1,"name":"test-user"}',
                            },
                        },
                        "comment": "获取用户信息",
                    },
                ],
            }
        }

    def _build_apifox_example(self) -> Dict[str, Any]:
        """构建 Apifox 示例对象"""
        example = self._build_openapi_example()
        example["info"]["title"] = "Apifox Sample API"
        example["info"]["description"] = "Apifox 导出示例，结构兼容 OpenAPI"
        example["x-apifox"] = {
            "projectId": "sample-project-id",
            "folderId": "sample-folder-id",
            "exportedAt": "2026-04-03T00:00:00Z",
        }
        return example

    def _build_insomnia_example(self) -> Dict[str, Any]:
        """构建 Insomnia 导出示例对象"""
        return {
            "_type": "export",
            "__export_format": 4,
            "__export_date": "2026-04-03T00:00:00.000Z",
            "__export_source": "insomnia.desktop.app:v10.0.0",
            "resources": [
                {
                    "_id": "wrk_sample",
                    "_type": "workspace",
                    "name": "接口自动化测试示例",
                },
                {
                    "_id": "env_sample",
                    "_type": "environment",
                    "parentId": "wrk_sample",
                    "name": "Base Environment",
                    "data": {
                        "base_url": "https://example.com",
                        "token": "your-token",
                    },
                },
                {
                    "_id": "req_login",
                    "_type": "request",
                    "parentId": "wrk_sample",
                    "name": "用户登录",
                    "method": "POST",
                    "url": "{{ _.base_url }}/api/login",
                    "headers": [
                        {"name": "Content-Type", "value": "application/json"},
                        {"name": "Authorization", "value": "Bearer {{ _.token }}"},
                    ],
                    "body": {
                        "mimeType": "application/json",
                        "text": '{\n  "username": "test",\n  "password": "123456"\n}',
                    },
                    "description": "用户登录接口",
                },
                {
                    "_id": "res_login",
                    "_type": "response",
                    "parentId": "req_login",
                    "statusCode": 200,
                    "body": '{\n  "code": 0,\n  "message": "success"\n}',
                },
                {
                    "_id": "req_user",
                    "_type": "request",
                    "parentId": "wrk_sample",
                    "name": "获取用户信息",
                    "method": "GET",
                    "url": "{{ _.base_url }}/api/user/1?verbose=true",
                    "headers": [
                        {"name": "Accept", "value": "application/json"},
                    ],
                    "description": "获取用户信息接口",
                },
            ],
        }

    @staticmethod
    def _normalize_case_timeout(value: Any) -> Optional[int]:
        """用例级超时（秒），None 表示沿用全局配置。"""
        if value in (None, "", 0):
            return None
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("用例 timeout 必须是整数秒") from exc
        if number < 1 or number > 300:
            raise ValueError("用例 timeout 必须在 1-300 秒之间")
        return number

    @staticmethod
    def _normalize_skip_if(value: Any) -> str:
        """声明式跳过条件：复用受限 DSL 做静态校验，运行期由沙箱求值。"""
        text = str(value or "").strip()[:500]
        if not text:
            return ""
        try:
            script_sb.validate_script("expect " + text, field="skip_if")
        except script_sb.ScriptValidationError as exc:
            raise ValueError(f"skip_if 表达式非法: {exc}") from exc
        return text

    @staticmethod
    def _normalize_poll(value: Any) -> Dict[str, Any]:
        """轮询断言配置（接口版 expect.poll，对标 Playwright web-first assertions）。

        显式声明才启用；默认关闭，保证「一次请求一次断言」的确定性不被破坏。
        expression 走受限 DSL 静态校验，间隔/次数/超时都有硬上限，防止把单机跑挂。
        """
        if value in (None, "", {}, False):
            return {}
        if not isinstance(value, dict):
            raise ValueError("poll 必须是对象")
        expression = str(value.get("expression") or "").strip()[:500]
        if not expression:
            raise ValueError("poll.expression 不能为空")
        try:
            script_sb.validate_script("expect " + expression, field="poll.expression")
        except script_sb.ScriptValidationError as exc:
            raise ValueError(f"poll.expression 非法: {exc}") from exc
        interval = auto_reg.clamp_int(value.get("interval_ms", 500), 500, 100, 5000)
        max_attempts = auto_reg.clamp_int(value.get("max_attempts", 10), 10, 1, 30)
        timeout = auto_reg.clamp_int(value.get("timeout_ms", 10000), 10000, 1000, 60000)
        return {
            "expression": expression,
            "interval_ms": interval,
            "max_attempts": max_attempts,
            "timeout_ms": timeout,
        }

    @staticmethod
    def _normalize_tags(value: Any) -> List[str]:
        """用例标签（对标 Playwright @tag）：支持数组或逗号串，统一小写去 @ 前缀。"""
        raw: List[str] = []
        if isinstance(value, str):
            raw = [item.strip() for item in value.split(",")]
        elif isinstance(value, (list, tuple)):
            raw = [str(item).strip() for item in value]
        result: List[str] = []
        for item in raw:
            tag = item.lstrip("@").strip().lower()
            if tag and len(tag) <= 40 and tag not in result:
                result.append(tag)
            if len(result) >= 20:
                break
        return result

    @staticmethod
    def _normalize_carry_over(value: Any) -> List[str]:
        """显式跨用例传值白名单：默认隔离，只有点名的变量带到下一个用例。"""
        if value in (None, "", False) or value == [] or value == ():
            return []
        if isinstance(value, str):
            raw = [value]
        elif isinstance(value, (list, tuple)):
            raw = list(value)
        else:
            raise ValueError("carry_over 必须是字符串或字符串数组")
        result: List[str] = []
        for item in raw:
            name = str(item or "").strip()
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,199}", name) or "__" in name:
                raise ValueError(f"carry_over 变量名非法: {name[:40]}")
            if name not in result:
                result.append(name)
            if len(result) >= 20:
                break
        return result

    @staticmethod
    def _normalize_fixtures(value: Any) -> Dict[str, Any]:
        """响应夹具：固定名字 + 体积上限，写进生成目录的 fixtures/ 子目录。"""
        if value in (None, "", {}, False):
            return {}
        if not isinstance(value, dict):
            raise ValueError("fixtures 必须是对象（文件名 -> 内容）")
        cleaned: Dict[str, Any] = {}
        for name, payload in value.items():
            filename = str(name or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", filename) or ".." in filename:
                raise ValueError(f"夹具文件名非法: {filename[:40]}")
            if not filename.lower().endswith((".json", ".txt", ".csv")):
                raise ValueError(f"夹具仅支持 .json/.txt/.csv: {filename[:40]}")
            serialized = json.dumps(payload, ensure_ascii=False, allow_nan=False)
            if len(serialized) > 200000:
                raise ValueError(f"夹具 {filename} 超过 200000 字符上限")
            cleaned[filename] = payload
            if len(cleaned) >= 50:
                break
        return cleaned

    @staticmethod
    def _resolve_fixture_references(cases: List[Dict[str, Any]], fixtures: Dict[str, Any]) -> List[Dict[str, Any]]:
        """把 expected_response / body 中的 {\"fixture\": \"x.json\"} 替换为夹具内容。"""
        def resolve(value: Any) -> Any:
            if isinstance(value, dict):
                if len(value) == 1 and isinstance(value.get("fixture"), str):
                    name = value["fixture"]
                    return deepcopy(fixtures[name]) if name in fixtures else deepcopy(value)
                return {key: resolve(item) for key, item in value.items()}
            if isinstance(value, list):
                return [resolve(item) for item in value]
            return value

        for case in cases:
            for field in ("expected_response", "body"):
                if field in case and case[field] is not None:
                    case[field] = resolve(case[field])
        return cases

    @staticmethod
    def _normalize_assert_requests(value: Any) -> List[Dict[str, Any]]:
        """请求级断言：断言本次执行实际发出的请求（次数 / query / body）。"""
        if value in (None, "", False):
            return []
        if not isinstance(value, list) or len(value) > 20:
            raise ValueError("assert_requests 必须是数组且不超过 20 条")
        result: List[Dict[str, Any]] = []
        for item in value:
            if not isinstance(item, dict):
                raise ValueError("assert_requests 每条必须是对象")
            method = str(item.get("method") or "GET").strip().upper()
            if method not in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"):
                raise ValueError(f"assert_requests.method 非法: {method[:20]}")
            path_glob = str(item.get("path_glob") or item.get("path") or "").strip()[:300]
            if not path_glob:
                raise ValueError("assert_requests.path_glob 不能为空")
            count_min = auto_reg.clamp_int(item.get("count_min", 1), 1, 0, 1000)
            count_max = auto_reg.clamp_int(item.get("count_max", 0), 0, 0, 1000)
            if count_max and count_max < count_min:
                raise ValueError("assert_requests.count_max 不能小于 count_min")
            query = item.get("query") if isinstance(item.get("query"), dict) else {}
            body_jq = str(item.get("body_jq") or "").strip()[:500]
            if body_jq:
                try:
                    assertion_rule_sb.compile_assertion_rules(
                        [{"source": "jq", "expression": body_jq, "operator": "exists"}], None
                    )
                except script_sb.ScriptValidationError as exc:
                    raise ValueError(f"assert_requests.body_jq 非法: {exc}") from exc
            result.append({
                "method": method,
                "path_glob": path_glob,
                "count_min": count_min,
                "count_max": count_max,
                "query": query,
                "body_jq": body_jq,
                "description": str(item.get("description") or "").strip()[:200],
            })
        return result

    @staticmethod
    def _normalize_stub(value: Any) -> Dict[str, Any]:
        """执行期路由 stub：默认关闭，必须给出夹具名与路由白名单。"""
        if value in (None, "", {}, False):
            return {}
        if not isinstance(value, dict):
            raise ValueError("stub 必须是对象")
        fixture = str(value.get("fixture") or "").strip()
        if not fixture or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", fixture):
            raise ValueError("stub.fixture 必须是合法夹具文件名")
        routes = value.get("routes")
        if not isinstance(routes, list) or not routes or len(routes) > 20:
            raise ValueError("stub.routes 必须是 1-20 条路由白名单")
        clean_routes = []
        for route in routes:
            text = str(route or "").strip()[:300]
            if text and text not in clean_routes:
                clean_routes.append(text)
        if not clean_routes:
            raise ValueError("stub.routes 不能为空")
        return {
            "fixture": fixture,
            "routes": clean_routes,
            "status_code": auto_reg.clamp_int(value.get("status_code", 200), 200, 100, 599),
        }

    def _normalize_interface(self, raw_interface: Dict[str, Any]) -> Dict[str, Any]:
        """归一化接口定义"""
        if not isinstance(raw_interface, dict):
            raise ValueError("接口定义必须是对象")

        path = self._clean_text(raw_interface.get("path") or raw_interface.get("url"))
        if not path:
            raise ValueError("接口路径不能为空")

        method, method_warning = auto_reg.normalize_method(raw_interface.get("method"), "GET")
        self._warn(method_warning)

        headers, header_warnings = auto_reg.sanitize_headers(
            self._ensure_mapping(raw_interface.get("headers"))
        )
        self._warn(header_warnings)
        parameters = raw_interface.get("parameters")
        path_params = self._ensure_mapping(raw_interface.get("path_params"))
        query_params = self._ensure_mapping(raw_interface.get("query_params"))
        body = raw_interface.get("body")
        if body is None and raw_interface.get("request_body") is not None:
            body = raw_interface.get("request_body")

        if body is None and raw_interface.get("data") is not None:
            body = raw_interface.get("data")

        if parameters is None and raw_interface.get("请求参数") is not None:
            parameters = raw_interface.get("请求参数")

        path_placeholders = set(re.findall(r"\{([^}]{1,200})\}", path))
        if isinstance(parameters, dict):
            temp_parameters = deepcopy(parameters)
            for key in list(temp_parameters.keys()):
                if key in path_placeholders and key not in path_params:
                    path_params[key] = temp_parameters.pop(key)

            if method == "GET":
                if not query_params:
                    query_params = temp_parameters
            elif body is None and not query_params:
                body = temp_parameters

        if parameters is None:
            if method == "GET":
                parameters = {**path_params, **query_params}
            elif isinstance(body, dict):
                parameters = {**path_params, **query_params, **body}
            elif body is not None:
                parameters = body
            else:
                parameters = {**path_params, **query_params}

        request_format = self._normalize_request_format(
            raw_interface.get("request_format")
            or raw_interface.get("body_type")
            or self._infer_request_format(headers, body)
        )
        raw_input_status = raw_interface.get("expected_status")
        expected_status, status_info = self._validate_expected_status(raw_input_status)
        # 保真：非法原始值留给下游（如接口研发辅助的文档体检）继续判定风险，
        # 但本工具生成脚本仍使用回落后的合法状态码，不发畸形请求。
        raw_status = raw_interface.get("raw_expected_status")
        if raw_status is None and not status_info["valid"]:
            raw_status = raw_input_status

        expected_response = raw_interface.get("expected_response")
        if isinstance(expected_response, str):
            parsed_expected = self.parse_json_field(expected_response)
            expected_response = parsed_expected if parsed_expected != "" else expected_response

        tags = self._normalize_tags(raw_interface.get("tags"))
        poll = self._normalize_poll(raw_interface.get("poll"))

        return {
            "name": self._clean_text(raw_interface.get("name")) or f"{method} {path}",
            "method": method,
            "path": path,
            "description": self._clean_text(raw_interface.get("description")),
            "headers": headers,
            "parameters": parameters,
            "path_params": path_params,
            "query_params": query_params,
            "body": body,
            "expected_status": expected_status,
            "raw_expected_status": raw_status,
            "status_bucket": status_info["label"],
            "status_valid": status_info["valid"],
            "expected_response": expected_response if expected_response is not None else {},
            "request_format": request_format,
            "tags": tags,
            "source": self._clean_text(raw_interface.get("source")),
            "issue": self._clean_text(raw_interface.get("issue") or raw_interface.get("issue_id")),
            "tms": self._clean_text(raw_interface.get("tms") or raw_interface.get("tms_id")),
            "docs": self._clean_text(raw_interface.get("docs") or raw_interface.get("documentation"))[:2000],
            "response_example": self._clip_json_example(raw_interface.get("response_example")),
            "enabled": raw_interface.get("enabled") is not False,
            "continue_on_failure": bool(raw_interface.get("continue_on_failure", False)),
            "timeout": self._normalize_case_timeout(raw_interface.get("timeout")),
            "skip_if": self._normalize_skip_if(raw_interface.get("skip_if")),
            "poll": poll,
            "xfail": bool(raw_interface.get("xfail", False)),
            "carry_over": self._normalize_carry_over(raw_interface.get("carry_over")),
            "reuse_session": bool(raw_interface.get("reuse_session", False)),
            "assert_requests": self._normalize_assert_requests(raw_interface.get("assert_requests")),
            "stub": self._normalize_stub(raw_interface.get("stub")),
        }

    def _expand_script_snippets(
        self,
        script: Optional[str],
        snippets: Optional[Dict[str, Any]],
        field: str = "脚本",
    ) -> str:
        """展开脚本里的 ``include 片段名`` 行（对标 Bruno 共享 .js 脚本文件）。"""
        if not snippets or not script:
            return script or ""
        lines: List[str] = []
        for raw in str(script).splitlines():
            stripped = raw.strip()
            if stripped.startswith("include "):
                name = stripped[8:].strip()
                if not re.match(r"^[A-Za-z_][A-Za-z0-9_]{0,40}$", name):
                    raise ValueError(f"{field}的 include 名称非法: {name[:40]}")
                body = snippets.get(name)
                if body is None:
                    raise ValueError(f"{field}引用了未定义的脚本片段: {name}")
                lines.append(f"# include {name}")
                lines.extend(str(body).splitlines())
            else:
                lines.append(raw)
        joined = "\n".join(lines)
        if len(joined) > 8000:
            raise ValueError(f"{field}片段展开后过长（上限 8000 字符）")
        return joined

    def _clip_json_example(self, value: Any) -> Any:
        """示例响应字段：保留 JSON 可表达结构，超限退化为截断字符串。"""
        if value in (None, "", {}, []):
            return None
        try:
            serialized = json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError):
            return str(value)[:2000]
        return value if len(serialized) <= 5000 else serialized[:2000]

    def _prepare_cases(self, interfaces: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """准备生成和执行时使用的标准用例"""
        cases: List[Dict[str, Any]] = []
        for index, interface in enumerate(interfaces, start=1):
            case = self._normalize_interface(interface)
            if not case["enabled"]:
                self._warn(f"用例 {case['name']} 已禁用（enabled=false），生成时跳过")
                continue
            case_id = f"case_{index:03d}"
            case["case_id"] = case_id
            case["test_name"] = self._build_test_name(case_id, case["name"])
            cases.append(case)
        return cases

    def _expand_data_iterations(
        self,
        cases: List[Dict[str, Any]],
        csv_rows: Optional[List[Dict[str, Any]]],
        *,
        max_rows: int = 50,
        max_expanded: int = 300,
    ) -> List[Dict[str, Any]]:
        """数据驱动（对标 Bruno Collection Runner 的 CSV 迭代）：每行一组变量，用例按行展开。

        展开后的用例带 ``iteration`` / ``iteration_vars``，运行时行变量覆盖同名变量池变量。
        """
        if not csv_rows:
            return cases
        rows = [
            {str(k): ("" if v is None else str(v)[:500]) for k, v in dict(row).items() if k}
            for row in csv_rows
            if isinstance(row, dict)
        ]
        if len(rows) > max_rows:
            self._warn(f"数据驱动 CSV 超过 {max_rows} 行，已截断到 {max_rows} 行")
            self.last_truncation["csv_rows"] = {"total": len(csv_rows), "kept": max_rows}
            rows = rows[:max_rows]
        if not rows:
            return cases
        expanded: List[Dict[str, Any]] = []
        for row_index, row in enumerate(rows, start=1):
            for case in cases:
                item = deepcopy(case)
                item["case_id"] = f"{case['case_id']}_r{row_index:02d}"
                item["test_name"] = self._build_test_name(item["case_id"], f"{case['name']} 第{row_index}行")
                item["name"] = f"{case['name']} [第{row_index}行]"
                item["iteration"] = row_index
                item["iteration_vars"] = row
                expanded.append(item)
        if len(expanded) > max_expanded:
            self._warn(
                f"数据驱动展开后用例数 {len(expanded)} 超过上限 {max_expanded}，已截断"
            )
            self.last_truncation["data_iterations"] = {"total": len(expanded), "kept": max_expanded}
            expanded = expanded[:max_expanded]
        else:
            self._warn(f"数据驱动：{len(rows)} 行 × {len(cases)} 用例 = {len(expanded)} 个迭代用例")
        return expanded

    def _render_pytest_file(self, cases: List[Dict[str, Any]], config: Dict[str, Any]) -> str:
        helpers = self._build_runtime_helpers(config, cases)
        tests = []
        for case in cases:
            tests.append(
                f"""
def {case["test_name"]}(api_session):
    execute_case(api_session, CASE_INDEX["{case["case_id"]}"])
""".rstrip()
            )

        return "\n\n".join(
            [
                '"""自动生成的接口测试脚本 - pytest"""',
                "import pytest",
                helpers,
                "",
                '@pytest.fixture(scope="session")',
                "def api_session():",
                "    session = requests.Session()",
                "    yield session",
                "    session.close()",
                "",
                "\n\n".join(tests),
                "",
            ]
        )

    def _render_unittest_file(self, cases: List[Dict[str, Any]], config: Dict[str, Any]) -> str:
        helpers = self._build_runtime_helpers(config, cases)
        methods = []
        for case in cases:
            methods.append(
                f"""
    def {case["test_name"]}(self):
        execute_case(self.session, CASE_INDEX["{case["case_id"]}"])
""".rstrip()
            )

        return "\n\n".join(
            [
                '"""自动生成的接口测试脚本 - unittest"""',
                "import unittest",
                helpers,
                "",
                "class GeneratedApiTests(unittest.TestCase):",
                "    @classmethod",
                "    def setUpClass(cls):",
                "        cls.session = requests.Session()",
                "",
                "    @classmethod",
                "    def tearDownClass(cls):",
                "        cls.session.close()",
                "",
                "\n\n".join(methods),
                "",
                'if __name__ == "__main__":',
                "    unittest.main(verbosity=2)",
                "",
            ]
        )

    def _render_requests_script(self, cases: List[Dict[str, Any]], config: Dict[str, Any]) -> str:
        helpers = self._build_runtime_helpers(config, cases)
        return "\n\n".join(
            [
                '"""自动生成的接口执行脚本 - requests"""',
                "import sys",
                helpers,
                "",
                "def main():",
                "    session = requests.Session()",
                "    failed = 0",
                "    blocked = False",
                "    try:",
                "        for case in CASES:",
                "            if CONFIG.get('stop_on_failure') and blocked:",
                "                detail = build_detail(case, 'skipped', None, 0.0, '', '前置用例失败，已跳过', [], '', {})",
                "                emit_case_result(detail)",
                "                continue",
                "            try:",
                "                execute_case(session, case)",
                "            except Exception:",
                "                failed += 1",
                "                if not case.get('continue_on_failure'):",
                "                    blocked = True",
                "    finally:",
                "        session.close()",
                "    return 1 if failed else 0",
                "",
                'if __name__ == "__main__":',
                "    sys.exit(main())",
                "",
            ]
        )

    def _build_runtime_helpers(self, config: Dict[str, Any], cases: List[Dict[str, Any]]) -> str:
        template = """
import json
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
        # 用 base64 表达式注入，而不是 str.replace 一个 repr(JSON 字符串)：
        # 后者会在用户配置/接口数据恰好含 "__CASES_JSON_LITERAL__" 等哨兵时
        # 触发二次替换，把 CONFIG 内容改坏、生成脚本不可编译（#415/R3-01）。
        # base64 字母表不含下划线，编码结果不可能与任何哨兵碰撞。
        return (
            template.replace("__SCRIPT_RUNTIME_SOURCE__", script_sb.RUNTIME_SOURCE)
            .replace("__CONFIG_JSON_LITERAL__", auto_reg.encode_json_literal(config))
            .replace("__CASES_JSON_LITERAL__", auto_reg.encode_json_literal(cases))
            .strip()
        )

    def _run_command(self, command: List[str], mode: str) -> Dict[str, Any]:
        """运行子进程并解析结构化输出"""
        start_time = time.time()
        timeout_seconds = auto_reg.get_automation_limits().subprocess_timeout_seconds
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                cwd=self.test_dir,
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            output_parts = []
            for part in (exc.stdout, exc.stderr):
                if not part:
                    continue
                output_parts.append(part.decode("utf-8", "replace") if isinstance(part, bytes) else str(part))
            return self._build_runner_error(
                f"测试执行超时（超过 {timeout_seconds} 秒）",
                output="\n".join(output_parts),
            )
        except Exception as exc:
            return self._build_runner_error(str(exc))

        parsed = self._parse_execution_output(result.stdout, result.stderr, result.returncode, mode)
        parsed["start_time"] = start_time
        parsed["end_time"] = time.time()
        parsed["duration"] = parsed["end_time"] - parsed["start_time"]
        return parsed

    def _parse_execution_output(
        self,
        stdout: str,
        stderr: str,
        return_code: int,
        mode: str,
    ) -> Dict[str, Any]:
        """解析执行输出"""
        manifest = self._load_manifest()
        cases = manifest.get("cases", [])
        results_by_case: Dict[str, Dict[str, Any]] = {}
        combined_output = "\n".join(part for part in [stdout, stderr] if part).strip()

        for line in (stdout or "").splitlines():
            if "CASE_RESULT::" not in line:
                continue
            raw_payload = line.split("CASE_RESULT::", 1)[1].strip()
            try:
                payload = json.loads(raw_payload)
            except json.JSONDecodeError:
                continue
            case_id = payload.get("case_id")
            if case_id:
                results_by_case[case_id] = payload

        test_details: List[Dict[str, Any]] = []
        for case in cases:
            case_id = case.get("case_id")
            detail = results_by_case.get(case_id)
            if detail:
                detail = self._merge_case_detail(case, detail)
            else:
                detail = self._build_missing_case_detail(case, combined_output, return_code)
            test_details.append(detail)

        if not test_details and results_by_case:
            test_details = list(results_by_case.values())

        passed = sum(1 for detail in test_details if detail.get("status") == "passed")
        failed = sum(1 for detail in test_details if detail.get("status") == "failed")
        errors = sum(1 for detail in test_details if detail.get("status") == "error")
        skipped = sum(1 for detail in test_details if detail.get("status") == "skipped")
        total = len(test_details)

        if total == 0 and return_code != 0:
            return self._build_runner_error(
                combined_output or f"{mode} 执行失败，退出码 {return_code}",
                output=combined_output,
            )

        return {
            "total": total,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "skipped": skipped,
            "success": failed == 0 and errors == 0 and return_code == 0,
            "test_details": test_details,
            "output": combined_output,
        }

    def _load_manifest(self) -> Dict[str, Any]:
        """读取生成时保存的 manifest"""
        manifest_path = os.path.join(self.test_dir, "interface_manifest.json")
        if not os.path.exists(manifest_path):
            return {}
        try:
            with open(manifest_path, "r", encoding="utf-8") as file:
                return json.load(file)
        except Exception:
            return {}

    def _merge_case_detail(self, case: Dict[str, Any], detail: Dict[str, Any]) -> Dict[str, Any]:
        """补齐单接口执行结果"""
        merged = {
            "case_id": case.get("case_id"),
            "test_name": case.get("test_name"),
            "name": case.get("name"),
            "method": case.get("method"),
            "path": case.get("path"),
            "status": detail.get("status", "error"),
            "status_code": detail.get("status_code", 0),
            "response_time": max(float(detail.get("response_time", 0)), 0.0),
            "headers": detail.get("headers") or case.get("headers", {}),
            "parameters": detail.get("parameters")
            if detail.get("parameters") is not None
            else case.get("parameters"),
            "response_body": detail.get("response_body", ""),
            "error": detail.get("error", ""),
            "assertions": detail.get("assertions", []),
            "url": detail.get("url", ""),
            "environment": detail.get("environment", ""),
            "issue": detail.get("issue") or case.get("issue") or case.get("issue_id") or "",
            "tms": detail.get("tms") or case.get("tms") or case.get("tms_id") or "",
            "attachment_path": detail.get("attachment_path", ""),
            "docs": case.get("docs", ""),
            "response_example": case.get("response_example"),
        }
        return merged

    def _build_missing_case_detail(
        self,
        case: Dict[str, Any],
        combined_output: str,
        return_code: int,
    ) -> Dict[str, Any]:
        """为未产出结构化日志的用例构造兜底结果"""
        message = combined_output.strip() if combined_output else "测试进程未输出结构化结果"
        if len(message) > 800:
            message = message[-800:]
        return {
            "case_id": case.get("case_id"),
            "test_name": case.get("test_name"),
            "name": case.get("name"),
            "method": case.get("method"),
            "path": case.get("path"),
            "status": "error" if return_code != 0 else "failed",
            "status_code": 0,
            "response_time": 0.0,
            "headers": case.get("headers", {}),
            "parameters": case.get("parameters"),
            "response_body": "",
            "error": message or "未知错误",
            "assertions": [],
            "url": "",
            "environment": "",
            "issue": case.get("issue") or case.get("issue_id") or "",
            "tms": case.get("tms") or case.get("tms_id") or "",
            "attachment_path": "",
        }

    def _build_runner_error(self, message: str, output: str = "") -> Dict[str, Any]:
        """构造执行失败结果"""
        return {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "errors": 1,
            "success": False,
            "error_message": message,
            "output": output,
            "test_details": [],
        }

    def _generate_report_rows(self, test_details: List[Dict[str, Any]]) -> str:
        rows = []
        for detail in test_details:
            rows.append(
                "<tr>"
                f"<td>{html.escape(str(detail.get('name', '未命名接口')))}</td>"
                f"<td>{html.escape(str(detail.get('method', 'GET')))}</td>"
                f"<td>{html.escape(str(detail.get('path', '')))}</td>"
                f"<td>{html.escape(str(detail.get('status', 'unknown')))}</td>"
                f"<td>{html.escape(str(detail.get('status_code', 0)))}</td>"
                f"<td>{html.escape(str(auto_reg.to_float(detail.get('response_time', 0))))}s</td>"
                "</tr>"
            )
        return "".join(rows) or "<tr><td colspan='6'>暂无测试详情</td></tr>"

    def _parse_curl_block(self, block: str) -> Dict[str, Any]:
        """解析 curl 命令"""
        normalized = self._normalize_curl_command(block)
        parts = [self._clean_curl_token(token) for token in shlex.split(normalized) if token != "^"]
        if not parts or parts[0].lower() != "curl":
            raise ValueError("curl 文本格式不正确")

        method = "GET"
        url = ""
        headers: Dict[str, Any] = {}
        body: Any = None
        request_format = "auto"
        force_get = False          # -G/--get：把 -d 数据转为 query string
        query_parts: List[str] = []  # 累加多次 -d（与 -G 配合或普通 body 拼接）
        basic_auth = ""            # -u/--user

        # 这些开关本身不带参数值，遇到直接跳过
        no_value_flags = {
            "--compressed", "--location", "-L", "-k", "--insecure", "-s", "--silent",
            "-v", "--verbose", "--include", "-i", "--fail", "-f", "--globoff", "-g",
        }

        index = 1
        while index < len(parts):
            token = parts[index]
            if token in {"-X", "--request"} and index + 1 < len(parts):
                method = self._clean_curl_token(parts[index + 1]).upper()
                index += 2
                continue
            if token in {"-G", "--get"}:
                force_get = True
                method = "GET"
                index += 1
                continue
            if token in {"--url"} and index + 1 < len(parts):
                url = self._clean_curl_token(parts[index + 1])
                index += 2
                continue
            if token in {"-H", "--header"} and index + 1 < len(parts):
                header = self._clean_curl_token(parts[index + 1])
                if ":" in header:
                    key, value = header.split(":", 1)
                    headers[key.strip()] = value.strip()
                index += 2
                continue
            if token in {"-b", "--cookie"} and index + 1 < len(parts):
                headers["Cookie"] = self._clean_curl_token(parts[index + 1]).strip()
                index += 2
                continue
            if token in {"-u", "--user"} and index + 1 < len(parts):
                basic_auth = self._clean_curl_token(parts[index + 1]).strip()
                index += 2
                continue
            if token in {"-A", "--user-agent"} and index + 1 < len(parts):
                headers["User-Agent"] = self._clean_curl_token(parts[index + 1]).strip()
                index += 2
                continue
            if token in {"-e", "--referer"} and index + 1 < len(parts):
                headers["Referer"] = self._clean_curl_token(parts[index + 1]).strip()
                index += 2
                continue
            if token in {"-o", "--output", "-O", "--remote-name"} and index + 1 < len(parts):
                # 输出文件与请求无关，忽略其参数
                index += 2
                continue
            if token in no_value_flags:
                index += 1
                continue
            if token == "--json" and index + 1 < len(parts):
                # curl 新版 --json 等价于 -H 'Content-Type: application/json' -d '<JSON>'
                headers.setdefault("Content-Type", "application/json")
                query_parts.append(self._clean_curl_token(parts[index + 1]))
                request_format = "data_json"
                index += 2
                continue
            if token in {"-d", "--data", "--data-raw", "--data-binary", "--form", "-F"} and index + 1 < len(parts):
                raw_value = self._clean_curl_token(parts[index + 1])
                if token in {"--form", "-F"}:
                    request_format = "form"
                else:
                    request_format = "data_json"
                query_parts.append(raw_value)
                index += 2
                continue
            if token.startswith(("http://", "https://")):
                url = token
            index += 1

        if not url:
            raise ValueError("curl 命令中缺少 URL")

        # Basic Auth：编码成 Authorization 头（本地工具不发起请求，仅解析成用例）
        if basic_auth and "Authorization" not in headers and "authorization" not in headers:
            try:
                import base64 as _b64
                encoded = _b64.b64encode(basic_auth.encode("utf-8")).decode("ascii")
                headers["Authorization"] = f"Basic {encoded}"
            except Exception:
                pass

        # 多次 -d 拼接：form 用 & 连接，data_json 取最后一段（避免拼出非法 JSON）
        if query_parts:
            joined = "&".join(query_parts) if request_format == "form" else query_parts[-1]
            body = self._parse_loose_value(joined)

        if force_get:
            # -G：把 body 数据并入 query string，body 清空、强制 GET
            if isinstance(body, dict):
                for k, v in body.items():
                    query_parts.append(f"{k}={v}")
            elif isinstance(body, str) and body:
                query_parts.append(body)
            body = None
            request_format = "auto"

        parsed_url = urlparse(url)
        if parsed_url.scheme and parsed_url.netloc and not self.last_parse_meta.get("detected_base_url"):
            self.last_parse_meta["detected_base_url"] = f"{parsed_url.scheme}://{parsed_url.netloc}"
        query_params = dict(parse_qsl(parsed_url.query, keep_blank_values=True))
        # -G/--get 或 --data-urlencode 产生的额外 query 段落并入 query_params
        for extra in query_parts:
            if force_get or request_format == "auto":
                for key, value in parse_qsl(extra, keep_blank_values=True):
                    query_params.setdefault(key, value)
        if isinstance(body, str):
            content_type = str(headers.get("Content-Type") or headers.get("content-type") or "").lower()
            if "application/json" in content_type:
                try:
                    body = json.loads(body)
                except json.JSONDecodeError:
                    pass
            elif "=" in body and "&" in body:
                body = dict(parse_qsl(body, keep_blank_values=True))
                request_format = "form"

        return self._normalize_interface(
            {
                "name": f"{method} {parsed_url.path or '/'}",
                "method": method,
                "path": url,
                "headers": headers,
                "query_params": query_params,
                "body": body,
                "expected_status": 200,
                "expected_response": {},
                "request_format": request_format,
                "source": "text",
            }
        )

    def _normalize_curl_command(self, block: str) -> str:
        """标准化 curl 命令，兼容 Unix 和 Windows CMD 的换行/转义风格。"""
        normalized = (block or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        normalized = re.sub(r"\\\s*\n\s*", " ", normalized)
        normalized = re.sub(r"\^\s*\n\s*", " ", normalized)
        normalized = normalized.replace('^"', '"').replace("^'", "'")
        normalized = normalized.replace(r"\^\"", r"\"").replace(r"\^'", r"\'")
        return normalized

    @staticmethod
    def _clean_curl_token(token: str) -> str:
        """清理 curl token 里残留的 Windows CMD 转义符。"""
        return (token or "").replace('^"', '"').replace("^'", "'")

    def _parse_structured_text_block(self, block: str) -> Dict[str, Any]:
        """解析结构化文本块"""
        key_map = {
            "接口名称": "name",
            "name": "name",
            "请求方法": "method",
            "method": "method",
            "接口路径": "path",
            "路径": "path",
            "path": "path",
            "url": "path",
            "接口描述": "description",
            "description": "description",
            "请求头": "headers",
            "headers": "headers",
            "请求参数": "parameters",
            "parameters": "parameters",
            "query_params": "query_params",
            "query": "query_params",
            "path_params": "path_params",
            "请求体": "body",
            "body": "body",
            "期望状态码": "expected_status",
            "expected_status": "expected_status",
            "期望响应": "expected_response",
            "expected_response": "expected_response",
            "tags": "tags",
            "标签": "tags",
            "请求格式": "request_format",
            "request_format": "request_format",
        }

        raw_interface: Dict[str, Any] = {}
        for raw_line in block.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            method_match = re.match(r"^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(.+)$", line, re.IGNORECASE)
            if method_match:
                raw_interface["method"] = method_match.group(1).upper()
                raw_interface["path"] = method_match.group(2).strip()
                continue

            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            normalized_key = key_map.get(key.strip()) or key_map.get(key.strip().lower())
            if not normalized_key:
                continue

            parsed_value = self._parse_loose_value(value.strip())
            if normalized_key == "tags" and isinstance(parsed_value, str):
                parsed_value = [item.strip() for item in parsed_value.split(",") if item.strip()]
            raw_interface[normalized_key] = parsed_value

        return self._normalize_interface(raw_interface)

    def _extract_openapi_expected_response(
        self,
        spec: Dict[str, Any],
        operation: Dict[str, Any],
    ) -> Tuple[int, Any]:
        """解析 OpenAPI 期望状态码和响应结构"""
        responses = operation.get("responses", {})
        if not isinstance(responses, dict):
            return 200, {}

        selected_code = "200"
        for status_code in responses.keys():
            status_text = str(status_code).lower()
            if status_text.startswith("2"):
                selected_code = str(status_code)
                break
            if status_text == "default":
                selected_code = str(status_code)

        expected_status = 200
        if selected_code.isdigit():
            expected_status = int(selected_code)

        response_def = responses.get(selected_code, {})
        if not isinstance(response_def, dict):
            return expected_status, {}

        if "content" in response_def and isinstance(response_def["content"], dict):
            content_type, content_def = self._pick_openapi_content(response_def["content"])
            if content_def:
                if "example" in content_def:
                    return expected_status, deepcopy(content_def["example"])
                if "examples" in content_def and isinstance(content_def["examples"], dict):
                    first_example = next(iter(content_def["examples"].values()), {})
                    if isinstance(first_example, dict) and "value" in first_example:
                        return expected_status, deepcopy(first_example["value"])
                if "schema" in content_def:
                    return expected_status, self._schema_to_example(content_def["schema"], spec)

        if "schema" in response_def:
            return expected_status, self._schema_to_example(response_def["schema"], spec)

        return expected_status, {}

    def _extract_openapi_parameter_value(self, parameter: Dict[str, Any], spec: Dict[str, Any]) -> Any:
        """提取参数默认值"""
        if "$ref" in parameter:
            parameter = self._resolve_ref(spec, parameter["$ref"])
        if "example" in parameter:
            return deepcopy(parameter["example"])
        if "schema" in parameter:
            return self._schema_to_example(parameter["schema"], spec)
        if parameter.get("enum"):
            return deepcopy(parameter["enum"][0])
        if "default" in parameter:
            return deepcopy(parameter["default"])
        param_type = parameter.get("type", "string")
        if param_type in {"integer", "number"}:
            return parameter.get("minimum", 1)
        if param_type == "boolean":
            return True
        return f"{parameter.get('name', 'value')}_sample"

    def _extract_openapi_request_body(
        self,
        spec: Dict[str, Any],
        operation: Dict[str, Any],
        merged_params: List[Dict[str, Any]],
    ) -> Tuple[Any, str, Dict[str, Any]]:
        """提取 OpenAPI 请求体"""
        request_body = operation.get("requestBody")
        if isinstance(request_body, dict) and "$ref" in request_body:
            request_body = self._resolve_ref(spec, request_body["$ref"])

        if isinstance(request_body, dict):
            content = request_body.get("content", {})
            if isinstance(content, dict):
                content_type, content_def = self._pick_openapi_content(content)
                if content_def:
                    example = content_def.get("example")
                    if example is None and isinstance(content_def.get("examples"), dict):
                        first_example = next(iter(content_def["examples"].values()), {})
                        if isinstance(first_example, dict):
                            example = first_example.get("value")
                    if example is None:
                        example = self._schema_to_example(content_def.get("schema", {}), spec)
                    return example, self._infer_request_format({"Content-Type": content_type}, example), {
                        "Content-Type": content_type
                    }

        body_param = None
        form_body: Dict[str, Any] = {}
        for parameter in merged_params:
            if not isinstance(parameter, dict):
                continue
            if parameter.get("in") == "body":
                body_param = parameter
            elif parameter.get("in") == "formData":
                form_body[parameter.get("name")] = self._extract_openapi_parameter_value(parameter, spec)

        if body_param:
            body_param = self._resolve_ref(spec, body_param["$ref"]) if "$ref" in body_param else body_param
            schema = body_param.get("schema", {})
            example = self._schema_to_example(schema, spec)
            return example, "json", {"Content-Type": "application/json"}

        if form_body:
            return form_body, "form", {"Content-Type": "application/x-www-form-urlencoded"}

        return None, "auto", {}

    def _merge_openapi_parameters(self, path_params: Any, op_params: Any) -> List[Dict[str, Any]]:
        """合并 path 级与 operation 级参数"""
        merged: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for group in [path_params or [], op_params or []]:
            for parameter in group:
                if not isinstance(parameter, dict):
                    continue
                name = parameter.get("name")
                location = parameter.get("in")
                if name and location:
                    merged[(name, location)] = parameter
        return list(merged.values())

    def _pick_openapi_content(self, content: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        """选择最合适的 content-type"""
        preferred_types = [
            "application/json",
            "application/x-www-form-urlencoded",
            "multipart/form-data",
            "text/plain",
        ]
        for content_type in preferred_types:
            if content_type in content:
                return content_type, content[content_type]
        first_type = next(iter(content.keys()), "")
        return first_type, content.get(first_type, {})

    def _schema_to_example(self, schema: Any, spec: Dict[str, Any], depth: int = 0) -> Any:
        """根据 schema 生成示例数据"""
        if depth > 6:
            return {}
        if not isinstance(schema, dict):
            return {}

        if "$ref" in schema:
            return self._schema_to_example(self._resolve_ref(spec, schema["$ref"]), spec, depth + 1)
        if "example" in schema:
            return deepcopy(schema["example"])
        if "default" in schema:
            return deepcopy(schema["default"])
        if schema.get("enum"):
            return deepcopy(schema["enum"][0])
        if schema.get("oneOf"):
            return self._schema_to_example(schema["oneOf"][0], spec, depth + 1)
        if schema.get("anyOf"):
            return self._schema_to_example(schema["anyOf"][0], spec, depth + 1)
        if schema.get("allOf"):
            merged_object: Dict[str, Any] = {}
            for item in schema["allOf"]:
                value = self._schema_to_example(item, spec, depth + 1)
                if isinstance(value, dict):
                    merged_object.update(value)
            return merged_object

        schema_type = schema.get("type")
        if schema_type == "object" or "properties" in schema:
            properties = schema.get("properties", {})
            return {
                key: self._schema_to_example(value, spec, depth + 1)
                for key, value in properties.items()
            }
        if schema_type == "array":
            return [self._schema_to_example(schema.get("items", {}), spec, depth + 1)]
        if schema_type in {"integer", "number"}:
            return schema.get("minimum", 1)
        if schema_type == "boolean":
            return True
        if schema.get("format") == "date-time":
            return "2026-01-01T00:00:00Z"
        if schema.get("format") == "date":
            return "2026-01-01"
        return "sample"

    def _resolve_ref(self, spec: Dict[str, Any], ref: str) -> Dict[str, Any]:
        """解析 schema/parameter 引用"""
        if not ref.startswith("#/"):
            return {}
        node: Any = spec
        for part in ref.lstrip("#/").split("/"):
            if not isinstance(node, dict):
                return {}
            node = node.get(part)
        return node if isinstance(node, dict) else {}

    def _detect_openapi_base_url(self, spec: Dict[str, Any]) -> str:
        """检测文档中的基础地址"""
        servers = spec.get("servers")
        if isinstance(servers, list) and servers:
            first_server = servers[0]
            if isinstance(first_server, dict):
                return self._clean_text(first_server.get("url"))

        host = self._clean_text(spec.get("host"))
        if host:
            schemes = spec.get("schemes") or ["https"]
            scheme = schemes[0] if isinstance(schemes, list) and schemes else "https"
            base_path = self._clean_text(spec.get("basePath"))
            return f"{scheme}://{host}{base_path}"
        return ""

    def _extract_postman_variables(self, collection: Dict[str, Any]) -> Dict[str, str]:
        """提取 Postman 变量"""
        variables: Dict[str, str] = {}
        for variable in collection.get("variable", []):
            if not isinstance(variable, dict):
                continue
            key = self._clean_text(variable.get("key"))
            if key:
                variables[key] = self._clean_text(variable.get("value"))
        return variables

    def _extract_postman_base_url(self, collection: Dict[str, Any], variables: Dict[str, str]) -> str:
        """提取 Postman 基础地址"""
        for key in ["baseUrl", "baseURL", "host", "api_host"]:
            if variables.get(key):
                return self._normalize_base_url(variables[key])

        for item in collection.get("item", []):
            request = item.get("request") if isinstance(item, dict) else None
            if not isinstance(request, dict):
                continue
            raw_url = self._extract_postman_raw_url(request.get("url"), variables)
            base_url, _, _ = self._split_url_parts(raw_url)
            if base_url:
                return base_url
        return ""

    def _postman_item_to_interface(
        self,
        item: Dict[str, Any],
        request: Dict[str, Any],
        parents: List[str],
        variables: Dict[str, str],
    ) -> Optional[Dict[str, Any]]:
        """将 Postman item 转成统一接口定义"""
        method = self._clean_text(request.get("method")) or "GET"
        raw_url = self._extract_postman_raw_url(request.get("url"), variables)
        if not raw_url:
            return None

        base_url, path, query_params = self._split_url_parts(raw_url)
        if base_url and not self.last_parse_meta.get("detected_base_url"):
            self.last_parse_meta["detected_base_url"] = base_url
        elif self.last_parse_meta.get("detected_base_url") and base_url and base_url != self.last_parse_meta["detected_base_url"]:
            path = raw_url

        headers = self._headers_list_to_dict(request.get("header"), variables)
        request_body, request_format = self._extract_postman_request_body(request.get("body"), headers, variables)

        if not query_params and isinstance(request.get("url"), dict):
            query_params = self._name_value_list_to_dict(request["url"].get("query"), variables)

        responses = item.get("response", [])
        expected_status = 200
        expected_response: Any = {}
        if isinstance(responses, list) and responses:
            first_response = responses[0] if isinstance(responses[0], dict) else {}
            expected_status = self._coerce_int(first_response.get("code"), 200)
            response_body = self._clean_text(first_response.get("body"))
            parsed_body = self.parse_json_field(response_body) if response_body else {}
            expected_response = parsed_body if parsed_body not in ("", None) else {}

        name_parts = parents + ([self._clean_text(item.get("name"))] if self._clean_text(item.get("name")) else [])
        description = request.get("description") or item.get("description")

        raw_interface = {
            "name": " / ".join(name_parts) if name_parts else f"{method.upper()} {path}",
            "method": method.upper(),
            "path": path or raw_url,
            "description": self._extract_description_text(description),
            "headers": headers,
            "query_params": query_params,
            "body": request_body,
            "expected_status": expected_status,
            "expected_response": expected_response,
            "request_format": request_format,
            "source": "postman",
        }
        return self._normalize_interface(raw_interface)

    def _extract_postman_raw_url(self, url_data: Any, variables: Dict[str, str]) -> str:
        """提取 Postman 请求 URL"""
        if isinstance(url_data, str):
            return self._replace_postman_variables(url_data, variables)

        if not isinstance(url_data, dict):
            return ""

        raw_url = self._clean_text(url_data.get("raw"))
        if raw_url:
            return self._replace_postman_variables(raw_url, variables)

        host_data = url_data.get("host", [])
        path_data = url_data.get("path", [])
        protocol = self._clean_text(url_data.get("protocol")) or "https"

        if isinstance(host_data, list):
            host = ".".join(self._replace_postman_variables(str(part), variables) for part in host_data if str(part))
        else:
            host = self._replace_postman_variables(str(host_data), variables)

        if isinstance(path_data, list):
            path = "/" + "/".join(self._replace_postman_variables(str(part), variables) for part in path_data if str(part))
        else:
            path = self._replace_postman_variables(str(path_data), variables)

        query = self._name_value_list_to_dict(url_data.get("query"), variables)
        query_suffix = ""
        if query:
            # 直接拼接会让值中的 & / = 被拆成额外参数，须按 URL 规则编码 key/value
            query_suffix = "?" + urlencode(
                [(key, "" if value is None else str(value)) for key, value in query.items()]
            )

        if host.startswith("http://") or host.startswith("https://"):
            return f"{host.rstrip('/')}{path}{query_suffix}"
        if host:
            return f"{protocol}://{host}{path}{query_suffix}"
        return f"{path}{query_suffix}"

    def _extract_postman_request_body(
        self,
        body_data: Any,
        headers: Dict[str, Any],
        variables: Dict[str, str],
    ) -> Tuple[Any, str]:
        """提取 Postman 请求体"""
        if not isinstance(body_data, dict):
            return None, "auto"

        mode = self._clean_text(body_data.get("mode"))
        if mode == "raw":
            raw_text = self._replace_postman_variables(self._clean_text(body_data.get("raw")), variables)
            language = self._clean_text(((body_data.get("options") or {}).get("raw") or {}).get("language")).lower()
            if language == "json" or "application/json" in str(headers.get("Content-Type") or "").lower():
                try:
                    return json.loads(raw_text), "json"
                except json.JSONDecodeError:
                    return raw_text, "raw"
            return raw_text, "raw"

        if mode in {"urlencoded", "formdata"}:
            body = self._name_value_list_to_dict(body_data.get(mode), variables)
            return body, "form"

        if mode == "graphql":
            graphql_data = body_data.get("graphql", {})
            return {
                "query": self._replace_postman_variables(self._clean_text(graphql_data.get("query")), variables),
                "variables": graphql_data.get("variables") or {},
            }, "json"

        return None, "auto"

    def _extract_har_request_body(self, request: Dict[str, Any], headers: Dict[str, Any]) -> Tuple[Any, str]:
        """提取 HAR 请求体"""
        post_data = request.get("postData", {})
        if not isinstance(post_data, dict):
            return None, "auto"

        mime_type = self._clean_text(post_data.get("mimeType")).lower()
        params = post_data.get("params")
        if isinstance(params, list) and params:
            body = self._name_value_list_to_dict(params)
            return body, "form"

        text = self._clean_text(post_data.get("text"))
        if not text:
            return None, "auto"

        if "application/json" in mime_type or "application/json" in str(headers.get("Content-Type") or "").lower():
            try:
                return json.loads(text), "json"
            except json.JSONDecodeError:
                return text, "raw"

        if "application/x-www-form-urlencoded" in mime_type:
            return dict(parse_qsl(text, keep_blank_values=True)), "form"

        return text, "raw"

    def _extract_har_response_example(self, response: Dict[str, Any]) -> Any:
        """提取 HAR 响应示例"""
        content = response.get("content", {})
        if not isinstance(content, dict):
            return {}

        text = self._clean_text(content.get("text"))
        if not text:
            return {}

        if self._clean_text(content.get("encoding")).lower() == "base64":
            return {}

        mime_type = self._clean_text(content.get("mimeType")).lower()
        if "application/json" in mime_type:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
        return text

    def _extract_insomnia_environment_values(self, resources: List[Dict[str, Any]]) -> Dict[str, str]:
        """提取 Insomnia 环境变量"""
        values: Dict[str, str] = {}
        for resource in resources:
            if not isinstance(resource, dict) or resource.get("_type") != "environment":
                continue
            data = resource.get("data", {})
            if not isinstance(data, dict):
                continue
            for key, value in data.items():
                if value is not None:
                    values[str(key)] = str(value)
        return values

    def _extract_insomnia_response_examples(self, resources: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """提取 Insomnia 请求对应的响应示例"""
        examples: Dict[str, Dict[str, Any]] = {}
        for resource in resources:
            if not isinstance(resource, dict) or resource.get("_type") != "response":
                continue
            parent_id = self._clean_text(resource.get("parentId"))
            if not parent_id:
                continue
            body_text = self._clean_text(resource.get("body"))
            parsed_body = self.parse_json_field(body_text) if body_text else {}
            examples[parent_id] = {
                "statusCode": self._coerce_int(resource.get("statusCode"), 200),
                "body": parsed_body if parsed_body not in ("", None) else {},
            }
        return examples

    def _extract_insomnia_request_body(
        self,
        body_data: Any,
        headers: Dict[str, Any],
        environment_values: Dict[str, str],
    ) -> Tuple[Any, str]:
        """提取 Insomnia 请求体"""
        if not isinstance(body_data, dict):
            return None, "auto"

        mime_type = self._clean_text(body_data.get("mimeType")).lower()
        text = self._replace_insomnia_variables(self._clean_text(body_data.get("text")), environment_values)
        params = body_data.get("params")

        if isinstance(params, list) and params:
            return self._name_value_list_to_dict(params, environment_values), "form"

        if not text:
            return None, "auto"

        if "application/json" in mime_type or "application/json" in str(headers.get("Content-Type") or "").lower():
            try:
                return json.loads(text), "json"
            except json.JSONDecodeError:
                return text, "raw"

        if "application/x-www-form-urlencoded" in mime_type:
            return dict(parse_qsl(text, keep_blank_values=True)), "form"

        return text, "raw"

    def _replace_insomnia_variables(self, text: str, environment_values: Dict[str, str]) -> str:
        """替换 Insomnia 变量"""
        value = text
        for key, replacement in environment_values.items():
            value = value.replace(f"{{{{ _.{key} }}}}", replacement)
            value = value.replace(f"{{{{ _.{key}}}}}", replacement)
            value = value.replace(f"{{{{{key}}}}}", replacement)
        return value

    def _insomnia_headers_to_dict(self, headers: Any, environment_values: Dict[str, str]) -> Dict[str, Any]:
        """将 Insomnia 头列表转成 dict"""
        result: Dict[str, Any] = {}
        for header in headers or []:
            if not isinstance(header, dict):
                continue
            key = self._clean_text(header.get("name") or header.get("key"))
            value = self._replace_insomnia_variables(self._clean_text(header.get("value")), environment_values)
            if key:
                result[key] = value
        return result

    def _parse_bruno_document(self, document: str) -> Optional[Dict[str, Any]]:
        """解析单个 Bruno 文档"""
        meta_block = self._extract_bruno_block(document, "meta")
        headers_block = self._extract_bruno_block(document, "headers")
        tests_block = self._extract_bruno_block(document, "tests")
        method_match = re.search(r"(?ms)^\s*(get|post|put|patch|delete|head|options)\s*\{(.*?)^\s*\}", document)
        if not method_match:
            return None

        method = method_match.group(1).upper()
        request_block = method_match.group(2)
        request_kv = self._parse_bruno_key_value_block(request_block)
        meta_kv = self._parse_bruno_key_value_block(meta_block)
        headers = self._parse_bruno_headers_block(headers_block)
        tests_kv = self._parse_bruno_key_value_block(tests_block)

        raw_url = request_kv.get("url", "")
        base_url, path, query_params = self._split_url_parts(raw_url)
        if base_url and not self.last_parse_meta.get("detected_base_url"):
            self.last_parse_meta["detected_base_url"] = base_url
        elif self.last_parse_meta.get("detected_base_url") and base_url and base_url != self.last_parse_meta["detected_base_url"]:
            path = raw_url

        body_mode = request_kv.get("body", "").lower()
        body = None
        request_format = "auto"
        if body_mode == "json":
            body_text = self._extract_bruno_typed_block(document, "body:json")
            body = self._parse_loose_value(body_text)
            request_format = "json"
        elif body_mode in {"form", "form-urlencoded"}:
            body_text = self._extract_bruno_typed_block(document, "body:form-urlencoded")
            body = self._parse_bruno_key_value_block(body_text)
            request_format = "form"
        elif body_mode in {"text", "raw"}:
            body = self._extract_bruno_typed_block(document, "body:text")
            request_format = "raw"

        raw_interface = {
            "name": meta_kv.get("name") or f"{method} {path or raw_url}",
            "method": method,
            "path": path or raw_url,
            "description": meta_kv.get("description", ""),
            "headers": headers,
            "query_params": query_params,
            "body": body,
            "expected_status": self._coerce_int(tests_kv.get("status"), 200),
            "expected_response": {},
            "request_format": request_format,
            "source": "bruno",
        }
        return self._normalize_interface(raw_interface)

    @staticmethod
    def _extract_braces_block(text: str, block_name: str) -> str:
        """按花括号配对提取块内容，支持块内嵌套 { }（如 body:json 的 JSON 对象）。

        历史实现用 ``(.*?)^\\s*\\}`` 非贪婪正则，遇到 JSON body 内部的 ``}``
        就提前截断，导致 ``body:json`` 解析出半截非法 JSON（#416/R3-02）。
        这里改为从 ``block_name {`` 的起始括号开始做深度计数，字符串内的花括号
        不计入深度，直到配对括号闭合为止。
        """
        match = re.search(rf"(?m)^[ \t]*{re.escape(block_name)}[ \t]*\{{", text)
        if not match:
            return ""
        start = match.end()  # 指向起始 '{' 之后
        depth = 1
        in_string = False
        escaped = False
        quote_char = ""
        for idx in range(start, len(text)):
            char = text[idx]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote_char:
                    in_string = False
                continue
            if char in {'"', "'"}:
                in_string = True
                quote_char = char
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[start:idx].strip()
        return text[start:].strip()

    def _extract_bruno_block(self, text: str, block_name: str) -> str:
        """提取 Bruno 普通块内容"""
        return self._extract_braces_block(text, block_name)

    def _extract_bruno_typed_block(self, text: str, block_name: str) -> str:
        """提取 Bruno 类型块内容"""
        return self._extract_braces_block(text, block_name)

    def _parse_bruno_key_value_block(self, block_text: str) -> Dict[str, str]:
        """解析 Bruno key/value 块"""
        result: Dict[str, str] = {}
        for raw_line in (block_text or "").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("//") or ":" not in line:
                continue
            key, value = line.split(":", 1)
            result[key.strip()] = value.strip()
        return result

    def _parse_bruno_headers_block(self, block_text: str) -> Dict[str, Any]:
        """解析 Bruno headers 块"""
        result: Dict[str, Any] = {}
        for raw_line in (block_text or "").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("//"):
                continue
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            result[key.strip()] = value.strip()
        return result

    def _extract_description_text(self, description: Any) -> str:
        """提取描述文本"""
        if isinstance(description, dict):
            return self._clean_text(description.get("content")) or self._clean_text(description.get("text"))
        return self._clean_text(description)

    def _headers_list_to_dict(self, headers: Any, variables: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """将头列表转成 dict"""
        result: Dict[str, Any] = {}
        for header in headers or []:
            if not isinstance(header, dict):
                continue
            if header.get("disabled") is True:
                continue
            key = self._clean_text(header.get("key") or header.get("name"))
            value = self._clean_text(header.get("value"))
            if variables:
                value = self._replace_postman_variables(value, variables)
            if key:
                result[key] = value
        return result

    def _name_value_list_to_dict(self, items: Any, variables: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """将 name/value 或 key/value 列表转成 dict"""
        result: Dict[str, Any] = {}
        for item in items or []:
            if not isinstance(item, dict):
                continue
            if item.get("disabled") is True:
                continue
            key = self._clean_text(item.get("key") or item.get("name"))
            value = item.get("value")
            if isinstance(value, str) and variables:
                value = self._replace_postman_variables(value, variables)
            if key:
                result[key] = value
        return result

    def _replace_postman_variables(self, text: str, variables: Dict[str, str]) -> str:
        """替换 Postman 变量"""
        value = text
        for key, replacement in variables.items():
            value = value.replace(f"{{{{{key}}}}}", replacement)
        return value

    def _split_url_parts(self, url: str) -> Tuple[str, str, Dict[str, Any]]:
        """拆分 URL 成 base_url/path/query"""
        parsed = urlparse(url)
        if parsed.scheme and parsed.netloc:
            base_url = f"{parsed.scheme}://{parsed.netloc}"
            path = parsed.path or "/"
            query_params = dict(parse_qsl(parsed.query, keep_blank_values=True))
            path = re.sub(r"/:([A-Za-z0-9_]+)", r"/{\1}", path)
            return base_url, path, query_params
        return "", url, {}

    def _build_test_name(self, case_id: str, name: str) -> str:
        """生成安全的测试函数名"""
        safe_name = re.sub(r"[^0-9a-zA-Z_]+", "_", name).strip("_").lower()
        if not safe_name:
            return f"test_{case_id}"
        if safe_name[0].isdigit():
            safe_name = f"case_{safe_name}"
        return f"test_{case_id}_{safe_name}"

    def _normalize_execution_mode(self, mode: str) -> str:
        """归一化执行模式（注册表驱动，未知取值写告警而非静默回落）。"""
        normalized, warning = auto_reg.normalize_execution_mode(mode)
        self._warn(warning)
        return normalized

    def _normalize_request_format(self, request_format: Any) -> str:
        """归一化请求格式（注册表驱动，未知取值写告警而非静默回落）。"""
        if request_format is None:
            return "auto"
        normalized, warning = auto_reg.normalize_request_format(request_format)
        self._warn(warning)
        return normalized

    def _validate_expected_status(self, value: Any) -> Tuple[int, Dict[str, Any]]:
        """校验期望状态码：非法值回落 200 并写告警，绝不生成永不可能通过的断言。"""
        info = auto_reg.classify_status_code(value, 200)
        if not info["valid"]:
            self._warn(
                f"接口期望状态码 {info['code']} 不在合法 HTTP 范围（100-599），已回落为 200，请确认契约"
            )
            return 200, info
        if info["warn"]:
            self._warn(f"接口期望状态码 {info['code']} 属于{info['label']}，请确认是刻意设计的错误场景")
        return info["code"], info

    def _normalize_environment_config(self, environment_config: Any, base_url: str) -> Dict[str, Any]:
        """标准化环境配置"""
        parsed = environment_config
        if isinstance(environment_config, str) and environment_config.strip():
            try:
                parsed = json.loads(environment_config)
            except json.JSONDecodeError:
                parsed = {}

        environments: Dict[str, Dict[str, Any]] = {}
        active_env = "custom"
        issue_url_pattern = ""
        tms_url_pattern = ""
        if isinstance(parsed, dict):
            raw_envs = parsed.get("environments", {})
            active_env = self._clean_text(parsed.get("active_env")) or active_env
            # 链接模板（对标 Allure 的 allure.link.*.pattern）：顶层为全局默认，环境级可覆盖。
            issue_url_pattern = self._clean_text(parsed.get("issue_url_pattern"))
            tms_url_pattern = self._clean_text(parsed.get("tms_url_pattern"))
            if isinstance(raw_envs, dict):
                for env_name, env_item in raw_envs.items():
                    if not isinstance(env_item, dict):
                        continue
                    env_base_url = self._normalize_base_url(
                        self._clean_text(env_item.get("base_url") or env_item.get("url")) or base_url
                    )
                    env_headers, env_warnings = auto_reg.sanitize_headers(
                        self._ensure_mapping(env_item.get("headers"))
                    )
                    self._warn([f"环境 {env_name}: {w}" for w in env_warnings])
                    if env_base_url:
                        ok, reason = auto_reg.validate_target_url(env_base_url)
                        if not ok:
                            self._warn(f"环境 {env_name} 基础地址校验提示: {reason}")
                    # 环境级变量池 / 前后置脚本：对标 MeterSphere 的环境分层，
                    # 与集合级变量按「环境 < 集合 < 临时（脚本 set）」优先级合并。
                    env_variables, env_var_warnings = script_sb.normalize_variables(
                        env_item.get("variables")
                    )
                    self._warn([f"环境 {env_name}: {w}" for w in env_var_warnings])
                    env_pre = env_item.get("pre_script") or env_item.get("pre") or ""
                    env_post = env_item.get("post_script") or env_item.get("post") or ""
                    environments[str(env_name)] = {
                        "base_url": env_base_url,
                        "headers": env_headers,
                        "variables": env_variables,
                        "pre_script": str(env_pre)[:4000],
                        "post_script": str(env_post)[:4000],
                        "issue_url_pattern": self._clean_text(env_item.get("issue_url_pattern"))
                        or issue_url_pattern,
                        "tms_url_pattern": self._clean_text(env_item.get("tms_url_pattern"))
                        or tms_url_pattern,
                    }

        fallback_base_url = self._normalize_base_url(base_url)
        if not environments:
            environments = {
                "custom": {
                    "base_url": fallback_base_url,
                    "headers": {},
                    "variables": {},
                    "pre_script": "",
                    "post_script": "",
                    "issue_url_pattern": issue_url_pattern,
                    "tms_url_pattern": tms_url_pattern,
                }
            }
            active_env = "custom"
        elif active_env not in environments:
            active_env = next(iter(environments.keys()))

        active_links = environments.get(active_env, {})
        return {
            "active_env": active_env,
            "environments": environments,
            "issue_url_pattern": active_links.get("issue_url_pattern") or issue_url_pattern,
            "tms_url_pattern": active_links.get("tms_url_pattern") or tms_url_pattern,
        }

    def _normalize_auth_config(self, auth_config: Any) -> Dict[str, Any]:
        """标准化鉴权配置（注册表驱动，未知方式写告警）。"""
        normalized = auto_reg.normalize_auth_config(auth_config)
        self._warn(normalized.get("mode_warning"))
        return normalized

    def _build_auth_headers(self, auth_config: Dict[str, Any]) -> Dict[str, str]:
        """根据注册式鉴权方式构建请求头；Header 名/值统一校验。"""
        headers, warnings = auto_reg.build_auth_headers(auth_config)
        self._warn(warnings)
        return headers

    def _normalize_base_url(self, base_url: str) -> str:
        """标准化基础 URL"""
        base = (base_url or "").strip()
        if not base:
            return ""
        if base.startswith(("http://", "https://")) or base.startswith("/"):
            return base.rstrip("/")
        return f"http://{base}".rstrip("/")

    def _infer_request_format(self, headers: Dict[str, Any], body: Any) -> str:
        """根据头和请求体推断请求格式"""
        content_type = str(headers.get("Content-Type") or headers.get("content-type") or "").lower()
        if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
            return "form"
        if "application/json" in content_type:
            return "json"
        if isinstance(body, str):
            return "raw"
        if isinstance(body, (dict, list)):
            return "json"
        return "auto"

    def _load_structured_content(self, content: str) -> Optional[Any]:
        """尝试解析 JSON / YAML"""
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        try:
            import yaml  # type: ignore
        except ImportError:
            return None

        try:
            return yaml.safe_load(content)
        except Exception:
            return None

    def _looks_like_collection(self, data: Any) -> bool:
        """判断是否为 qa-toolkit 集合（collection-v1 JSON / collection-dir 元数据 / 裸接口列表）。"""
        if not isinstance(data, dict):
            return False
        schema = str(data.get("schema") or "")
        if schema.startswith("qa-toolkit/"):
            return True
        interfaces = data.get("interfaces")
        return isinstance(interfaces, list) and all(isinstance(x, dict) for x in interfaces[:3])

    def _looks_like_openapi(self, data: Any) -> bool:
        """判断内容是否像 Swagger/OpenAPI"""
        return isinstance(data, dict) and (
            "openapi" in data
            or "swagger" in data
            or (isinstance(data.get("paths"), dict) and ("info" in data or "servers" in data or "host" in data))
        )

    def _looks_like_postman_collection(self, data: Any) -> bool:
        """判断内容是否像 Postman Collection"""
        if not isinstance(data, dict):
            return False
        info = data.get("info")
        schema = self._clean_text((info or {}).get("schema")) if isinstance(info, dict) else ""
        return "postman" in schema.lower() or (isinstance(info, dict) and isinstance(data.get("item"), list))

    def _looks_like_har(self, data: Any) -> bool:
        """判断内容是否像 HAR"""
        if not isinstance(data, dict):
            return False
        log = data.get("log")
        return isinstance(log, dict) and isinstance(log.get("entries"), list)

    def _looks_like_insomnia_export(self, data: Any) -> bool:
        """判断内容是否像 Insomnia 导出"""
        if not isinstance(data, dict):
            return False
        export_type = self._clean_text(data.get("_type")).lower()
        export_source = self._clean_text(data.get("__export_source")).lower()
        return (export_type == "export" or "insomnia" in export_source) and isinstance(data.get("resources"), list)

    def _looks_like_bruno_text(self, text: str) -> bool:
        """判断文本是否像 Bruno .bru"""
        return bool(
            re.search(r"(?m)^\s*meta\s*\{", text)
            and re.search(r"(?m)^\s*(get|post|put|patch|delete|head|options)\s*\{", text, flags=re.IGNORECASE)
        )

    def _looks_like_url(self, text: str) -> bool:
        """判断文本是否为 URL"""
        parsed = urlparse(text)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)

    def _fetch_remote_content(self, url: str) -> str:
        """拉取远程 Swagger/OpenAPI 文档（带 SSRF 护栏，避免探测内网/元数据服务）。"""
        # 延迟导入，避免共享解析器与注册中心形成模块级循环依赖。
        from qa_toolkit.core.api_dev_registry import validate_resolved_ips, validate_target_url

        allow_private = bool(getattr(self, "allow_private_targets", False))
        current = str(url or "").strip()
        # 逐跳校验重定向目标：公网 URL 302 跳到 169.254.169.254 同样是 SSRF。
        for _ in range(4):
            ok, reason = validate_target_url(current, allow_private=allow_private)
            if not ok:
                raise ValueError(f"远程文档地址校验失败：{reason}")
            # hostname 字符串通过后再查一次 DNS：拦截「先解析到公网、连接时重绑定到内网」。
            ok, reason = validate_resolved_ips(current, allow_private=allow_private)
            if not ok:
                raise ValueError(f"远程文档地址校验失败：{reason}")
            response = requests.get(current, timeout=20, allow_redirects=False)
            location = response.headers.get("Location") if response.is_redirect else None
            if location:
                current = urljoin(current, location)
                continue
            response.raise_for_status()
            return response.text
        raise ValueError("远程文档重定向次数过多，已中止拉取")

    def _ensure_mapping(self, value: Any) -> Dict[str, Any]:
        """确保值为 dict"""
        if value is None:
            return {}
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            parsed = self.parse_json_field(value)
            if isinstance(parsed, dict):
                return parsed
        return {}

    def _parse_loose_value(self, value: str) -> Any:
        """尽量宽松地解析文本值"""
        text = (value or "").strip()
        if not text:
            return ""
        if text.startswith(("{", "[")):
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                pass
        if text.lower() in {"true", "false"}:
            return text.lower() == "true"
        if re.fullmatch(r"-?\d+", text):
            return int(text)
        if re.fullmatch(r"-?\d+\.\d+", text):
            return float(text)
        return text

    def _coerce_int(self, value: Any, default: int) -> int:
        """安全转换为 int"""
        if value is None:
            return default
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, (int, float)):
            return int(value)
        text = str(value).strip()
        if not text or text.lower() == "nan":
            return default
        try:
            return int(float(text))
        except (ValueError, OverflowError):
            return default

    def _clean_text(self, value: Any) -> str:
        """清理文本"""
        if self._is_empty_value(value):
            return ""
        return str(value).strip()

    def _is_empty_value(self, value: Any) -> bool:
        """判断空值，不依赖 pandas（这是解析主路径，不能每次都拉起数据栈）。

        覆盖 None、float NaN / NaT 这类「自比较不等」的缺失值；list/dict/
        ndarray 等容器比较会抛错或非布尔，走 except 返回 False——与原先
        ``pd.isna`` 抛错被吞掉的行为一致。
        """
        if value is None:
            return True
        try:
            if value != value:
                return True
        except Exception:
            pass
        return False

    def _reset_parse_meta(self):
        """重置解析元数据"""
        self.last_parse_meta = {
            "source_type": "",
            "source_name": "",
            "detected_base_url": "",
            "interface_count": 0,
        }

    def _finalize_interfaces(
        self,
        interfaces: List[Dict[str, Any]],
        source_type: str,
        source_name: str,
    ) -> List[Dict[str, Any]]:
        """收尾处理解析结果"""
        cleaned = [self._normalize_interface(item) for item in interfaces if isinstance(item, dict)]
        if not cleaned:
            raise ValueError("未解析到有效接口，请检查导入内容格式")

        self.last_parse_meta["source_type"] = source_type
        self.last_parse_meta["source_name"] = source_name
        self.last_parse_meta["interface_count"] = len(cleaned)
        return cleaned
