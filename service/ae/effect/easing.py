from exceptions import AfterEffectsError


_PRESETS: dict[str, tuple[float, float, float, float] | None] = {
    "linear": None,
    "hold": None,
    "ease.in": (0.42, 0, 0.99, 0.9828),
    "ease.out": (0.01, 0.0172, 0.58, 1),
    "ease.inOut": (0.42, 0, 0.58, 1),
    "sine.in": (0.47, 0, 0.745, 0.715),
    "sine.out": (0.39, 0.575, 0.565, 1),
    "sine.inOut": (0.37, 0, 0.63, 1),
    "power1.in": (0.55, 0.085, 0.68, 0.53),
    "power1.out": (0.25, 0.46, 0.45, 0.94),
    "power1.inOut": (0.455, 0.03, 0.515, 0.955),
    "power2.in": (0.55, 0.055, 0.675, 0.19),
    "power2.out": (0.215, 0.61, 0.355, 1),
    "power2.inOut": (0.645, 0.045, 0.355, 1),
    "power3.in": (0.895, 0.03, 0.685, 0.22),
    "power3.out": (0.165, 0.84, 0.44, 1),
    "power3.inOut": (0.77, 0, 0.175, 1),
    "power4.in": (0.755, 0.05, 0.855, 0.06),
    "power4.out": (0.23, 1, 0.32, 1),
    "power4.inOut": (0.86, 0, 0.07, 1),
    "expo.in": (0.95, 0.05, 0.795, 0.035),
    "expo.out": (0.19, 1, 0.22, 1),
    "expo.inOut": (0.99, 0, 0.01, 1),
    "circ.in": (0.6, 0.04, 0.98, 0.335),
    "circ.out": (0.075, 0.82, 0.165, 1),
    "circ.inOut": (0.785, 0.135, 0.15, 0.86),
}


def resolve_ease(name: str) -> dict:
    key = "linear" if name == "none" else name
    if key not in _PRESETS and f"{key}.out" in _PRESETS:
        key = f"{key}.out"
    if key not in _PRESETS:
        raise AfterEffectsError("ae_unknown_ease", 422, "未知缓动预设，请用 ae_list_eases 查询。", details={"ease": name})
    curve = _PRESETS[key]
    if curve is None:
        return {"interpolation": key}
    return {"curve": dict(zip(("x1", "y1", "x2", "y2"), curve, strict=True))}


def list_eases() -> dict:
    return {"eases": [{"name": name, **resolve_ease(name)} for name in _PRESETS]}
