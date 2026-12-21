import cv2
import numpy as np


def mask_observation(mask, x: int, y: int, method: str) -> dict:
    area = int(cv2.countNonZero(mask))
    if area == 0:
        return {"status": "not_detected", "method": method, "area_pixels": 0, "bounds": None, "contours": []}
    left, top, width, height = cv2.boundingRect(mask)
    contours, hierarchy = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    outlines = []
    for index, contour in enumerate(contours):
        if cv2.contourArea(contour) < 2:
            continue
        points = cv2.approxPolyDP(contour, max(0.5, cv2.arcLength(contour, True) * 0.002), True).reshape(-1, 2)
        outlines.append({"points": (points + [x, y]).tolist(), "hole": bool(hierarchy[0][index][3] >= 0)})
    return {"status": "visible", "method": method, "area_pixels": area,
            "bounds": [x + left, y + top, width, height], "contours": outlines}


def _changed_regions(previous: dict, current: dict) -> dict:
    bounds = [item["bounds"] for item in (previous, current) if item.get("bounds")]
    if not bounds:
        return {"gained": None, "lost": None}
    x, y = min(b[0] for b in bounds), min(b[1] for b in bounds)
    width = max(b[0] + b[2] for b in bounds) - x
    height = max(b[1] + b[3] for b in bounds) - y

    def rasterize(item):
        mask = np.zeros((height, width), dtype=np.uint8)
        for hole in (False, True):
            for contour in item.get("contours", []):
                if contour["hole"] == hole:
                    points = np.array(contour["points"], dtype=np.int32) - np.array([x, y], dtype=np.int32)
                    cv2.fillPoly(mask, [points], 0 if hole else 255)
        return mask

    before, after = rasterize(previous), rasterize(current)
    gained = cv2.bitwise_and(after, cv2.bitwise_not(before))
    lost = cv2.bitwise_and(before, cv2.bitwise_not(after))
    return {"gained": mask_observation(gained, x, y, "contour_difference"),
            "lost": mask_observation(lost, x, y, "contour_difference")}


def summarize_visibility(records: list[dict], frame_width: int, frame_height: int) -> dict:
    areas = [row["visibility"]["area_pixels"] for row in records if row.get("visibility", {}).get("area_pixels") is not None]
    maximum = max(areas, default=0)
    previous = None
    for record in records:
        current = record.get("visibility")
        if current is None:
            continue
        area = current.get("area_pixels")
        if area is None:
            current.update(area_ratio=None, frame_fraction=None, change="unknown", expanded_sides=[], contracted_sides=[])
            previous = None
            continue
        current["area_ratio"] = round(area / maximum, 5) if maximum else 0
        current["frame_fraction"] = round(area / (frame_width * frame_height), 6)
        current.update(change="initial" if previous is None else "stable", expanded_sides=[], contracted_sides=[], boundary_delta=None)
        if previous is not None:
            old_area = previous["area_pixels"]
            delta = area - old_area
            current["area_delta_pixels"] = delta
            current["changed_regions"] = _changed_regions(previous, current)
            current["change"] = "appeared" if area and not old_area else "not_detected" if not area else "growing" if delta > max(3, old_area * .02) else "shrinking" if delta < -max(3, old_area * .02) else "stable"
            if current["bounds"] and previous["bounds"]:
                x, y, w, h = current["bounds"]
                ox, oy, ow, oh = previous["bounds"]
                edges = {"left": x - ox, "top": y - oy, "right": x + w - ox - ow, "bottom": y + h - oy - oh}
                current["boundary_delta"] = edges
                if current["change"] in {"growing", "shrinking"}:
                    for side, movement in edges.items():
                        outward = movement if side in {"right", "bottom"} else -movement
                        if outward > 1:
                            current["expanded_sides"].append(side)
                        elif outward < -1:
                            current["contracted_sides"].append(side)
        previous = current
    return {"reference_area_pixels": maximum, "ratio_reference": "max_observed_area", "direction_reference": "image_axes"}
