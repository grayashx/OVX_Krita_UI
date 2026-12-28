"""Palette proportion calculations from ChromaCraft."""

from __future__ import annotations

import typing

from .color_math import clamp, js_round, percent_array
from .style_engine import STYLE_PROFILES, STYLE_PROFILE_ROWS


def default_style_key() -> str:
    return "anime"


def get_style_default_proportions(
    count: int, style_key: str = "anime"
) -> typing.List[int]:
    if count <= 1:
        return [100]
    profile = STYLE_PROFILES.get(style_key) or STYLE_PROFILES["anime"]
    weights = list(profile["ratioWeights"])[:count]
    return percent_array(weights)


def redistribute_palette_proportions(
    values: typing.Sequence[int], index: int, next_value: float
) -> typing.List[int]:
    count = len(values)
    if count <= 1:
        return [100]

    next_val = clamp(js_round(float(next_value or 0)), 0, 100)
    remaining_indexes = [i for i in range(count) if i != index]
    old_other_total = sum(max(0, int(values[i])) for i in remaining_indexes)
    raw: typing.List[float] = []
    for i in remaining_indexes:
        if old_other_total > 0:
            raw.append((max(0, int(values[i])) / old_other_total) * (100 - next_val))
        else:
            raw.append((100 - next_val) / len(remaining_indexes))

    rounded = [int(value // 1) for value in raw]
    remainder = (100 - next_val) - sum(rounded)
    order = sorted(
        range(len(raw)), key=lambda pos: -(raw[pos] - rounded[pos])
    )
    for i in range(remainder):
        rounded[order[i % len(order)]] += 1

    result: typing.List[int] = []
    for i in range(count):
        if i == index:
            result.append(int(next_val))
        else:
            result.append(rounded[remaining_indexes.index(i)])
    return result


def ensure_proportions(
    current_values: typing.Sequence[int],
    current_count: int,
    count: int,
    style_key: str,
    force_style_defaults: bool = False,
) -> typing.Tuple[typing.List[int], int, bool]:
    if (
        force_style_defaults
        or current_count != count
        or len(current_values) != count
    ):
        return get_style_default_proportions(count, style_key), count, True
    return list(current_values), current_count, False
