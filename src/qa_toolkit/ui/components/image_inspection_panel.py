"""图片体检面板：属性报告 / 差异对比 / 质量阶梯 / 放大增强。

对标 ImageMagick identify + compare、squoosh 质量体积权衡、upscayl 放大增强。
本模块只依赖 core / components / utils，不反向 import 页面，避免循环引用。
"""
from __future__ import annotations

import io

import streamlit as st
from PIL import Image

from qa_toolkit.core.image_registry import get_image_formats, get_image_limits, get_resample_methods
from qa_toolkit.ui.components.action_controls import action_download_button, primary_action_button
from qa_toolkit.ui.components.status_feedback import render_error_feedback, render_success_feedback, render_warning_feedback
from qa_toolkit.utils.image_parity import (
    compare_images,
    inspect_image,
    quality_ladder,
    upscale_image,
)

_UPLOAD_TYPES = sorted({spec.extension for spec in get_image_formats().values()} | {"jpeg"})
_LOSSY_FORMATS = [name for name, spec in get_image_formats().items() if spec.lossy]


def _fmt_size(size: int | None) -> str:
    if size is None:
        return "未提供"
    if size >= 1024 * 1024:
        return f"{size / 1024 / 1024:.2f} MB"
    if size >= 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size} B"


def _load_upload(uploaded_file) -> Image.Image:
    payload = uploaded_file.getvalue()
    limits = get_image_limits()
    if len(payload) > limits.max_upload_bytes:
        raise ValueError(f"对比图片超过 {limits.max_upload_bytes // 1024 // 1024} MB 上传上限")
    image = Image.open(io.BytesIO(payload))
    image.load()
    return image


