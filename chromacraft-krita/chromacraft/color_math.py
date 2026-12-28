"""Color math for ChromaCraft.

This module is a direct Python port of the math in the reference ChromaCraft
HTML application. It depends only on the Python standard library so it can be
tested outside Krita.
"""

from __future__ import annotations

import math
import re
import typing

RYB_TO_RGB_STOPS: typing.Tuple[typing.Tuple[float, float], ...] = (
    (0, 0),
    (60, 30),
    (120, 60),
    (180, 120),
    (240, 240),
    (300, 285),
    (360, 360),
)


def clamp(value: float, min_value: float, max_value: float) -> float:
    return min(max_value, max(min_value, value))


def js_round(value: float) -> int:
    """Match JavaScript Math.round for the finite values used here."""
    return int(math.floor(value + 0.5))


def _mod360(value: float) -> float:
    return ((value % 360.0) + 360.0) % 360.0


def ryb_hue_to_rgb_hue(ryb_deg: float) -> float:
    h = _mod360(ryb_deg)
    for index in range(len(RYB_TO_RGB_STOPS) - 1):
        x0, y0 = RYB_TO_RGB_STOPS[index]
        x1, y1 = RYB_TO_RGB_STOPS[index + 1]
        if x0 <= h <= x1:
            return y0 + ((h - x0) / (x1 - x0)) * (y1 - y0)
    return h


def rgb_hue_to_ryb_hue(rgb_deg: float) -> float:
    h = _mod360(rgb_deg)
    for index in range(len(RYB_TO_RGB_STOPS) - 1):
        x0, y0 = RYB_TO_RGB_STOPS[index]
        x1, y1 = RYB_TO_RGB_STOPS[index + 1]
        if y0 <= h <= y1:
            return x0 + ((h - y0) / (y1 - y0)) * (x1 - x0)
    return h


def wheel_angle_to_rgb_hue(wheel_deg: float, wheel_type: str) -> float:
    if wheel_type == "ryb":
        return ryb_hue_to_rgb_hue(wheel_deg)
    return _mod360(wheel_deg)


def hsv_to_rgb(h: float, s: float, v: float) -> typing.Tuple[int, int, int]:
    h = _mod360(h)
    c = v * s
    x = c * (1 - abs(((h / 60.0) % 2) - 1))
    m = v - c
    r1 = g1 = b1 = 0.0

    if h < 60:
        r1, g1, b1 = c, x, 0.0
    elif h < 120:
        r1, g1, b1 = x, c, 0.0
    elif h < 180:
        r1, g1, b1 = 0.0, c, x
    elif h < 240:
        r1, g1, b1 = 0.0, x, c
    elif h < 300:
        r1, g1, b1 = x, 0.0, c
    else:
        r1, g1, b1 = c, 0.0, x

    return (
        js_round((r1 + m) * 255),
        js_round((g1 + m) * 255),
        js_round((b1 + m) * 255),
    )


def rgb_to_hsv(r: float, g: float, b: float) -> typing.Tuple[float, float, float]:
    r /= 255.0
    g /= 255.0
    b /= 255.0
    max_c = max(r, g, b)
    min_c = min(r, g, b)
    d = max_c - min_c
    h = 0.0
    s = 0.0 if max_c == 0 else d / max_c
    v = max_c

    if d != 0:
        if max_c == r:
            h = ((g - b) / d + (6 if g < b else 0)) * 60
        elif max_c == g:
            h = ((b - r) / d + 2) * 60
        else:
            h = ((r - g) / d + 4) * 60
    return h, s, v


def oklch_to_linear_srgb(L: float, C: float, h_deg: float) -> typing.List[float]:
    h_rad = (h_deg * math.pi) / 180.0
    a = C * math.cos(h_rad)
    b = C * math.sin(h_rad)

    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b

    l = l_ * l_ * l_
    m = m_ * m_ * m_
    s = s_ * s_ * s_

    return [
        +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    ]


def in_srgb_gamut(rgb: typing.Sequence[float]) -> bool:
    eps = 0.0005
    return all(-eps <= channel <= 1 + eps for channel in rgb)


def linear_to_srgb_channel(c: float) -> float:
    clamped = max(0.0, min(1.0, c))
    if clamped <= 0.0031308:
        return 12.92 * clamped
    return 1.055 * (clamped ** (1 / 2.4)) - 0.055


def perceptual_hsv_to_rgb(rgb_hue: float, s: float, v: float) -> typing.Tuple[int, int, int]:
    oklch_hue = (rgb_hue + 28) % 360
    L = 0.12 + v * 0.80
    target_c = s * 0.32

    lin = oklch_to_linear_srgb(L, target_c, oklch_hue)
    if not in_srgb_gamut(lin):
        lo = 0.0
        hi = target_c
        for _ in range(12):
            mid = (lo + hi) * 0.5
            if in_srgb_gamut(oklch_to_linear_srgb(L, mid, oklch_hue)):
                lo = mid
            else:
                hi = mid
        lin = oklch_to_linear_srgb(L, lo, oklch_hue)

    return (
        js_round(linear_to_srgb_channel(lin[0]) * 255),
        js_round(linear_to_srgb_channel(lin[1]) * 255),
        js_round(linear_to_srgb_channel(lin[2]) * 255),
    )


