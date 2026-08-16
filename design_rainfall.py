from __future__ import annotations

from dataclasses import dataclass
from io import StringIO
import csv
import math


@dataclass(frozen=True)
class RainfallPoint:
    time: str
    value: float


def validate_horner_params(a: float, b: float, c: float) -> None:
    if not all(math.isfinite(value) for value in (a, b, c)):
        raise ValueError("a, b, and c must be finite numbers.")
    if a <= 0:
        raise ValueError("a must be greater than 0.")
    if b < 0:
        raise ValueError("b must be greater than or equal to 0.")


def horner_intensity(duration_min: int, a: float, b: float, c: float) -> float:
    if duration_min <= 0:
        raise ValueError("duration_min must be greater than 0.")
    return a / math.pow(duration_min + b, c)


def cumulative_rainfall(duration_min: int, a: float, b: float, c: float) -> float:
    intensity_mm_per_hr = horner_intensity(duration_min, a, b, c)
    return intensity_mm_per_hr * duration_min / 60


def incremental_blocks(
    a: float,
    b: float,
    c: float,
    duration_hours: int = 24,
    step_minutes: int = 10,
) -> list[float]:
    validate_horner_params(a, b, c)
    if duration_hours <= 0:
        raise ValueError("duration_hours must be greater than 0.")
    if step_minutes <= 0:
        raise ValueError("step_minutes must be greater than 0.")
    total_minutes = duration_hours * 60
    if total_minutes % step_minutes != 0:
        raise ValueError("duration_hours must be divisible by step_minutes.")

    blocks: list[float] = []
    previous = 0.0
    for duration_min in range(step_minutes, total_minutes + step_minutes, step_minutes):
        current = cumulative_rainfall(duration_min, a, b, c)
        blocks.append(max(current - previous, 0.0))
        previous = current
    return blocks


def alternating_block_pattern(blocks: list[float]) -> list[float]:
    if not blocks:
        return []

    pattern = [0.0] * len(blocks)
    center = len(blocks) // 2
    offsets = [0]
    for distance in range(1, len(blocks)):
        offsets.extend([-distance, distance])

    sorted_blocks = sorted(blocks, reverse=True)
    placed = 0
    for offset in offsets:
        index = center + offset
        if 0 <= index < len(pattern):
            pattern[index] = sorted_blocks[placed]
            placed += 1
            if placed == len(sorted_blocks):
                break
    return pattern


def format_time(total_minutes: int) -> str:
    hours = total_minutes // 60
    minutes = total_minutes % 60
    return f"{hours}:{minutes:02d}"


def generate_design_rainfall(
    a: float,
    b: float,
    c: float,
    duration_hours: int = 24,
    step_minutes: int = 10,
    decimals: int = 3,
) -> list[RainfallPoint]:
    blocks = incremental_blocks(a, b, c, duration_hours, step_minutes)
    values = alternating_block_pattern(blocks)
    return [
        RainfallPoint(format_time(index * step_minutes), round(value, decimals))
        for index, value in enumerate(values)
    ]


def to_csv(points: list[RainfallPoint]) -> str:
    output = StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["Time(H:M)", "Value"])
    for point in points:
        writer.writerow([point.time, point.value])
    return output.getvalue()
