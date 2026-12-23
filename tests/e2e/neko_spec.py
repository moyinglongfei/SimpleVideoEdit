"""《小猫追星记 / Neko Star Hop》声明式动画规格、数学参考帧渲染器与 PR 伴随素材生成器。"""

from __future__ import annotations

import math
import wave
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from service.ae.effect.easing import resolve_ease

# =============================================================================
# 1. 声明式场景规格（AE 工具制作与程序化参考帧共用同一份参数！）
# =============================================================================

COMP_WIDTH = 1280
COMP_HEIGHT = 720
COMP_FPS = 30.0
COMP_DURATION = 3.0

# 柔和马卡龙夜空高对比配色（0..255 与 0..1 同步定义）
SKY_RGB = (30, 36, 72)          # #1E2448 蓝莓夜空
STAR_RGB = (255, 228, 94)       # #FFE45E 重复器小星点
RIBBON_RGB = (60, 230, 181)     # #3CE6B5 蒙版揭示薄荷星光条
MOON_RGB = (76, 201, 240)       # #4CC9F0 轨道遮罩弯月
CAT_RGB = (255, 140, 66)        # #FF8C42 橘猫大脸与双耳
EYE_RGB = (35, 25, 66)          # #231942 滴溜溜小猫眼
BLUSH_RGB = (255, 92, 168)      # #FF5CA8 腮红（multiply 混合模式）
TITLE_RGB = (250, 246, 255)     # #FAF6FF 底部标题文字


def rgb01(rgb255: tuple[int, int, int]) -> list[float]:
    return [round(c / 255.0, 4) for c in rgb255]


# 重复器星点：顶部 5 颗嫩黄小圆星
STAR_SIZE = 28
STAR_COUNT = 5
STAR_ORIGIN = (240.0, 130.0)
STAR_STEP = (200.0, 0.0)

# 薄荷星光揭示条（全画布纯色层 + 蒙版从左向右展开）
RIBBON_Y0 = 515.0
RIBBON_Y1 = 555.0
RIBBON_X_START = 160.0
RIBBON_X_MIN_END = 240.0
RIBBON_X_MAX_END = 1120.0
RIBBON_T0 = 0.0
RIBBON_T1 = 2.4

# 右上弯月（天蓝圆 + alpha_inverted 遮罩圆）
MOON_CENTER = (1030.0, 230.0)
MOON_DIAMETER = 150.0
MOON_CUT_CENTER = (1075.0, 205.0)
MOON_CUT_DIAMETER = 138.0

# 主角橘猫（父图层圆脸 + 左右三角猫耳 + multiply 粉红腮红）
CAT_FACE_W = 190.0
CAT_FACE_H = 165.0
CAT_POS_T0 = 0.0
CAT_POS_T1 = 2.0
CAT_POS_START = (280.0, 390.0)
CAT_POS_END = (860.0, 390.0)
CAT_POS_EASE = "power2.out"

# 橘猫缩放呼吸：0s=88% -> 1.0s=112% -> 2.0s=100%
CAT_SCALE_KEYS = ((0.0, 88.0), (1.0, 112.0), (2.0, 100.0))

# 子图层相对圆脸中心的偏移（未缩放基准坐标）
LEFT_EAR_OFFSET = (-58.0, -78.0)
RIGHT_EAR_OFFSET = (58.0, -78.0)
EAR_W = 66.0
EAR_H = 74.0
LEFT_EAR_ROT = -22.0
RIGHT_EAR_ROT = 22.0

BLUSH_OFFSET = (44.0, 18.0)
BLUSH_W = 52.0
BLUSH_H = 34.0
LEFT_EYE_OFFSET = (-30.0, -14.0)
RIGHT_EYE_OFFSET = (30.0, -14.0)
EYE_W = 24.0
EYE_H = 28.0

# 底部标题文字（仅淡入，字体因机而异，视觉比对时不强卡像素相等）
TITLE_TEXT = "MEOW STAR!"
TITLE_POS = (640.0, 640.0)
TITLE_OPACITY_KEYS = ((0.3, 0.0), (1.5, 100.0))

# AE 抓帧校验时间点（严格对齐 30fps 整帧：0 / 24 / 45 / 75 帧）
AE_CHECK_TIMES = (0.0, 0.8, 1.5, 2.5)


# =============================================================================
# 2. 数学缓动与插值工具（与 AE `cubic-bezier` 控制点一致）
# =============================================================================

