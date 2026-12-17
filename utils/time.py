from decimal import Decimal
from pathlib import Path

TICKS_PER_SECOND = 254_016_000_000


def seconds_to_ticks(seconds: float) -> int:
    return round(Decimal(str(seconds)) * TICKS_PER_SECOND)


def ticks_to_seconds(ticks: int | str) -> float:
    return int(ticks) / TICKS_PER_SECOND


def rate_to_ticks(numerator: int, denominator: int = 1) -> int:
    """把帧率或采样率换算为每帧或每个采样的 ticks。"""
    return TICKS_PER_SECOND * denominator // numerator


def seconds_to_frame_ticks(seconds: float, frame_ticks: int) -> int:
    """按 Premiere 序列的帧时长，把秒数对齐至最近一帧。"""
    ticks = seconds_to_ticks(seconds)
    return ((ticks + frame_ticks // 2) // frame_ticks) * frame_ticks


def ticks_to_srt_timecode(ticks: int) -> str:
    milliseconds = round(ticks * 1000 / TICKS_PER_SECOND)
    seconds, ms = divmod(milliseconds, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02}:{minute:02}:{sec:02},{ms:03}"


def read_time_jsx() -> str:
    script = Path(__file__).with_suffix(".jsx").read_text(encoding="utf-8")
    return script.replace("__TICKS_PER_SECOND__", str(TICKS_PER_SECOND), 1)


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


def exact_frame_rate(frame_rate: float) -> float:
    preset = FRAME_RATES.get(frame_rate)
    return frame_rate if preset is None else preset[0] / preset[1]
