"""AI 测试三角色编排（对标 Playwright 官方 planner / generator / healer agents）。

设计要点（见 DESIGN.md）：
- 三段职责分开，每段都有**可审查的中间产物**：覆盖计划（Markdown）、用例列表（JSON）、
  失败归因建议（文本）；不把「AI 一次生成」做成黑盒。
- 模型调用复用 ``llm_client.call_llm``，prompt 从 YAML 读取（热更新），不引入新依赖。
- 本模块只做编排与产物规范化，不碰 Streamlit UI；页面可在任意一段单独调用。
- generator 段复用既有 ``TestCaseGenerator``（含需求-用例追踪矩阵），不造第二套生成逻辑。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from qa_toolkit.config import prompt_registry
from qa_toolkit.tools import llm_client

PLANNER_NAMESPACE = "test_planning"
HEALER_NAMESPACE = "test_healing"
GENERATOR_NAMESPACE = "test_case_generation"

# 失败归因白名单（healer 输出第一段必须是这四类之一）
VERDICT_CATEGORIES = ("产品缺陷", "测试断言问题", "环境数据问题", "网络或超时")


def _load_template(namespace: str, key: str, fallback: str) -> str:
    """读取 prompt 模板；文件缺失时返回内置兜底，不让工具整体不可用。"""
    config = prompt_registry.get_config(namespace)
    # 新 namespace 缺文件时 get_config 会回退到 test_case_generation 的配置，
    # 其 templates 里没有 planner/healer 的 key，此时用兜底。
    template = (config.get("templates") or {}).get(key)
    return str(template) if template else fallback


def build_plan_prompt(requirement: str, context: str = "", language: str = "中文") -> str:
    template = _load_template(
        PLANNER_NAMESPACE,
        "zh" if language != "英文" else "en",
        "请基于需求 {requirement} 输出可审查的测试覆盖计划（范围/风险/覆盖清单/不测项）。上下文：{context}",
    )
    return template.replace("{requirement}", str(requirement or "")[:20000]).replace(
        "{context}", str(context or "")[:10000]
    )


def build_healing_prompt(
    case_name: str, error: str, request: str = "", response: str = "", language: str = "中文"
) -> str:
    template = _load_template(
        HEALER_NAMESPACE,
        "zh" if language != "英文" else "en",
        "失败用例 {case_name}，错误 {error}。请求：{request}；响应：{response}。请给出归因与修复建议。",
    )
    return (
        template.replace("{case_name}", str(case_name or "")[:200])
        .replace("{error}", str(error or "")[:2000])
        .replace("{request}", str(request or "")[:4000])
        .replace("{response}", str(response or "")[:4000])
    )


def plan(requirement: str, platform: str, api_config: Dict[str, Any],
         context: str = "", language: str = "中文") -> Dict[str, Any]:
    """planner 段：产出可审查的覆盖计划（Markdown）。"""
    prompt = build_plan_prompt(requirement, context, language)
    text = llm_client.call_llm(prompt, platform, api_config)
    return {"artifact_type": "plan", "text": str(text or "").strip(), "source_requirement": str(requirement or "")[:200]}


def generate_from_plan(plan_text: str, id_prefix: str, platform: str, api_config: Dict[str, Any],
                       language: str = "中文", case_style: str = "标准格式") -> Dict[str, Any]:
    """generator 段：按计划生成用例，复用既有 TestCaseGenerator 的 prompt/解析链。"""
    from qa_toolkit.tools.test_case_generator import TestCaseGenerator

    generator = TestCaseGenerator()
    cases = generator.generate_testcases(
        requirement=plan_text,
        id_prefix=id_prefix,
        case_style=case_style,
        language=language,
        platform=platform,
        api_config=api_config,
    )
    return {"artifact_type": "cases", "cases": cases, "source_plan": str(plan_text or "")[:20000]}


def heal(case_name: str, error: str, platform: str, api_config: Dict[str, Any],
         request: str = "", response: str = "", language: str = "中文") -> Dict[str, Any]:
    """healer 段：失败归因 + 修复建议，不自动改代码。"""
    prompt = build_healing_prompt(case_name, error, request, response, language)
    text = str(llm_client.call_llm(prompt, platform, api_config) or "").strip()
    verdict = ""
    for category in VERDICT_CATEGORIES:
        if category in text:
            verdict = category
            break
    return {
        "artifact_type": "healing",
        "text": text,
        "verdict": verdict or "未归类",
        "source_case": str(case_name or "")[:200],
    }


def run_pipeline(requirement: str, id_prefix: str, platform: str, api_config: Dict[str, Any],
                 language: str = "中文") -> Dict[str, Any]:
    """三段式一键跑：plan → generate，保留每阶段产物供人工审查。"""
    plan_artifact = plan(requirement, platform, api_config, language=language)
    cases_artifact = generate_from_plan(
        plan_artifact["text"], id_prefix, platform, api_config, language=language
    )
    return {
        "plan": plan_artifact,
        "cases": cases_artifact,
        "traceability": {
            "source_requirement": plan_artifact["source_requirement"],
            "case_count": len(cases_artifact.get("cases") or []),
            "intermediate_artifacts": ["plan", "cases"],
        },
    }
