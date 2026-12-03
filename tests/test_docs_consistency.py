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
def test_roadmap_records_this_round(readme):
    text = _read(readme)
    roadmap = text.split("## 路线图" if readme == "README.md" else "## Roadmap", 1)[1].split("\n## ", 1)[0]
    if readme == "README.md":
        needles = (
            "对标 Faker", "对标 SDV", "对标 distilabel", "对标 audiocraft / easy-dataset",
            "演示动图", "仓库 SEO", "容器多阶段构建", "回归锁语义修复",
        )
    else:
        needles = (
            "Faker inspired", "SDV inspired", "distilabel inspired", "audiocraft / easy-dataset inspired",
            "Demo animations", "Repository SEO", "multi-stage containers", "lock semantics fixed",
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
    ):
        assert needle.lower() in text.lower(), f"{readme} 缺能力描述「{needle}」"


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


def test_design_records_the_benchmark_decision():
    text = _read("DESIGN.md")
    assert "## 40." in text and "对标五库" in text, "DESIGN 缺第 40 节对标决策"
    section = text.split("## 40.", 1)[1]
    for needle in ("SDV", "Faker", "audiocraft", "distilabel", "easy-dataset"):
        assert needle in section, f"DESIGN 第 40 节缺「{needle}」的取舍"


@pytest.mark.parametrize("doc", ["docs/SCREENSHOTS.zh-CN.md", "docs/SCREENSHOTS.md"])
def test_demo_doc_points_to_manual_for_new_features(doc):
    text = _read(doc)
    assert "MANUAL.md" in text and "JSONL" in text, f"{doc} 没指向 MANUAL 的新功能说明"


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
    for readme in ("README.md", "README.en.md"):
        text = _read(readme)
        for zh, en in pairs:
            for name in (zh, en):
                assert name in text, f"{readme} 缺深度文档入口「{name}」"
