"""图片工具对标 dayjs/ImageMagick/squoosh/upscayl 语义层能力的回归测试。

对标 ImageMagick identify/compare、squoosh 质量体积权衡、upscayl 放大增强。
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.core import image_registry
from qa_toolkit.utils import image_parity as parity


def _detail_image(width: int = 64, height: int = 48) -> Image.Image:
    image = Image.new("RGB", (width, height))
    pixels = []
    for y in range(height):
        for x in range(width):
            pixels.append(((x * 17 + y * 13) % 256, (x * 29 + y * 19) % 256, (x * 7 + y * 23) % 256))
    image.putdata(pixels)
    return image


class TestInspectImage:
    def test_reports_basic_attributes(self):
        image = Image.new("RGB", (64, 48), (30, 90, 180))
        report = parity.inspect_image(image, source_bytes=2048)

        assert report["width"] == 64 and report["height"] == 48
        assert report["mode"] == "RGB"
        assert report["byte_size"] == 2048
        assert report["channel_means"] == [30.0, 90.0, 180.0]
        assert report["channel_extrema"] == [(30, 30), (90, 90), (180, 180)]
        assert report["has_alpha"] is False
        assert report["has_animation"] is False

    def test_detects_alpha_and_animation_and_recommends_format(self):
        animated = Image.new("RGBA", (16, 16), (255, 0, 0, 128))
        animated.n_frames = 3
        report = parity.inspect_image(animated)

        assert report["has_alpha"] is True
        assert report["has_animation"] is True
        assert report["frame_count"] == 3
        assert "GIF" in report["recommended_format"]

    def test_large_image_is_sampled(self):
        image = Image.new("RGB", (2000, 2000), (10, 20, 30))
        report = parity.inspect_image(image)

        assert report["sample_applied"] is True
        assert report["sampled_pixels"] <= parity.MAX_SAMPLE_PIXELS
        assert report["channel_means"] == [10.0, 20.0, 30.0]

    def test_rejects_non_image(self):
        with pytest.raises(ValueError, match="图片对象无效"):
            parity.inspect_image("not an image")


class TestCompareImages:
    def test_identical_images_report_zero_difference(self):
        image = _detail_image()
        result = parity.compare_images(image, image.copy())

        assert result["identical"] is True
        assert result["different_pixels"] == 0
        assert result["psnr"] is None
        assert result["diff_bbox"] is None

    def test_single_pixel_change_is_located(self):
        image = Image.new("RGB", (32, 32), (10, 20, 30))
        changed = image.copy()
        changed.putpixel((5, 7), (255, 0, 0))
        result = parity.compare_images(image, changed)

        assert result["identical"] is False
        assert result["different_pixels"] == 1
        assert result["psnr"] is not None
        assert result["diff_bbox"] == (5, 7, 6, 8)
        assert result["max_channel_diff"] > 0
        assert result["different_ratio"] > 0

    def test_size_mismatch_is_rejected(self):
        with pytest.raises(ValueError, match="尺寸不一致"):
            parity.compare_images(Image.new("RGB", (10, 10)), Image.new("RGB", (10, 12)))

    def test_psnr_higher_for_near_identical_than_for_different(self):
        base = _detail_image()
        near = base.copy()
        near.putpixel((0, 0), (base.getpixel((0, 0))[0] + 1, 20, 30))
        far = base.copy()
        far.putpixel((0, 0), (255, 0, 0))
        assert parity.psnr_from_images(base, near) > parity.psnr_from_images(base, far)


class TestQualityLadder:
    def test_returns_one_row_per_quality_with_tradeoff(self):
        rows = parity.quality_ladder(_detail_image(96, 72), "JPG", [40, 70, 95])

        assert [row["quality"] for row in rows] == [40, 70, 95]
        assert all(row["size_bytes"] > 0 for row in rows)
        assert all("psnr" in row for row in rows)

    def test_rejects_lossless_format(self):
        with pytest.raises(ValueError, match="无损格式"):
            parity.quality_ladder(_detail_image(), "PNG", [50, 90])

    def test_caps_quality_steps(self):
        with pytest.raises(ValueError, match="最多"):
            parity.quality_ladder(_detail_image(), "JPG", list(range(1, parity.MAX_LADDER_STEPS + 3)))

    def test_rejects_empty_steps(self):
        with pytest.raises(ValueError, match="至少"):
            parity.quality_ladder(_detail_image(), "JPG", [])


class TestUpscaleImage:
    def test_scales_dimensions_and_can_sharpen(self):
        image = _detail_image(32, 24)
        plain = parity.upscale_image(image, 2)
        sharpened = parity.upscale_image(image, 2, sharpen=True)

        assert plain.size == (64, 48)
        assert sharpened.size == (64, 48)
        # 放大再缩回不可能逐像素还原高细节图，这是插值确实发生的可靠证据
        # （角点像素在 LANCZOS 下保持不变，不能拿单个角点做断言）。
        from PIL import ImageChops

        restored = plain.resize(image.size, Image.Resampling.LANCZOS)
        assert ImageChops.difference(restored, image).getbbox() is not None

    def test_rejects_out_of_range_factor(self):
        image = Image.new("RGB", (8, 8))
        with pytest.raises(ValueError, match="放大倍数"):
            parity.upscale_image(image, 0)
        with pytest.raises(ValueError, match="放大倍数"):
            parity.upscale_image(image, parity.MAX_UPSCALE_FACTOR + 1)

    def test_respects_output_limits(self):
        original = image_registry.get_image_limits()
        try:
            image_registry.configure_image_limits(max_output_side=64)
            with pytest.raises(ValueError, match="超过上限"):
                parity.upscale_image(Image.new("RGB", (32, 32)), 4)
        finally:
            image_registry.configure_image_limits(
                max_output_side=original.max_output_side,
                max_image_pixels=original.max_image_pixels,
                max_upload_bytes=original.max_upload_bytes,
                max_font_bytes=original.max_font_bytes,
            )


def test_image_page_exposes_inspection_tab():
    from streamlit.testing.v1 import AppTest

    buffer = io.BytesIO()
    Image.new("RGB", (32, 24), (40, 120, 200)).save(buffer, format="PNG")
    app = AppTest.from_string(
        'import sys; sys.path.insert(0, "src")\n'
        'from qa_toolkit.ui.pages.image_processor_page import render_image_processor_page\n'
        'render_image_processor_page()\n',
        default_timeout=120,
    )
    app.run()
    app.file_uploader[0].set_value(("fixture.png", buffer.getvalue(), "image/png"))
    app.run()

    assert not app.exception, [e.value for e in app.exception]
    labels = [tab.label for tab in app.tabs]
    assert "图片体检" in labels
    for sub_tab in ("属性报告", "差异对比", "质量阶梯", "放大增强"):
        assert sub_tab in labels