def eval_cubic_bezier(u: float, curve: tuple[float, float, float, float]) -> float:
    """给定归一化时间 u in [0, 1] 与控制点 (x1, y1, x2, y2)，求输出进度 y。"""
    if u <= 0.0:
        return 0.0
    if u >= 1.0:
        return 1.0
    x1, y1, x2, y2 = curve

    def bezier_x(t: float) -> float:
        mt = 1.0 - t
        return 3 * mt * mt * t * x1 + 3 * mt * t * t * x2 + t * t * t

    def bezier_y(t: float) -> float:
        mt = 1.0 - t
        return 3 * mt * mt * t * y1 + 3 * mt * t * t * y2 + t * t * t

    lo, hi = 0.0, 1.0
    for _ in range(32):
        mid = 0.5 * (lo + hi)
        if bezier_x(mid) < u:
            lo = mid
        else:
            hi = mid
    return bezier_y(0.5 * (lo + hi))


def cat_position_at(t: float) -> tuple[float, float]:
    if t <= CAT_POS_T0:
        return CAT_POS_START
    if t >= CAT_POS_T1:
        return CAT_POS_END
    u = (t - CAT_POS_T0) / (CAT_POS_T1 - CAT_POS_T0)
    c = resolve_ease(CAT_POS_EASE)["curve"]
    progress = eval_cubic_bezier(u, (c["x1"], c["y1"], c["x2"], c["y2"]))
    x = CAT_POS_START[0] + (CAT_POS_END[0] - CAT_POS_START[0]) * progress
    y = CAT_POS_START[1] + (CAT_POS_END[1] - CAT_POS_START[1]) * progress
    return x, y


def cat_scale_at(t: float) -> float:
    if t <= CAT_SCALE_KEYS[0][0]:
        return CAT_SCALE_KEYS[0][1]
    for (t0, v0), (t1, v1) in zip(CAT_SCALE_KEYS, CAT_SCALE_KEYS[1:]):
        if t <= t1:
            u = (t - t0) / (t1 - t0)
            return v0 + (v1 - v0) * u
    return CAT_SCALE_KEYS[-1][1]


def ribbon_right_x_at(t: float) -> float:
    if t <= RIBBON_T0:
        return RIBBON_X_MIN_END
    if t >= RIBBON_T1:
        return RIBBON_X_MAX_END
    u = (t - RIBBON_T0) / (RIBBON_T1 - RIBBON_T0)
    return RIBBON_X_MIN_END + (RIBBON_X_MAX_END - RIBBON_X_MIN_END) * u


def multiply_rgb(base: tuple[int, int, int], top: tuple[int, int, int]) -> tuple[int, int, int]:
    return tuple(round((b * t) / 255.0) for b, t in zip(base, top))


# =============================================================================
# 3. OpenCV / Pillow 程序化标准参考帧渲染器（与 AE 几何 1:1 对齐）
# =============================================================================

def _rotated_triangle_pts(
    cx: float, cy: float, width: float, height: float, angle_deg: float,
) -> np.ndarray:
    """复刻 `place_element.jsx` 的等腰三角形顶点：[[0, -h/2], [w/2, h/2], [-w/2, h/2]]。"""
    hw, hh = width / 2.0, height / 2.0
    local = np.array([[0.0, -hh], [hw, hh], [-hw, hh]], dtype=np.float64)
    rad = math.radians(angle_deg)
    cos_a, sin_a = math.cos(rad), math.sin(rad)
    rot = np.array([[cos_a, -sin_a], [sin_a, cos_a]], dtype=np.float64)
    pts = (local @ rot.T) + np.array([cx, cy])
    return np.round(pts).astype(np.int32)


