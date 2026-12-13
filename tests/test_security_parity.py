"""安全语义层回归：Strix / Astra / VulnAPI 的本地可审计映射。"""
import pytest

from qa_toolkit.utils import security_parity as sp


SAMPLE_FINDINGS = [
    {
        "Severity": "high", "Category": "cors", "Title": "CORS 通配反射",
        "Target": "GET /api/user", "Evidence": "Access-Control-Allow-Origin=* with credentials=true",
        "OWASP": "API8:2023", "Recommendation": "改为精确白名单",
    },
    {
        "Severity": "medium", "Category": "auth_review", "Title": "变更接口缺鉴权提示",
        "Target": "POST /api/order", "Evidence": "（响应未提供可观测值）",
        "OWASP": "API5:2023", "Recommendation": "确认网关鉴权",
    },
    {
        "Severity": "info", "Category": "fingerprint", "Title": "Server 头暴露指纹",
        "Target": "GET /", "Evidence": "Server: nginx/1.2",
        "OWASP": "API8:2023", "Recommendation": "弱化指纹头",
    },
]

SAMPLE_INTERFACES = [
    {"method": "POST", "path": "/api/login", "name": "用户登录", "description": "user login"},
    {"method": "POST", "path": "/api/logout", "name": "退出", "description": "sign out"},
    {"method": "POST", "path": "/api/token/refresh", "name": "刷新令牌", "description": "refresh token"},
    {"method": "GET", "path": "/api/swagger.json", "name": "契约", "description": "swagger doc"},
    {"method": "GET", "path": "/actuator/env", "name": "运维", "description": "spring actuator"},
]


class TestNormalize:
    def test_normalizes_uppercase_keys(self):
        items = sp.normalize_findings(SAMPLE_FINDINGS)
        assert items[0]["severity"] == "high"
        assert items[0]["title"] == "CORS 通配反射"
        assert items[0]["category"] == "cors"

    def test_ignores_non_mapping_and_clamps_evidence(self):
        long = "x" * (sp.MAX_EVIDENCE_CHARS + 100)
        items = sp.normalize_findings([
            "not a dict",
            {"Severity": "low", "Evidence": long},
        ])
        assert len(items) == 1
        assert len(items[0]["evidence"]) == sp.MAX_EVIDENCE_CHARS

    def test_rejects_non_list_and_over_limit(self):
        with pytest.raises(ValueError, match="必须是列表"):
            sp.normalize_findings({"a": 1})
        with pytest.raises(ValueError, match="最多"):
            sp.normalize_findings([{}] * (sp.MAX_FINDINGS + 1))


class TestRiskGrading:
    def test_single_finding_score_and_reasons(self):
        row = sp.classify_finding_risk(SAMPLE_FINDINGS[0])
        assert row["severity"] == "high"
        assert row["score"] >= 7.5
        assert row["level"] in ("high", "critical")
        assert "OWASP" in row["reasons"]

    def test_placeholder_evidence_does_not_boost(self):
        boosted = sp.classify_finding_risk(SAMPLE_FINDINGS[0])
        plain = sp.classify_finding_risk({
            "Severity": "high", "Title": "配置问题", "Evidence": "missing hsts header", "OWASP": "API9:2023"
        })
        assert boosted["score"] > plain["score"]

    def test_grade_counts_and_ordering(self):
        report = sp.grade_findings_risks(SAMPLE_FINDINGS)
        assert report["total"] == 3
        assert report["counts"]["high"] == 1
        assert report["counts"]["medium"] == 1
        assert report["rows"][0]["score"] >= report["rows"][-1]["score"]
        assert "不是官方 CVSS" in report["explanation"]

    def test_empty_findings_top_level_none(self):
        report = sp.grade_findings_risks([])
        assert report["total"] == 0
        assert report["top_level"] == "none"

    def test_score_is_bounded_even_with_all_boosts(self):
        row = sp.classify_finding_risk({
            "Severity": "critical", "Title": "越权明文泄露",
            "Evidence": "anonymous 未授权 wildcard public 通配 泄露", "OWASP": "API1:2023,API5:2023",
        })
        assert row["score"] <= 10.0


class TestDiscovery:
    def test_matches_candidate_paths_and_fingerprints(self):
        report = sp.discover_attack_surface(SAMPLE_INTERFACES, base_url="https://api.example.com")
        types = {row["类型"] for row in report["rows"]}
        assert "接口契约" in types
        assert "运维端点" in types
        assert any("Swagger" in tag or "OpenAPI" in tag for tag in report["fingerprints"])
        assert all(row["路径"].startswith("https://") for row in report["rows"])

    def test_base_url_validation(self):
        with pytest.raises(ValueError, match="userinfo"):
            sp.discover_attack_surface(SAMPLE_INTERFACES, base_url="https://u:p@api.example.com")
        with pytest.raises(ValueError, match="http"):
            sp.discover_attack_surface(SAMPLE_INTERFACES, base_url="ftp://api.example.com")

    def test_dedupes_and_bounds_candidates(self):
        many = [{"method": "GET", "path": "/.env"} for _ in range(100)]
        report = sp.discover_attack_surface(many)
        assert len(report["rows"]) <= sp.MAX_DISCOVERY_ITEMS
        assert len(report["rows"]) == len({row["路径"] for row in report["rows"]})

    def test_no_interfaces_still_lists_well_known(self):
        report = sp.discover_attack_surface([])
        assert len(report["rows"]) >= 1
        assert any("请求" in note for note in report["notes"])


