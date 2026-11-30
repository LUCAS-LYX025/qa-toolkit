"""需求追踪矩阵 / 变更 Diff 面板（用例生成器第 4 个 tab）。

设计：组件只负责渲染与收集输入，业务逻辑全部在
``tools/requirement_traceability`` 的纯函数里，便于单测。
"""
from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from qa_toolkit.tools.requirement_traceability import (
    build_trace_matrix,
    diff_requirements,
    extract_requirements_local,
)


def render_traceability_panel(
    requirement_text: str,
    cases: List[Dict[str, Any]],
    platform: str = "",
    api_config: Dict[str, Any] | None = None,
) -> None:
    """渲染「需求追踪」面板：矩阵覆盖分析 + 变更 Diff。"""
    st.markdown("#### 需求-用例追踪矩阵")
    st.caption(
        "从需求中提取可验证条目，与已生成用例建立映射，找出漏测的需求（covered/uncovered）。"
        "未填 API Key 时走本地关键词规则，填了则额外做 AI 语义映射。"
    )

    if not (requirement_text or "").strip():
        st.info("请先在「需求输入」里填写需求，再来看追踪矩阵。")
    else:
        try:
            report = build_trace_matrix(
                requirement_text, cases or [], platform=platform, api_config=api_config
            )
        except Exception as exc:
            st.error(f"生成追踪矩阵失败: {exc}")
            report = None

        if report is not None:
            col1, col2, col3, col4 = st.columns(4)
            stats = report.to_dict()["stats"]
            col1.metric("需求条目", stats["requirements"])
            col2.metric("已覆盖", stats["covered"])
            col3.metric("未覆盖", stats["uncovered"])
            col4.metric("覆盖率", f"{stats['coverage_rate'] * 100:.1f}%")

            if report.links:
                st.markdown("**映射明细**")
                st.dataframe(
                    pd.DataFrame([
                        {"需求ID": l.req_id, "用例ID": l.case_id,
                         "置信度": l.confidence, "依据": l.evidence}
                        for l in report.links
                    ]),
                    use_container_width=True,
                )
            if report.uncovered_req_ids:
                st.warning("以下需求尚未被任何用例覆盖：" + "、".join(report.uncovered_req_ids))
                st.caption("可以把这些条目补进需求重新生成用例，或手动补对应用例。")
            else:
                st.success("所有需求条目都有用例覆盖。")

    st.divider()
    st.markdown("#### 需求变更增量分析（AI Diff）")
    st.caption(
        "粘贴变更后的需求，与当前需求对比，识别新增/修改/删除的条目，"
        "并标注受影响的用例。纯本地也能跑（SequenceMatcher），AI 增强需配置模型。"
    )

    new_requirement = st.text_area(
        "变更后的需求文本",
        height=140,
        key="tcg_diff_new_requirement",
        placeholder="粘贴修改后的需求……",
    )
    if secondary := st.button("分析变更", key="tcg_diff_run"):
        if not (requirement_text or "").strip() or not (new_requirement or "").strip():
            st.warning("需要同时有原需求和变更后的需求。")
        else:
            try:
                matrix = build_trace_matrix(requirement_text, cases or []) if cases else None
                diff = diff_requirements(
                    requirement_text, new_requirement,
                    platform=platform, api_config=api_config, matrix=matrix,
                )
                st.session_state["tcg_diff_result"] = diff.to_dict()
            except Exception as exc:
                st.error(f"变更分析失败: {exc}")

    result = st.session_state.get("tcg_diff_result")
    if result:
        st.markdown("**变更摘要**")
        s = result["stats"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("新增", s["added"])
        c2.metric("修改", s["modified"])
        c3.metric("删除", s["removed"])
        c4.metric("未变", s["unchanged"])
        st.dataframe(
            pd.DataFrame([
                {
                    "条目ID": c["req_id"], "变更类型": c["change_type"],
                    "原内容": c["old_text"], "新内容": c["new_text"],
                    "相似度": round(c["similarity"], 2),
                    "受影响用例": "、".join(c["impacted_case_ids"]),
                    "建议": c["suggestion"],
                }
                for c in result["changes"]
            ]),
            use_container_width=True,
        )
