"""字段模板（schema 先行）：先定义字段类型与约束，再造数并校验。

借鉴 SDV 的 metadata 思路（数据类型 / 主键 / 约束），但保持轻量：
纯声明式、不引入 ML、不做复杂推断。输出可直接接质量体检模块。
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class FieldSpec:
    """单字段约束。"""

    name: str
    kind: str = "text"          # text / int / phone / email / id_card / choice
    primary_key: bool = False
    required: bool = True
    choices: tuple = field(default_factory=tuple)
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    pattern: Optional[str] = None


# 常用模板：用户选一个，即可开始生成
FIELD_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "用户账号": {
        "description": "用户名（主键）、手机号、邮箱、注册时间",
        "fields": [
            {"name": "username", "kind": "text", "primary_key": True},
            {"name": "phone", "kind": "phone"},
            {"name": "email", "kind": "email"},
            {"name": "created_at", "kind": "text"},
        ],
    },
    "订单记录": {
        "description": "订单号（主键）、金额、支付方式、状态",
        "fields": [
            {"name": "order_id", "kind": "text", "primary_key": True},
            {"name": "amount", "kind": "int", "min_value": 0, "max_value": 100000},
            {"name": "pay_status", "kind": "choice", "choices": ("待支付", "支付成功", "已退款")},
            {"name": "channel", "kind": "choice", "choices": ("Web", "iOS", "Android")},
        ],
    },
    "员工档案": {
        "description": "工号（主键）、姓名、年龄段、部门",
        "fields": [
            {"name": "employee_id", "kind": "text", "primary_key": True},
            {"name": "name", "kind": "text"},
            {"name": "age", "kind": "int", "min_value": 18, "max_value": 65},
            {"name": "department", "kind": "choice",
             "choices": ("测试", "研发", "产品", "运营")},
        ],
    },
}


def field_spec_from_dict(raw: Dict[str, Any]) -> FieldSpec:
    allowed_kinds = {"text", "int", "phone", "email", "id_card", "choice"}
    kind = raw.get("kind", "text")
    if kind not in allowed_kinds:
        raise ValueError(f"不支持的字段类型: {kind}，可用: {sorted(allowed_kinds)}")
    pattern = raw.get("pattern")
    if pattern and len(str(pattern)) > 128:
        raise ValueError("字段正则上限 128 字符")
    return FieldSpec(
        name=str(raw["name"]),
        kind=kind,
        primary_key=bool(raw.get("primary_key", False)),
        required=bool(raw.get("required", True)),
        choices=tuple(raw.get("choices", ())),
        min_value=raw.get("min_value"),
        max_value=raw.get("max_value"),
        pattern=str(pattern) if pattern else None,
    )


def validate_record(record: Dict[str, Any], specs: List[FieldSpec]) -> List[str]:
    """返回违规说明列表；空列表表示全部通过。"""
    problems: List[str] = []
    for spec in specs:
        value = record.get(spec.name)
        if value is None or value == "":
            if spec.required:
                problems.append(f"{spec.name}: 必填字段为空")
            continue

        text = str(value)
        if spec.pattern:
            try:
                if re.search(spec.pattern, text) is None:
                    problems.append(f"{spec.name}: 不匹配正则 {spec.pattern}")
            except re.error:
                problems.append(f"{spec.name}: 正则不合法")
        if spec.kind == "int":
            try:
                number = float(text)
            except ValueError:
                problems.append(f"{spec.name}: 不是数字")
            else:
                if not math.isfinite(number):
                    problems.append(f"{spec.name}: 不是有限数字")
                else:
                    if spec.min_value is not None and number < spec.min_value:
                        problems.append(f"{spec.name}: 小于下限 {spec.min_value}")
                    if spec.max_value is not None and number > spec.max_value:
                        problems.append(f"{spec.name}: 超过上限 {spec.max_value}")
        elif spec.kind == "phone" and not re.fullmatch(r"1\d{10}", text):
            problems.append(f"{spec.name}: 不是 11 位手机号")
        elif spec.kind == "email" and "@" not in text:
            problems.append(f"{spec.name}: 不是合法邮箱")
        elif spec.kind == "choice" and spec.choices and text not in {str(c) for c in spec.choices}:
            problems.append(f"{spec.name}: 不在候选项内")
    return problems


def validate_dataset(records: List[Dict[str, Any]], specs: List[FieldSpec]) -> Dict[str, Any]:
    """批量校验，含主键唯一性。"""
    pk_names = [s.name for s in specs if s.primary_key]
    field_problems = []
    for idx, record in enumerate(records):
        for problem in validate_record(record, specs):
            field_problems.append(f"第 {idx + 1} 条 · {problem}")

    pk_duplicates = []
    for name in pk_names:
        values = [str(r.get(name, "")) for r in records]
        dup_count = len(values) - len(set(values))
        if dup_count:
            pk_duplicates.append(f"{name}: {dup_count} 个重复值")

    all_problems = field_problems + pk_duplicates
    return {
        "checked": len(records),
        "passed": len(all_problems) == 0,
        "problems": all_problems[:20],
        "problem_count": len(all_problems),
        "primary_keys": pk_names,
    }
