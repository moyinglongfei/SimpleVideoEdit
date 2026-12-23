"""命令行运行入口：`python -m tests.e2e [--suite all|ae|pr|offline] [--keep] [--skip-export]`。"""

from __future__ import annotations

import argparse
from pathlib import Path

from .harness import isolated_e2e_env
from .neko_spec import (
    AE_CHECK_TIMES,
    CAT_RGB,
    MOON_RGB,
    PAW_PAD_RGB,
    RIBBON_RGB,
    generate_chiptune_beat_wav,
    generate_paw_badge_png,
    render_neko_reference_frame,
    render_pr_theater_reference_frame,
)
from .test_ae_motion import run_ae_motion_suite
from .test_pr_edit import run_pr_edit_suite
from .visual import compare_frame, save_comparison_sheet


def run_offline_self_check(*, keep_files: bool = False) -> Path:
    """不启动 Adobe 软件，离线验证参考渲染器、素材生成器、视觉对比引擎与隔离夹具。"""
    import numpy as np
    from PIL import Image

    with isolated_e2e_env(prefix="offline-check", keep_files=keep_files) as env:
        badge_path = generate_paw_badge_png(env.artifact_dir / "paw_badge.png")
        wav_path = generate_chiptune_beat_wav(env.artifact_dir / "neko_120bpm.wav")
        assert badge_path.is_file() and wav_path.is_file() and wav_path.stat().st_size > 10000

        badge_rgb = np.asarray(Image.open(badge_path).convert("RGB"), dtype=np.uint8)
        rows = []
        for t in AE_CHECK_TIMES:
            ref = render_neko_reference_frame(t, include_title=True)
            metrics = compare_frame(
                f"REF t={t:.2f}s",
                ref,
                ref,
                tracked_colors=(("cat", CAT_RGB, 45.0), ("ribbon", RIBBON_RGB, 45.0), ("moon", MOON_RGB, 45.0)),
            )
            assert metrics.ssim > 0.999 and metrics.mae == 0.0
            rows.append((metrics, ref, ref))

        pr_ref = render_pr_theater_reference_frame(1.5, badge_rgb=badge_rgb)
        pr_metrics = compare_frame(
            "PR REF t=1.50s",
            pr_ref,
            pr_ref,
            tracked_colors=(("cat", CAT_RGB, 45.0), ("paw_pad", PAW_PAD_RGB, 45.0)),
        )
        assert pr_metrics.ssim > 0.999
        rows.append((pr_metrics, pr_ref, pr_ref))

        sheet = save_comparison_sheet(rows, env.artifact_dir / "offline_neko_preview.png")
        print(f"[OFFLINE] PASS -> preview sheet: {sheet}")
        return sheet


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="SimpleVideoEdit AE/PR 可爱小动画 E2E 视觉回归测试")
    parser.add_argument("--suite", choices=("all", "ae", "pr", "offline"), default="all",
                        help="选择运行的测试套件：all（AE->PR 联动）、ae、pr、offline（离线自检与参考预览）。")
    parser.add_argument("--keep", action="store_true", help="保留 projects/_e2e_* 里的临时工程文件供人工打开检查。")
    parser.add_argument("--skip-export", action="store_true", help="Suite 1 跳过 AE MP4 导出（Suite 2 将使用程序化回退视频）。")
    parser.add_argument("--output-format", default=None, help="指定 AE 导出格式，例如 'AfterCodecs .mp4'。")
    args = parser.parse_args(argv)

    if args.suite == "offline":
        run_offline_self_check(keep_files=args.keep)
        return

    with isolated_e2e_env(prefix=f"neko-{args.suite}", keep_files=args.keep) as env:
        ae_mp4: Path | None = None
        if args.suite in ("all", "ae"):
            ae_res = run_ae_motion_suite(env, export_mp4=not args.skip_export, output_format=args.output_format)
            ae_mp4 = ae_res.exported_mp4
            print(f"[Suite 1 AE] PASS ({ae_res.tool_calls} tool calls) -> diff sheet: {ae_res.report_path}")
            for c in ae_res.comparisons:
                print(f"  {c.label}: SSIM={c.ssim:.3f}, MAE={c.mae:.1f}")
        if args.suite in ("all", "pr"):
            pr_res = run_pr_edit_suite(env, video_path=ae_mp4)
            print(f"[Suite 2 PR] PASS ({pr_res.tool_calls} tool calls, bpm={pr_res.detected_bpm}) -> diff sheet: {pr_res.report_path}")
            for c in pr_res.comparisons:
                print(f"  {c.label}: SSIM={c.ssim:.3f}, MAE={c.mae:.1f}")


if __name__ == "__main__":
    main()
