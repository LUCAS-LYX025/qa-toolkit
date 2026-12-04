"""Prompt 配置注册表 —— YAML 懒加载 + LRU 缓存 + 热更新。

设计目标（对标 ai_test_agent 的 skills/prompts 机制）：
- 提示词集中放在 ``config/prompts/*.yaml``，改配置即生效，不改代码、不发新包、不重启。
- 懒加载：第一次真正用到某个 namespace 才读盘。
- LRU 缓存 + 文件签名（mtime_ns + size）：文件没变直接命中缓存；一旦改动，
  签名变化 -> 缓存键失效 -> 下次调用自动重新读取，实现热更新。
- 路径基于本模块 __file__ 解析，不依赖进程当前工作目录（Streamlit Cloud / Docker 均适用）。
- 内置兜底：YAML 缺失或损坏时退回内置默认值，保证工具不会因配置问题整体不可用。

维护约定：日常只需改 YAML；下方 ``_BUILTIN_*`` 仅作为最后防线，正常情况下不会被读取。
"""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any, Dict, Tuple

import yaml

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
_DEFAULT_NAMESPACE = "test_case_generation"


# ---------------------------------------------------------------------------
# 内置兜底：仅当 YAML 缺失 / 损坏时使用，内容与 prompts/*.yaml 保持一致
# ---------------------------------------------------------------------------
_BUILTIN_STYLE_INSTRUCTIONS: Dict[str, Dict[str, str]] = {
    "标准格式": {
        "中文": "使用标准测试用例格式，包含清晰的步骤和预期结果",
        "英文": "Use standard test case format with clear steps and expected results",
    },
    "详细步骤": {
        "中文": "提供非常详细的测试步骤，每个步骤都要具体明确，包含具体的操作细节和输入数据",
        "英文": "Provide very detailed test steps, each step should be specific and clear with concrete operation details and input data",
    },
    "简洁格式": {
        "中文": "使用简洁的格式，重点描述关键测试点，省略不必要的细节",
        "英文": "Use concise format, focus on key test points, omit unnecessary details",
    },
    "BDD格式(Given-When-Then)": {
        "中文": "使用Given-When-Then格式编写测试场景，明确给定条件、执行动作和预期结果",
        "英文": "Write test scenarios using Given-When-Then format, clearly specifying given conditions, when actions, and then expected results",
    },
}

_BUILTIN_LANGUAGE_INSTRUCTIONS: Dict[str, str] = {
    "中文": "所有内容请使用中文，包括用例名称、步骤描述和预期结果",
    "英文": "All content should be in English, including case names, step descriptions and expected results",
    "中英混合": "用例名称和说明主要使用中文，必要的技术术语、字段名和按钮名可保留英文",
}

_BUILTIN_COVERAGE_FOCUS: Dict[str, str] = {
    "核心功能": "覆盖主流程和核心业务动作",
    "异常处理": "覆盖失败提示、异常分支和恢复逻辑",
    "边界值": "覆盖长度、范围、数量、格式等边界条件",
    "权限角色": "覆盖不同角色、权限和数据隔离场景",
    "状态流转": "覆盖状态变化、重复操作和幂等性",
    "数据校验": "覆盖必填、格式、唯一性和数据一致性",
    "兼容性与易用性": "覆盖设备、浏览器、交互易用性和提示文案",
    "性能与稳定性": "覆盖响应时延、并发、重试和稳定性",
}

_BUILTIN_TEST_DESIGN_METHODS: Dict[str, str] = {
    "等价类划分": "将输入划分为有效等价类与无效等价类，每类至少取一个代表值设计用例",
    "边界值分析": "在等价类边界及边界附近（刚好等于/略大/略小）取值设计用例",
    "判定表驱动": "对多条件组合场景列出判定表，覆盖有意义的规则组合",
    "场景法": "基于主流程与备选流程串联步骤，覆盖基本流与关键分支流",
    "错误推测": "基于经验推测易错点（如空值、特殊字符、重复提交）设计用例",
    "状态转换": "针对有状态的对象覆盖合法/非法状态迁移与幂等操作",
}

_BUILTIN_TEST_DESIGN_METHODS_EN: Dict[str, str] = {
    "Equivalence Partitioning": "Divide inputs into valid and invalid equivalence classes and pick a representative for each",
    "Boundary Value Analysis": "Pick values at and just around class boundaries (equal, just above, just below)",
    "Decision Table": "List a decision table for multi-condition scenarios and cover meaningful rule combinations",
    "Scenario Testing": "Chain steps across main and alternative flows to cover the happy path and key branches",
    "Error Guessing": "Use experience to target likely defects (empty values, special characters, duplicate submits)",
    "State Transition": "Cover legal and illegal state transitions and idempotent operations for stateful objects",
}

