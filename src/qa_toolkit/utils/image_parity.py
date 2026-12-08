"""图片工具语义层：图片体检、差异对比、质量阶梯与放大增强。

借鉴三个上游项目的设计：
- ImageMagick ``identify``：一份说清楚图片属性的体检报告；``compare -metric``：可量化的差异指标；
- squoosh：质量/体积权衡的阶梯视图与并排对比思路；
- upscayl：放大增强，同时诚实交代能力边界（插值放大不生成新细节）。

设计约束（与 ``datetime_parity`` 一致）：
1. 纯 Pillow + 标准库，零新依赖，不调用外部命令、不联网；
2. 全链路有界：采样像素、限制档位数量、限制放大倍数，避免大图拖垮 Streamlit；
3. 差异统计走 Pillow 的 C 实现（ImageStat / 直方图），不做 Python 逐像素循环；
4. 所有失败给明确中文诊断，不静默降级。
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageFilter, ImageStat

from qa_toolkit.core.image_registry import (
    get_image_format,
    get_image_limits,
    get_resample_spec,
)

# 体检时像素统计的采样上限：超过则按比例缩到 100 万像素以内（C 实现仍很快，但避免超大图）。
MAX_SAMPLE_PIXELS = 1_000_000
# 质量阶梯最多档位，避免一次导出几十张图拖慢页面。
MAX_LADDER_STEPS = 10
# 放大倍数上限：插值放大超过 8 倍没有实际意义，且内存/出图时间陡增。
MAX_UPSCALE_FACTOR = 8.0
# EXIF 摘要最多列几条，避免报告被海量元数据淹没。
MAX_EXIF_FIELDS = 12


def _as_rgb(image: Image.Image) -> Image.Image:
    """统一成 RGB 便于跨模式比较；RGBA 直接丢弃 alpha（差异对比按可见色值）。"""
    if image.mode == "RGB":
        return image
    return image.convert("RGB")


def _sampled(image: Image.Image) -> Image.Image:
    """超大图按比例缩小到采样上限，返回副本，不改原图。"""
    width, height = image.size
    if width <= 0 or height <= 0:
        raise ValueError("图片尺寸必须大于 0")
    if width * height <= MAX_SAMPLE_PIXELS:
        return image
    scale = math.sqrt(MAX_SAMPLE_PIXELS / (width * height))
    sample_width = max(1, int(width * scale))
    sample_height = max(1, int(height * scale))
    return image.resize((sample_width, sample_height), Image.Resampling.BILINEAR)


def _exif_summary(image: Image.Image) -> Dict[str, Any]:
    """只挑对测试排查有用的 EXIF 字段，且限制条数。"""
    from PIL.ExifTags import TAGS

    raw = image.info.get("exif")
    if not raw:
        return {}
    try:
        exif = image.getexif()
    except Exception:
        return {}
    interesting = {
        "DateTime", "DateTimeOriginal", "Make", "Model", "Orientation",
        "Software", "ImageDescription", "ExposureTime", "FNumber", "ISOSpeedRatings",
    }
    summary: Dict[str, Any] = {}
    for tag_id, value in exif.items():
        name = TAGS.get(tag_id, str(tag_id))
        if name == "GPSInfo":
            summary["GPSInfo"] = "含定位信息"
        elif name in interesting:
            text = str(value)
            summary[name] = text[:80]
        if len(summary) >= MAX_EXIF_FIELDS:
            break
    return summary


def inspect_image(image: Image.Image, *, source_bytes: Optional[int] = None) -> Dict[str, Any]:
    """产生一份图片体检报告（对标 ImageMagick identify）。

    返回字段稳定，便于页面展示与测试断言。像素统计走采样，超大图不卡顿。
    """
    if not isinstance(image, Image.Image):
        raise ValueError("图片对象无效")

    width, height = image.size
    sampled = _sampled(_as_rgb(image))
    stat = ImageStat.Stat(sampled)
    extrema = stat.extrema

    fmt = (image.format or "").upper() or None
    dpi = image.info.get("dpi")
    if isinstance(dpi, (tuple, list)) and len(dpi) == 2:
        dpi_text = f"{float(dpi[0]):.0f}×{float(dpi[1]):.0f}"
    else:
        dpi_text = "未记录"

    has_alpha = image.mode in {"RGBA", "LA"} or (image.mode == "P" and "transparency" in image.info)
    frame_count = getattr(image, "n_frames", 1)

    if frame_count > 1:
        recommendation = "GIF / WEBP（支持动画）"
    elif has_alpha:
        recommendation = "PNG / WEBP（需要透明通道）"
    elif fmt in {"JPEG", "JPG"}:
        recommendation = "JPG（照片类有损压缩更省体积）"
    else:
        recommendation = "WEBP（同等质量通常比 JPG 更小）"

    return {
        "format": fmt,
        "mode": image.mode,
        "width": width,
        "height": height,
        "megapixels": round(width * height / 1_000_000, 3),
        "dpi": dpi_text,
        "has_alpha": has_alpha,
        "has_animation": frame_count > 1,
        "frame_count": frame_count,
        "byte_size": source_bytes,
        "exif": _exif_summary(image),
        "channel_means": [round(value, 1) for value in stat.mean],
        "channel_extrema": [(int(low), int(high)) for low, high in extrema],
        "sampled_pixels": sampled.width * sampled.height,
        "sample_applied": sampled.size != image.size,
        "recommended_format": recommendation,
    }


def _mean_squared_error(left: Image.Image, right: Image.Image) -> float:
    """用 ImageStat 的均方根求 MSE，全程 C 实现，不逐像素循环。"""
    diff = ImageChops.difference(_as_rgb(left), _as_rgb(right))
    rms = ImageStat.Stat(diff).rms
    if not rms:
        return 0.0
    return sum(value * value for value in rms) / len(rms)


def psnr_from_images(left: Image.Image, right: Image.Image) -> Optional[float]:
    """返回 PSNR（dB）；两图完全一致时返回 None，避免用无穷大误导展示。"""
    mse = _mean_squared_error(left, right)
    if mse <= 1e-12:
        return None
    return round(10 * math.log10((255.0 * 255.0) / mse), 2)


def _difference_mask(diff: Image.Image) -> Image.Image:
    """把多通道差异合成单通道最大差值图（任一通道有差异即计为差异像素）。"""
    channels = diff.split()
    mask = channels[0]
    for channel in channels[1:]:
        mask = ImageChops.lighter(mask, channel)
    return mask


def compare_images(left: Image.Image, right: Image.Image) -> Dict[str, Any]:
    """对比两张同尺寸图片，给出可量化的差异报告（对标 ImageMagick compare）。

    尺寸不一致直接报错——截图回归里尺寸不同本身就是首要问题，静默缩放会掩盖缺陷。
    """
    if not isinstance(left, Image.Image) or not isinstance(right, Image.Image):
        raise ValueError("对比双方都必须是图片对象")
    if left.size != right.size:
        raise ValueError(
            f"两张图片尺寸不一致：{left.size} vs {right.size}；"
            "请先对齐尺寸再比较，直接缩放会掩盖问题"
        )

    diff = ImageChops.difference(_as_rgb(left), _as_rgb(right))
    mask = _difference_mask(diff)
    histogram = mask.histogram()
    total = left.width * left.height
    different = sum(histogram[1:])
    mse = _mean_squared_error(left, right)
    psnr = None if mse <= 1e-12 else round(10 * math.log10((255.0 * 255.0) / mse), 2)
    bbox = diff.getbbox()

    return {
        "size": left.size,
        "total_pixels": total,
        "different_pixels": different,
        "different_ratio": round(different / total, 6) if total else 0.0,
        "mse": round(mse, 4),
        "rmse": round(math.sqrt(mse), 4),
        "psnr": psnr,
        "identical": different == 0,
        "max_channel_diff": max(index for index, count in enumerate(histogram) if count) if different else 0,
        "diff_bbox": bbox,
        "diff_image": diff,
    }


def quality_ladder(
    image: Image.Image,
    output_format: str,
    qualities: Sequence[int],
    *,
    preserve_metadata: bool = False,
) -> List[Dict[str, Any]]:
    """同一张图在多个质量档的导出体积与 PSNR（squoosh 质量/体积权衡）。"""
    if not qualities:
        raise ValueError("至少提供一个质量档位")
    steps = list(qualities)
    if len(steps) > MAX_LADDER_STEPS:
        raise ValueError(f"质量档位最多 {MAX_LADDER_STEPS} 个，当前 {len(steps)} 个")
    spec = get_image_format(output_format)
    if not spec.lossy:
        raise ValueError(f"{spec.name} 是无损格式，质量档位没有意义；请选 JPG 或 WEBP")

    # 延迟导入避免循环：这里复用已有导出逻辑，保证阶梯与正式导出口径完全一致。
    from qa_toolkit.utils.image_processing import ImageProcessor

    processor = ImageProcessor()
    rows: List[Dict[str, Any]] = []
    for quality in steps:
        data = processor.save_image_to_bytes(
            image, spec.name, quality, preserve_metadata=preserve_metadata
        )
        import io

        exported = Image.open(io.BytesIO(data))
        exported.load()
        rows.append({
            "quality": quality,
            "size_bytes": len(data),
            "psnr": psnr_from_images(image, exported),
            "data": data,
        })
    return rows


def upscale_image(
    image: Image.Image,
    factor: float,
    *,
    resample_method: str = "LANCZOS",
    sharpen: bool = False,
    unsharp_radius: float = 2.0,
    unsharp_percent: int = 150,
    unsharp_threshold: int = 3,
) -> Image.Image:
    """按比例放大，可选 USM 锐化（借鉴 upscayl，但不做 AI 超分）。

    放大结果只做插值与锐化，不会凭空生成真实细节：文档与页面须如实说明，
    不能替代 AI 超分，也不能修复失焦/运动模糊。
    """
    if isinstance(factor, bool):
        raise ValueError("放大倍数必须是数字")
    try:
        scale = float(factor)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"放大倍数必须是数字，当前值: {factor}") from exc
    if not 0 < scale <= MAX_UPSCALE_FACTOR:
        raise ValueError(f"放大倍数必须在 0 到 {MAX_UPSCALE_FACTOR:g} 之间，当前值: {factor}")

    width = max(1, int(round(image.width * scale)))
    height = max(1, int(round(image.height * scale)))
    limits = get_image_limits()
    if width > limits.max_output_side or height > limits.max_output_side:
        raise ValueError(
            f"放大后边长 {width}×{height} 超过上限 {limits.max_output_side}；"
            "请降低倍数或调高 max_output_side"
        )
    if width * height > limits.max_image_pixels:
        raise ValueError(
            f"放大后像素数 {width * height:,} 超过上限 {limits.max_image_pixels:,}；"
            "请降低倍数或调高 max_image_pixels"
        )

    resample = get_resample_spec(resample_method or "LANCZOS").resample
    result = image.resize((width, height), resample)
    if sharpen:
        if unsharp_radius <= 0 or unsharp_percent < 0 or unsharp_threshold < 0:
            raise ValueError("锐化参数必须为非负数，且半径大于 0")
        result = result.filter(
            ImageFilter.UnsharpMask(
                radius=float(unsharp_radius),
                percent=int(unsharp_percent),
                threshold=int(unsharp_threshold),
            )
        )
    return result
