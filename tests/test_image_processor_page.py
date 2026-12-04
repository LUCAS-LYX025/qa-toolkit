import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest


ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
sys.path.insert(0, str(SRC_DIR))

from qa_toolkit.ui.pages.image_processor_page import (
    PREVIEW_MAX_HEIGHT,
    PREVIEW_MAX_WIDTH,
    _build_default_crop_box,
    _build_upload_signature,
    _preview_width,
    _to_cropper_default_coords,
)
from qa_toolkit.utils.image_processing import ImageProcessor

IMAGE_PROCESSOR_PAGE_SCRIPT = f"""
import sys
sys.path.insert(0, {str(SRC_DIR)!r})
from qa_toolkit.ui.pages.image_processor_page import render_image_processor_page
render_image_processor_page()
"""


class _DummyUploadedFile:
    def __init__(self, name: str, payload: bytes) -> None:
        self.name = name
        self._payload = payload
        self.size = len(payload)

    def getvalue(self) -> bytes:
        return self._payload


def test_build_upload_signature_is_stable_for_same_file():
    uploaded_file = _DummyUploadedFile("sample-image.png", b"sample-image-payload")

    signature_a = _build_upload_signature(uploaded_file)
    signature_b = _build_upload_signature(uploaded_file)

    assert signature_a == signature_b
    assert signature_a.startswith("sample-image-")


def test_build_default_crop_box_uses_centered_inset_for_free_crop():
    processor = ImageProcessor()

    crop_box = _build_default_crop_box(processor, 1000, 600, None)

    assert crop_box == (80, 48, 920, 552)
    assert _to_cropper_default_coords(processor, crop_box, 1000, 600) == (80, 920, 48, 552)


def test_build_default_crop_box_respects_aspect_ratio():
    processor = ImageProcessor()

    crop_box = _build_default_crop_box(processor, 1000, 600, (1, 1))

    assert crop_box == (248, 48, 752, 552)
    assert (crop_box[2] - crop_box[0]) == (crop_box[3] - crop_box[1])


def test_image_processor_page_renders_empty_state_without_exceptions():
    app = AppTest.from_string(IMAGE_PROCESSOR_PAGE_SCRIPT, default_timeout=5).run()

    assert not app.exception, [item.value for item in app.exception]
    markdown_values = [getattr(item, "value", "") for item in app.markdown]
    assert any("图片处理工具" in value for value in markdown_values)
    assert any("等待图片输入" in value for value in markdown_values)


def test_preview_width_caps_small_and_large_images():
    """issue #598 同类问题：预览一律 use_container_width 会把小图放大到整屏高，
    把功能区按钮顶出首屏。预览宽度必须让高度不超过 PREVIEW_MAX_HEIGHT。"""
    from PIL import Image

    small = Image.new("RGB", (160, 100))
    large = Image.new("RGB", (4000, 3000))
    tall = Image.new("RGB", (800, 4000))

    # 用硬编码契约值断言，不复用模块常量 —— 否则把上限改大后测试照样通过（假锁）。
    for image in (small, large, tall):
        width = _preview_width(image)
        height = round(width * image.size[1] / image.size[0])
        assert width <= 560, f"{image.size} 预览宽 {width} 超上限"
        assert height <= 360, f"{image.size} 预览高 {height} 超上限"

    # 小图允许放大到宽度上限，但不该超过上限
    assert _preview_width(small) == 560
    # 常量本身也要锁住，避免有人只改常量不改行为
    assert PREVIEW_MAX_WIDTH == 560 and PREVIEW_MAX_HEIGHT == 360
    # 异常输入回退到默认宽度，不抛异常
    assert _preview_width(object()) == PREVIEW_MAX_WIDTH
