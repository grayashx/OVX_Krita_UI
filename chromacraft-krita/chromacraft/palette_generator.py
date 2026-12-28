"""State and palette generation for ChromaCraft."""

from __future__ import annotations

import copy
import typing

from .color_math import compute_rgb, js_round, rgb_to_hex
from .harmonies import (
    DEFAULT_MODE,
    DEFAULT_SPREAD,
    HARMONY_MODES,
    get_harmony_role_label,
    get_offsets_for_mode,
    spread_is_adjustable,
    spread_label_and_value,
)
from .proportions import ensure_proportions, redistribute_palette_proportions
from .style_engine import STYLE_PROFILES, apply_harmony_style

DEFAULTS = {
    "wheelHue": 210.0,
    "s": 0.85,
    "v": 0.92,
    "mode": DEFAULT_MODE,
    "spread": DEFAULT_SPREAD,
    "toneShift": 0,
}


def format_tone_label(shift: int) -> str:
    if shift == 0:
        return "Base"
    return ("+" if shift > 0 else "") + str(shift) + "%"


def get_shifted_params(shift: int, base_s: float, base_v: float) -> typing.Dict[str, float]:
    if shift == 0:
        return {"s": base_s, "v": base_v}
    if shift > 0:
        t = shift / 80.0
        return {
            "s": max(0.08, base_s * (1 - 0.65 * t)),
            "v": min(1.0, base_v + (1 - base_v) * (0.85 * t)),
        }
    d = abs(shift) / 65.0
    return {
        "s": min(1.0, base_s * (1 + 0.12 * d)),
        "v": max(0.08, base_v * (1 - 0.65 * d)),
    }


