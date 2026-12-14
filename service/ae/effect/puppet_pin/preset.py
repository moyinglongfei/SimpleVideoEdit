from math import hypot
from pathlib import Path
from struct import error as StructError, iter_unpack, pack_into, unpack_from

from ...project.crud import _error


_TEMPLATE_WIDTH = 1920
_TEMPLATE_HEIGHT = 1080
_PIN = b"ADBE FreePin3 PosPin "
_MESH_SIGNATURE = bytes.fromhex("ad0beb0a0000000120")


def _chunk(data: bytearray, name: bytes, start: int, end: int, size: int) -> int:
    offset = data.index(name, start, end)
    if unpack_from(">I", data, offset + 4)[0] != size or offset + 8 + size > end:
        raise ValueError("Unexpected FFX chunk size")
    return offset + 8


def _retarget_mesh(
    data: bytearray, size: tuple[int, int], positions: list[tuple[float, float]],
    bounds: tuple[float, float, float, float],
) -> None:
    from scipy.spatial import Delaunay, QhullError

    width, height = size
    if data[:4] != b"RIFX" or data[8:12] != b"FaFX" or data.count(b"fpms") != 1:
        raise ValueError("Unsupported Puppet preset")
    mesh = data.index(b"fpms") + 8
    mesh_end = mesh + unpack_from(">I", data, mesh - 4)[0]
    if mesh_end > len(data) or unpack_from(">ff", data, mesh + 10) != (_TEMPLATE_HEIGHT, _TEMPLATE_WIDTH):
        raise ValueError("Unknown Puppet mesh coordinate system")
    vertex_header = data.index(_MESH_SIGNATURE, mesh, mesh + 128)
    count = unpack_from(">I", data, vertex_header + len(_MESH_SIGNATURE))[0]
    vertex_data = vertex_header + len(_MESH_SIGNATURE) + 4
    triangles = vertex_data + count * 16
    triangle_count = unpack_from(">I", data, triangles)[0]
    if not 3 <= count <= 1000 or triangles + 4 + triangle_count * 12 + 1 != mesh_end:
        raise ValueError("Unexpected Puppet mesh layout")
    original_vertices = list(iter_unpack(">dd", data[vertex_data:triangles]))
    left, right = min(x for x, _ in original_vertices), max(x for x, _ in original_vertices)
    top, bottom = min(y for _, y in original_vertices), max(y for _, y in original_vertices)
    if not (left < right and top < bottom):
        raise ValueError("Empty Puppet template bounds")
    target_left, target_top, target_right, target_bottom = bounds
    scale_x = (target_right - target_left) / (right - left)
    scale_y = (target_bottom - target_top) / (bottom - top)
    vertices = [
        (target_left + (x - left) * scale_x, target_top + (y - top) * scale_y)
        for x, y in original_vertices
    ]

    atom = _PIN + b"Atom\x00"
    pin = data.index(atom, mesh_end)
    if data.count(atom) != len(positions):
        raise ValueError("Incorrect Puppet pin count")
    bindings = {}
    for x, y in positions:
        index_field = data.index(_PIN + b"Vtx Index", pin, pin + 450)
        index_data = _chunk(data, b"cdat", index_field, index_field + 275, 40)
        (index_value,) = unpack_from(">d", data, index_data)
        index = int(index_value)
        position_field = data.index(_PIN + b"Position", pin, pin + 1300)
        key = _chunk(data, b"ldat", position_field, position_field + 445, 104) + 56
        offset_field = data.index(_PIN + b"Vtx Offset", pin, index_field)
        offset = _chunk(data, b"cdat", offset_field, index_field, 48)
        if index_value != index or not 4 <= index < count or index in bindings:
            raise ValueError("Unknown Puppet pin vertex")
        if unpack_from(">dd", data, offset) != (0, 0):
            raise ValueError("Unknown Puppet pin binding")
        old_x, old_y = (value * _TEMPLATE_WIDTH for value in original_vertices[index])
        old_position = unpack_from(">dd", data, key)
        if hypot(old_x - old_position[0] * _TEMPLATE_WIDTH, old_y - old_position[1] * _TEMPLATE_HEIGHT) > 0.25:
            raise ValueError("Puppet pin position does not match the mesh")

        # Bake the positional offset into the rest mesh before AE calculates the deformation.
        bindings[index] = (x, y)
        pack_into(">dd", data, key, x / _TEMPLATE_WIDTH, y / _TEMPLATE_HEIGHT)
        pin = data.find(atom, position_field)

    for index, (x, y) in enumerate(vertices):
        if index in bindings:
            vertices[index] = bindings[index]
        elif any(hypot(x - px, y - py) < 1e-6 for px, py in positions):
            vertices[index] = (x + 0.001, y + 0.001)

    try:
        layout = Delaunay(vertices)
    except QhullError as error:
        raise ValueError("Cannot triangulate Puppet vertices") from error
    if len(layout.simplices) != triangle_count or len(layout.coplanar):
        raise ValueError("Incorrect Puppet triangulation")
    pack_into(">ff", data, mesh + 10, height, width)
    for index, (x, y) in enumerate(vertices):
        pack_into(">dd", data, vertex_data + index * 16, x / width, y / width)
    pack_into(f">{triangle_count * 3}I", data, triangles + 4, *layout.simplices.ravel())


def build_preset(
    template: Path, destination: Path, size: tuple[int, int], positions: list[tuple[float, float]],
    bounds: tuple[float, float, float, float],
) -> None:
    """写出临时 FFX，保留原模板和 RIFX 区块布局。"""
    if not template.is_file():
        raise _error("ae_preset_not_found")
    try:
        data = bytearray(template.read_bytes())
        _retarget_mesh(data, size, positions, bounds)
        destination.write_bytes(data)
    except (OSError, ValueError, OverflowError, StructError) as error:
        raise _error("ae_puppet_template_invalid") from error
