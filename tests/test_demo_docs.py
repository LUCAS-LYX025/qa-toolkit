"""演示文档与动图素材的回归锁。

对应 docs/SCREENSHOTS.zh-CN.md 与 CONTRIBUTING 里的「演示素材规范」。
这里只校验可机检的部分：文件存在、引用有效、动图规格合理、入口没丢。
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "SCREENSHOTS.zh-CN.md"
IMAGES = ROOT / "docs" / "images"

THREE_PART_KEYS = ("**做什么**", "**怎么用**", "**看什么**")


def _doc_text() -> str:
    return DOC.read_text(encoding="utf-8")


def test_demo_doc_exists():
    assert DOC.is_file(), "docs/SCREENSHOTS.zh-CN.md 不见了"


def test_demo_doc_images_all_resolve():
    text = _doc_text()
    missing = []
    for match in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", text):
        target = match.group(1).strip()
        if target.startswith(("http://", "https://")):
            continue
        if not (DOC.parent / target).resolve().exists():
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


def test_each_demo_entry_answers_three_questions():
    text = _doc_text()
    for key in THREE_PART_KEYS:
        count = text.count(key)
        assert count >= 12, f"{key} 只出现 {count} 次，演示条目缺了这个段落"


def test_demo_doc_is_linked_from_entry_points():
    for name in ("README.md", "README.en.md", "MANUAL.md"):
        assert "docs/SCREENSHOTS.zh-CN.md" in (ROOT / name).read_text(encoding="utf-8"), (
            f"{name} 没有链接到演示文档"
        )


def test_contributing_documents_demo_asset_rules():
    for name in ("CONTRIBUTING.md", "docs/contributing.zh-CN.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "docs/images/demo-" in text, f"{name} 没写明动图存放位置"
        assert "webp" in text.lower(), f"{name} 没写明动图格式"


# 每个小节该配哪张动图。批量插图时最容易犯的错就是插串到相邻章节，
# 尤其是 `##` 二级标题会被误并进上一个 `###` 的正文。
SECTION_IMAGE_MAP = {
    "2.1 数据生成工具": "demo-data-generator.webp",
    "2.2 测试用例生成器": "demo-case-generator.webp",
    "2.3 缺陷绩效分析": "demo-defect-performance.webp",
    "3.1 接口自动化测试": "demo-api-automation.webp",
    "3.2 接口研发辅助": "demo-api-dev-tools.webp",
    "3.3 接口性能测试": "demo-api-performance.webp",
    "3.4 接口安全测试": "demo-api-security.webp",
    "4.1 日志分析": "demo-log-analysis.webp",
    "4.2 JSON 处理": "demo-json-tools.webp",
    "4.3 BI 数据分析": "demo-bi-analysis.webp",
    "5.1 文本对比": "demo-text-diff.webp",
    "5.2 正则测试": "demo-regex-tester.webp",
    "5.3 字数统计": "demo-word-counter.webp",
    "6.1 时间处理": "demo-time-tools.webp",
    "6.2 加密 / 解密": "demo-crypto-tools.webp",
    "6.3 IP / 域名查询": "demo-ip-lookup.webp",
    "6.4 图片处理": "demo-image-tools.webp",
    "8.1 单文件离线报告查看器": "demo-special-report-viewer.webp",
}


def _section_images(text: str) -> dict:
    """按 `###` 小节收集动图引用；遇到 `##` 立即结束当前小节。"""
    sections = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = None
        elif line.startswith("### "):
            current = line[4:].strip()
            sections.setdefault(current, [])
        elif current:
            for match in re.finditer(r"images/(demo-[^)\s]+\.webp)", line):
                sections[current].append(match.group(1))
    return sections


def test_each_section_shows_its_own_animation():
    sections = _section_images(_doc_text())
    problems = []
    for title, expected in SECTION_IMAGE_MAP.items():
        assert title in sections, f"文档里找不到小节「{title}」"
        if expected not in sections[title]:
            problems.append(f"「{title}」应有 {expected}，实际 {sections[title] or '无'}")
    assert not problems, "动图插串了：\n" + "\n".join(problems)


def test_no_animation_is_reused_across_sections():
    sections = _section_images(_doc_text())
    seen = {}
    for title, images in sections.items():
        for image in images:
            if image in seen:
                raise AssertionError(f"{image} 同时出现在「{seen[image]}」和「{title}」")
            seen[image] = title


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