class PaletteGenerator:
    """Mutable ChromaCraft state, equivalent to the HTML `state` plus the
    proportion and style state."""

    def __init__(self) -> None:
        self.wheel_hue = DEFAULTS["wheelHue"]
        self.s = DEFAULTS["s"]
        self.v = DEFAULTS["v"]
        self.mode = DEFAULTS["mode"]
        self.spread = DEFAULTS["spread"]
        self.tone_shift = DEFAULTS["toneShift"]
        self.wheel_type = "rgb"
        self.color_space = "hsv"
        self.locked_colors: typing.Dict[int, typing.Dict[str, typing.Any]] = {}
        self.proportion_style = "anime"
        self.proportion_values: typing.List[int] = []
        self.current_proportion_count = 0

    # -- state helpers -----------------------------------------------------
    def reset_defaults(self) -> None:
        self.wheel_hue = DEFAULTS["wheelHue"]
        self.s = DEFAULTS["s"]
        self.v = DEFAULTS["v"]
        self.mode = DEFAULTS["mode"]
        self.spread = DEFAULTS["spread"]
        self.tone_shift = DEFAULTS["toneShift"]
        self.locked_colors = {}
        self.proportion_style = "anime"
        self.current_proportion_count = 0
        self.ensure_proportions(self.mode_offset_count(), force_style_defaults=True)

    def mode_offset_count(self) -> int:
        return len(get_offsets_for_mode(self.mode, self.spread))

    def ensure_proportions(self, count: int, force_style_defaults: bool = False) -> bool:
        values, current_count, changed = ensure_proportions(
            self.proportion_values,
            self.current_proportion_count,
            count,
            self.proportion_style,
            force_style_defaults,
        )
        self.proportion_values = values
        self.current_proportion_count = current_count
        return changed

    def redistribute_proportion(self, index: int, next_value: float) -> None:
        self.proportion_values = redistribute_palette_proportions(
            self.proportion_values, index, next_value
        )

    def set_style(self, style_key: str) -> None:
        self.proportion_style = style_key if style_key in STYLE_PROFILES else "anime"
        self.ensure_proportions(self.mode_offset_count(), force_style_defaults=True)

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.locked_colors = {}

    def apply_hex(self, rgb: typing.Tuple[int, int, int]) -> None:
        from .color_math import rgb_to_hsv

        h, s, v = rgb_to_hsv(rgb[0], rgb[1], rgb[2])
        if self.wheel_type == "ryb":
            from .color_math import rgb_hue_to_ryb_hue

            self.wheel_hue = rgb_hue_to_ryb_hue(h)
        else:
            self.wheel_hue = h
        self.s = s
        self.v = v

    def toggle_lock(self, index: int, item: typing.Mapping[str, typing.Any]) -> None:
        if index in self.locked_colors:
            del self.locked_colors[index]
        else:
            self.locked_colors[index] = {
                "wheelHue": item["wheelHue"],
                "s": item["s"],
                "v": item["v"],
                "rgb": tuple(item["baseRgb"]),
                "hex": item["baseHex"],
            }

    def snapshot_for_save(self, palette: typing.Sequence[typing.Mapping[str, typing.Any]]) -> typing.Dict[str, typing.Any]:
        return {
            "wheelHue": self.wheel_hue,
            "s": self.s,
            "v": self.v,
            "mode": self.mode,
            "spread": self.spread,
            "toneShift": self.tone_shift,
            "paletteProportions": list(self.proportion_values),
            "proportionStyle": self.proportion_style,
            "colors": [item["hex"] for item in palette],
        }

    def load_snapshot(self, entry: typing.Mapping[str, typing.Any]) -> bool:
        """Load a saved palette snapshot. Returns False for damaged data.

        Every value is checked before it is applied, so a damaged state file
        cannot crash the window or leave the generator half-loaded.
        """
        import math

        from .color_math import percent_array

        if not isinstance(entry, typing.Mapping):
            return False

        def number(key: str, default: float, low: float, high: float) -> float:
            value = entry.get(key, default)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return default
            try:
                value = float(value)
            except (TypeError, ValueError):
                return default
            if not math.isfinite(value):
                return default
            return max(low, min(high, value))

        modes = tuple(mode for mode, _label in HARMONY_MODES)
        mode = entry.get("mode", DEFAULTS["mode"])
        if mode not in modes:
            mode = DEFAULTS["mode"]
        style = entry.get("proportionStyle")
        if style not in STYLE_PROFILES:
            style = None
        wheel_hue = number("wheelHue", DEFAULTS["wheelHue"], -360.0, 720.0) % 360.0
        sat = number("s", DEFAULTS["s"], 0.0, 1.0)
        val = number("v", DEFAULTS["v"], 0.0, 1.0)
        spread = number("spread", DEFAULTS["spread"], 10.0, 60.0)
        tone = int(round(number("toneShift", DEFAULTS["toneShift"], -65.0, 80.0)))
        saved_ratios = entry.get("paletteProportions")
        colors = entry.get("colors")
        ratios: typing.List[int] = []
        if isinstance(saved_ratios, list) and isinstance(colors, list) \
                and len(saved_ratios) == len(colors) and saved_ratios:
            safe = all(isinstance(v, (int, float)) and not isinstance(v, bool)
                       and math.isfinite(float(v)) and float(v) >= 0
                       for v in saved_ratios)
            if safe:
                ratios = percent_array([float(v) for v in saved_ratios])

        self.locked_colors = {}
        self.wheel_hue = wheel_hue
        self.s = sat
        self.v = val
        self.mode = mode
        self.spread = spread
        self.tone_shift = tone
        if style is not None:
            self.proportion_style = style
        if ratios:
            self.proportion_values = ratios
            self.current_proportion_count = len(ratios)
        else:
            self.proportion_values = []
            self.current_proportion_count = 0
        return True

    # -- palette math ------------------------------------------------------
    def build_color_for_shift(
        self, wheel_deg: float, base_s: float, base_v: float, shift: int
    ) -> typing.Dict[str, typing.Any]:
        params = get_shifted_params(shift, base_s, base_v)
        rgb = compute_rgb(
            wheel_deg,
            params["s"],
            params["v"],
            self.wheel_type,
            self.color_space,
        )
        return {
            "stepLabel": format_tone_label(shift),
            "rgb": rgb,
            "hex": rgb_to_hex(*rgb),
        }

    def generate_palette(self) -> typing.List[typing.Dict[str, typing.Any]]:
        offsets = get_offsets_for_mode(self.mode, self.spread)
        self.ensure_proportions(len(offsets))

        primary_lock = self.locked_colors.get(0)
        if primary_lock:
            primary_hue = primary_lock["wheelHue"]
            primary_s = primary_lock["s"]
            primary_v = primary_lock["v"]
        else:
            primary_hue = self.wheel_hue
            primary_s = self.s
            primary_v = self.v
        primary_variant = self.build_color_for_shift(
            primary_hue, primary_s, primary_v, self.tone_shift
        )
        style_base_hex = primary_variant["hex"]

        palette: typing.List[typing.Dict[str, typing.Any]] = []
        for index, offset in enumerate(offsets):
            is_locked = False
            if index in self.locked_colors:
                locked = self.locked_colors[index]
                wheel_hue = locked["wheelHue"]
                s = locked["s"]
                v = locked["v"]
                base_rgb = tuple(locked["rgb"])
                base_hex = locked["hex"]
                is_locked = True
            else:
                wheel_hue = ((self.wheel_hue + offset) % 360 + 360) % 360
                s = self.s
                v = self.v
                base_rgb = compute_rgb(
                    wheel_hue, s, v, self.wheel_type, self.color_space
                )
                base_hex = rgb_to_hex(*base_rgb)

            active_variant = self.build_color_for_shift(
                wheel_hue, s, v, self.tone_shift
            )
            styled_rgb = apply_harmony_style(
                active_variant["rgb"],
                index,
                offset,
                style_base_hex,
                self.proportion_style,
            )
            pct = self.proportion_values[index] if index < len(self.proportion_values) else 0
            palette.append(
                {
                    "wheelHue": wheel_hue,
                    "s": s,
                    "v": v,
                    "baseRgb": base_rgb,
                    "baseHex": base_hex,
                    "rgb": styled_rgb,
                    "hex": rgb_to_hex(*styled_rgb),
                    "stepLabel": active_variant["stepLabel"],
                    "isPrimary": index == 0,
                    "isLocked": is_locked,
                    "role": {
                        "label": get_harmony_role_label(
                            offset, index, len(offsets), self.mode
                        ),
                        "pct": pct,
                    },
                }
            )
        return palette

    def spread_description(self) -> typing.Tuple[bool, str, str]:
        return (
            spread_is_adjustable(self.mode),
            *spread_label_and_value(self.mode, self.spread),
        )

    def readout_text(self) -> str:
        if self.color_space == "oklch":
            return (
                "H:" + str(js_round(self.wheel_hue))
                + " C:" + str(js_round(self.s * 100)) + "%"
                + " L:" + str(js_round(self.v * 100)) + "%"
            )
        return (
            "H:" + str(js_round(self.wheel_hue))
            + " S:" + str(js_round(self.s * 100)) + "%"
            + " V:" + str(js_round(self.v * 100)) + "%"
        )

    def engine_badge(self) -> str:
        return (
            ("Painter RYB" if self.wheel_type == "ryb" else "Digital RGB")
            + " | "
            + ("Perceptual OKLCH" if self.color_space == "oklch" else "Standard HSV")
        )

    def palette_name(self, palette: typing.Sequence[typing.Mapping[str, typing.Any]]) -> str:
        style = STYLE_PROFILES[self.proportion_style]["label"]
        pcts = "/".join(f"{item['role']['pct']}%" for item in palette)
        return f"ChromaCraft {self.mode} ({style} - {pcts} - {format_tone_label(self.tone_shift)})"


