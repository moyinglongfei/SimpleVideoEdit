from math import atan2, degrees, hypot, isfinite, log
from pathlib import Path

import cv2
import numpy as np

from exceptions import PremiereError
from model.pr_element import TrackVideoArgs
from .tracking_visibility import mask_observation, summarize_visibility


def _angle_near(angle: float, previous: float) -> float:
    return previous + (angle - previous + 180) % 360 - 180


def _rect_pose(rect, previous_angle: float) -> tuple:
    (x, y), (width, height), angle = rect
    candidates = [(width, height, angle), (height, width, angle + 90),
                  (width, height, angle + 180), (height, width, angle + 270)]
    width, height, angle = min(candidates, key=lambda item: abs(_angle_near(item[2], previous_angle) - previous_angle))
    return x, y, width, height, _angle_near(angle, previous_angle)


def _color_pose(lab, color, previous: tuple, gap: int = 1, observe: bool = False):
    lower = np.maximum(color - 18, 0).astype(np.uint8)
    upper = np.minimum(color + 18, 255).astype(np.uint8)
    mask = cv2.inRange(lab, lower, upper)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    px, py, pw, ph, angle = previous
    extent = max(pw, ph, 1)
    candidates = []
    for contour in contours:
        if cv2.contourArea(contour) < 4:
            continue
        pose = _rect_pose(cv2.minAreaRect(contour), angle)
        x, y, w, h, _ = pose
        ratio = w * h / (pw * ph)
        distance = hypot(x - px, y - py) / extent
        if 0.30 <= ratio <= 3.0 and distance <= min(2.5 * gap, 10):
            score = distance + abs(log(ratio)) + abs(log((w / h) / (pw / ph))) * 0.4
            candidates.append((score, pose, contour))
    if not candidates:
        return (None, {"status": "unknown", "area_pixels": None}) if observe else None
    _, pose, contour = min(candidates, key=lambda candidate: candidate[0])
    if not observe:
        return pose
    x, y, w, h = cv2.boundingRect(contour)
    component = np.zeros((h, w), dtype=np.uint8)
    cv2.drawContours(component, [(contour - [x, y]).astype(np.int32)], -1, 255, cv2.FILLED)
    return pose, mask_observation(cv2.bitwise_and(component, mask[y:y+h, x:x+w]), x, y, "color_component")


