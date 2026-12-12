from decimal import Decimal

TICKS_PER_SECOND = 254_016_000_000


def seconds_to_ticks(seconds: float) -> int:
    return round(Decimal(str(seconds)) * TICKS_PER_SECOND)


FRAME_RATES: dict[float, tuple[int, int, int]] = {
    23.976: (24_000, 1001, 110),
    24: (24, 1, 100),
    25: (25, 1, 101),
    29.97: (30_000, 1001, 103),
    30: (30, 1, 104),
    48: (48, 1, 113),
    50: (50, 1, 105),
    59.94: (60_000, 1001, 107),
    60: (60, 1, 108),
}
