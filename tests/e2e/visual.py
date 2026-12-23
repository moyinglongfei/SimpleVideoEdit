"""E2E 视觉对比引擎：SSIM、色块质心/包围盒/IoU 指标与三列差异对比报告图生成。"""

from __future__ import annotations

from base64 import b64decode
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np
from PIL import Image, ImageDraw


@dataclass(frozen=True)
class ColorBlobMetrics:
    name: str
    ref_area: int
    actual_area: int
    iou: float
    centroid_error_px: float | None
    ref_centroid: tuple[float, float] | None
    actual_centroid: tuple[float, float] | None


@dataclass(frozen=True)
class FrameComparison:
    label: str
    ssim: float
    mae: float
    blobs: tuple[ColorBlobMetrics, ...]


def decode_base64_rgb(image_base64: str) -> np.ndarray:
    """将工具返回的 base64 PNG 解码为 RGB uint8 数组。"""
    raw = b64decode(image_base64)
    img = Image.open(BytesIO(raw)).convert("RGB")
    return np.asarray(img, dtype=np.uint8)


def resize_rgb(image: np.ndarray, width: int, height: int) -> np.ndarray:
    if image.shape[1] == width and image.shape[0] == height:
        return image
    return cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)


def compute_ssim(ref_rgb: np.ndarray, actual_rgb: np.ndarray) -> float:
    """计算轻量级高斯窗口 SSIM（灰度通道，范围 [-1, 1]）。"""
    actual_rgb = resize_rgb(actual_rgb, ref_rgb.shape[1], ref_rgb.shape[0])
    a = cv2.cvtColor(ref_rgb, cv2.COLOR_RGB2GRAY).astype(np.float64)
    b = cv2.cvtColor(actual_rgb, cv2.COLOR_RGB2GRAY).astype(np.float64)
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    mu1 = cv2.GaussianBlur(a, (11, 11), 1.5)
    mu2 = cv2.GaussianBlur(b, (11, 11), 1.5)
    mu1_sq = mu1 * mu1
    mu2_sq = mu2 * mu2
    mu1_mu2 = mu1 * mu2
    sigma1_sq = cv2.GaussianBlur(a * a, (11, 11), 1.5) - mu1_sq
    sigma2_sq = cv2.GaussianBlur(b * b, (11, 11), 1.5) - mu2_sq
    sigma12 = cv2.GaussianBlur(a * b, (11, 11), 1.5) - mu1_mu2
    num = (2 * mu1_mu2 + c1) * (2 * sigma12 + c2)
    den = (mu1_sq + mu2_sq + c1) * (sigma1_sq + sigma2_sq + c2)
    return float(np.mean(num / den))


def compute_mae(ref_rgb: np.ndarray, actual_rgb: np.ndarray) -> float:
    actual_rgb = resize_rgb(actual_rgb, ref_rgb.shape[1], ref_rgb.shape[0])
    return float(np.mean(np.abs(ref_rgb.astype(np.float32) - actual_rgb.astype(np.float32))))


def color_mask(rgb: np.ndarray, target_rgb: tuple[int, int, int], tolerance: float = 48.0) -> np.ndarray:
    """按欧氏 RGB 距离提取目标色块掩码。"""
    diff = rgb.astype(np.float32) - np.asarray(target_rgb, dtype=np.float32)
    dist = np.linalg.norm(diff, axis=2)
    return dist <= tolerance


def _mask_centroid(mask: np.ndarray) -> tuple[float, float] | None:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return float(np.mean(xs)), float(np.mean(ys))


