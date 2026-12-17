def polygon_center(vertices: list[list[float]] | list[tuple[float, float]]) -> tuple[float, float]:
    """按有向面积计算质心，退化时取顶点均值。"""
    if not vertices:
        return 0.0, 0.0

    scale = max(1.0, max(abs(coordinate) for point in vertices for coordinate in point))
    origin_x, origin_y = (coordinate / scale for coordinate in vertices[0])
    points = [(x / scale - origin_x, y / scale - origin_y) for x, y in vertices]
    twice_area = moment_x = moment_y = 0.0
    previous_x, previous_y = points[-1]
    for x, y in points:
        cross = previous_x * y - x * previous_y
        twice_area += cross
        moment_x += (previous_x + x) * cross
        moment_y += (previous_y + y) * cross
        previous_x, previous_y = x, y

    xs, ys = zip(*points)
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    if abs(twice_area) > 1e-12 * (right - left) * (bottom - top):
        x, y = moment_x / (3 * twice_area), moment_y / (3 * twice_area)
        if left <= x <= right and top <= y <= bottom:
            return (origin_x + x) * scale, (origin_y + y) * scale
    return (sum(xs) / len(xs) + origin_x) * scale, (sum(ys) / len(ys) + origin_y) * scale