def _initial_color(frame, region, initial: tuple):
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    x, y, w, h = region.x, region.y, region.width, region.height
    interior = lab[y + h // 4:y + h - h // 4, x + w // 4:x + w - w // 4]
    color = np.median(interior.reshape(-1, 3), axis=0)
    if np.mean(np.max(np.abs(interior.astype(float) - color), axis=2) <= 18) < 0.80:
        return None, None
    pose = _color_pose(lab, color, initial)
    if pose is None:
        return None, None
    cx, cy, width, height, _ = pose
    if not (x <= cx <= x + w and y <= cy <= y + h and 0.45 <= width * height / (w * h) <= 1.5):
        return None, None
    return color, pose


def _hue_mask(frame, hue: int):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    distance = np.abs(hsv[:, :, 0].astype(np.int16) - hue)
    return ((np.minimum(distance, 180 - distance) <= 10) & (hsv[:, :, 1] >= 85) & (hsv[:, :, 2] >= 45)).astype(np.uint8) * 255


def _checker_reference(frame, region):
    x, y, w, h = region.x, region.y, region.width, region.height
    crop = frame[y:y+h, x:x+w]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    saturated = (hsv[:, :, 1] >= 85) & (hsv[:, :, 2] >= 45)
    if not saturated.any():
        raise PremiereError("video_tracking_checker_invalid", 422, "标记的网格区域缺少可识别的彩色格子。")
    hue = int(np.argmax(np.bincount(hsv[:, :, 0][saturated], minlength=180)))
    mask = cv2.erode(_hue_mask(crop, hue), np.ones((3, 3), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
    cells = [(int(cx), int(cy), int(cw), int(ch)) for cx, cy, cw, ch, area in stats[1:]
             if area >= 9 and min(cw, ch) >= 3 and 0.3 <= cw / ch <= 3]
    if len(cells) < 2:
        raise PremiereError("video_tracking_checker_invalid", 422, "请标记清晰可见的至少两个彩色棋盘格方块。")
    step_x = max(3, round(float(np.median([cell[2] for cell in cells]))) + 2)
    step_y = max(3, round(float(np.median([cell[3] for cell in cells]))) + 2)
    cells = [cell for cell in cells if cell[2] <= 1.8 * step_x and cell[3] <= 1.8 * step_y]
    if len(cells) < 2:
        raise PremiereError("video_tracking_checker_invalid", 422, "目标区域无法分离出重复的棋盘格单元。")
    return hue, cells, step_x, step_y


def _checker_observation(frame, region, reference, observe=False):
    hue, cells, sx, sy = reference
    x, y, w, h = region.x, region.y, region.width, region.height
    crop = frame[y:y+h, x:x+w]
    blue = _hue_mask(crop, hue) > 0
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    light = (hsv[:, :, 1] < 45) & (hsv[:, :, 2] > 200)
    visible = []
    for cx, cy, cw, ch in cells:
        if np.mean(blue[cy:cy+ch, cx:cx+cw]) <= 0.45:
            continue
        neighbors = []
        for dx, dy in ((sx, 0), (-sx, 0), (0, sy), (0, -sy)):
            nx, ny = cx + dx, cy + dy
            if 0 <= nx <= w - cw and 0 <= ny <= h - ch:
                neighbors.append(np.mean(light[ny:ny+ch, nx:nx+cw]))
        if not neighbors or max(neighbors) > 0.35:
            visible.append((cx, cy, cw, ch))
    bounds = None
    if visible:
        left, top = min(cell[0] for cell in visible), min(cell[1] for cell in visible)
        right = max(cell[0] + cell[2] for cell in visible)
        bottom = max(cell[1] + cell[3] for cell in visible)
        bounds = [x + left, y + top, right - left, bottom - top]
    result = {"visible_cells": len(visible), "reference_cells": len(cells),
              "visible_ratio": round(len(visible) / len(cells), 4), "visible_bounds": bounds}
    if observe:
        sampled = np.zeros((h, w), dtype=np.uint8)
        for cx, cy, cw, ch in visible:
            sampled[cy:cy+ch, cx:cx+cw] = blue[cy:cy+ch, cx:cx+cw].astype(np.uint8) * 255
        result["visibility"] = mask_observation(sampled, x, y, "checker_cells")
    return result


def _color_mask(frame, color, color_template):
    if color is not None:
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        return cv2.inRange(lab, np.maximum(color-18, 0).astype(np.uint8), np.minimum(color+18, 255).astype(np.uint8))
    return _hue_mask(frame, color_template[0]) if color_template is not None else None


def _fixed_visibility(frame, region, color, color_template, previous):
    x, y, w, h = region.x, region.y, region.width, region.height
    mask = _color_mask(frame[y:y+h, x:x+w], color, color_template)
    if mask is None:
        return None, {"status": "unavailable", "area_pixels": None}
    points = cv2.findNonZero(mask)
    observation = mask_observation(mask, x, y, "fixed_color_region")
    if points is None or len(points) < 4:
        return None, observation
    pose = _rect_pose(cv2.minAreaRect((points + [x, y]).astype(np.float32)), previous[4])
    return pose if pose[2] > 0 and pose[3] > 0 else None, observation


def _template_visibility(frame, color_template, pose):
    if pose is None:
        return {"status": "unknown", "area_pixels": None}
    x, y, w, h, angle = pose
    points = cv2.boxPoints(((x, y), (w, h), angle))
    left, top = np.maximum(np.floor(points.min(axis=0)).astype(int), 0)
    right, bottom = np.minimum(np.ceil(points.max(axis=0)).astype(int) + 1, [frame.shape[1], frame.shape[0]])
    if right <= left or bottom <= top:
        return {"status": "unknown", "area_pixels": None}
    mask = _hue_mask(frame[top:bottom, left:right], color_template[0])
    window = np.zeros(mask.shape, dtype=np.uint8)
    cv2.fillConvexPoly(window, np.rint(points - [left, top]).astype(np.int32), 255)
    return mask_observation(cv2.bitwise_and(mask, window), int(left), int(top), "color_template_region")


def _initial_color_template(frame, region):
    x, y, w, h = region.x, region.y, region.width, region.height
    hsv = cv2.cvtColor(frame[y:y+h, x:x+w], cv2.COLOR_BGR2HSV)
    saturation = (hsv[:, :, 1] >= 85) & (hsv[:, :, 2] >= 45)
    if np.mean(saturation) < 0.12:
        return None
    hue = int(np.argmax(np.bincount(hsv[:, :, 0][saturation], minlength=180)))
    mask = _hue_mask(frame[y:y+h, x:x+w], hue)
    if np.count_nonzero(mask) / np.count_nonzero(saturation) < 0.6:
        return None
    points = cv2.findNonZero(mask)
    if points is None:
        return None
    left, top, width, height = cv2.boundingRect(points)
    if width < 6 or height < 6:
        return None
    template = mask[top:top+height, left:left+width]
    if not 0.10 <= np.mean(template > 0) <= 0.85:
        return None
    factor = min(1.0, 960 / frame.shape[1])
    template = cv2.resize(template, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)
    return hue, template, factor, (x + left + width / 2, y + top + height / 2, width, height, 0.0)


def _track_color_template(frame, tracking, previous, gap=1):
    hue, template, factor, initial = tracking
    mask = cv2.resize(_hue_mask(frame, hue), None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)
    h, w = template.shape
    scale = previous[2] / initial[2]
    angle = previous[4]
    radius = max(previous[2], previous[3]) * min(2.0 * gap, 5.0)
    best = None
    for candidate_scale in (scale, scale * 0.9, scale * 1.1):
        for candidate_angle in (angle, angle - 5, angle + 5):
            rad = np.deg2rad(candidate_angle)
            tw = max(1, int(np.ceil(candidate_scale * (w * abs(np.cos(rad)) + h * abs(np.sin(rad))))))
            th = max(1, int(np.ceil(candidate_scale * (h * abs(np.cos(rad)) + w * abs(np.sin(rad))))))
            if min(tw, th) < 3 or tw > mask.shape[1] or th > mask.shape[0]:
                continue
            matrix = cv2.getRotationMatrix2D((w / 2, h / 2), -candidate_angle, candidate_scale)
            matrix[:, 2] += [tw / 2 - w / 2, th / 2 - h / 2]
            transformed = cv2.warpAffine(template, matrix, (tw, th))
            if np.std(transformed) < 1:
                continue
            scores = cv2.matchTemplate(mask, transformed, cv2.TM_CCOEFF_NORMED)
            px, py = previous[0] * factor - tw / 2, previous[1] * factor - th / 2
            x0, y0 = max(0, int(px - radius * factor)), max(0, int(py - radius * factor))
            x1, y1 = min(scores.shape[1], int(px + radius * factor) + 1), min(scores.shape[0], int(py + radius * factor) + 1)
            if x0 >= x1 or y0 >= y1:
                continue
            local = scores[y0:y1, x0:x1]
            yy, xx = np.ogrid[y0:y1, x0:x1]
            distance = np.hypot(xx - px, yy - py) / max(radius * factor, 1)
            adjusted = local - 0.12 * distance
            _, score, _, location = cv2.minMaxLoc(adjusted.astype(np.float32))
            similarity = float(local[location[1], location[0]])
            if similarity >= 0.60 and (best is None or score > best[0]):
                best = score, ((location[0] + x0 + tw / 2) / factor, (location[1] + y0 + th / 2) / factor,
                               initial[2] * candidate_scale, initial[3] * candidate_scale, candidate_angle)
    return best[1] if best is not None else None


def _feature_points(gray, corners):
    mask = np.zeros(gray.shape, dtype=np.uint8)
    cv2.fillConvexPoly(mask, np.rint(corners).astype(np.int32), 255)
    return cv2.goodFeaturesToTrack(gray, maxCorners=100, qualityLevel=0.01, minDistance=3, mask=mask)


def _track_corners(previous_gray, gray, corners):
    points = _feature_points(previous_gray, corners)
    if points is None or len(points) < 4:
        return None
    next_points, status, _ = cv2.calcOpticalFlowPyrLK(previous_gray, gray, points, None)
    if next_points is None or status is None:
        return None
    back_points, back_status, _ = cv2.calcOpticalFlowPyrLK(gray, previous_gray, next_points, None)
    if back_points is None or back_status is None:
        return None
    good = (status.ravel() == 1) & (back_status.ravel() == 1)
    good &= np.linalg.norm(points.reshape(-1, 2) - back_points.reshape(-1, 2), axis=1) <= 1.5
    if np.count_nonzero(good) < 4:
        return None
    matrix, inliers = cv2.estimateAffine2D(points[good], next_points[good], method=cv2.RANSAC, ransacReprojThreshold=2.0)
    if matrix is None or inliers is None or np.count_nonzero(inliers) < 4 or np.mean(inliers) < 0.6:
        return None
    if not np.isfinite(matrix).all() or np.linalg.det(matrix[:, :2]) <= 0:
        return None
    transformed = cv2.transform(corners[None, :, :], matrix)[0]
    old_area = abs(cv2.contourArea(corners))
    new_area = abs(cv2.contourArea(transformed))
    if not 0.35 <= new_area / max(old_area, 1) <= 3.0:
        return None
    return transformed


def _corner_pose(corners, previous_angle: float) -> tuple:
    center = corners.mean(axis=0)
    horizontal = corners[1] - corners[0]
    vertical = corners[3] - corners[0]
    angle = _angle_near(degrees(atan2(float(horizontal[1]), float(horizontal[0]))), previous_angle)
    return float(center[0]), float(center[1]), float(np.linalg.norm(horizontal)), float(np.linalg.norm(vertical)), angle


def _record(frame: int, time: float | None, pose: tuple | None) -> dict:
    return {"frame": frame, "time_seconds": round(time, 6) if time is not None else None, "tracked": pose is not None,
            "position": [round(float(pose[0]), 3), round(float(pose[1]), 3)] if pose else None,
            "width": round(float(pose[2]), 3) if pose else None, "height": round(float(pose[3]), 3) if pose else None,
            "rotation_degrees": round(float(pose[4]), 3) if pose else None}


def _frame_time(capture, index: int, fps):
    timestamp = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000
    if not isfinite(timestamp) or timestamp < 0 or (index > 0 and timestamp == 0):
        return index / fps if fps else None
    return timestamp


def _forward_frames(capture, anchor: int, end: int | None, fps):
    index = anchor + 1
    while end is None or index < end:
        ok, frame = capture.read()
        if not ok:
            break
        yield index, frame, _frame_time(capture, index, fps)
        index += 1


def _backward_frames(capture, anchor: int, fps):
    end = anchor
    while end > 0:
        start = max(0, end - 12)
        if not capture.set(cv2.CAP_PROP_POS_FRAMES, start):
            raise PremiereError("video_tracking_seek_failed", 422, "OpenCV 无法向前定位视频帧。")
        block = []
        for index in range(start, end):
            ok, frame = capture.read()
            if not ok:
                raise PremiereError("video_tracking_seek_failed", 422, "OpenCV 无法读取向前追踪的帧。")
            block.append((index, frame, _frame_time(capture, index, fps)))
        yield from reversed(block)
        end = start


def _trace(frames, anchor_frame, initial, color, color_template, corners, args, checker=None):
    previous = initial
    previous_gray = cv2.cvtColor(anchor_frame, cv2.COLOR_BGR2GRAY)
    last_tracked = args.start_frame
    missing = 0
    records = []
    for index, frame, timestamp in frames:
        if frame.shape != anchor_frame.shape:
            raise PremiereError("video_tracking_size_changed", 422, "视频帧尺寸发生变化，无法继续使用原始像素坐标。")
        visibility = None
        if checker is not None:
            visibility = _checker_observation(frame, args.region, checker, args.analyze_visibility)
            pose = initial if visibility["visible_cells"] else None
        elif args.visibility_region is not None and (color is not None or color_template is not None):
            pose, observed = _fixed_visibility(frame, args.visibility_region, color, color_template, previous)
            visibility = {"visibility": observed}
        elif color is not None:
            matched = _color_pose(cv2.cvtColor(frame, cv2.COLOR_BGR2LAB), color, previous, abs(index - last_tracked), args.analyze_visibility)
            if args.analyze_visibility:
                pose, observed = matched
                visibility = {"visibility": observed}
            else:
                pose = matched
        elif color_template is not None:
            pose = _track_color_template(frame, color_template, previous, abs(index - last_tracked))
            if args.analyze_visibility:
                visibility = {"visibility": _template_visibility(frame, color_template, pose)}
        else:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            updated = _track_corners(previous_gray, gray, corners)
            pose = None if updated is None else _corner_pose(updated, previous[4])
            if pose is not None:
                corners, previous_gray = updated, gray
            if args.analyze_visibility:
                visibility = {"visibility": {"status": "unavailable", "area_pixels": None}}
        if pose is None:
            missing += 1
        else:
            previous, last_tracked, missing = pose, index, 0
        record = _record(index, timestamp, pose)
        if visibility is not None:
            record.update(visibility)
        records.append(record)
        if args.bidirectional and missing > args.max_missing_frames:
            break
    boundary = None
    if args.bidirectional:
        while records and not records[-1]["tracked"]:
            boundary = records.pop()
    return records, boundary


def track_frames(path: Path, args: TrackVideoArgs) -> dict:
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        capture.release()
        raise PremiereError("video_tracking_open_failed", 422, "OpenCV 无法打开指定视频。")
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        fps = fps if isfinite(fps) and fps > 0 else None
        for index in range(args.start_frame + 1):
            ok, frame = capture.read()
            if not ok:
                raise PremiereError("video_frame_range_invalid", 422, "锚点帧超出可解码的视频帧。", details={"frame_count": index})
        anchor_time = _frame_time(capture, args.start_frame, fps)
        height, width = frame.shape[:2]
        region = args.region
        x, y, w, h = region.x, region.y, region.width, region.height
        if x + w > width or y + h > height:
            raise PremiereError("video_tracking_region_invalid", 422, "目标区域超出初始帧范围。")
        if args.visibility_region is not None:
            visible = args.visibility_region
            if (visible.x + visible.width > width or visible.y + visible.height > height
                    or not (visible.x <= x and visible.y <= y and visible.x + visible.width >= x + w and visible.y + visible.height >= y + h)):
                raise PremiereError("video_tracking_region_invalid", 422, "可见性分析范围必须覆盖锚点区域并位于视频画面内。")
        initial = (x + w / 2, y + h / 2, w, h, 0.0)
        checker = _checker_reference(frame, region) if args.tracking_method == "checker_grid" else None
        color, pose = (None, None) if checker is not None else _initial_color(frame, region, initial)
        color_template = None if color is not None or checker is not None else _initial_color_template(frame, region)
        if color_template is not None:
            pose = color_template[3]
        initial = pose if pose is not None else initial
        anchor_visibility = None
        if args.analyze_visibility and checker is None:
            if args.visibility_region is not None and (color is not None or color_template is not None):
                fixed_pose, anchor_visibility = _fixed_visibility(frame, args.visibility_region, color, color_template, initial)
                initial = fixed_pose if fixed_pose is not None else initial
            elif color is not None:
                _, anchor_visibility = _color_pose(cv2.cvtColor(frame, cv2.COLOR_BGR2LAB), color, initial, observe=True)
            elif color_template is not None:
                anchor_visibility = _template_visibility(frame, color_template, initial)
            else:
                anchor_visibility = {"status": "unavailable", "area_pixels": None}
        corners = np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], dtype=np.float32)
        forward, after_boundary = _trace(_forward_frames(capture, args.start_frame, args.end_frame, fps), frame, initial, color, color_template, corners, args, checker)
        if not args.bidirectional and args.end_frame is not None and len(forward) != args.end_frame - args.start_frame - 1:
            raise PremiereError("video_frame_range_invalid", 422, "指定帧范围超出可解码的视频帧。")
        backward, before_boundary = _trace(_backward_frames(capture, args.start_frame, fps), frame, initial, color, color_template, corners, args, checker) if args.bidirectional else ([], None)
        anchor_record = _record(args.start_frame, anchor_time, initial)
        if checker is not None:
            anchor_record.update(_checker_observation(frame, region, checker, args.analyze_visibility))
        elif anchor_visibility is not None:
            anchor_record["visibility"] = anchor_visibility
        records = list(reversed(backward)) + [anchor_record] + forward
        result = {"source_path": str(path), "width": width, "height": height, "fps": fps,
                  "anchor_frame": args.start_frame, "start_frame": records[0]["frame"], "end_frame": records[-1]["frame"] + 1,
                  "method": "checker_grid" if checker is not None else "color_contour" if color is not None else "color_template" if color_template is not None else "optical_flow",
                  "coordinate_system": "source_pixels_top_left", "rotation_unit": "degrees_clockwise",
                  "tracked_count": sum(record["tracked"] for record in records), "frames": records}
        if args.fit_curves:
            from .tracking_curves import fit_animation
            result["ae_animation"] = fit_animation(records, args.start_frame, fps)
        if args.analyze_visibility:
            samples = ([before_boundary] if before_boundary is not None else []) + records + ([after_boundary] if after_boundary is not None else [])
            result["visibility_analysis"] = summarize_visibility(samples, width, height)
            result["visibility_analysis"]["boundary_frames"] = {"before": before_boundary, "after": after_boundary}
        return result
    except cv2.error as error:
        raise PremiereError("video_tracking_failed", 422, "OpenCV 无法处理指定视频帧。") from error
    finally:
        capture.release()