def compare_color_blob(
    name: str,
    ref_rgb: np.ndarray,
    actual_rgb: np.ndarray,
    target_rgb: tuple[int, int, int],
    *,
    tolerance: float = 48.0,
    roi: tuple[int, int, int, int] | None = None,
) -> ColorBlobMetrics:
    """比对单个颜色目标在参考帧与实际帧中的面积、IoU 和质心偏移（单位：参考图坐标像素）。"""
    actual_rgb = resize_rgb(actual_rgb, ref_rgb.shape[1], ref_rgb.shape[0])
    if roi is not None:
        x0, y0, x1, y1 = roi
        ref_slice = ref_rgb[y0:y1, x0:x1]
        act_slice = actual_rgb[y0:y1, x0:x1]
    else:
        x0, y0 = 0, 0
        ref_slice, act_slice = ref_rgb, actual_rgb

    m_ref = color_mask(ref_slice, target_rgb, tolerance)
    m_act = color_mask(act_slice, target_rgb, tolerance)
    inter = int(np.count_nonzero(m_ref & m_act))
    union = int(np.count_nonzero(m_ref | m_act))
    iou = 1.0 if union == 0 else inter / union

    c_ref = _mask_centroid(m_ref)
    c_act = _mask_centroid(m_act)
    if c_ref is not None:
        c_ref = (c_ref[0] + x0, c_ref[1] + y0)
    if c_act is not None:
        c_act = (c_act[0] + x0, c_act[1] + y0)

    err: float | None = None
    if c_ref is not None and c_act is not None:
        err = float(np.hypot(c_ref[0] - c_act[0], c_ref[1] - c_act[1]))

    return ColorBlobMetrics(
        name=name,
        ref_area=int(np.count_nonzero(m_ref)),
        actual_area=int(np.count_nonzero(m_act)),
        iou=iou,
        centroid_error_px=err,
        ref_centroid=c_ref,
        actual_centroid=c_act,
    )


def compare_frame(
    label: str,
    ref_rgb: np.ndarray,
    actual_rgb: np.ndarray,
    *,
    tracked_colors: Sequence[tuple[str, tuple[int, int, int], float]] = (),
) -> FrameComparison:
    actual_resized = resize_rgb(actual_rgb, ref_rgb.shape[1], ref_rgb.shape[0])
    blobs = tuple(
        compare_color_blob(name, ref_rgb, actual_resized, rgb, tolerance=tol)
        for name, rgb, tol in tracked_colors
    )
    return FrameComparison(
        label=label,
        ssim=compute_ssim(ref_rgb, actual_resized),
        mae=compute_mae(ref_rgb, actual_resized),
        blobs=blobs,
    )


def save_comparison_sheet(
    rows: Sequence[tuple[FrameComparison, np.ndarray, np.ndarray]],
    output_path: Path,
    *,
    panel_width: int = 480,
) -> Path:
    """生成三列对比报告图：[参考帧 | 实际渲染帧 | 差异热力图 + 指标]。"""
    header_h = 34
    pad = 8
    strips: list[Image.Image] = []

    for metrics, ref_rgb, actual_rgb in rows:
        h, w = ref_rgb.shape[:2]
        panel_h = max(1, round(panel_width * h / w))
        ref_s = resize_rgb(ref_rgb, panel_width, panel_h)
        act_s = resize_rgb(actual_rgb, panel_width, panel_h)

        diff = np.abs(ref_s.astype(np.int16) - act_s.astype(np.int16)).max(axis=2)
        heat_bgr = cv2.applyColorMap(np.clip(diff * 4, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
        heat_rgb = cv2.cvtColor(heat_bgr, cv2.COLOR_BGR2RGB)

        strip_w = panel_width * 3 + pad * 4
        strip_h = header_h + panel_h + pad * 2
        strip = Image.new("RGB", (strip_w, strip_h), (24, 28, 44))
        draw = ImageDraw.Draw(strip)

        blob_summary = "  ".join(
            f"{b.name}:IoU={b.iou:.2f}" + (f"/d={b.centroid_error_px:.1f}px" if b.centroid_error_px is not None else "")
            for b in metrics.blobs
        )
        title = f"{metrics.label}  |  SSIM={metrics.ssim:.3f}  MAE={metrics.mae:.1f}  |  {blob_summary}"
        draw.text((pad, 9), title, fill=(240, 244, 255))

        for idx, (panel, tag) in enumerate(((ref_s, "REF"), (act_s, "ACTUAL"), (heat_rgb, "DIFF x4"))):
            x = pad + idx * (panel_width + pad)
            y = header_h + pad
            strip.paste(Image.fromarray(panel), (x, y))
            draw.rectangle((x + 6, y + 6, x + 76, y + 24), fill=(15, 18, 30))
            draw.text((x + 10, y + 9), tag, fill=(255, 228, 94))
        strips.append(strip)

    total_w = max(s.width for s in strips)
    total_h = sum(s.height for s in strips)
    sheet = Image.new("RGB", (total_w, total_h), (16, 18, 28))
    y_cursor = 0
    for strip in strips:
        sheet.paste(strip, (0, y_cursor))
        y_cursor += strip.height

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path)
    return output_path
