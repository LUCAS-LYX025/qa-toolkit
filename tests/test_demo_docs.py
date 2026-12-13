"""演示文档与动图素材的回归锁。

对应 docs/SCREENSHOTS.zh-CN.md / docs/SCREENSHOTS.md 与 CONTRIBUTING 里的「演示素材规范」。
这里只校验可机检的部分：文件存在、引用有效、动图规格合理、入口没丢。
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "SCREENSHOTS.zh-CN.md"
DOC_EN = ROOT / "docs" / "SCREENSHOTS.md"
IMAGES = ROOT / "docs" / "images"

THREE_PART_KEYS = ("**做什么**", "**怎么用**", "**看什么**")
THREE_PART_KEYS_EN = ("**What it does**", "**How to use it**", "**What to look at**")


def _doc_text(en: bool = False) -> str:
    return (DOC_EN if en else DOC).read_text(encoding="utf-8")


def test_demo_doc_exists():
    assert DOC.is_file(), "docs/SCREENSHOTS.zh-CN.md 不见了"
    assert DOC_EN.is_file(), "docs/SCREENSHOTS.md 不见了"


@pytest.mark.parametrize("en", [False, True])
def test_demo_doc_images_all_resolve(en):
    doc = DOC_EN if en else DOC
    text = _doc_text(en=en)
    missing = []
    for match in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", text):
        target = match.group(1).strip()
        if target.startswith(("http://", "https://")):
            continue
        if not (doc.parent / target).resolve().exists():
            missing.append(target)
    assert not missing, f"演示文档引用了不存在的图片：{missing}"


def test_demo_animations_are_webp_and_bounded():
    Image = pytest.importorskip("PIL.Image")
    files = sorted(IMAGES.glob("demo-*.webp"))
    assert files, "docs/images 下没有 demo-*.webp"

    for path in files:
        image = Image.open(path)
        assert getattr(image, "is_animated", False), f"{path.name} 不是动图"
        assert 2 <= image.n_frames <= 10, f"{path.name} 帧数 {image.n_frames} 不在 2-10"

        total_ms = 0
        for index in range(image.n_frames):
            image.seek(index)
            image.load()
            total_ms += image.info.get("duration") or 0
        assert 3000 <= total_ms <= 15000, f"{path.name} 总时长 {total_ms}ms 不在 3-15 秒"
        assert path.stat().st_size <= 400 * 1024, f"{path.name} 超过 400 KB"


@pytest.mark.parametrize(
    "en,keys",
    [(False, THREE_PART_KEYS), (True, THREE_PART_KEYS_EN)],
)
def test_each_demo_entry_answers_three_questions(en, keys):
    text = _doc_text(en=en)
    for key in keys:
        count = text.count(key)
        assert count >= 12, f"{key} 只出现 {count} 次，演示条目缺了这个段落"


def test_demo_doc_is_linked_from_entry_points():
    zh = (ROOT / "README.md").read_text(encoding="utf-8")
    en = (ROOT / "README.en.md").read_text(encoding="utf-8")
    manual = (ROOT / "MANUAL.md").read_text(encoding="utf-8")
    # 中文入口链中文版，英文入口链英文版；两边互相留一个跨语言入口
    assert "docs/SCREENSHOTS.zh-CN.md" in zh, "README.md 没有链接到中文演示文档"
    assert "docs/SCREENSHOTS.md" in en, "README.en.md 没有链接到英文演示文档"
    assert "docs/SCREENSHOTS.zh-CN.md" in en, "README.en.md 没有留中文版入口"
    assert "docs/SCREENSHOTS.md" in zh, "README.md 没有留英文版入口"
    assert "docs/SCREENSHOTS.zh-CN.md" in manual, "MANUAL.md 没有链接到演示文档"


def test_en_doc_matches_zh_section_structure():
    """英文版与中文版的小节骨架要一一对应，别翻译着翻译着少了一节。"""
    def sections(en: bool) -> list:
        return [line[4:].strip() for line in _doc_text(en=en).splitlines() if line.startswith("### ")]

    zh_sections, en_sections = sections(False), sections(True)
    assert len(zh_sections) == len(en_sections), (
        f"中英小节数不一致：zh={len(zh_sections)} en={len(en_sections)}"
    )
    # 编号必须对上（2.1 / 2.2 / …），标题本身允许翻译
    zh_nums = [re.match(r"^[\d.]+", s).group(0) for s in zh_sections]
    en_nums = [re.match(r"^[\d.]+", s).group(0) for s in en_sections]
    assert zh_nums == en_nums, "中英小节的编号顺序对不上"

    # 新增的 6.5 / 6.6 / 6.7 曾被直接追加到「演示说明」之后，章节看着还在第六章、
    # 实际排在第八章和附录后面。这里锁住编号递增与附录位置，防止再次「追加了事」。
    tuples = [tuple(int(part) for part in num.strip(".").split(".")) for num in zh_nums]
    assert tuples == sorted(tuples), f"演示小节编号不是按章节递增：{zh_nums}"
    lines = _doc_text().splitlines()
    last_sub = max(i for i, line in enumerate(lines) if line.startswith("### "))
    notes = next(i for i, line in enumerate(lines) if line.startswith("## ") and "演示说明" in line)
    assert notes > last_sub, "「演示说明」必须排在所有编号小节之后"


def test_contributing_documents_demo_asset_rules():
    for name in ("CONTRIBUTING.md", "docs/contributing.zh-CN.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "docs/images/demo-" in text, f"{name} 没写明动图存放位置"
        assert "webp" in text.lower(), f"{name} 没写明动图格式"
    assert "About the demos" in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "演示说明" in (ROOT / "docs/contributing.zh-CN.md").read_text(encoding="utf-8")


# 每个小节该配哪张动图。批量插图时最容易犯的错就是插串到相邻章节，
# 尤其是 `##` 二级标题会被误并进上一个 `###` 的正文。
# 以小节编号为键，中英两版共用一份映射——避免翻译时把动图插串到相邻章节。
# 尤其 `##` 二级标题会被误并进上一个 `###` 的正文（历史踩坑）。
SECTION_IMAGE_MAP = {
    "2.1": "demo-data-generator.webp",
    "2.2": "demo-case-generator.webp",
    "2.3": "demo-defect-performance.webp",
    "3.1": "demo-api-automation.webp",
    "3.2": "demo-api-dev-tools.webp",
    "3.3": "demo-api-performance.webp",
    "3.4": "demo-api-security.webp",
    "4.1": "demo-log-analysis.webp",
    "4.2": "demo-json-tools.webp",
    "4.3": "demo-bi-analysis.webp",
    "5.1": "demo-text-diff.webp",
    "5.2": "demo-regex-tester.webp",
    "5.3": "demo-word-counter.webp",
    "6.1": "demo-time-tools.webp",
    "6.2": "demo-crypto-tools.webp",
    "6.3": "demo-ip-lookup.webp",
    "6.4": "demo-image-tools.webp",
    "8.1": "demo-special-report-viewer.webp",
}


def _section_images(text: str) -> dict:
    """按 `###` 小节收集动图引用；遇到 `##` 立即结束当前小节。

    键统一取标题开头的编号（如「2.1」），中英标题不同也能对齐。
    """
    sections = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = None
        elif line.startswith("### "):
            title = line[4:].strip()
            match = re.match(r"^([\d.]+)", title)
            current = match.group(1) if match else title
            sections.setdefault(current, [])
        elif current:
            for match in re.finditer(r"images/(demo-[^)\s]+\.webp)", line):
                sections[current].append(match.group(1))
    return sections


@pytest.mark.parametrize("en", [False, True])
def test_each_section_shows_its_own_animation(en):
    sections = _section_images(_doc_text(en=en))
    problems = []
    for number, expected in SECTION_IMAGE_MAP.items():
        assert number in sections, f"文档里找不到小节「{number}」"
        if expected not in sections[number]:
            problems.append(f"「{number}」应有 {expected}，实际 {sections[number] or '无'}")
    assert not problems, "动图插串了：\n" + "\n".join(problems)


@pytest.mark.parametrize("en", [False, True])
def test_new_tabs_are_documented_in_demo(en):
    """6.1 / 6.3 / 6.4 的正文要提到后加的语义时间、IP 语义层、图片体检 tab。

    这两个 tab 是基于旧分支合入的，演示文档曾完全没提——只在 README /
    DESIGN 里登记很容易漏掉用户实际看得最多的演示页。锁住小节正文，
    并锁住「动图未录入」的说明，避免读者按图操作找不到入口。
    """
    text = _doc_text(en=en)
    sections = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = None
        elif line.startswith("### "):
            match = re.match(r"^([\d.]+)", line[4:].strip())
            current = match.group(1) if match else None
            if current:
                sections.setdefault(current, "")
        elif current:
            sections[current] += line + "\n"
    if en:
        need = {
            "6.1": ("Semantic time", "Advanced", "not in the animation"),
            "6.3": ("IP semantics", "not in the animation", "WHOIS parsing"),
            "6.4": ("Image inspection", "not in the animation", "40 dB"),
            "6.5": ("Performance semantics", "Threshold gate", "No demo animation"),
        }
    else:
        need = {
            "6.1": ("语义时间", "高级能力", "没有录入动图"),
            "6.3": ("IP 语义层", "没有录入动图", "WHOIS"),
            "6.4": ("图片体检", "没有录入动图", "40dB"),
            "6.5": ("性能语义层", "阈值门禁", "没有录入动图"),
        }
    for number, needles in need.items():
        body = sections.get(number, "")
        for needle in needles:
            assert needle in body, f"{'SCREENSHOTS.md' if en else 'SCREENSHOTS.zh-CN.md'} 的小节「{number}」缺「{needle}」"


@pytest.mark.parametrize("en", [False, True])
def test_semantics_sections_have_their_own_panel_screenshot(en):
    """6.5 / 6.6 / 6.7 没有动图，必须各留一张面板截图，别把补图又弄丢。"""
    text = _doc_text(en=en)
    expected = {
        "6.5": "20_performance_semantics.png",
        "6.6": "21_security_semantics.png",
        "6.7": "22_api_dev_semantics.png",
    }
    current = None
    found = {}
    for line in text.splitlines():
        if line.startswith("## "):
            current = None
        elif line.startswith("### "):
            match = re.match(r"^([\d.]+)", line[4:].strip())
            current = match.group(1) if match else None
        elif current in expected:
            for name in expected.values():
                if name in line:
                    found[current] = name
    assert found == expected, f"语义层小节截图缺失或串节：{found}"


@pytest.mark.parametrize("en", [False, True])
def test_no_animation_is_reused_across_sections(en):
    sections = _section_images(_doc_text(en=en))
    seen = {}
    for number, images in sections.items():
        for image in images:
            if image in seen:
                raise AssertionError(f"{image} 同时出现在「{seen[image]}」和「{number}」")
            seen[image] = number


def test_all_screenshot_links_resolve():
    """所有 Markdown 里引用的截图都必须真实存在。

    删图或改名时最容易漏改引用，这条能直接把死链拦下来。
    """
    missing = []
    for md in ROOT.glob("**/*.md"):
        if {"node_modules", ".git", "output"} & set(md.parts):
            continue
        text = md.read_text(encoding="utf-8", errors="ignore")
        for match in re.finditer(r"!\[[^\]]*\]\((?:\.\./)?(assets/images/screenshots/[^)\s]+\.png)\)", text):
            if not (ROOT / match.group(1)).exists():
                missing.append(f"{md.relative_to(ROOT)} -> {match.group(1)}")
    assert not missing, "引用了不存在的截图：\n" + "\n".join(sorted(set(missing)))


def test_tool_screenshots_share_one_viewport():
    """同一批工具截图应当同尺寸，避免文档里一高一矮。"""
    Image = pytest.importorskip("PIL.Image")
    shots = sorted((ROOT / "assets" / "images" / "screenshots").glob("*.png"))
    sizes = {}
    for path in shots:
        sizes.setdefault(Image.open(path).size, []).append(path.name)
    assert len(sizes) == 1, f"截图尺寸不统一：{ {k: len(v) for k, v in sizes.items()} }"