def compute_rgb(
    wheel_deg: float,
    s: float,
    v: float,
    wheel_type: str = "rgb",
    color_space: str = "hsv",
) -> typing.Tuple[int, int, int]:
    rgb_hue = wheel_angle_to_rgb_hue(wheel_deg, wheel_type)
    if color_space == "oklch":
        return perceptual_hsv_to_rgb(rgb_hue, s, v)
    return hsv_to_rgb(rgb_hue, s, v)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return "#" + "".join(f"{max(0, min(255, int(n))):02X}" for n in (r, g, b))


_HEX_RE = re.compile(r"^[0-9A-Fa-f]{6}$")


def hex_to_rgb(hex_value: str) -> typing.Optional[typing.Tuple[int, int, int]]:
    clean = str(hex_value).strip()
    if clean.startswith("#"):
        clean = clean[1:]
    if not _HEX_RE.match(clean):
        return None
    return int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16)


def get_luminance(r: int, g: int, b: int) -> float:
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0


# ---------------------------------------------------------------------------
# Proportion-engine color helpers (adapted from Swatch Tool in the reference)
# ---------------------------------------------------------------------------


def prop_hex_to_rgb(hex_value: str) -> typing.Dict[str, float]:
    clean = str(hex_value or "").replace("#", "").strip()
    full = "".join(ch * 2 for ch in clean) if len(clean) == 3 else clean
    try:
        num = int(full, 16)
    except ValueError:
        return {"r": 0.0, "g": 0.0, "b": 0.0}
    return {
        "r": ((num >> 16) & 255) / 255.0,
        "g": ((num >> 8) & 255) / 255.0,
        "b": (num & 255) / 255.0,
    }


def prop_rgb_to_hex(rgb: typing.Mapping[str, float]) -> str:
    def to_byte(x: float) -> str:
        value = js_round(clamp(x, 0.0, 1.0) * 255)
        return f"{value:02x}"

    return ("#" + to_byte(rgb["r"]) + to_byte(rgb["g"]) + to_byte(rgb["b"])).upper()


def prop_srgb_to_linear(c: float) -> float:
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def prop_linear_to_srgb(c: float) -> float:
    safe = clamp(c, 0.0, 1.0)
    if safe <= 0.0031308:
        return 12.92 * safe
    return 1.055 * (safe ** (1 / 2.4)) - 0.055


def prop_hex_to_oklch(hex_value: str) -> typing.Dict[str, float]:
    rgb = prop_hex_to_rgb(hex_value)
    lr = prop_srgb_to_linear(rgb["r"])
    lg = prop_srgb_to_linear(rgb["g"])
    lb = prop_srgb_to_linear(rgb["b"])
    l = 0.4122214708 * lr + 0.5363325366 * lg + 0.0514459929 * lb
    m = 0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb
    ss = 0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb
    l_ = math.cbrt(l)
    m_ = math.cbrt(m)
    s_ = math.cbrt(ss)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b_oklab = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    C = math.hypot(a, b_oklab)
    H = math.atan2(b_oklab, a) * 180.0 / math.pi
    if H < 0:
        H += 360.0
    return {"L": L, "C": C, "H": H}


def prop_oklch_to_hex(oklch: typing.Mapping[str, float]) -> str:
    L = clamp(float(oklch["L"]), 0.02, 0.98)
    C = float(oklch["C"])
    H = float(oklch["H"])

    def to_linear(chroma: float) -> typing.List[float]:
        rad = H * math.pi / 180.0
        a = chroma * math.cos(rad)
        b = chroma * math.sin(rad)
        l_ = L + 0.3963377774 * a + 0.2158037573 * b
        m_ = L - 0.1055613458 * a - 0.0638541728 * b
        s_ = L - 0.0894841775 * a - 1.2914855480 * b
        l = l_ * l_ * l_
        m = m_ * m_ * m_
        ss = s_ * s_ * s_
        return [
            4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * ss,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * ss,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * ss,
        ]

    safe_c = clamp(C, 0.0, 0.4)
    linear = to_linear(safe_c)
    if any(channel < 0 or channel > 1 for channel in linear):
        low = 0.0
        high = safe_c
        for _ in range(20):
            mid = (low + high) / 2.0
            if all(0 <= channel <= 1 for channel in to_linear(mid)):
                low = mid
            else:
                high = mid
        safe_c = low
        linear = to_linear(safe_c)

    return prop_rgb_to_hex(
        {
            "r": prop_linear_to_srgb(linear[0]),
            "g": prop_linear_to_srgb(linear[1]),
            "b": prop_linear_to_srgb(linear[2]),
        }
    )


def circular_hue_blend(from_hue: float, to_hue: float, amount: float) -> float:
    delta = ((to_hue - from_hue + 540) % 360) - 180
    return (from_hue + delta * amount + 360) % 360


def percent_array(values: typing.Sequence[float]) -> typing.List[int]:
    if not len(values):
        return []
    safe = [max(0.0, float(v) if v else 0.0) for v in values]
    total = sum(safe)
    if total <= 0:
        return [100 if i == 0 else 0 for i in range(len(safe))]
    raw = [v / total * 100.0 for v in safe]
    whole = [int(math.floor(v)) for v in raw]
    remainder = 100 - sum(whole)
    order = sorted(range(len(raw)), key=lambda i: -(raw[i] - whole[i]))
    for i in range(remainder):
        whole[order[i % len(order)]] += 1
    return whole
