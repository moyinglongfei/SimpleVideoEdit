"""Suite 2：PR 端到端剪辑与布局测试《小猫放映厅 / Neko Theater》。

全链路走 `tools.runtime.dispatch.dispatch`：
  pr_start_app -> pr_create_project -> create_sequence -> create_script -> edit_script_item_layout
  -> register_element -> analyze_audio (验 120 BPM) -> analyze_media
  -> place_video (layout 左舞台适配) -> place_image (layout 右猫爪徽章适配) -> place_audio
  -> cut_clip -> set_clip_speed -> move_clip -> edit_clip_properties -> pr_add_keyframes
  -> pr_read_effects + add_transition (如有可用视频转场则自动添加)
  -> pr_close_project -> read_preference -> place_text (layout 底部字幕条) -> place_subtitle -> pr_open_project
  -> pr_capture_frame (与标准参考帧对比并输出差异报告图) -> pr_close_project
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from .harness import E2EEnvironment, isolated_e2e_env
from .neko_spec import (
    CAT_RGB,
    COMP_FPS,
    COMP_HEIGHT,
    COMP_WIDTH,
    MOON_RGB,
    PAW_BG_RGB,
    PAW_BORDER_RGB,
    PAW_PAD_RGB,
    PR_BADGE_RECT,
    PR_CAPTION_RECT,
    PR_STAGE_RECT,
    RIBBON_RGB,
    generate_chiptune_beat_wav,
    generate_fallback_neko_mp4,
    generate_paw_badge_png,
    render_pr_theater_reference_frame,
)
from .visual import FrameComparison, compare_color_blob, compare_frame, decode_base64_rgb, resize_rgb, save_comparison_sheet


@dataclass
class PrSuiteResult:
    run_id: str
    report_path: Path
    detected_bpm: float | None
    comparisons: list[FrameComparison]
    tool_calls: int


def _pick_font(available_fonts: list[str]) -> str | None:
    preferred = ("Arial-BoldMT", "ArialMT", "SegoeUI-Bold", "MicrosoftYaHei-Bold", "MicrosoftYaHei")
    for candidate in preferred:
        if candidate in available_fonts:
            return candidate
    return available_fonts[0] if available_fonts else None


def _pick_transition(transitions: list[str]) -> str | None:
    for preferred in ("Cross Dissolve", "交叉溶解", "Dip to Black", "浸入黑场"):
        for item in transitions:
            if item.lower() == preferred.lower():
                return item
    return transitions[0] if transitions else None


def run_pr_edit_suite(
    env: E2EEnvironment | None = None,
    *,
    video_path: Path | None = None,
    keep_files: bool = False,
) -> PrSuiteResult:
    """在真实 Premiere Pro 中运行《小猫放映厅》E2E 测试并对比布局与画面。"""
    if env is None:
        with isolated_e2e_env(prefix="pr-neko", keep_files=keep_files) as managed_env:
            return _execute_pr_suite(managed_env, video_path=video_path)
    return _execute_pr_suite(env, video_path=video_path)


def _execute_pr_suite(env: E2EEnvironment, *, video_path: Path | None) -> PrSuiteResult:
    runner = env.runner

    # 准备测试素材（如果未传入 Suite 1 AE 导出的视频，则自动生成同款 3 秒小猫视频）
    media_dir = env.artifact_dir / "media"
    stage_video = video_path.resolve() if video_path and video_path.is_file() else generate_fallback_neko_mp4(media_dir / "neko_fallback.mp4")
    badge_png = generate_paw_badge_png(media_dir / "paw_badge.png")
    beat_wav = generate_chiptune_beat_wav(media_dir / "neko_120bpm.wav", bpm=120.0, duration=4.0)
    badge_rgb = np.asarray(Image.open(badge_png).convert("RGB"), dtype=np.uint8)

    # 1. 启动并确认 Pymiere Link 就绪
    app_state = runner.call("pr_start_app", {})
    assert app_state.get("bridge_ready") is True, f"Pymiere Link 未就绪: {app_state}"

    # 2. 新建隔离 PR 工程并切换工作间（由 pr_create_project 自行创建独立目录）
    created = runner.call("pr_create_project", {
        "project_name": env.pr_project_name,
        "switch_workspace": True,
    })
    project_id = created["project_id"]

    try:
        # 3. 读取工程上下文并新建 1280x720 30fps 序列
        runner.call("pr_read_project", {"project_id": project_id, "full_context": True})
        seq = runner.call("create_sequence", {
            "project_id": project_id,
            "sequence_name": "NekoTheater",
            "width": COMP_WIDTH,
            "height": COMP_HEIGHT,
            "frame_rate": COMP_FPS,
            "video_tracks": 3,
            "audio_tracks": 2,
        })
        sequence_id = seq["sequence_id"]

        # 4. 登记素材、分析 120 BPM 八音盒音轨、预览猫爪图片
        runner.call("register_element", {
            "project_id": project_id,
            "path": str(stage_video),
            "source": "e2e_test_ae_or_fallback",
            "analyze": "《小猫追星记》3秒 1280x720 测试动画。",
        })
        runner.call("register_element", {
            "project_id": project_id,
            "path": str(badge_png),
            "source": "e2e_test_generated",
            "analyze": "奶油底粉嫩猫爪徽章卡片，带葡萄紫边框。",
        })
        audio_info = runner.call("analyze_audio", {
            "project_id": project_id,
            "media_path": str(beat_wav),
        })
        detected_bpm = audio_info.get("analysis_data", {}).get("bpm")
        if isinstance(detected_bpm, (int, float)):
            # 允许 120 BPM 或半倍/倍频（60 / 120 / 240）±10%
            normalized = detected_bpm * 2 if detected_bpm < 85 else (detected_bpm / 2 if detected_bpm > 170 else detected_bpm)
            assert abs(normalized - 120.0) <= 12.0, f"音频 BPM 偏差过大: raw={detected_bpm}"

        img_preview = runner.call("analyze_media", {
            "project_id": project_id,
            "media_path": str(badge_png),
        })
        assert img_preview.get("kind") == "image"

        # 5. 建脚本与 3 个矩形布局区域（左舞台 / 右猫爪徽章 / 底部字幕条）
        script = runner.call("create_script", {
            "project_id": project_id,
            "name": "小猫放映厅",
            "timeline_id": sequence_id,
            "chapters": [{
                "name": "放映测试",
                "items": [
                    {"text": "左舞台播放《小猫追星记》，右卡片展示猫爪徽章。", "type": "展示视频", "duration_seconds": 3.0},
                ],
            }],
        })
        item_id = script["chapters"][0]["items"][0]["script_item_id"]

        layout_read = runner.call("read_script_item_layout", {"script_item_id": item_id})
        layout_saved = runner.call("edit_script_item_layout", {
            "script_item_id": item_id,
            "revision": layout_read["revision"],
            "sequence_id": sequence_id,
            "layouts": [
                {"name": "stage_left", "vertices": [list(pt) for pt in PR_STAGE_RECT]},
                {"name": "badge_right", "vertices": [list(pt) for pt in PR_BADGE_RECT]},
                {"name": "caption_bar", "vertices": [list(pt) for pt in PR_CAPTION_RECT]},
            ],
        })
        layouts_by_name = {region["name"]: region["layout_id"] for region in layout_saved["scene_layout"]["layouts"]}

        # 6. 用 layout 放置视频、猫爪徽章图片和 120 BPM 音频
        placed_video = runner.call("place_video", {
            "project_id": project_id,
            "sequence_id": sequence_id,
            "media_path": str(stage_video),
            "video_track": 1,
            "script_item_id": item_id,
            "layout": {"layout_id": layouts_by_name["stage_left"]},
        })
        video_clip_id = placed_video["clip_id"]

        placed_badge = runner.call("place_image", {
            "project_id": project_id,
            "sequence_id": sequence_id,
            "media_path": str(badge_png),
            "video_track": 2,
            "script_item_id": item_id,
            "layout": {"layout_id": layouts_by_name["badge_right"]},
        })
        badge_clip_id = placed_badge["clip_id"]

        runner.call("place_audio", {
            "project_id": project_id,
            "sequence_id": sequence_id,
            "media_path": str(beat_wav),
            "audio_track": 1,
            "script_item_id": item_id,
        })

        # 7. 剪辑组合操作：切割视频 + 后半段 1.5x 变速 + 贴回对齐 + 猫爪徽章微调不透明度关键帧
        cut_res = runner.call("cut_clip", {
            "project_id": project_id,
            "sequence_id": sequence_id,
            "clip_id": video_clip_id,
            "cut_seconds": 1.5,
            "keep": "both",
        })
        left_clip_id = cut_res.get("left_clip_id") or video_clip_id
        right_clip_id = cut_res.get("right_clip_id")

        if right_clip_id:
            runner.call("set_clip_speed", {
                "project_id": project_id,
                "sequence_id": sequence_id,
                "clip_id": right_clip_id,
                "speed": 1.5,
            })
            runner.call("move_clip", {
                "project_id": project_id,
                "sequence_id": sequence_id,
                "clip_id": right_clip_id,
                "placement_seconds": 1.5,
            })

            # 若本机 PR 效果目录有可用视频转场，则在切点添加 8 帧转场
            effects_catalog = runner.call("pr_read_effects", {})
            transition_name = _pick_transition(effects_catalog.get("video_transitions", []))
            if transition_name:
                runner.call("add_transition", {
                    "project_id": project_id,
                    "sequence_id": sequence_id,
                    "left_clip_id": left_clip_id,
                    "right_clip_id": right_clip_id,
                    "effect_name": transition_name,
                    "duration_frames": 8,
                })

        # 给右猫爪徽章打不透明度关键帧（0s=100%, 2.0s=100%, 2.8s=75%）
        runner.call("pr_add_keyframes", {
            "project_id": project_id,
            "sequence_id": sequence_id,
            "clip_id": badge_clip_id,
            "property": "opacity_percent",
            "keyframes": [
                {"time_seconds": 0.0, "value": 100.0},
                {"time_seconds": 2.0, "value": 100.0},
                {"time_seconds": 2.8, "value": 75.0},
            ],
        })

        # 8. 离线放置原生文字（走 caption_bar 布局自动估字号居中）与原生字幕
        pref = runner.call("read_preference", {})
        font_name = _pick_font(pref.get("available_fonts", []))

        runner.call("pr_close_project", {"project_id": project_id})
        text_args: dict = {
            "project_id": project_id,
            "sequence_id": sequence_id,
            "script_item_id": item_id,
            "video_track": 3,
            "text": "NEKO THEATER",
            "layout": {"layout_id": layouts_by_name["caption_bar"]},
            "source": "e2e_test_caption",
            "analyze": "底部原生标题条",
        }
        if font_name:
            text_args["font_family"] = font_name
        runner.call("place_text", text_args)

        sub_args: dict = {
            "project_id": project_id,
            "sequence_id": sequence_id,
            "script_item_id": item_id,
            "text": "Meow Star Hop E2E!",
            "source": "e2e_test_subtitle",
            "analyze": "测试原生字幕轨",
        }
        if font_name:
            sub_args["font_family"] = font_name
        runner.call("place_subtitle", sub_args)

        # 重新打开工程抓帧验收
        runner.call("pr_open_project", {"project_id": project_id})
        runner.call("switch_sequence", {"project_id": project_id, "sequence_id": sequence_id})

        # 9. 抓帧对比：0.5s（原速段）与 2.0s（1.5x 加速段，对应源视频 1.5 + 0.5 * 1.5 = 2.25s）
        stage_roi = (PR_STAGE_RECT[0][0], PR_STAGE_RECT[0][1], PR_STAGE_RECT[2][0], PR_STAGE_RECT[2][1])
        badge_roi = (PR_BADGE_RECT[0][0], PR_BADGE_RECT[0][1], PR_BADGE_RECT[2][0], PR_BADGE_RECT[2][1])
        check_points = (
            ("PR t=0.50s (1.0x)", 0.50, 0.50),
            ("PR t=2.00s (1.5x)", 2.00, 2.25),
        )
        rows = []
        comparisons: list[FrameComparison] = []

        for label, seq_t, src_video_t in check_points:
            cap = runner.call("pr_capture_frame", {
                "project_id": project_id,
                "sequence_id": sequence_id,
                "time_seconds": seq_t,
            })
            actual_full = resize_rgb(decode_base64_rgb(cap["image_base64"]), COMP_WIDTH, COMP_HEIGHT)
            ref_full = render_pr_theater_reference_frame(src_video_t, badge_rgb=badge_rgb, show_badge=True)

            # 只对比上半双区（排除底部字幕条，避免系统字体差异干扰）
            top_ref = ref_full[:520, :, :]
            top_act = actual_full[:520, :, :]
            metrics = compare_frame(
                label,
                top_ref,
                top_act,
                tracked_colors=(
                    ("cat", CAT_RGB, 60.0),
                    ("ribbon", RIBBON_RGB, 60.0),
                    ("moon", MOON_RGB, 60.0),
                    ("paw_pad", PAW_PAD_RGB, 55.0),
                    ("paw_bg", PAW_BG_RGB, 55.0),
                ),
            )
            comparisons.append(metrics)
            rows.append((metrics, ref_full, actual_full))

            assert metrics.ssim >= 0.80, f"{label} SSIM 偏低: {metrics.ssim:.3f}"
            stage_cat = compare_color_blob("stage_cat", ref_full, actual_full, CAT_RGB, tolerance=60.0, roi=stage_roi)
            badge_pad = compare_color_blob("badge_pad", ref_full, actual_full, PAW_PAD_RGB, tolerance=55.0, roi=badge_roi)
            badge_border = compare_color_blob("badge_border", ref_full, actual_full, PAW_BORDER_RGB, tolerance=65.0, roi=badge_roi)
            assert stage_cat.iou >= 0.70, f"{label} 左舞台区视频布局适配偏差: {stage_cat}"
            assert badge_pad.iou >= 0.75 and badge_border.actual_area > 500, f"{label} 右猫爪徽章区布局适配偏差: {badge_pad}"

            # 验证底部 caption_bar 确实出现了亮色原生文字像素
            cap_x0, cap_y0 = PR_CAPTION_RECT[0]
            cap_x1, cap_y1 = PR_CAPTION_RECT[2]
            caption_band = actual_full[cap_y0:cap_y1, cap_x0:cap_x1]
            bright_pixels = int((caption_band.mean(axis=2) > 160).sum())
            assert bright_pixels >= 120, f"{label} 底部原生文字区域亮像素不足: {bright_pixels}"

        report_path = save_comparison_sheet(rows, env.artifact_dir / "pr_neko_theater_diff.png")
        return PrSuiteResult(
            run_id=env.run_id,
            report_path=report_path,
            detected_bpm=detected_bpm if isinstance(detected_bpm, (int, float)) else None,
            comparisons=comparisons,
            tool_calls=len(runner.call_log),
        )
    finally:
        try:
            runner.call("pr_close_project", {"project_id": project_id})
        except Exception:
            pass
