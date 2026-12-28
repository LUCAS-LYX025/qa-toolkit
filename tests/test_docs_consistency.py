"""文档一致性的回归锁：中英 README 对标内容、路线图、数量口径与深度文档。

对标五库那轮之后，对标表 / 怎么选 / 能力表 / 已完成清单散落在中英 README 多处，
靠人工同步容易漏（曾出现代码合了但 README 对标表没更新）。这里锁住可机检的部分。
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


BENCHMARK_PROJECTS = {
    "SDV": "sdv-dev/SDV",
    "Faker": "fzaninotto/Faker",
    "audiocraft": "facebookresearch/audiocraft",
    "distilabel": "argilla-io/distilabel",
    "easy-dataset": "ConardLi/easy-dataset",
    "Keploy": "keploy/keploy",
    "gotests": "cweill/gotests",
    "qodo-cover": "qodo-ai/qodo-cover",
    "DevPulse": "scalefirstai/DevPulse",
    "coverity_metrics": "lejouni/coverity_metrics",
    "MantisBT": "mantisbt/mantisbt",
    "lnav": "tstack/lnav",
    "Graylog": "Graylog2/graylog2-server",
    "Loki": "grafana/loki",
    "Superset": "apache/superset",
    "Metabase": "metabase/metabase",
    "Redash": "getredash/redash",
    "delta": "dandavison/delta",
    "difftastic": "Wilfred/difftastic",
    "WinMerge": "WinMerge/winmerge",
    "Text-Statistics": "DaveChild/Text-Statistics",
    "text-count": "sen-ltd/text-count",
    "RegExr": "gskinner/regexr",
    "grex": "pemistahl/grex",
    "regex-tester-with-explainer": "0xelitesystem/regex-tester-with-explainer",
    "json_repair": "mangiucugna/json_repair",
    "json-formatter": "koniz-dev/json-formatter",
    "JSONify": "andy-zhangtao/JSONify",
    "CyberChef": "gchq/CyberChef",
    "Ciphey": "Ciphey/Ciphey",
    "VeraCrypt": "veracrypt/VeraCrypt",
    "dayjs": "iamkun/dayjs",
    "Joda-Time": "JodaOrg/joda-time",
    "date-fns": "date-fns/date-fns",
    "Upscayl": "upscayl/upscayl",
    "ImageMagick": "ImageMagick/ImageMagick",
    "Squoosh": "GoogleChromeLabs/squoosh",
    "MyIP": "jason5ng32/MyIP",
    "ip2region": "lionsoul2014/ip2region",
    "weppos/whois": "weppos/whois",
    "k6": "grafana/k6",
    "Locust": "locustio/locust",
    "Apache JMeter": "apache/jmeter",
    "Strix": "usestrix/strix",
    "Astra": "flipkart-incubator/Astra",
    "VulnAPI": "cerberauth/vulnapi",
    "Swagger UI": "swagger-api/swagger-ui",
    "Scalar": "scalar/scalar",
    "MSW": "mswjs/msw",
    "Karate": "karatelabs/karate",
}


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_benchmark_projects_present_in_comparison_table(readme):
    text = _read(readme)
    # 只查「对照知名开源项目 / Compared with well-known」那一节，避免致谢里提到 Faker 就算通过。
    marker = "### 对照知名开源项目" if readme == "README.md" else "### Compared with well-known open-source projects"
    assert marker in text, f"{readme} 找不到对标章节"
    section = text.split(marker, 1)[1].split("\n## ", 1)[0]
    for name, slug in BENCHMARK_PROJECTS.items():
        assert slug in section, f"{readme} 对标表缺 {name}（{slug}）"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_time_parity_projects_registered_in_both_directions(readme):
    """本轮三个项目必须在字典和 README 双向登记（只删字典也要能发现）。"""
    text = _read(readme)
    for name, slug in (
        ("dayjs", "iamkun/dayjs"),
        ("Joda-Time", "JodaOrg/joda-time"),
        ("date-fns", "date-fns/date-fns"),
    ):
        assert BENCHMARK_PROJECTS.get(name) == slug, f"{name} 未登记进 BENCHMARK_PROJECTS"
        assert slug in text, f"{readme} 对标表缺 {name}（{slug}）"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_image_parity_projects_registered_in_both_directions(readme):
    """本轮三个图像项目必须在字典和 README 双向登记（只删字典也要能发现）。"""
    text = _read(readme)
    for name, slug in (
        ("Upscayl", "upscayl/upscayl"),
        ("ImageMagick", "ImageMagick/ImageMagick"),
        ("Squoosh", "GoogleChromeLabs/squoosh"),
    ):
        assert BENCHMARK_PROJECTS.get(name) == slug, f"{name} 未登记进 BENCHMARK_PROJECTS"
        assert slug in text, f"{readme} 对标表缺 {name}（{slug}）"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_ip_parity_projects_registered_in_both_directions(readme):
    """本轮三个 IP 项目必须在字典和 README 双向登记（只删一边也要能发现）。"""
    text = _read(readme)
    for name, slug in (
        ("MyIP", "jason5ng32/MyIP"),
        ("ip2region", "lionsoul2014/ip2region"),
        ("weppos/whois", "weppos/whois"),
    ):
        assert BENCHMARK_PROJECTS.get(name) == slug, f"{name} 未登记进 BENCHMARK_PROJECTS"
        assert slug in text, f"{readme} 对标表缺 {name}（{slug}）"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_performance_parity_projects_registered_in_both_directions(readme):
    """本轮三个性能项目必须在字典和 README 双向登记。"""
    text = _read(readme)
    for name, slug in (
        ("k6", "grafana/k6"),
        ("Locust", "locustio/locust"),
        ("Apache JMeter", "apache/jmeter"),
    ):
        assert BENCHMARK_PROJECTS.get(name) == slug, f"{name} 未登记进 BENCHMARK_PROJECTS"
        assert slug in text, f"{readme} 对标表缺 {name}（{slug}）"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_security_parity_projects_registered_in_both_directions(readme):
    """本轮三个安全项目必须在字典和 README 双向登记（只删一边也要能发现）。"""
    text = _read(readme)
    for name, slug in (
        ("Strix", "usestrix/strix"),
        ("Astra", "flipkart-incubator/Astra"),
        ("VulnAPI", "cerberauth/vulnapi"),
    ):
        assert BENCHMARK_PROJECTS.get(name) == slug, f"{name} 未登记进 BENCHMARK_PROJECTS"
        assert slug in text, f"{readme} 对标表缺 {name}（{slug}）"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_api_dev_parity_projects_registered_in_both_directions(readme):
    """本轮四个 API 协作项目必须在字典和 README 双向登记（只删一边也要能发现）。"""
    text = _read(readme)
    for name, slug in (
        ("Swagger UI", "swagger-api/swagger-ui"),
        ("Scalar", "scalar/scalar"),
        ("MSW", "mswjs/msw"),
        ("Karate", "karatelabs/karate"),
    ):
        assert BENCHMARK_PROJECTS.get(name) == slug, f"{name} 未登记进 BENCHMARK_PROJECTS"
        assert slug in text, f"{readme} 对标表缺 {name}（{slug}）"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_full_comparison_count_matches_actual_rows(readme):
    """顶层「最近新增」与完整表是两处独立表格：新增对标项目必须两处都加，
    且声明的项目数要等于完整表实际行数。曾出现只改了顶层表和计数、完整表漏加两行。"""
    text = _read(readme)
    marker = "### 对照知名开源项目" if readme == "README.md" else "### Compared with well-known open-source projects"
    section = text.split(marker, 1)[1].split("\n## ", 1)[0]
    full_marker = "**完整对照表**" if readme == "README.md" else "**Full comparison table**"
    assert full_marker in section, f"{readme} 找不到完整对照表"
    full = section.split(full_marker, 1)[1]

    declared = set(re.findall(r"(\d+) 个项目|(\d+) projects", full))
    declared_numbers = {int(a or b) for a, b in declared}
    assert len(declared_numbers) == 1, f"{readme} 完整表声明的项目数前后不一致：{declared_numbers}"
    declared_count = declared_numbers.pop()

    # 数据行：带 github.com 链接的项目行 + QA Toolkit 自身行；排除表头与分隔线。
    rows = [
        line for line in full.splitlines()
        if line.startswith("| [") and "github.com" in line
        or line.startswith("| **QA Toolkit**")
    ]
    assert len(rows) == declared_count, (
        f"{readme} 完整表声明 {declared_count} 个项目，实际 {len(rows)} 行——新增对标项目只改了计数或只加了顶层表"
    )
    for name, slug in BENCHMARK_PROJECTS.items():
        assert slug in full, f"{readme} 完整对照表缺 {name}（{slug}）——顶层表加了不算"

    # 未展开的短表只放最近 5 个，按新→旧排；完整表仍是所有项目的入口。
    top_head = "最近新增的 5 个对照项目：" if readme == "README.md" else "The 5 most recently added comparison projects:"
    top_start = text.index(top_head)
    full_summary = "展开查看完整对照表" if readme == "README.md" else "Show the full comparison table"
    top_end = text.index(full_summary, top_start)
    top = text[top_start:top_end]
    top_rows = [
        line for line in top.splitlines()
        if re.match(r"\|\s*\[[^\]]+\]\(https://github\.com/[^)]+\)", line)
    ]
    assert len(top_rows) == 5, f"{readme} 短表应只展示 5 个项目，实际 {len(top_rows)} 行"
    assert "swagger-api/swagger-ui" in top_rows[0], f"{readme} 短表首行应是最新项目 Swagger UI"
    assert "usestrix/strix" in top_rows[-1], f"{readme} 短表末行应是第 5 新的项目 Strix"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_details_tags_are_balanced(readme):
    """对照表折叠区曾用裸 <summary> 丢掉 <details> 开标签，导致多一个闭合标签、折叠失效。"""
    text = _read(readme)
    assert text.count("<details>") == text.count("</details>"), (
        f"{readme} 的 <details> 与 </details> 不配对："
        f"{text.count('<details>')} vs {text.count('</details>')}"
    )
    assert text.count("<details>") == text.count("<summary"), (
        f"{readme} 的 <details> 与 <summary> 数量不一致："
        f"{text.count('<details>')} vs {text.count('<summary')}"
    )


def test_language_switch_faq_mentions_collapsed_sidebar():
    """侧栏默认收起是实际行为，中英 FAQ 都要提示如何展开，避免一侧漏写。"""
    assert "»" in _read("README.md") and "侧栏默认收起" in _read("README.md"), (
        "中文 FAQ 缺侧栏默认收起的展开提示"
    )
    en = _read("README.en.md")
    assert "sidebar starts collapsed" in en and "`»`" in en, (
        "英文 FAQ 缺侧栏默认收起的展开提示"
    )


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_roadmap_expands_only_latest_version(readme):
    """路线图默认只展开当前最新版本，其余版本与后续计划折叠；说明文字要与折叠区一致。"""
    text = _read(readme)
    if readme == "README.md":
        assert "仅当前最新版本默认展开" in text
        assert "最近 3 个版本默认展开" not in text
        summary = "展开查看更早版本与后续计划（v1.7.8 → v1.0.0，共 19 个版本）"
        planned = "### 进行中 / 计划中"
    else:
        assert "only the current latest version is expanded by default" in text
        assert "the 3 most recent versions are expanded" not in text
        summary = "Show earlier versions and the roadmap ahead (v1.7.8 → v1.0.0, 19 versions)"
        planned = "### In progress / Planned"
    assert summary in text, f"{readme} 折叠区标题未同步到 v1.7.8 起"
    roadmap = text.split("## 路线图" if readme == "README.md" else "## Roadmap", 1)[1].split("\n## ", 1)[0]
    visible = roadmap.split("<details>", 1)[0]
    assert "### v1.7.9" in visible, f"{readme} 默认展开区缺当前最新版 v1.7.9"
    # 按版本标题判断，不用裸版本号：v1.7.4 条目正文会如实提到更早版本的发布范围。
    for version in ("v1.7.8", "v1.7.7", "v1.7.6", "v1.7.5", "v1.7.4", "v1.7.3", "v1.7.2", "v1.7.1", "v1.7.0"):
        assert f"### {version}" not in visible, f"{readme} {version} 版本段应折叠"
        assert f"### {version}" in roadmap, f"{readme} 折叠区缺 {version} 版本段"
    assert planned not in visible, f"{readme} 后续计划也应折叠"
    assert planned in roadmap, f"{readme} 折叠区缺后续计划小节"
    # 已合入的对标条目不得再退回「进行中」：#627 随 #628 一起进 master，#628 单独合入，#632 / #634 随后合入。
    marker = "🔄 进行中 | " if readme == "README.md" else "🔄 In progress | "
    stale = (
        ("对标 dayjs", "对标 Upscayl", "对标 MyIP", "对标 k6", "对标 Strix", "对标 Swagger UI")
        if readme == "README.md"
        else ("dayjs / Joda-Time", "Upscayl / ImageMagick", "MyIP / ip2region", "k6 / Locust", "Strix / Astra", "Swagger UI / Scalar")
    )
    for name in stale:
        assert f"{marker}{name}" not in roadmap, f"{readme} {name} 已合入，不应残留为进行中"
    # 发版后：#637/#638 归入折叠的历史 v1.7.6 版本段；更早的 #632/#634 在 v1.7.5 段。
    for pr in ("637", "638", "644", "646"):
        assert f"#{pr}" in roadmap, f"{readme} 历史 v1.7.6 版本段缺 #{pr} 的正式发布登记"
    for pr in ("632", "634", "640", "641", "642"):
        assert f"#{pr}" in roadmap, f"{readme} 历史版本段缺 #{pr} 的发布登记"
    # 已发布条目不得退回到计划区写成「已合入」，也不得残留「待 PR」措辞。
    pending = "已合入（待 PR）" if readme == "README.md" else "Merged (pending PR)"
    assert pending not in roadmap, f"{readme} 已发布条目不应残留「待 PR」措辞"
    for stale_marker in (("✅ 已合入（#632）", "✅ 已合入（#634）") if readme == "README.md" else ("✅ Merged (#632)", "✅ Merged (#634)")):
        assert stale_marker not in roadmap, f"{readme} 已发布条目不应残留「已合入」状态"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_comparison_table_collapses_full_table_and_guide(readme):
    """对照表短表常驻，完整表与「怎么选」必须包在同一组 <details> 内默认收起。

    曾经短表后的 <summary> 缺了 <details> 开标签，浏览器把完整表全部展开，
    这里锁住折叠结构，避免只改文案不改标签导致的回归。
    """
    text = _read(readme)
    head = "### 对照知名开源项目" if readme == "README.md" else "### Compared with well-known open-source projects"
    section = text.split(head, 1)[1].split("\n## ", 1)[0]
    short_head = "最近新增的 5 个对照项目" if readme == "README.md" else "The 5 most recently added"
    full_summary = "展开查看完整对照表" if readme == "README.md" else "Show the full comparison table"
    guide_head = "**怎么选**" if readme == "README.md" else "**How to choose"
    assert "<details>" in section, f"{readme} 对照表缺 <details> 开标签，完整表会全部展开"
    assert "</details>" in section, f"{readme} 对照表缺 </details> 闭合标签"
    open_tag = section.index("<details>")
    close_tag = section.index("</details>")
    assert section.index(short_head) < open_tag, f"{readme} 短表应在折叠区之外"
    assert full_summary in section[open_tag:close_tag], f"{readme} 完整表 summary 应在折叠区内"
    assert guide_head in section[open_tag:close_tag], f"{readme}「怎么选」应一起折叠"
    assert section.count("<details>") == section.count("</details>") == 1, f"{readme} 对照表折叠标签应成对且只有一组"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_roadmap_records_this_round(readme):
    text = _read(readme)
    roadmap = text.split("## 路线图" if readme == "README.md" else "## Roadmap", 1)[1].split("\n## ", 1)[0]
    if readme == "README.md":
        needles = (
            "对标 Faker", "对标 SDV", "对标 distilabel", "对标 audiocraft / easy-dataset",
            "演示动图", "仓库 SEO", "容器多阶段构建", "回归锁语义修复",
            "对标 Keploy", "对标 gotests", "对标 qodo-cover",
            "对标 DevPulse", "对标 coverity_metrics", "对标 MantisBT",
            "UI 工程判断 6 项改进", "响应式三级断点", "反馈文案诚实化", "版本面板",
            "内核整理三项", "typed store", "执行句柄",
            "对标 Strix / Astra / VulnAPI", "安全语义层", "攻击面发现", "CI 门禁", "密钥引用审计",
            "对标 Swagger UI / Scalar / MSW / Karate", "API 协作语义层", "规范体检", "示例语言", "Mock 场景", "Karate 骨架",
            "v1.7.1", "对标 lnav / Graylog / Loki", "对标 Superset / Metabase / Redash", "全局文档同步",
            "v1.7.2", "对标 delta", "对标 difftastic", "对标 WinMerge", "ZIP 文件对比",
            "对标 Text-Statistics", "对标 text-count", "英文可读性评分", "平假名/片假名", "社交渠道字数检查",
            "对标 RegExr", "grex", "regex-tester-with-explainer", "逐 token", "重复子串量化",
            "对标 json_repair", "容错修复", "对标 json-formatter", "结构统计", "树形视图",
            "对标 JSONify", "差异统计筛选", "实时查询", "全量 pytest 1220 通过",
            "对标 CyberChef", "对标 Ciphey", "对标 VeraCrypt", "Auto Bake", "密钥文件", "PIM",
            "依赖升级（#623）", "reportlab 锁 4.5.1", "python-dateutil 锁 2.9",
        )
    else:
        needles = (
            "Faker inspired", "SDV inspired", "distilabel inspired", "audiocraft / easy-dataset inspired",
            "Demo animations", "Repository SEO", "multi-stage containers", "lock semantics fixed",
            "Keploy inspired", "gotests inspired", "qodo-cover inspired",
            "DevPulse inspired", "coverity_metrics inspired", "MantisBT inspired",
            "Six UI engineering fixes", "responsive breakpoints", "skip link", "honest feedback copy", "version panel",
            "Three core refactors", "typed store", "streaming subprocess",
            "Strix / Astra / VulnAPI parity", "Security semantics", "attack-surface discovery", "CI gates", "secret-reference audit",
            "Swagger UI / Scalar / MSW / Karate parity", "API collaboration semantics", "spec audit", "example languages", "mock scenarios", "Karate skeleton",
            "v1.7.1", "lnav / Graylog / Loki inspired", "Superset / Metabase / Redash inspired", "Global docs sync",
            "v1.7.2", "delta inspired", "difftastic inspired", "WinMerge inspired", "ZIP file comparison",
            "Text-Statistics inspired", "text-count inspired", "English readability scores", "hiragana/katakana", "social platform",
            "RegExr", "grex", "regex-tester-with-explainer inspired", "token-by-token", "Repeated-substring quantification",
            "json_repair inspired", "bounded repair", "json-formatter inspired", "structure stats", "tree view",
            "JSONify inspired", "diff buckets", "live JSONPath queries", "full pytest suite 1220 passing",
            "CyberChef inspired", "Ciphey inspired", "VeraCrypt inspired", "Auto Bake", "keyfile", "PIM",
            "Dependency updates (#623)", "reportlab pinned to 4.5.1", "python-dateutil pinned to 2.9",
        )
    for needle in needles:
        assert needle in roadmap, f"{readme} 路线图缺「{needle}」"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_capability_table_and_tool_row_cover_new_features(readme):
    text = _read(readme)
    for needle in (
        "JSONL",
        "Alpaca",
        "ShareGPT",
        "unique",
        "quality check" if readme == "README.en.md" else "质量体检",
        "noise fields" if readme == "README.en.md" else "噪声字段",
        "template parameters" if readme == "README.en.md" else "模板参数",
        "attempt" if readme == "README.en.md" else "尝试记录",
        "health score" if readme == "README.en.md" else "健康分",
        "report-from-zip" if readme == "README.en.md" else "report-from-zip",
        "anonym" if readme == "README.en.md" else "匿名化",
        "layered settings" if readme == "README.en.md" else "分层配置",
        "label facets" if readme == "README.en.md" else "标签分面",
        "gzip-zip import" if readme == "README.en.md" else "gzip/zip 导入",
        "field X-Ray" if readme == "README.en.md" else "字段 X-Ray",
        "AST",
        "语法速查" if readme == "README.md" else "syntax cheat sheet",
        "逐 token" if readme == "README.md" else "token-by-token",
        "容错修复" if readme == "README.md" else "Bounded JSON repair",
        "子串搜索" if readme == "README.md" else "substring search",
        "差异筛选" if readme == "README.md" else "diff filtering",
        "实时查询" if readme == "README.md" else "Live JSONPath queries",
        "线索子串" if readme == "README.md" else "crib substring",
        "Auto Bake",
        "PIM" if readme == "README.md" else "PIM-to-iteration",
    ):
        assert needle.lower() in text.lower(), f"{readme} 缺能力描述「{needle}」"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_capability_table_lists_semantic_time_and_image_inspection(readme):
    """语义时间 / 图片体检必须出现在能力对比表里，不能只在对标表或 MANUAL 里登记。

    这两个 tab 是基于旧分支合入的，README 的能力表曾整段漏掉——
    这里把检查范围限定在「能力对比表」的 details 块内，避免别处提到同名能力假通过。
    """
    text = _read(readme)
    head = "<summary>能力对比表</summary>" if readme == "README.md" else "<summary>Capability comparison</summary>"
    assert head in text, f"{readme} 找不到能力对比表"
    table = text.split(head, 1)[1].split("</details>", 1)[0]
    if readme == "README.md":
        need = (
            "相对时间", "ISO 周历", "图片属性报告", "PSNR", "质量体积阶梯", "IP 子网计算", "WHOIS 文本解析",
            "攻击面发现清单", "CVSS 风格风险分级", "认证流覆盖", "证据体检", "CI 门禁", "密钥引用审计",
            "规范方言兼容体检", "Mock 场景编排", "Gherkin 断言骨架",
        )
    else:
        need = (
            "Relative time", "ISO week calendar", "Image attribute report", "PSNR", "quality-size ladder", "IP subnet math", "WHOIS text parsing",
            "Attack-surface list", "CVSS-style risk grading", "auth-flow coverage", "evidence audit", "CI gates", "secret-reference audit",
            "Spec dialect compatibility audit", "mock scenario planning", "Gherkin assertion skeleton",
        )
    for needle in need:
        assert needle.lower() in table.lower(), f"{readme} 能力对比表缺「{needle}」"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_tool_table_lists_new_tabs(readme):
    """17 个工具表里时间/图片两行要带上后加的子能力，不能停在合入前的功能清单。"""
    text = _read(readme)
    if readme == "README.md":
        need = (
            ("🕒 时间处理工具", "语义时间"),
            ("🖼️ 图片处理工具", "图片体检"),
            ("🌐 IP/域名查询工具", "IP 语义层"),
            ("🚀 接口性能测试", "性能语义层"),
            ("🛡️ 接口安全测试", "安全语义层"),
            ("🔧 接口研发辅助", "API 协作语义层"),
        )
    else:
        need = (
            ("🕒 Time processor", "semantic time"),
            ("🖼️ Image processor", "image inspection"),
            ("🌐 IP/domain lookup", "IP semantics"),
            ("🚀 API performance", "performance semantics"),
            ("🛡️ API security", "Security semantics"),
            ("🔧 API dev tools", "API collaboration semantics"),
        )
    for row_prefix, needle in need:
        row = next((line for line in text.splitlines() if line.startswith("| " + row_prefix)), None)
        assert row, f"{readme} 工具表缺「{row_prefix}」行"
        assert needle.lower() in row.lower(), f"{readme} 工具表「{row_prefix}」行缺「{needle}」"


def test_test_count_is_consistent_across_docs():
    match = re.search(r"tests-(\d+)%20passed", _read("README.md"))
    assert match, "README 徽章里找不到测试条数"
    count = match.group(1)

    assert f"tests-{count}%20passed" in _read("README.en.md"), "中英徽章测试条数不一致"
    targets = {
        "README.md": f"（{count} 条用例）",
        "README.en.md": f"({count} cases)",
        "CONTRIBUTING.md": f"~{count} cases",
        "docs/contributing.zh-CN.md": f"约 {count} 条",
        "docs/security.zh-CN.md": f"{count} 条 `pytest` 用例",
        "SECURITY.md": f"{count} `pytest` cases",
        "DESIGN.md": f"全量 {count} passed",
    }
    for name, needle in targets.items():
        assert needle in _read(name), f"{name} 的测试条数没同步到 {count}（应有「{needle}」）"


def test_manual_documents_new_data_generator_features():
    text = _read("MANUAL.md")
    section = text.split("## 2. 数据生成工具", 1)[1].split("\n## 3.", 1)[0]
    for needle in (
        "造数据修饰符",
        "值不重复",
        "按比例留空",
        "valid` 的 8 种规则",
        "质量体检",
        "字段模板先行",
        "JSONL",
        "ShareGPT",
    ):
        assert needle in section, f"MANUAL 数据生成章节缺「{needle}」"

    generator_section = text.split("## 3. 测试用例生成器", 1)[1].split("\n## 4.", 1)[0]
    for needle in ("模板参数", "质量体检", "尝试记录"):
        assert needle in generator_section, f"MANUAL 用例生成章节缺「{needle}」"
    api_section = text.split("## 5. 接口自动化测试", 1)[1].split("\n## 6.", 1)[0]
    for needle in ("回放噪声字段", "--noise-field"):
        assert needle in api_section, f"MANUAL 接口自动化章节缺「{needle}」"


def test_design_records_the_benchmark_decision():
    text = _read("DESIGN.md")
    assert "## 40." in text and "对标五库" in text, "DESIGN 缺第 40 节对标决策"
    section = text.split("## 40.", 1)[1]
    for needle in ("SDV", "Faker", "audiocraft", "distilabel", "easy-dataset"):
        assert needle in section, f"DESIGN 第 40 节缺「{needle}」的取舍"
    assert "## 41." in text, "DESIGN 缺第 41 节对标决策"
    section_41 = text.split("## 41.", 1)[1]
    for needle in ("Keploy", "gotests", "qodo-cover", "噪声字段", "模板参数", "质量体检"):
        assert needle in section_41, f"DESIGN 第 41 节缺「{needle}」的取舍"
    assert "## 42." in text, "DESIGN 缺第 42 节对标决策"
    section_42 = text.split("## 42.", 1)[1]
    for needle in ("DevPulse", "coverity_metrics", "MantisBT", "健康分", "匿名化", "分层配置"):
        assert needle in section_42, f"DESIGN 第 42 节缺「{needle}」的取舍"
    assert "## 44." in text, "DESIGN 缺第 44 节日志对标决策"
    section_44 = text.split("## 44.", 1)[1]
    for needle in ("lnav", "Graylog", "Loki", "解压体积上限", "标签分面", "阈值告警"):
        assert needle in section_44, f"DESIGN 第 44 节缺「{needle}」的取舍"
    assert "## 45." in text, "DESIGN 缺第 45 节 BI 对标决策"
    section_45 = text.split("## 45.", 1)[1]
    for needle in ("Superset", "Metabase", "Redash", "AST 白名单", "字段 X-Ray", "rerun"):
        assert needle in section_45, f"DESIGN 第 45 节缺「{needle}」的取舍"
    assert "## 51." in text, "DESIGN 缺第 51 节时间语义层对标决策"
    section_51 = text.split("## 51.", 1)[1]
    for needle in (
        "dayjs", "Joda-Time", "date-fns", "relativeTime", "Period", "Duration",
        "customParseFormat", "isWithinInterval", "ISO8601", "advancedFormat", "ReDoS",
    ):
        assert needle in section_51, f"DESIGN 第 51 节缺「{needle}」的取舍"
    assert "## 52." in text, "DESIGN 缺第 52 节图片语义层对标决策"
    section_52 = text.split("## 52.", 1)[1]
    for needle in (
        "Upscayl", "ImageMagick", "Squoosh", "identify", "compare", "PSNR",
        "质量阶梯", "USM", "不生成真实细节", "configure_image_limits",
    ):
        assert needle in section_52, f"DESIGN 第 52 节缺「{needle}」的取舍"
    assert "## 56." in text, "DESIGN 缺第 56 节安全语义层对标决策"
    section_56 = text.split("## 56.", 1)[1].split("\n## 57.", 1)[0]
    for needle in (
        "Strix", "Astra", "VulnAPI", "discover", "CVSS", "密钥",
        "认证流", "CI 门禁", "PoC", "证据", "不发包", "1370 passed",
    ):
        assert needle in section_56, f"DESIGN 第 56 节缺「{needle}」的取舍"
    assert "## 57." in text, "DESIGN 缺第 57 节 API 协作语义层对标决策"
    section_57 = text.split("## 57.", 1)[1]
    for needle in (
        "Swagger UI", "Scalar", "MSW", "Karate", "兼容矩阵", "多语言",
        "handler", "Gherkin", "match", "不发请求", "1415 passed",
    ):
        assert needle in section_57, f"DESIGN 第 57 节缺「{needle}」的取舍"


@pytest.mark.parametrize("doc", ["docs/SCREENSHOTS.zh-CN.md", "docs/SCREENSHOTS.md"])
def test_demo_doc_points_to_manual_for_new_features(doc):
    text = _read(doc)
    assert "MANUAL.md" in text and "JSONL" in text, f"{doc} 没指向 MANUAL 的新功能说明"
    if doc.endswith(".zh-CN.md"):
        needles = (
            "模板参数", "生成质量体检", "回放噪声字段", "质量健康分", "report-from-zip", "settings",
            "条件预设在「过滤」页", "危险表达式会被拒绝", "安全语义层", "攻击面发现", "证据体检",
            "API 协作语义层", "规范体检", "示例语言", "Mock 场景", "Karate 骨架", "不解析 `$ref`",
        )
    else:
        needles = (
            "template parameters", "generation quality check", "replay noise fields", "health score", "report-from-zip", "settings",
            "saved filters live in **Filter**", "hostile expressions are rejected", "Security semantics", "attack surface", "evidence audit",
            "API collaboration semantics", "Spec audit", "Example languages", "Mock scenarios", "Karate skeleton", "no user-script execution",
        )
    for needle in needles:
        assert needle.lower() in text.lower(), f"{doc} 没标注新增能力「{needle}」"


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_news_banner_refers_to_latest_release(readme):
    """News 条长期停在 v1.5.1，读者会以为后面没再发布；锁住最新版本。"""
    text = _read(readme)
    assert "News · v1.7.9" in text, f"{readme} 的 News 还停在旧版本"
    assert "releases/tag/v1.7.9" in text, f"{readme} 的 News 缺最新 Release 链接"
    assert "News · v1.7.8" not in text, f"{readme} 的 News 还残留上一版本"
    assert "releases/tag/v1.5.1" not in text, f"{readme} 仍残留旧版 News 链接"


@pytest.mark.parametrize(
    "readme,needles,stale",
    [
        ("README.md",
         ("Streamlit-1.65.0", "Streamlit 固定 1.65.0", "pandas 2.3.3", "numpy 2.2.6", "pyarrow 25.0.1"),
         ("Streamlit-1.54.0", "Streamlit 固定 1.54.0", "pandas 2.1.4", "numpy 1.26.3", "pyarrow 23.0.1")),
        ("README.en.md",
         ("Streamlit-1.65.0", "pinned to 1.65.0", "pandas to 2.3.3", "numpy to 2.2.6", "pyarrow to 25.0.1"),
         ("Streamlit-1.54.0", "pinned to 1.54.0", "pandas to 2.1.4", "numpy to 1.26.3", "pyarrow to 23.0.1")),
    ],
)
def test_readme_dependency_pins_follow_requirements(readme, needles, stale):
    """README 的徽章与正文版本说明曾漏跟依赖升级，这里和 SECURITY 的 pin 一起锁住。"""
    text = _read(readme)
    for needle in needles:
        assert needle in text, f"{readme} 缺「{needle}」（依赖已升级，文档未跟上）"
    for old in stale:
        assert old not in text, f"{readme} 仍残留旧版本「{old}」"


def test_security_policies_cover_new_input_surfaces():
    """英文 SECURITY.md 曾长期停在 749 条用例和旧依赖版本，这里把两边一起锁住。"""
    for name, needles in (
        ("SECURITY.md", ("Template parameters", "noise fields", "streamlit==1.65.0", "report-from-zip", "--anonymize", "AST allowlist", "no decompressed-size cap", "Security semantics", "no regex, no eval", "not official CVSS", "API collaboration semantics", "no request interception", "never executes the DSL", "userinfo rejected")),
        ("docs/security.zh-CN.md", ("模板参数", "噪声字段", "streamlit==1.65.0", "report-from-zip", "--anonymize", "AST 白名单", "没有解压后体积上限", "安全语义层", "不用正则也不调用 eval", "非官方 CVSS", "API 协作语义层", "不拦截请求", "不执行 DSL", "拒绝 userinfo")),
    ):
        text = _read(name)
        for needle in needles:
            assert needle in text, f"{name} 缺「{needle}」"


def test_deep_docs_and_guides_cover_benchmark_features():
    """新能力散落在多个深度文档里，逐个锁住，避免只改 README。"""
    flaky = _read("docs/retry-and-flaky.zh-CN.md")
    for needle in ("回放噪声字段", "--noise-field", "字段本来就每次都变"):
        assert needle in flaky, f"Flaky 排查手册缺「{needle}」"

    prompt = _read("docs/prompt-configuration.md")
    for needle in ("template_params_text", "模板参数", "内置占位符", "本次生成生效"):
        assert needle in prompt, f"提示词配置文档缺「{needle}」"

    zh_api = _read("docs/tools/api-automation.zh-CN.md")
    for needle in ("回放噪声字段", "--noise-field", "噪声字段写了没生效"):
        assert needle in zh_api, f"接口自动化中文深度文档缺「{needle}」"
    en_api = _read("docs/tools/api-automation.md")
    for needle in ("noise fields", "--noise-field"):
        assert needle in en_api, f"接口自动化英文深度文档缺「{needle}」"

    zh_viewer = _read("docs/tools/report-viewer.zh-CN.md")
    for needle in ("report-from-zip", "--anonymize", "大列表"):
        assert needle in zh_viewer, f"报告查看器中文深度文档缺「{needle}」"
    en_viewer = _read("docs/tools/report-viewer.md")
    for needle in ("report-from-zip", "--anonymize", "Large lists"):
        assert needle in en_viewer, f"报告查看器英文深度文档缺「{needle}」"


def test_deep_docs_are_linked_from_manual():
    manual = _read("MANUAL.md")
    for needle in ("docs/tools/api-automation.zh-CN.md", "docs/tools/report-viewer.zh-CN.md"):
        assert needle in manual, f"MANUAL 缺深度文档入口「{needle}」"
        assert (ROOT / needle).is_file(), f"深度文档不存在：{needle}"


def test_deep_docs_have_both_languages_and_entry_points():
    """深度文档和演示文档一样，中英必须成对存在且两侧 README 都留入口。"""
    pairs = (
        ("api-automation.zh-CN.md", "api-automation.md"),
        ("report-viewer.zh-CN.md", "report-viewer.md"),
    )
    for zh, en in pairs:
        for name in (zh, en):
            assert (ROOT / "docs" / "tools" / name).is_file(), f"深度文档缺文件：{name}"
    for name in ("api-automation.zh-CN.md", "api-automation.md"):
        text = (ROOT / "docs" / "tools" / name).read_text(encoding="utf-8")
        needle = "噪声字段" if name.endswith(".zh-CN.md") else "noise fields"
        assert needle in text, f"深度文档 {name} 缺噪声字段说明"
    for readme in ("README.md", "README.en.md"):
        text = _read(readme)
        for zh, en in pairs:
            for name in (zh, en):
                assert name in text, f"{readme} 缺深度文档入口「{name}」"


def test_contributing_records_browser_regression_scale():
    """E2E 文件数从 20 涨到 27 后，两份贡献文档都漏改过，这里锁住口径。"""
    for name, current, stale in (
        ("CONTRIBUTING.md", "35 test files", "34 test files"),
        ("docs/contributing.zh-CN.md", "35 个用例文件", "34 个用例文件"),
        ("README.md", "35 个用例文件", "34 个用例文件"),
        ("README.en.md", "35 test files", "34 test files"),
    ):
        text = _read(name)
        assert current in text, f"{name} 的 E2E 文件数没同步到 35"
        assert stale not in text, f"{name} 仍残留旧文件数「{stale}」"


def test_global_docs_cover_platform_parity_and_honest_status():
    """近两轮对标后最容易漏的是 README 的跨章节内容，而不只是工具条目。"""
    zh_readme = _read("README.md")
    en_readme = _read("README.en.md")
    for name, text, needles, stale in (
        (
            "README.md",
            zh_readme,
            (
                "News · v1.7.9", "releases/tag/v1.7.9",
                "最近新增的 5 个对照项目", "完整对照表（59 个项目）", "展开查看完整对照表（59 个项目）",
                "✅ 已完成 | 对标 Superset / Metabase / Redash",
                "✅ 已完成 | 对标 delta", "ZIP 文件对比",
                "对标 Text-Statistics", "对标 text-count", "英文可读性评分",
                "对标 RegExr", "逐 token", "表达式详解",
                "对标 json_repair", "容错修复", "json-formatter", "子串搜索", "JSONify", "实时查询",
                "对标 CyberChef", "对标 Ciphey", "对标 VeraCrypt", "Auto Bake", "密钥文件", "PIM",
                "对标 MyIP", "ip2region", "weppos/whois", "IP 语义层", "EUI-64", "WHOIS 解析",
                "[k6]", "Locust", "Apache JMeter", "性能语义层", "阈值门禁", "负载计划",
                "[Strix]", "[Astra]", "[VulnAPI]", "安全语义层", "攻击面发现", "CI 门禁", "密钥引用审计",
                "[Swagger UI]", "[Scalar]", "[MSW]", "[Karate]", "API 协作语义层", "规范体检", "示例语言", "Mock 场景", "Karate 骨架",
            ),
            ("预览 · v1.7.1", "预览 · v1.7.2", "News · v1.7.2", "🔄 待合入", "最近新增的 14 个对照项目", "最近新增的 9 个对照项目", "（29 个项目）"),
        ),
        (
            "README.en.md",
            en_readme,
            (
                "News · v1.7.9", "releases/tag/v1.7.9",
                "The 5 most recently added", "full comparison table (59 projects)", "59 projects",
                "✅ Shipped | Superset / Metabase / Redash inspired",
                "✅ Shipped | delta inspired", "ZIP file comparison",
                "Text-Statistics inspired", "text-count inspired", "English readability scores",
                "RegExr inspired", "token-by-token", "Expression explained",
                "json_repair", "bounded repair", "json-formatter", "substring search", "JSONify", "live queries",
                "CyberChef inspired", "Ciphey inspired", "VeraCrypt inspired", "Auto Bake", "keyfile", "PIM",
                "MyIP", "ip2region", "weppos/whois", "IP semantics", "EUI-64", "WHOIS parsing",
                "[k6]", "Locust", "JMeter", "performance semantics", "threshold gate", "load plan",
                "[Strix]", "[Astra]", "[VulnAPI]", "Security semantics", "attack-surface", "CI gates", "secret-reference audit",
                "[Swagger UI]", "[Scalar]", "[MSW]", "[Karate]", "API collaboration semantics", "spec audit", "example languages", "mock scenarios", "Karate skeleton",
            ),
            ("Preview · v1.7.1", "Preview · v1.7.2", "News · v1.7.2", "🔄 Pending merge", "14 most recently added", "9 most recently added", "29 projects"),
        ),
    ):
        for needle in needles:
            assert needle in text, f"{name} 缺「{needle}」"
        for needle in stale:
            assert needle not in text, f"{name} 仍残留发布前口径「{needle}」"

    manual = _read("MANUAL.md")
    for needle in (
        ".gz / .zip", "标签分面", "字段 X-Ray", "AST 白名单", "全局过滤",
        "结构差异", "ZIP 文件对比", "行内词级高亮", "跳转到差异组",
        "英文可读性", "平假名 / 片假名", "可读性与发布检查", "六个渠道上限",
        "表达式详解", "逐段", "悬停", "引擎差异",
        "容错修复", "修复动作", "结构统计", "子串搜索", "忽略数组顺序", "仅比较结构", "实时查询",
        "智能解码", "配方流水线", "Auto Bake", "PIM", "密钥文件", "线索子串", "人工复核", "不兼容 VeraCrypt",
        "子网计算", "日志提取 IP", "归属对照", "WHOIS 解析", "20 万字符",
        "安全语义层", "攻击面发现", "风险分级", "CI 门禁", "密钥引用", "非官方评分",
        "API 协作语义层", "Swagger UI", "Scalar", "MSW", "Karate", "规范体检", "示例语言", "Mock 场景", "不解析 `$ref`",
    ):
        assert needle in manual, f"MANUAL 缺平台对标能力「{needle}」"

    design = _read("DESIGN.md")
    for needle in (
        "## 46. 对标 delta / difftastic / WinMerge",
        "## 47. 对标 Text-Statistics / text-count",
        "## 48. 对标 RegExr / grex / regex-tester-with-explainer",
        "## 49. 对标 CyberChef / Ciphey / VeraCrypt",
        "## 50. 对标 json_repair / json-formatter / JSONify",
        "ZIP 文件对比", "tree-sitter", "ReDoS", "1220 passed",
        "Auto Bake", "线索子串", "不兼容 VeraCrypt", "20,000 字符",
        "容错修复", "实时查询", "20 万字符",
        "Gunning Fog", "Dale-Chall", "同音异义词", "平台按字节权重的精算",
        "严格快路径", "多重集匹配", "URL 加载", "人工复核",
    ):
        assert needle in design, f"DESIGN 缺本轮取舍「{needle}」"

    for name, needles in (
        ("docs/SCREENSHOTS.zh-CN.md", ("结构差异", "文件对比", "行内词级高亮", "没有录进动图", "可读性与渠道", "三档时长", "表达式详解", "逐 token", "容错修复", "结构统计", "差异筛选", "实时查询", "智能解码", "配方流水线", "Auto Bake", "PIM", "密钥文件")),
        ("docs/SCREENSHOTS.md", ("Structural diff", "File compare", "inline word highlight", "not recorded", "Readability & channels", "three time tiers", "Expression explained", "token-by-token", "Repair JSON", "structure stats", "diff filter", "Live query", "Smart decode", "recipe pipeline", "Auto Bake", "PIM", "keyfile")),
        ("SECURITY.md", ("200 KB", "path traversal", "escape all dynamic text", "syllable counting", "platform guarantee", "200,000 characters", "multiset", "no URL loading", "not compatible with VeraCrypt", "ReDoS", "keyfile")),
        ("docs/security.zh-CN.md", ("200 KB", "路径穿越", "转义所有动态文本", "音节统计", "平台承诺", "20 万字符", "多重集", "不做 URL 加载", "不兼容 VeraCrypt", "ReDoS", "密钥文件")),
    ):
        text = _read(name)
        for needle in needles:
            assert needle in text, f"{name} 缺全局同步内容「{needle}」"

    # 「怎么选」是按场景给指引的另一处入口：对标项目只在对照表里出现不算同步。
    for readme, marker in (("README.md", "**怎么选**"), ("README.en.md", "**How to choose")):
        text = _read(readme)
        guide = text.split(marker, 1)[1].split("</details>", 1)[0]
        for name in ("Strix", "Astra", "VulnAPI", "Swagger UI", "Scalar", "MSW", "Karate"):
            assert name in guide, f"{readme}「怎么选」缺 {name} 的场景指引"

    # 流程也要锁：下次只改工具表、忘了跨章节同步时，贡献文档里的清单还在，人能照着做。
    for name, needle in (
        ("CONTRIBUTING.md", "Checklist for every feature / benchmark round"),
        ("docs/contributing.zh-CN.md", "每轮功能/对标改动都要过一遍的清单"),
    ):
        assert needle in _read(name), f"{name} 缺全局文档更新清单"
