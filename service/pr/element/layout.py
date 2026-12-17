from dataclasses import dataclass

from exceptions import PremiereError
from model.layout import LayoutReference
from service.script import read_script_item_layout


@dataclass(frozen=True)
class LayoutRectangle:
    layout_id: str
    canvas_width: int
    canvas_height: int
    left: float
    top: float
    right: float
    bottom: float

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def center(self) -> dict[str, float]:
        return {"x": (self.left + self.right) / (2 * self.canvas_width),
                "y": (self.top + self.bottom) / (2 * self.canvas_height)}

    def placement(self) -> dict:
        return {"layout_id": self.layout_id, "canvas_width": self.canvas_width, "canvas_height": self.canvas_height,
                "width": self.width, "height": self.height, "center": self.center}


def layout_rectangle(reference: LayoutReference, project_id: str, sequence_id: str) -> LayoutRectangle:
    """把脚本条目的矩形区域换算成 PR 序列使用的像素宽高与归一化中心。"""
    scene = read_script_item_layout(reference)["scene_layout"]
    if scene is None:
        raise PremiereError("scene_layout_not_found", 404, "此脚本条目尚未设置画面布局。")
    if scene["project_id"] != project_id or scene["sequence_id"] != sequence_id:
        raise PremiereError("layout_sequence_mismatch", 409, "布局画布与目标 PR 序列不一致，请切换到布局所属序列。")

    region = next((region for region in scene["layouts"] if region["layout_id"] == reference.layout_id), None)
    if region is None:
        raise PremiereError("scene_region_not_found", 404, "该脚本条目没有指定的 layout_id。")
    points = [tuple(point) for point in region["vertices"]]
    xs, ys = set(x for x, _ in points), set(y for _, y in points)
    if (len(points) != 4 or len(set(points)) != 4 or len(xs) != 2 or len(ys) != 2
            or any((x == previous_x) == (y == previous_y)
                   for (x, y), (previous_x, previous_y) in zip(points, points[-1:] + points[:-1]))):
        raise PremiereError("layout_rectangle_required", 422, "PR 布局放置需要四个沿边界排列、边与画布平行的矩形顶点。")
    left, right = sorted(xs)
    top, bottom = sorted(ys)
    width, height = scene["width"], scene["height"]
    if not (width and height and 0 <= left < right <= width and 0 <= top < bottom <= height):
        raise PremiereError("layout_rectangle_outside_canvas", 422, "矩形必须完整位于有效的序列画布内。")
    return LayoutRectangle(reference.layout_id, width, height, left, top, right, bottom)