def render_image_inspection_panel(
    image: Image.Image,
    stem_name: str,
    *,
    source_bytes: int | None = None,
    preserve_metadata: bool = False,
) -> None:
    """渲染图片体检的四个子区。"""
    info_tab, compare_tab, ladder_tab, upscale_tab = st.tabs(
        ["属性报告", "差异对比", "质量阶梯", "放大增强"]
    )

    with info_tab:
        st.caption("一份说清楚图片属性的体检报告，便于核对测试产物与排查导出问题。")
        if primary_action_button("生成体检报告", key="img_parity_inspect_btn"):
            try:
                report = inspect_image(image, source_bytes=source_bytes)
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("尺寸", f"{report['width']}×{report['height']}")
                c2.metric("颜色模式", str(report["mode"]))
                c3.metric("帧数", str(report["frame_count"]))
                c4.metric("文件体积", _fmt_size(report["byte_size"]))
                rows = [
                    {"项目": "格式", "值": report["format"] or "未记录"},
                    {"项目": "像素总量", "值": f"{report['megapixels']} MP"},
                    {"项目": "DPI", "值": report["dpi"]},
                    {"项目": "透明通道", "值": "有" if report["has_alpha"] else "无"},
                    {"项目": "动画", "值": f"是（{report['frame_count']} 帧）" if report["has_animation"] else "否"},
                    {"项目": "RGB 均值", "值": str(report["channel_means"])},
                    {"项目": "通道范围", "值": str(report["channel_extrema"])},
                    {"项目": "建议导出格式", "值": report["recommended_format"]},
                ]
                st.dataframe(rows, use_container_width=True, hide_index=True)
                if report["exif"]:
                    st.caption("EXIF 摘要（可能影响隐私，导出默认不携带）")
                    st.json(report["exif"])
                else:
                    st.caption("未发现可展示的 EXIF 字段")
                if report["sample_applied"]:
                    st.caption(
                        f"原图较大，像素统计基于 {report['sampled_pixels']:,} 像素的等比采样。"
                    )
                render_success_feedback("体检报告已生成")
            except Exception as exc:
                render_error_feedback(f"生成体检报告失败: {exc}")

    with compare_tab:
        st.caption("上传第二张图与原图做像素级对比，适合截图回归与压缩质量评估。尺寸不同会明确报错。")
        other = st.file_uploader("上传对比图片", type=_UPLOAD_TYPES, key="img_parity_compare_upload")
        if primary_action_button("开始对比", key="img_parity_compare_btn"):
            if other is None:
                render_error_feedback("请先上传用于对比的第二张图片")
            else:
                try:
                    compared = _load_upload(other)
                    result = compare_images(image, compared)
                    c1, c2, c3 = st.columns(3)
                    c1.metric("PSNR", "一致（∞）" if result["psnr"] is None else f"{result['psnr']} dB")
                    c2.metric("差异像素", f"{result['different_pixels']:,} / {result['total_pixels']:,}")
                    c3.metric("差异占比", f"{result['different_ratio'] * 100:.3f}%")
                    st.caption(
                        f"RMSE: {result['rmse']} | 最大通道差: {result['max_channel_diff']} | "
                        f"差异区域: {result['diff_bbox']}"
                    )
                    if result["identical"]:
                        render_success_feedback("两张图片逐像素一致")
                    else:
                        st.image(result["diff_image"], caption="差异图（亮处为不同像素）", width=320)
                        render_warning_feedback(
                            "PSNR 超过 40 dB 通常肉眼难辨；截图回归建议同时看差异占比与差异区域。"
                        )
                except Exception as exc:
                    render_error_feedback(f"图片对比失败: {exc}")

    with ladder_tab:
        st.caption("同一张图在不同质量档下的体积与相对原图的 PSNR，挑一个够用又省空间的档位。")
        fmt = st.selectbox("导出格式", _LOSSY_FORMATS, key="img_parity_ladder_fmt")
        qualities = st.multiselect(
            "质量档位",
            options=[30, 40, 50, 60, 70, 80, 90, 95],
            default=[50, 70, 95],
            key="img_parity_ladder_qualities",
        )
        if primary_action_button("生成质量阶梯", key="img_parity_ladder_btn"):
            try:
                rows = quality_ladder(
                    image, fmt, qualities, preserve_metadata=preserve_metadata
                )
                st.dataframe(
                    [
                        {
                            "质量": row["quality"],
                            "体积": _fmt_size(row["size_bytes"]),
                            "PSNR": "一致" if row["psnr"] is None else f"{row['psnr']} dB",
                        }
                        for row in rows
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
                if rows:
                    chosen = st.selectbox(
                        "下载其中一档",
                        options=list(range(len(rows))),
                        format_func=lambda idx: f"质量 {rows[idx]['quality']}（{_fmt_size(rows[idx]['size_bytes'])}）",
                        key="img_parity_ladder_download",
                    )
                    action_download_button(
                        "下载该档位",
                        data=rows[chosen]["data"],
                        file_name=f"{stem_name}_q{rows[chosen]['quality']}.{fmt.lower()}",
                        mime=f"image/{fmt.lower()}",
                    )
                render_success_feedback(f"已生成 {len(rows)} 档质量阶梯")
            except Exception as exc:
                render_error_feedback(f"生成质量阶梯失败: {exc}")

    with upscale_tab:
        st.caption("插值放大 + 可选 USM 锐化：只会让画面看起来更清晰，不会生成真实细节。")
        factor = st.slider("放大倍数", min_value=1.0, max_value=8.0, value=2.0, step=0.5, key="img_parity_up_factor")
        resample = st.selectbox("重采样算法", list(get_resample_methods()), key="img_parity_up_resample")
        sharpen = st.checkbox("启用 USM 锐化", value=False, key="img_parity_up_sharpen")
        if primary_action_button("开始放大", key="img_parity_up_btn"):
            try:
                result = upscale_image(
                    image,
                    factor,
                    resample_method=resample,
                    sharpen=sharpen,
                )
                render_success_feedback(
                    f"放大完成：{image.width}×{image.height} → {result.width}×{result.height}"
                )
                st.image(result, caption="放大结果预览", width=320)
                buffer = io.BytesIO()
                result.save(buffer, format="PNG")
                action_download_button(
                    "导出放大结果",
                    data=buffer.getvalue(),
                    file_name=f"{stem_name}_upscale_{factor:g}x.png",
                    mime="image/png",
                )
                st.warning(
                    "能力边界：插值放大与锐化不会凭空生成细节，不能替代 AI 超分，"
                    "也无法修复失焦或运动模糊。需要真实细节请用 upscayl 等 AI 超分工具。"
                )
            except Exception as exc:
                render_error_feedback(f"图片放大失败: {exc}")