def build_gpl_content(generator: PaletteGenerator, palette: typing.Sequence[typing.Mapping[str, typing.Any]]) -> str:
    lines = [
        "GIMP Palette",
        "Name: " + generator.palette_name(palette),
        "Columns: " + str(max(1, len(palette))),
        "#",
    ]
    for idx, item in enumerate(palette):
        red, grn, blu = item["rgb"]
        lines.append(
            f"{red:>3} {grn:>3} {blu:>3}\t"
            f"{item['role']['label']}_{item['role']['pct']}pct_{idx + 1}_{item['stepLabel']}"
        )
    return "\n".join(lines)


def build_css_content(generator: PaletteGenerator, palette: typing.Sequence[typing.Mapping[str, typing.Any]]) -> str:
    import re

    style = STYLE_PROFILES[generator.proportion_style]["label"]
    pcts = " / ".join(f"{item['role']['pct']}%" for item in palette)
    lines = [
        ":root {",
        f"  /* Style: {style} | Color proportions: {pcts} | Tone step: {format_tone_label(generator.tone_shift)} */",
    ]
    for i, item in enumerate(palette):
        role_slug = re.sub(r"[^a-z0-9]+", "-", item["role"]["label"].lower()).strip("-")
        lines.append(
            f"  --color-{role_slug}-{i + 1}: {item['hex']}; /* {item['role']['pct']}% | {item['stepLabel']} */"
        )
    lines.append("}")
    return "\n".join(lines)


def build_json_payload(generator: PaletteGenerator, palette: typing.Sequence[typing.Mapping[str, typing.Any]]) -> typing.Dict[str, typing.Any]:
    return {
        "mode": generator.mode,
        "style": STYLE_PROFILES[generator.proportion_style]["label"],
        "toneShift": generator.tone_shift,
        "toneLabel": format_tone_label(generator.tone_shift),
        "distribution": {
            "id": "custom-palette-proportions",
            "name": "Harmony color proportions",
            "ratios": [item["role"]["pct"] for item in palette],
        },
        "colors": [
            {
                "role": item["role"]["label"],
                "proportion": f"{item['role']['pct']}%",
                "tone": item["stepLabel"],
                "hex": item["hex"],
                "rgb": list(item["rgb"]),
            }
            for item in palette
        ],
    }


def copy_snapshot(entry: typing.Mapping[str, typing.Any]) -> typing.Dict[str, typing.Any]:
    return copy.deepcopy(dict(entry))