def render_neko_reference_frame(t: float, *, include_title: bool = False) -> np.ndarray:
    """渲染指定秒数的《小猫追星记》标准参考帧（1280x720 RGB uint8）。"""
    canvas = np.zeros((COMP_HEIGHT, COMP_WIDTH, 3), dtype=np.uint8)
    canvas[:, :] = SKY_RGB

    # 1. 顶部 5 颗重复器小星点
    for i in range(STAR_COUNT):
        sx = round(STAR_ORIGIN[0] + i * STAR_STEP[0])
        sy = round(STAR_ORIGIN[1] + i * STAR_STEP[1])
        cv2.circle(canvas, (sx, sy), STAR_SIZE // 2, STAR_RGB, thickness=-1, lineType=cv2.LINE_AA)

    # 2. 薄荷星光蒙版揭示条
    rx1 = round(ribbon_right_x_at(t))
    cv2.rectangle(
        canvas,
        (round(RIBBON_X_START), round(RIBBON_Y0)),
        (rx1, round(RIBBON_Y1)),
        RIBBON_RGB,
        thickness=-1,
    )

    # 3. 右上弯月（天蓝圆减去 alpha_inverted 遮罩圆）
    moon_mask = np.zeros((COMP_HEIGHT, COMP_WIDTH), dtype=np.uint8)
    cut_mask = np.zeros((COMP_HEIGHT, COMP_WIDTH), dtype=np.uint8)
    cv2.circle(moon_mask, (round(MOON_CENTER[0]), round(MOON_CENTER[1])), round(MOON_DIAMETER / 2), 255, -1, cv2.LINE_AA)
    cv2.circle(cut_mask, (round(MOON_CUT_CENTER[0]), round(MOON_CUT_CENTER[1])), round(MOON_CUT_DIAMETER / 2), 255, -1, cv2.LINE_AA)
    crescent_alpha = (moon_mask.astype(np.float32) / 255.0) * (1.0 - cut_mask.astype(np.float32) / 255.0)
    for c in range(3):
        canvas[:, :, c] = np.clip(
            canvas[:, :, c] * (1.0 - crescent_alpha) + MOON_RGB[c] * crescent_alpha, 0, 255,
        ).astype(np.uint8)

    # 4. 主角橘猫（双耳 + 圆脸 + multiply 粉红腮红）
    cx, cy = cat_position_at(t)
    scale = cat_scale_at(t) / 100.0

    for offset, rot in ((LEFT_EAR_OFFSET, LEFT_EAR_ROT), (RIGHT_EAR_OFFSET, RIGHT_EAR_ROT)):
        ex = cx + offset[0] * scale
        ey = cy + offset[1] * scale
        tri = _rotated_triangle_pts(ex, ey, EAR_W * scale, EAR_H * scale, rot)
        cv2.fillConvexPoly(canvas, tri, CAT_RGB, lineType=cv2.LINE_AA)

    cv2.ellipse(
        canvas,
        (round(cx), round(cy)),
        (round(CAT_FACE_W * scale / 2.0), round(CAT_FACE_H * scale / 2.0)),
        0, 0, 360, CAT_RGB, thickness=-1, lineType=cv2.LINE_AA,
    )

    # 滴溜溜两只小猫眼
    for offset in (LEFT_EYE_OFFSET, RIGHT_EYE_OFFSET):
        ex = round(cx + offset[0] * scale)
        ey = round(cy + offset[1] * scale)
        cv2.ellipse(
            canvas,
            (ex, ey),
            (round(EYE_W * scale / 2.0), round(EYE_H * scale / 2.0)),
            0, 0, 360, EYE_RGB, thickness=-1, lineType=cv2.LINE_AA,
        )

    # multiply 混合模式腮红
    blush_mask = np.zeros((COMP_HEIGHT, COMP_WIDTH), dtype=np.uint8)
    bx = round(cx + BLUSH_OFFSET[0] * scale)
    by = round(cy + BLUSH_OFFSET[1] * scale)
    cv2.ellipse(
        blush_mask,
        (bx, by),
        (round(BLUSH_W * scale / 2.0), round(BLUSH_H * scale / 2.0)),
        0, 0, 360, 255, thickness=-1, lineType=cv2.LINE_AA,
    )
    blush_alpha = blush_mask.astype(np.float32) / 255.0
    blended = (canvas.astype(np.float32) * np.asarray(BLUSH_RGB, dtype=np.float32)) / 255.0
    canvas = np.clip(canvas * (1.0 - blush_alpha[:, :, None]) + blended * blush_alpha[:, :, None], 0, 255).astype(np.uint8)

    if include_title and t >= TITLE_OPACITY_KEYS[0][0]:
        img = Image.fromarray(canvas)
        draw = ImageDraw.Draw(img)
        draw.text((round(TITLE_POS[0] - 110), round(TITLE_POS[1] - 12)), TITLE_TEXT, fill=TITLE_RGB)
        canvas = np.asarray(img, dtype=np.uint8)

    return canvas


# =============================================================================
# 4. PR Suite 2 伴随素材生成器（猫爪徽章卡片 + 120 BPM 八音盒音轨 + 备用视频）
# =============================================================================

PAW_BG_RGB = (255, 241, 208)    # #FFF1D0 奶油底
PAW_PAD_RGB = (255, 107, 157)   # #FF6B9D 粉嫩猫爪肉垫
PAW_BORDER_RGB = (114, 9, 183)  # #7209B7 葡萄紫边框

# PR 1280x720 布局矩形（四顶点严格平行于画布，适配 PR layout 自动缩放）
PR_STAGE_RECT = ((40, 60), (800, 60), (800, 500), (40, 500))       # 760x440
PR_BADGE_RECT = ((860, 60), (1240, 60), (1240, 500), (860, 500))   # 380x440
PR_CAPTION_RECT = ((80, 540), (1200, 540), (1200, 680), (80, 680)) # 1120x140


def generate_paw_badge_png(output_path: Path, *, width: int = 380, height: int = 440) -> Path:
    """生成高对比度的可爱猫爪徽章卡片 PNG。"""
    canvas = np.zeros((height, width, 3), dtype=np.uint8)
    canvas[:, :] = PAW_BG_RGB
    cv2.rectangle(canvas, (14, 14), (width - 15, height - 15), PAW_BORDER_RGB, thickness=12)
    # 主肉垫
    cv2.ellipse(canvas, (width // 2, int(height * 0.60)), (86, 68), 0, 0, 360, PAW_PAD_RGB, -1, cv2.LINE_AA)
    # 四颗小脚趾肉垫
    toes = [
        (int(width * 0.25), int(height * 0.37), 28, 36, -24),
        (int(width * 0.42), int(height * 0.27), 28, 38, -8),
        (int(width * 0.58), int(height * 0.27), 28, 38, 8),
        (int(width * 0.75), int(height * 0.37), 28, 36, 24),
    ]
    for tx, ty, rx, ry, angle in toes:
        cv2.ellipse(canvas, (tx, ty), (rx, ry), angle, 0, 360, PAW_PAD_RGB, -1, cv2.LINE_AA)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(canvas).save(output_path)
    return output_path


def generate_chiptune_beat_wav(output_path: Path, *, bpm: float = 120.0, duration: float = 4.0, sample_rate: int = 44100) -> Path:
    """生成 120 BPM 清晰节拍的可爱八音盒 WAV，供 `analyze_audio` 与 PR 音轨测试。"""
    total_samples = int(duration * sample_rate)
    t = np.arange(total_samples, dtype=np.float64) / sample_rate
    beat_period = 60.0 / bpm
    notes_hz = (523.25, 659.25, 783.99, 1046.50)  # C5 E5 G5 C6
    signal = np.zeros(total_samples, dtype=np.float64)

    beat_index = 0
    while beat_index * beat_period < duration:
        start = int(beat_index * beat_period * sample_rate)
        length = min(int(0.28 * sample_rate), total_samples - start)
        if length <= 0:
            break
        local_t = np.arange(length, dtype=np.float64) / sample_rate
        env = np.exp(-local_t * 14.0)
        freq = notes_hz[beat_index % len(notes_hz)]
        # 八音盒正弦 + 清晰低频鼓点脉冲（让 librosa/onset 轻松识别 120 BPM）
        kick = 0.65 * np.sin(2 * math.pi * (120.0 * np.exp(-local_t * 25.0) + 45.0) * local_t) * np.exp(-local_t * 28.0)
        bell = 0.35 * np.sin(2 * math.pi * freq * local_t) * env
        signal[start:start + length] += kick + bell
        beat_index += 1

    peak = np.max(np.abs(signal)) or 1.0
    pcm = np.clip((signal / peak) * 0.85 * 32767, -32767, 32767).astype(np.int16)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return output_path


def generate_fallback_neko_mp4(output_path: Path) -> Path:
    """独立运行 Suite 2 时，用参考渲染器生成 3 秒《小猫追星记》MP4 作为测试视频素材。"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(output_path), fourcc, COMP_FPS, (COMP_WIDTH, COMP_HEIGHT))
    if not writer.isOpened():
        raise RuntimeError(f"无法创建临时测试视频: {output_path}")
    total_frames = int(round(COMP_DURATION * COMP_FPS))
    try:
        for frame_idx in range(total_frames):
            rgb = render_neko_reference_frame(frame_idx / COMP_FPS)
            writer.write(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    finally:
        writer.release()
    return output_path


def render_pr_theater_reference_frame(video_time_seconds: float, *, badge_rgb: np.ndarray, show_badge: bool = True) -> np.ndarray:
    """渲染 PR《小猫放映厅》1280x720 标准参考帧（黑色背景 + 左舞台适配视频 + 右猫爪卡片）。"""
    canvas = np.zeros((COMP_HEIGHT, COMP_WIDTH, 3), dtype=np.uint8)

    def fit_into_rect(src: np.ndarray, rect: tuple[tuple[int, int], ...]) -> None:
        x0, y0 = rect[0]
        x1, y1 = rect[2]
        rw, rh = x1 - x0, y1 - y0
        sh, sw = src.shape[:2]
        scale = min(rw / sw, rh / sh)
        tw, th = max(1, round(sw * scale)), max(1, round(sh * scale))
        resized = cv2.resize(src, (tw, th), interpolation=cv2.INTER_AREA)
        ox = x0 + (rw - tw) // 2
        oy = y0 + (rh - th) // 2
        canvas[oy:oy + th, ox:ox + tw] = resized

    video_frame = render_neko_reference_frame(video_time_seconds)
    fit_into_rect(video_frame, PR_STAGE_RECT)
    if show_badge:
        fit_into_rect(badge_rgb, PR_BADGE_RECT)
    return canvas
