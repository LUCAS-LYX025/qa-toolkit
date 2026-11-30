"""轻量 LLM 客户端：把一段 prompt 发给任意受支持平台，拿回纯文本响应。

与 ``test_case_generator`` 的 6 个 ``_call_*_api`` 区别：那些方法绑定了
「用例生成」的固定 schema 与解析；这里只做传输层（prompt 文本进、响应文本出），
供「需求追踪矩阵」「需求变更 Diff」等需要自定义结构化输出的场景复用。

不修改既有生成器，零回归风险。平台/凭证约定与 ``REQUIRED_API_FIELDS`` 一致。
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import requests

REQUEST_TIMEOUT_SECONDS = 60

SUPPORTED_PLATFORMS = ("ali", "openai", "anthropic", "baidu", "spark", "glm")

REQUIRED_FIELDS: Dict[str, tuple] = {
    "ali": ("api_key",),
    "openai": ("api_key",),
    "anthropic": ("api_key",),
    "baidu": ("api_key", "secret_key"),
    "spark": ("api_key", "model_id"),
    "glm": ("api_key", "model_version"),
}


def validate_config(platform: str, api_config: Dict[str, Any]) -> Optional[str]:
    """返回缺失字段说明；配置合法返回 None。"""
    if platform not in SUPPORTED_PLATFORMS:
        return f"不支持的平台: {platform}"
    if not isinstance(api_config, dict):
        return "API 配置必须是字典"
    missing = [f for f in REQUIRED_FIELDS[platform] if not str(api_config.get(f, "") or "").strip()]
    return f"缺少必要配置: {', '.join(missing)}" if missing else None


def _chat_url(platform: str, api_base: Optional[str]) -> str:
    base = str(api_base or "").strip().rstrip("/")
    if platform == "ali":
        base = base or "https://dashscope.aliyuncs.com/compatible-mode/v1"
        return base if base.endswith("/chat/completions") else f"{base}/chat/completions"
    if platform == "anthropic":
        base = base or "https://api.anthropic.com/v1/messages"
        if base.endswith("/messages"):
            return base
        return f"{base}/messages"
    base = base or "https://api.openai.com/v1"
    return base if base.endswith("/chat/completions") else f"{base}/chat/completions"


def _post_json(url: str, headers: Dict[str, str], payload: Dict[str, Any]) -> Dict[str, Any]:
    response = requests.post(url, headers=headers, json=payload, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def call_llm(prompt: str, platform: str, api_config: Dict[str, Any]) -> str:
    """发送 prompt 并返回模型响应文本（不做业务层解析）。"""
    error = validate_config(platform, api_config)
    if error:
        raise ValueError(error)

    if platform == "baidu":
        from urllib.parse import urlencode
        query = urlencode({
            "grant_type": "client_credentials",
            "client_id": api_config["api_key"],
            "client_secret": api_config["secret_key"],
        })
        token_data = _post_json(f"https://aip.baidubce.com/oauth/2.0/token?{query}", {}, {})
        token = token_data.get("access_token")
        if not token:
            raise RuntimeError("获取百度 access_token 失败")
        data = _post_json(
            f"https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/completions?access_token={token}",
            {"Content-Type": "application/json"},
            {"messages": [{"role": "user", "content": prompt}], "temperature": 0.2},
        )
        if "result" not in data:
            raise RuntimeError("百度响应格式错误")
        return str(data["result"])

    if platform == "spark":
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("请安装 openai 库: pip install openai") from exc
        client = OpenAI(
            api_key=api_config["api_key"],
            base_url=str(api_config.get("api_base") or "http://maas-api.cn-huabei-1.xf-yun.com/v1"),
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response = client.chat.completions.create(
            model=api_config["model_id"],
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            stream=False,
        )
        if response.choices and response.choices[0].message.content:
            return str(response.choices[0].message.content)
        raise RuntimeError("星火响应格式错误")

    if platform == "anthropic":
        data = _post_json(
            _chat_url("anthropic", api_config.get("api_base")),
            {
                "x-api-key": api_config["api_key"],
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            {
                "model": str(api_config.get("model_version") or "claude-3-haiku-20240307"),
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 4096,
                "temperature": 0.2,
            },
        )
        texts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
        if not texts:
            raise RuntimeError("Anthropic 响应格式错误")
        return "".join(texts)

    # ali / openai / glm：OpenAI 兼容 chat completions
    model_key = "model_version" if platform in ("ali", "glm") else "model_version"
    default_model = {
        "ali": "qwen-flash", "openai": "gpt-3.5-turbo", "glm": "glm-4-flash",
    }[platform]
    data = _post_json(
        _chat_url(platform, api_config.get("api_base")),
        {
            "Authorization": f"Bearer {api_config['api_key']}",
            "Content-Type": "application/json",
        },
        {
            "model": str(api_config.get(model_key) or default_model),
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        },
    )
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"{platform} 响应格式错误")
    return str(choices[0]["message"]["content"])


def extract_json_list(text: str) -> List[Dict[str, Any]]:
    """从模型文本里稳健提取 JSON 数组（兼容围栏与包裹对象）。"""
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```json\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    candidates = [cleaned]
    match = re.search(r"\[\s*\{.*\}\s*\]", cleaned, re.DOTALL)
    if match:
        candidates.insert(0, match.group())

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except (ValueError, TypeError):
            continue
        if isinstance(parsed, list):
            return [x for x in parsed if isinstance(x, dict)]
        if isinstance(parsed, dict):
            for key in ("items", "data", "results", "requirements", "changes", "links"):
                value = parsed.get(key)
                if isinstance(value, list):
                    return [x for x in value if isinstance(x, dict)]
    raise ValueError("无法从响应中提取 JSON 数组")


def call_llm_json(prompt: str, platform: str, api_config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """调用模型并直接解析为 JSON 对象列表。"""
    return extract_json_list(call_llm(prompt, platform, api_config))
