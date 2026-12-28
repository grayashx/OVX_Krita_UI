"""Harmony rules and labels from the ChromaCraft HTML reference."""

from __future__ import annotations

import typing

HARMONY_MODES: typing.Tuple[typing.Tuple[str, str], ...] = (
    ("complementary", "Complementary (2 Hues - 180 deg)"),
    ("split_complementary", "Split-Complementary (3 Hues)"),
    ("triadic", "Triadic (3 Hues - 120 deg)"),
    ("analogous_3", "Analogous (3 Hues)"),
    ("analogous_5", "Analogous (5 Hues)"),
    ("tetradic", "Tetradic / Rectangular (4 Hues)"),
    ("square", "Square (4 Hues - 90 deg)"),
    ("accented_analogous", "Accented Analogous (4 Hues)"),
    ("monochromatic", "Monochromatic (1 Hue)"),
)

DEFAULT_MODE = "split_complementary"
DEFAULT_SPREAD = 30

ADJUSTABLE_MODES = (
    "split_complementary",
    "analogous_3",
    "analogous_5",
    "tetradic",
    "accented_analogous",
)

MODE_LABELS = {
    "complementary": "Complementary",
    "split_complementary": "Split-Complementary",
    "triadic": "Triadic",
    "analogous_3": "Analogous 3",
    "analogous_5": "Analogous 5",
    "tetradic": "Tetradic",
    "square": "Square",
    "accented_analogous": "Accented Analogous",
    "monochromatic": "Monochromatic",
}


def get_offsets_for_mode(mode: str, spread: float) -> typing.List[float]:
    if mode == "complementary":
        return [0, 180]
    if mode == "split_complementary":
        return [0, 180 - spread, 180 + spread]
    if mode == "triadic":
        return [0, 120, 240]
    if mode == "analogous_3":
        return [0, -spread, spread]
    if mode == "analogous_5":
        return [0, -spread, spread, -spread * 2, spread * 2]
    if mode == "tetradic":
        return [0, spread * 2, 180, 180 + spread * 2]
    if mode == "square":
        return [0, 90, 180, 270]
    if mode == "accented_analogous":
        return [0, -spread, spread, 180]
    if mode == "monochromatic":
        return [0]
    return [0]


def get_harmony_role_label(
    offset: float, index: int, count: int, mode: str
) -> str:
    if index == 0:
        return "Base" if count == 1 else "Primary"
    if mode == "complementary":
        return "Complementary"
    if mode == "split_complementary":
        return "Split complement A" if index == 1 else "Split complement B"
    if mode == "triadic":
        return "Triadic color A" if index == 1 else "Triadic color B"
    if mode in ("analogous_3", "analogous_5"):
        return "Analogous color " + str(index)
    if mode == "tetradic":
        return "Complementary" if index == 2 else "Tetradic color " + str(index)
    if mode == "square":
        return "Square color " + str(index)
    if mode == "accented_analogous":
        return (
            "Complementary accent"
            if index == count - 1
            else "Analogous color " + str(index)
        )
    return "Harmony color " + str(index + 1)


def spread_is_adjustable(mode: str) -> bool:
    return mode in ADJUSTABLE_MODES


def spread_label_and_value(mode: str, spread: float) -> typing.Tuple[str, str]:
    if mode == "tetradic":
        return "Rectangle Angle", f"{int(spread * 2)} deg"
    return "Harmony Spread Angle", f"{int(spread)} deg"