_BUILTIN_TEMPLATES: Dict[str, str] = {
    "en": """You are a senior software testing expert. Please generate test cases based on the following requirements:

    Requirement Description:
    {requirement}

    Please generate comprehensive and accurate test cases, {style}.
    Target case count: around {target_case_count}.

    Please prioritize the following coverage dimensions:
    {focus_text}

    Apply these test design methods where applicable:
    {method_text}

    Each test case should contain the following fields:
    - Case ID: Format as {id_prefix}001, {id_prefix}002, etc.
    - Case Name: Clearly describe the test scenario
    - Precondition: Conditions that need to be met before test execution
    - Test Steps: Detailed test operation steps
    - Expected Result: Expected output or behavior
    - Priority: High, Medium, Low

    {language_instruction}

    {template_params_text}

    Please ensure the test cases:
    1. Cover all major functional points
    2. Include normal and abnormal scenarios
    3. Consider boundary conditions and error handling
    4. Set reasonable priorities
    5. Follow the {case_style} style consistently
    6. If requirements are incomplete, infer carefully and reflect assumptions in preconditions
    7. Return only a valid JSON array without markdown fences

    Output schema example:
    [
      {{
        "Case ID": "{id_prefix}001",
        "Case Name": "User logs in with valid credentials",
        "Precondition": "Login page is available",
        "Test Steps": "1. Enter username\\n2. Enter password\\n3. Click Login",
        "Expected Result": "Login succeeds and user enters dashboard",
        "Priority": "High",
        "Test Type": "Functional"
      }}
    ]""",
    "zh": """你是一位资深软件测试专家，请基于以下需求生成测试用例：

    需求描述：
    {requirement}

    请生成全面、精准的测试用例，{style}。
    目标用例数量：约{target_case_count}条，可按风险和场景适当增减。

    请优先覆盖以下维度：
    {focus_text}

    酌情运用以下测试设计方法：
    {method_text}

    每个测试用例包含以下字段：
    - 用例ID：格式为{id_prefix}001, {id_prefix}002等
    - 用例名称：清晰描述测试场景
    - 前置条件：执行测试前需要满足的条件
    - 测试步骤：详细的测试操作步骤
    - 预期结果：期望的输出或行为
    - 优先级：高、中、低
    - 测试类型：如功能、异常、边界、权限、流程等，可选但建议返回

    {language_instruction}

    {template_params_text}

    请确保测试用例：
    1. 覆盖所有主要功能点
    2. 包含正常和异常场景
    3. 考虑边界条件和错误处理
    4. 优先级设置合理
    5. 严格遵循{case_style}的风格要求
    6. 若需求存在不明确之处，请基于合理假设补全，并在前置条件中体现假设
    7. 只返回合法 JSON 数组，不要附带 ```json 代码块或额外解释

    输出格式示例：
    [
      {{
        "用例ID": "{id_prefix}001",
        "用例名称": "用户使用正确账号密码登录",
        "前置条件": "系统已发布登录功能，测试账号状态正常",
        "测试步骤": "1. 打开登录页\\n2. 输入正确用户名\\n3. 输入正确密码\\n4. 点击登录",
        "预期结果": "登录成功并进入首页",
        "优先级": "高",
        "测试类型": "功能"
      }}
    ]""",
}


def _builtin_config() -> Dict[str, Any]:
    """返回内置兜底配置（深拷贝语义：每次新建字典，避免被外部修改污染）。"""
    return {
        "version": 1,
        "style_instructions": {k: dict(v) for k, v in _BUILTIN_STYLE_INSTRUCTIONS.items()},
        "language_instructions": dict(_BUILTIN_LANGUAGE_INSTRUCTIONS),
        "coverage_focus_options": dict(_BUILTIN_COVERAGE_FOCUS),
        "test_design_methods": dict(_BUILTIN_TEST_DESIGN_METHODS),
        "test_design_methods_en": dict(_BUILTIN_TEST_DESIGN_METHODS_EN),
        "templates": dict(_BUILTIN_TEMPLATES),
    }