class TestSecretReferences:
    def test_safe_references_pass(self):
        config = 'default:\n  env: JWT_TOKEN\n  api_key: file:/run/secrets/key\n  password: command:op read\n  authorization: oauth2:default'
        report = sp.audit_secret_references(config)
        assert report["safe"] is True
        assert report["plain_count"] == 0

    def test_plain_secret_is_flagged(self):
        report = sp.audit_secret_references('token: sk-live-abc123secret\nx-api-key: abcdef123456')
        assert report["safe"] is False
        assert report["plain_count"] == 2
        assert any(row["判定"] == "疑似明文" for row in report["rows"])

    def test_comments_and_irrelevant_keys_ignored(self):
        report = sp.audit_secret_references('# token: commented\nname: my-service\nport: 8080')
        assert report["checked"] == 0
        assert report["rows"][0]["判定"] == "未发现"

    def test_empty_and_over_limit(self):
        with pytest.raises(ValueError, match="不能为空"):
            sp.audit_secret_references("")
        with pytest.raises(ValueError, match="字符"):
            sp.audit_secret_references("x" * (sp.MAX_CONFIG_CHARS + 1))


class TestAuthFlowCoverage:
    def test_detects_covered_flows(self):
        report = sp.plan_auth_flow_coverage(SAMPLE_INTERFACES)
        flow_map = {row["认证流"]: row for row in report["rows"]}
        assert flow_map["登录"]["状态"] == "已覆盖"
        assert flow_map["登出"]["状态"] == "已覆盖"
        assert flow_map["令牌刷新"]["状态"] == "已覆盖"
        assert report["covered"] >= 3
        assert report["gap_count"] == report["total"] - report["covered"]

    def test_missing_flows_are_gaps(self):
        report = sp.plan_auth_flow_coverage([{"method": "GET", "path": "/health"}])
        assert all(row["状态"] == "待补充" for row in report["rows"])
        assert report["covered"] == 0

    def test_review_notes_present(self):
        report = sp.plan_auth_flow_coverage(SAMPLE_INTERFACES)
        assert all(row["复核要点"] for row in report["rows"])


class TestEvidenceAudit:
    def test_placeholder_needs_evidence(self):
        report = sp.audit_poc_evidence(SAMPLE_FINDINGS)
        row_map = {row["标题"]: row for row in report["rows"]}
        assert row_map["变更接口缺鉴权提示"]["判定"] == "需补证"
        assert "占位" in row_map["变更接口缺鉴权提示"]["问题"]
        assert row_map["CORS 通配反射"]["判定"] == "可复核"

    def test_empty_evidence_and_missing_recommendation(self):
        report = sp.audit_poc_evidence([{"Severity": "low", "Title": "X"}])
        row = report["rows"][0]
        assert row["判定"] == "需补证"
        assert "证据为空" in row["问题"]
        assert "缺少修复建议" in row["问题"]

    def test_counts_and_disclaimer(self):
        report = sp.audit_poc_evidence(SAMPLE_FINDINGS)
        assert report["reviewable"] + report["needs_evidence"] == report["total"]
        assert "不等于漏洞真实存在" in report["explanation"]


class TestGate:
    def test_gate_fails_when_high_exceeds_limit(self):
        report = sp.evaluate_security_gate(SAMPLE_FINDINGS, {"critical": 0, "high": 0})
        assert report["gate"] == "Fail"
        assert report["failed"] >= 1
        high_row = next(row for row in report["rows"] if row["级别"] == "high")
        assert high_row["实际"] == 1 and high_row["结果"] == "Fail"

    def test_gate_passes_when_within_limit(self):
        report = sp.evaluate_security_gate(SAMPLE_FINDINGS, {"critical": 0, "high": 1})
        assert report["gate"] == "Pass"
        assert report["failed"] == 0

    def test_empty_policy_is_unset(self):
        report = sp.evaluate_security_gate(SAMPLE_FINDINGS, {})
        assert report["gate"] == "未设置门禁"

    def test_invalid_policy_rejected(self):
        with pytest.raises(ValueError, match="键值结构"):
            sp.evaluate_security_gate(SAMPLE_FINDINGS, ["critical"])
        with pytest.raises(ValueError, match="未知严重级别"):
            sp.evaluate_security_gate(SAMPLE_FINDINGS, {"urgent": 1})
        with pytest.raises(ValueError, match="上限"):
            sp.evaluate_security_gate(SAMPLE_FINDINGS, {"high": -1})


class TestPenetrationPlan:
    def test_four_stages_and_guardrails(self):
        plan = sp.plan_penetration_stages(interface_count=5, finding_count=3)
        assert plan["stage_count"] == 4
        assert "侦察" in plan["rows"][0]["阶段"]
        assert "不发包" in plan["rows"][0]["护栏"]
        assert plan["interface_count"] == 5

    def test_counts_are_bounded(self):
        with pytest.raises(ValueError, match="接口数"):
            sp.plan_penetration_stages(interface_count=-1)
        with pytest.raises(ValueError, match="发现数"):
            sp.plan_penetration_stages(finding_count=sp.MAX_FINDINGS + 1)


class TestHostileInput:
    """敌意输入与性能边界：单个字符只消费一次，不把用户文本喂给正则。"""

    def test_no_regex_module_imported(self):
        assert not hasattr(sp, "re"), "security_parity 不应 import re，避免 ReDoS 面"

    def test_large_findings_input_is_bounded(self):
        hostile = [{"Severity": "high", "Evidence": "x" * 400}] * sp.MAX_FINDINGS
        report = sp.grade_findings_risks(hostile)
        assert report["total"] == sp.MAX_FINDINGS

    def test_number_scanner_rejects_polynomial_style_input(self):
        assert sp._strict_number("99999999999999999999.999999") is not None
        assert sp._strict_number("1e1000000") is None
        assert sp._strict_number("++1") is None
        assert sp._strict_number("1.2.3") is None
