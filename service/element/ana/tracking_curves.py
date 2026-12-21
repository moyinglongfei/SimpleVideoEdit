import numpy as np


def _segment(times, values):
    duration = times[-1] - times[0]
    normalized = (times - times[0]) / duration
    delta = values[-1] - values[0]
    samples = np.linspace(0, 1, 257)
    grid = (0.10, 0.20, 1 / 3, 0.50, 2 / 3, 0.80, 0.90)
    best = None
    for x1 in grid:
        for x2 in grid:
            if x2 < x1:
                continue
            x = 3 * (1 - samples) ** 2 * samples * x1 + 3 * (1 - samples) * samples ** 2 * x2 + samples ** 3
            u = np.interp(normalized, x, samples)
            basis = np.column_stack((3 * (1 - u) ** 2 * u, 3 * (1 - u) * u ** 2))
            if np.dot(delta, delta) > 1e-12 and len(times) > 2:
                progress = (values - values[0]) @ delta / np.dot(delta, delta)
                y1, y2 = np.clip(np.linalg.lstsq(basis, progress - u ** 3, rcond=None)[0], 0, 1)
            else:
                y1, y2 = x1, x2
            predicted = values[0] + (basis @ [y1, y2] + u ** 3)[:, None] * delta
            errors = np.linalg.norm(values - predicted, axis=1)
            score = float(np.mean(errors ** 2))
            if best is None or score < best[0]:
                best = score, errors, {key: round(float(value), 6) for key, value in zip(("x1", "y1", "x2", "y2"), (x1, y1, x2, y2))}
    return best[1], best[2]


def _fit_track(times, frames, values, property_name: str, tolerance: float, scalar: bool = False) -> dict:
    def keyframe(index):
        value = values[index].tolist()
        return {"time_seconds": round(float(times[index]), 6), "value": value[0] if scalar else value}

    if len(values) == 1 or np.max(np.linalg.norm(values - values[0], axis=1)) <= tolerance:
        error = float(np.max(np.linalg.norm(values - values[0], axis=1)))
        keys = [keyframe(0)]
    else:
        keys = []
        error = 0.0

        pending = [(0, len(values) - 1)]
        while pending:
            left, right = pending.pop()
            errors, curve = _segment(times[left:right + 1], values[left:right + 1])
            maximum = float(np.max(errors))
            candidates = [index for index in range(left + 1, right)
                          if frames[index] - frames[left] >= 3 and frames[right] - frames[index] >= 3]
            if maximum > tolerance and candidates and len(keys) + len(pending) < 498:
                split = max(candidates, key=lambda index: errors[index - left])
                pending.extend(((split, right), (left, split)))
            else:
                error = max(error, maximum)
                keys.append({**keyframe(left), "curve": curve})

        keys.append(keyframe(len(values) - 1))
    return {"property_path": ["ADBE Transform Group", property_name], "keyframes": keys,
            "max_error": round(error, 3), "tolerance": tolerance, "within_tolerance": error <= tolerance}


def fit_animation(records: list[dict], anchor_frame: int, fps: float | None) -> dict:
    tracked = [record for record in records if record["tracked"]]
    anchor = next(record for record in tracked if record["frame"] == anchor_frame)
    frames = np.array([record["frame"] for record in tracked])
    timestamps = [record["time_seconds"] for record in tracked]
    if all(time is not None for time in timestamps) and all(b > a for a, b in zip(timestamps, timestamps[1:])):
        origin = timestamps[0]
        times = np.array(timestamps, dtype=float) - origin
    elif fps:
        origin = float(frames[0]) / fps
        times = (frames - frames[0]) / fps
    else:
        return {"error": "video_frame_timestamps_unavailable", "tracks": []}
    positions = np.array([record["position"] for record in tracked], dtype=float)
    scales = np.array([[record["width"] / anchor["width"] * 100, record["height"] / anchor["height"] * 100]
                       for record in tracked])
    rotations = np.array([[record["rotation_degrees"] - anchor["rotation_degrees"]] for record in tracked])
    return {"time_origin_seconds": round(float(origin), 6), "anchor_frame": anchor_frame,
            "reference_size": [anchor["width"], anchor["height"]], "reference_rotation_degrees": anchor["rotation_degrees"],
            "position_unit": "source_pixels", "scale_unit": "percent_of_anchor_size", "rotation_unit": "degrees_relative_to_anchor",
            "tracks": [_fit_track(times, frames, positions, "ADBE Position", 3.0),
                       _fit_track(times, frames, scales, "ADBE Scale", 1.5),
                       _fit_track(times, frames, rotations, "ADBE Rotate Z", 1.0, scalar=True)]}