def _config_path(namespace: str) -> Path:
    """根据 namespace 解析 YAML 路径，拒绝目录穿越。"""
    safe = Path(namespace).name
    if safe != namespace or not safe or safe in (".", ".."):
        raise ValueError(f"非法 prompt namespace: {namespace!r}")
    return _PROMPTS_DIR / f"{safe}.yaml"


def _file_signature(path: Path) -> Tuple[int, int]:
    """文件签名：mtime_ns + size，用于 LRU 缓存的热更新失效。"""
    stat = path.stat()
    return (stat.st_mtime_ns, stat.st_size)


@functools.lru_cache(maxsize=32)
def _load_cached(namespace: str, signature: Tuple[int, int]) -> Dict[str, Any]:
    """真正读盘并解析 YAML（受 lru_cache 保护）。signature 变化即失效重载。"""
    path = _config_path(namespace)
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Prompt 配置文件不是映射结构: {path}")
    return data


def get_config(namespace: str = _DEFAULT_NAMESPACE) -> Dict[str, Any]:
    """返回配置字典。文件未变命中缓存；改动后自动重载（热更新）。

    YAML 缺失 / 解析失败时退回内置兜底，保证调用方永远拿到可用配置。
    """
    path = _config_path(namespace)
    try:
        signature = _file_signature(path)
        return _load_cached(namespace, signature)
    except (OSError, ValueError, yaml.YAMLError):
        return _builtin_config()


def get_section(namespace: str, section: str) -> Dict[str, Any]:
    """取配置中的某个映射段（如 style_instructions），返回副本防止污染缓存。"""
    value = get_config(namespace).get(section)
    if not isinstance(value, dict):
        raise KeyError(f"Prompt 配置段不存在或格式错误: {namespace}.{section}")
    return dict(value)


def get_template(namespace: str, key: str) -> str:
    """取单个模板字符串。"""
    templates = get_config(namespace).get("templates", {})
    if key not in templates:
        raise KeyError(f"Prompt 模板不存在: {namespace}.templates.{key}")
    return str(templates[key])


def render(namespace: str, key: str, **variables: Any) -> str:
    """取模板并用 str.format 渲染变量（模板中 {{ }} 会转义为字面大括号）。"""
    return get_template(namespace, key).format(**variables)


_RESERVED_TEMPLATE_KEYS = {
    "requirement", "style", "target_case_count", "focus_text", "method_text",
    "id_prefix", "language_instruction", "case_style", "template_params_text",
}


def normalize_template_params(value: Any) -> Dict[str, str]:
    """把用户传入的 JSON 模板参数收敛为安全的字符串映射。

    借鉴 gotests 的 ``-template_params``：参数只作为附加约束进入提示词，
    不允许覆盖内置变量，也不允许塞入超长内容把提示词撑爆。
    """
    if value is None or value == "":
        return {}
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"模板参数不是合法 JSON: {exc.msg}") from exc
    elif isinstance(value, dict):
        parsed = value
    else:
        raise ValueError("模板参数必须是 JSON 对象")
    if not isinstance(parsed, dict):
        raise ValueError("模板参数必须是 JSON 对象")

    normalized: Dict[str, str] = {}
    for raw_key, raw_value in parsed.items():
        key = str(raw_key).strip()
        if not key or key in _RESERVED_TEMPLATE_KEYS:
            raise ValueError(f"模板参数键 {key!r} 非法或与内置变量冲突")
        if len(key) > 50:
            raise ValueError(f"模板参数键过长: {key[:30]}...")
        text = str(raw_value).strip()
        if len(text) > 500:
            raise ValueError(f"模板参数 {key!r} 的值过长（上限 500 字符）")
        if text:
            normalized[key] = text
    if len(normalized) > 20:
        raise ValueError("模板参数最多 20 项")
    return normalized


def format_template_params(params: Any) -> str:
    """把模板参数渲染成提示词里的附加约束段落。"""
    normalized = normalize_template_params(params)
    if not normalized:
        return "（无附加模板参数）"
    return "\n".join(f"- {key}: {value}" for key, value in normalized.items())


def clear_cache() -> None:
    """清空 LRU 缓存（测试或手动强制刷新用）。"""
    _load_cached.cache_clear()


def set_prompts_dir(directory: Path) -> Path:
    """临时切换 prompts 目录，返回切换前的目录（便于测试隔离与恢复）。

    切换后建议调用 clear_cache() 以避免命中旧目录的缓存条目。
    """
    global _PROMPTS_DIR
    old = _PROMPTS_DIR
    _PROMPTS_DIR = Path(directory).resolve()
    clear_cache()
    return old
