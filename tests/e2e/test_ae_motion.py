"""Suite 1：AE 端到端动效测试《小猫追星记 / Neko Star Hop》。

全链路走 `tools.runtime.dispatch.dispatch`：
  ae_start_app -> ae_create_project -> create_composition -> create_script -> edit_script_item_layout
  -> read_preference -> place_element (纯色/重复器星点/蒙版纯色/轨道遮罩弯月/圆脸/三角猫耳/腮红/原生文字)
  -> precompose_layers -> place_mask -> edit_path -> update_layer (父子级/轨道遮罩/multiply混合模式)
  -> list_eases -> read_keyframe_properties -> ae_add_keyframes -> ae_read_project -> ae_save_project
  -> ae_capture_frame (逐帧与数学参考帧做 SSIM + 质心 + IoU 对比 & 生成热力图报告)
  -> ae_export_composition (导出真实 MP4，可供 Suite 2 衔接) -> ae_close_project
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .harness import E2EEnvironment, isolated_e2e_env
from .neko_spec import (
    AE_CHECK_TIMES,
    BLUSH_H,
    BLUSH_OFFSET,
    BLUSH_RGB,
    BLUSH_W,
    CAT_FACE_H,
    CAT_FACE_W,
    CAT_POS_EASE,
    CAT_POS_END,
    CAT_POS_START,
    CAT_POS_T0,
    CAT_POS_T1,
    CAT_RGB,
    CAT_SCALE_KEYS,
    COMP_DURATION,
    COMP_FPS,
    COMP_HEIGHT,
    COMP_WIDTH,
    EAR_H,
    EAR_W,
    EYE_H,
    EYE_RGB,
    EYE_W,
    LEFT_EAR_OFFSET,
    LEFT_EAR_ROT,
    LEFT_EYE_OFFSET,
    MOON_CENTER,
    MOON_CUT_CENTER,
    MOON_CUT_DIAMETER,
    MOON_DIAMETER,
    MOON_RGB,
    RIBBON_RGB,
    RIBBON_T0,
    RIBBON_T1,
    RIBBON_X_MAX_END,
    RIBBON_X_MIN_END,
    RIBBON_X_START,
    RIBBON_Y0,
    RIBBON_Y1,
    RIGHT_EAR_OFFSET,
    RIGHT_EAR_ROT,
    RIGHT_EYE_OFFSET,
    SKY_RGB,
    STAR_COUNT,
    STAR_ORIGIN,
    STAR_RGB,
    STAR_SIZE,
    STAR_STEP,
    TITLE_OPACITY_KEYS,
    TITLE_POS,
    TITLE_RGB,
    TITLE_TEXT,
    cat_position_at,
    multiply_rgb,
    render_neko_reference_frame,
    rgb01,
)
from .visual import FrameComparison, color_mask, compare_frame, decode_base64_rgb, resize_rgb, save_comparison_sheet


@dataclass
class AeSuiteResult:
    run_id: str
    report_path: Path
    exported_mp4: Path | None
    comparisons: list[FrameComparison]
    tool_calls: int


def _rect_path(x0: float, y0: float, x1: float, y1: float) -> dict:
    return {
        "vertices": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
        "closed": True,
    }


def _pick_font(available_fonts: list[str]) -> str | None:
    preferred = ("Arial-BoldMT", "ArialMT", "SegoeUI-Bold", "MicrosoftYaHei-Bold", "MicrosoftYaHei")
    for candidate in preferred:
        if candidate in available_fonts:
            return candidate
    return available_fonts[0] if available_fonts else None


def run_ae_motion_suite(
    env: E2EEnvironment | None = None,
    *,
    keep_files: bool = False,
    export_mp4: bool = True,
    output_format: str | None = None,
) -> AeSuiteResult:
    """在真实 After Effects 中运行《小猫追星记》E2E 测试并执行量化视觉对比。"""
    if env is None:
        with isolated_e2e_env(prefix="ae-neko", keep_files=keep_files) as managed_env:
            return _execute_ae_suite(managed_env, export_mp4=export_mp4, output_format=output_format)
    return _execute_ae_suite(env, export_mp4=export_mp4, output_format=output_format)


def _execute_ae_suite(env: E2EEnvironment, *, export_mp4: bool, output_format: str | None = None) -> AeSuiteResult:
    runner = env.runner
    aep_path = (env.project_dir / "neko_star_hop.aep").resolve()
    exported_mp4: Path | None = None

    # 1. 启动并确认 AE Link 就绪
    app_state = runner.call("ae_start_app", {})
    assert app_state.get("bridge_ready") is True, f"AE Link 未就绪: {app_state}"

    # 2. 新建隔离 .aep 工程并切换工作间
    created = runner.call("ae_create_project", {
        "project_path": str(aep_path),
        "switch_workspace": True,
    })
    project_id = created["project_id"]

    try:
        # 3. 新建 1280x720 30fps 3s 合成
        comp = runner.call("create_composition", {
            "project_id": project_id,
            "comp_name": "NekoStarHop",
            "width": COMP_WIDTH,
            "height": COMP_HEIGHT,
            "duration_seconds": COMP_DURATION,
            "frame_rate": COMP_FPS,
        })
        comp_id = comp["comp_id"]

        # 4. 登记可爱分镜脚本并写入标题布局
        script = runner.call("create_script", {
            "project_id": project_id,
            "name": "小猫追星记",
            "timeline_id": comp_id,
            "chapters": [{
                "name": "夜空启程",
                "items": [{
                    "text": "橘猫团子伴随薄荷星光与弯月蹦向星空，底部标题淡入。",
                    "type": "动效镜头",
                    "duration_seconds": COMP_DURATION,
                }],
            }],
        })
        script_item_id = script["chapters"][0]["items"][0]["script_item_id"]

        layout_read = runner.call("read_script_item_layout", {"script_item_id": script_item_id})
        layout_saved = runner.call("edit_script_item_layout", {
            "script_item_id": script_item_id,
            "revision": layout_read["revision"],
            "comp_id": comp_id,
            "layouts": [{
                "name": "title_zone",
                "vertices": [
                    [TITLE_POS[0] - 260, TITLE_POS[1] - 40],
                    [TITLE_POS[0] + 260, TITLE_POS[1] - 40],
                    [TITLE_POS[0] + 260, TITLE_POS[1] + 40],
                    [TITLE_POS[0] - 260, TITLE_POS[1] + 40],
                ],
            }],
        })
        title_layout_id = layout_saved["scene_layout"]["layouts"][0]["layout_id"]

        # 5. 查询可用字体与缓动
        pref = runner.call("read_preference", {})
        font_name = _pick_font(pref.get("available_fonts", []))
        eases = runner.call("list_eases", {})
        ease_names = {item["name"] for item in eases.get("eases", [])} if isinstance(eases.get("eases"), list) else set()
        if ease_names:
            assert CAT_POS_EASE in ease_names, f"缺少预期缓动 {CAT_POS_EASE}"

        # 6. 背景夜空纯色 + 重复器星点 -> precompose_layers 打包为 SkyBackdrop
        sky = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "SkySolid",
            "script_item_id": script_item_id,
            "element": {"kind": "solid", "fill_color": rgb01(SKY_RGB)},
        })
        stars = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "StarRepeater",
            "script_item_id": script_item_id,
            "transform": {"position": [STAR_ORIGIN[0], STAR_ORIGIN[1]]},
            "element": {
                "kind": "shape",
                "shape": "ellipse",
                "width": float(STAR_SIZE),
                "height": float(STAR_SIZE),
                "fill_color": rgb01(STAR_RGB),
                "repeater": {
                    "copies": float(STAR_COUNT),
                    "position": [STAR_STEP[0], STAR_STEP[1]],
                },
            },
        })
        runner.call("precompose_layers", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_ids": [sky["layer_id"], stars["layer_id"]],
            "comp_name": "SkyBackdrop",
        })

        # 7. 薄荷星光揭示条（纯色层 + 原生蒙版 + 动态路径关键帧）
        ribbon = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "MintRibbon",
            "script_item_id": script_item_id,
            "element": {"kind": "solid", "fill_color": rgb01(RIBBON_RGB)},
        })
        ribbon_id = ribbon["layer_id"]
        mask = runner.call("place_mask", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_id": ribbon_id,
            "name": "RevealMask",
            "path": _rect_path(RIBBON_X_START, RIBBON_Y0, RIBBON_X_MIN_END, RIBBON_Y1),
        })
        runner.call("edit_path", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_id": ribbon_id,
            "property_path": mask["property_path"],
            "keyframes": [
                {"time_seconds": RIBBON_T0, "value": _rect_path(RIBBON_X_START, RIBBON_Y0, RIBBON_X_MIN_END, RIBBON_Y1), "interpolation": "linear"},
                {"time_seconds": RIBBON_T1, "value": _rect_path(RIBBON_X_START, RIBBON_Y0, RIBBON_X_MAX_END, RIBBON_Y1), "interpolation": "linear"},
            ],
        })

        # 8. 右上弯月（轨道遮罩 alpha_inverted）
        moon_base = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "MoonBase",
            "script_item_id": script_item_id,
            "transform": {"position": [MOON_CENTER[0], MOON_CENTER[1]]},
            "element": {
                "kind": "shape",
                "shape": "ellipse",
                "width": MOON_DIAMETER,
                "height": MOON_DIAMETER,
                "fill_color": rgb01(MOON_RGB),
            },
        })
        moon_cut = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "MoonMatteCut",
            "script_item_id": script_item_id,
            "transform": {"position": [MOON_CUT_CENTER[0], MOON_CUT_CENTER[1]]},
            "element": {
                "kind": "shape",
                "shape": "ellipse",
                "width": MOON_CUT_DIAMETER,
                "height": MOON_CUT_DIAMETER,
                "fill_color": [1.0, 1.0, 1.0],
            },
        })
        runner.call("update_layer", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_id": moon_base["layer_id"],
            "track_matte_layer_id": moon_cut["layer_id"],
            "track_matte_type": "alpha_inverted",
        })

        # 9. 主角橘猫（先以 100% 缩放建父子级，再给父层打位置与呼吸缩放关键帧）
        sx0, sy0 = CAT_POS_START
        left_ear = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "CatEarLeft",
            "script_item_id": script_item_id,
            "transform": {
                "position": [sx0 + LEFT_EAR_OFFSET[0], sy0 + LEFT_EAR_OFFSET[1]],
                "rotation_degrees": LEFT_EAR_ROT,
            },
            "element": {"kind": "shape", "shape": "triangle", "width": EAR_W, "height": EAR_H, "fill_color": rgb01(CAT_RGB)},
        })
        right_ear = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "CatEarRight",
            "script_item_id": script_item_id,
            "transform": {
                "position": [sx0 + RIGHT_EAR_OFFSET[0], sy0 + RIGHT_EAR_OFFSET[1]],
                "rotation_degrees": RIGHT_EAR_ROT,
            },
            "element": {"kind": "shape", "shape": "triangle", "width": EAR_W, "height": EAR_H, "fill_color": rgb01(CAT_RGB)},
        })
        cat_face = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "CatFace",
            "script_item_id": script_item_id,
            "transform": {"position": [sx0, sy0]},
            "element": {"kind": "shape", "shape": "ellipse", "width": CAT_FACE_W, "height": CAT_FACE_H, "fill_color": rgb01(CAT_RGB)},
        })
        cat_face_id = cat_face["layer_id"]

        left_eye = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "CatEyeLeft",
            "script_item_id": script_item_id,
            "transform": {"position": [sx0 + LEFT_EYE_OFFSET[0], sy0 + LEFT_EYE_OFFSET[1]]},
            "element": {"kind": "shape", "shape": "ellipse", "width": EYE_W, "height": EYE_H, "fill_color": rgb01(EYE_RGB)},
        })
        right_eye = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "CatEyeRight",
            "script_item_id": script_item_id,
            "transform": {"position": [sx0 + RIGHT_EYE_OFFSET[0], sy0 + RIGHT_EYE_OFFSET[1]]},
            "element": {"kind": "shape", "shape": "ellipse", "width": EYE_W, "height": EYE_H, "fill_color": rgb01(EYE_RGB)},
        })
        blush = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "CatBlush",
            "script_item_id": script_item_id,
            "transform": {"position": [sx0 + BLUSH_OFFSET[0], sy0 + BLUSH_OFFSET[1]]},
            "element": {"kind": "shape", "shape": "ellipse", "width": BLUSH_W, "height": BLUSH_H, "fill_color": rgb01(BLUSH_RGB)},
        })

        for child_id, extra in (
            (left_ear["layer_id"], {}),
            (right_ear["layer_id"], {}),
            (left_eye["layer_id"], {}),
            (right_eye["layer_id"], {}),
            (blush["layer_id"], {"blending_mode": "multiply"}),
        ):
            runner.call("update_layer", {
                "project_id": project_id,
                "comp_id": comp_id,
                "layer_id": child_id,
                "parent_layer_id": cat_face_id,
                **extra,
            })

        # 查询可动画属性并给橘猫父层加位置（power2.out）与呼吸缩放关键帧
        kf_props = runner.call("read_keyframe_properties", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_id": cat_face_id,
            "property_path": ["ADBE Transform Group"],
        })
        assert kf_props.get("properties"), "read_keyframe_properties 未返回变换属性"

        runner.call("ae_add_keyframes", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_id": cat_face_id,
            "property_path": ["ADBE Transform Group", "ADBE Position"],
            "keyframes": [
                {"time_seconds": CAT_POS_T0, "value": [CAT_POS_START[0], CAT_POS_START[1]], "ease": CAT_POS_EASE},
                {"time_seconds": CAT_POS_T1, "value": [CAT_POS_END[0], CAT_POS_END[1]]},
            ],
        })
        runner.call("ae_add_keyframes", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_id": cat_face_id,
            "property_path": ["ADBE Transform Group", "ADBE Scale"],
            "keyframes": [
                {"time_seconds": t, "value": [s, s], "interpolation": "linear"}
                for t, s in CAT_SCALE_KEYS
            ],
        })

        # 10. 底部可爱原生文字（走 layout 区域中心定位 + 不透明度淡入）
        title_element: dict = {
            "kind": "text",
            "text": TITLE_TEXT,
            "font_size": 52.0,
            "fill_color": rgb01(TITLE_RGB),
            "justification": "center",
        }
        if font_name:
            title_element["font"] = font_name
        title_layer = runner.call("place_element", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_name": "TitleText",
            "script_item_id": script_item_id,
            "layout": {"layout_id": title_layout_id},
            "element": title_element,
        })
        runner.call("ae_add_keyframes", {
            "project_id": project_id,
            "comp_id": comp_id,
            "layer_id": title_layer["layer_id"],
            "property_path": ["ADBE Transform Group", "ADBE Opacity"],
            "keyframes": [
                {"time_seconds": t, "value": op, "interpolation": "linear"}
                for t, op in TITLE_OPACITY_KEYS
            ],
        })

        # 回读工程与手动保存确认同步完整
        snapshot = runner.call("ae_read_project", {"project_id": project_id})
        assert len(snapshot.get("compositions", [])) >= 2, "应包含主合成与 SkyBackdrop 预合成"
        runner.call("ae_save_project", {"project_id": project_id})

        # 11. 逐时间点抓帧并与程序化数学参考帧做量化对比
        blended_blush = multiply_rgb(CAT_RGB, BLUSH_RGB)
        tracked_colors = (
            ("cat", CAT_RGB, 55.0),
            ("ribbon", RIBBON_RGB, 55.0),
            ("moon", MOON_RGB, 55.0),
            ("stars", STAR_RGB, 60.0),
            ("blush", blended_blush, 55.0),
        )
        rows = []
        comparisons: list[FrameComparison] = []
        cat_xs_by_time: dict[float, float] = {}

        for t in AE_CHECK_TIMES:
            cap = runner.call("ae_capture_frame", {
                "project_id": project_id,
                "comp_id": comp_id,
                "time_seconds": t,
                "resolution": "half",
            })
            actual_full = resize_rgb(decode_base64_rgb(cap["image_base64"]), COMP_WIDTH, COMP_HEIGHT)
            ref_full = render_neko_reference_frame(t, include_title=False)

            # 主画面（排除底部文字带 y>=580，避免不同系统字体影响 SSIM）
            main_ref = ref_full[:580, :, :]
            main_act = actual_full[:580, :, :]
            metrics = compare_frame(f"AE t={t:.2f}s", main_ref, main_act, tracked_colors=tracked_colors)
            comparisons.append(metrics)
            rows.append((metrics, ref_full, actual_full))

            # 关键视觉断言
            assert metrics.ssim >= 0.88, f"t={t:.2f}s SSIM 偏低: {metrics.ssim:.3f}"
            by_name = {b.name: b for b in metrics.blobs}
            assert by_name["cat"].iou >= 0.78 and (by_name["cat"].centroid_error_px or 999) <= 14.0, f"t={t:.2f}s 橘猫定位偏差: {by_name['cat']}"
            assert by_name["ribbon"].iou >= 0.78, f"t={t:.2f}s 薄荷星光蒙版揭示偏差: {by_name['ribbon']}"
            assert by_name["moon"].iou >= 0.75, f"t={t:.2f}s 轨道遮罩弯月偏差: {by_name['moon']}"
            assert by_name["stars"].iou >= 0.60, f"t={t:.2f}s 重复器星点偏差: {by_name['stars']}"
            assert by_name["blush"].actual_area > 400, f"t={t:.2f}s multiply 腮红未生效: {by_name['blush']}"
            if by_name["cat"].actual_centroid is not None:
                cat_xs_by_time[t] = by_name["cat"].actual_centroid[0]

            # 在 2.5s 检查底部标题文字区确实渲染出了亮色文字像素
            if t >= 2.0:
                title_band = actual_full[585:705, 320:960]
                title_pixels = int(color_mask(title_band, TITLE_RGB, tolerance=80.0).sum())
                assert title_pixels >= 150, f"t={t:.2f}s 底部原生文字区域像素不足: {title_pixels}"

        # 额外验证 power2.out 缓动特征：在 t=0.80s（40% 时间）橘猫位移应明显超过线性插值
        linear_x_080 = CAT_POS_START[0] + (CAT_POS_END[0] - CAT_POS_START[0]) * (0.8 / (CAT_POS_T1 - CAT_POS_T0))
        expected_x_080 = cat_position_at(0.8)[0]
        assert cat_xs_by_time[0.8] > linear_x_080 + 45.0, (
            f"power2.out 缓动未体现加速前置特征: actual_x={cat_xs_by_time[0.8]:.1f}, "
            f"linear={linear_x_080:.1f}, expected={expected_x_080:.1f}"
        )

        # 生成三列视觉对比报告图
        report_path = save_comparison_sheet(rows, env.artifact_dir / "ae_neko_star_hop_diff.png")

        # 顺带验证一次多帧拼图抓帧
        contact = runner.call("ae_capture_frame", {
            "project_id": project_id,
            "comp_id": comp_id,
            "times_seconds": [0.0, 1.5, 2.5],
            "resolution": "quarter",
        })
        assert contact.get("image_base64"), "多帧拼图抓帧未返回 image_base64"

        # 12. 导出视频（留到 artifact_dir，直接交给 Suite 2 PR 使用！）
        if export_mp4:
            mp4_out = (env.artifact_dir / "neko_star_hop.mp4").resolve()
            export_args: dict = {
                "project_id": project_id,
                "comp_id": comp_id,
                "output_path": str(mp4_out),
            }
            if output_format:
                export_args["output_format"] = output_format
            try:
                exp = runner.call("ae_export_composition", export_args)
            except Exception as error:
                details = getattr(error, "details", None)
                raise AssertionError(f"ae_export_composition 失败: {error} | details={details}") from error
            assert exp.get("exported") is True and mp4_out.is_file() and mp4_out.stat().st_size > 0
            exported_mp4 = mp4_out

        return AeSuiteResult(
            run_id=env.run_id,
            report_path=report_path,
            exported_mp4=exported_mp4,
            comparisons=comparisons,
            tool_calls=len(runner.call_log),
        )
    finally:
        try:
            runner.call("ae_close_project", {"project_id": project_id})
        except Exception:
            pass
