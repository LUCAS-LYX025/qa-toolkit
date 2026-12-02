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
