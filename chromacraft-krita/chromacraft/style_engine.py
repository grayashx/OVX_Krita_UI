"""Style profiles and palette adaptation from the ChromaCraft HTML reference.

All 40 style profiles from the reference are ported below. The light, shadow
and chroma values match the Swatch Tool style map; the hue, value and ratio
behaviour matches the ChromaCraft adaptation.
"""

from __future__ import annotations

import math
import typing

from .color_math import (
    circular_hue_blend,
    clamp,
    hex_to_rgb,
    js_round,
    prop_hex_to_oklch,
    prop_oklch_to_hex,
    rgb_to_hex,
)

RATIO_MOODS: typing.Dict[str, typing.Tuple[int, ...]] = {
    "expressive": (58, 19, 12, 7, 4),
    "soft": (48, 24, 15, 9, 4),
    "natural": (54, 22, 13, 7, 4),
    "muted": (63, 19, 10, 5, 3),
    "balanced": (52, 22, 13, 8, 5),
    "cinematic": (68, 18, 8, 4, 2),
    "minimal": (76, 15, 5, 3, 1),
    "dramatic": (64, 19, 9, 5, 3),
    "futuristic": (55, 18, 12, 9, 6),
    "graphic": (57, 19, 12, 7, 5),
}

# id, label, light, shadow, chroma, hueBias, valueBias, ratioMood, description, flags
STYLE_PROFILE_ROWS: typing.Tuple[typing.Tuple, ...] = (
    ("whimsical", "Whimsical", 0.16, 0.11, 1.03, 7, 0.018, "expressive", "Bright, imaginative color with lively supporting hues and a soft complementary reflection."),
    ("storybook", "Storybook", 0.16, 0.13, 0.78, 7, 0.026, "soft", "Warm storybook color, gentle highlights, softened shadows and readable accent colors."),
    ("cozy", "Cozy Fantasy", 0.15, 0.11, 0.80, 12, 0.035, "soft", "Warm golden light, earthy supporting tones and restrained cool contrast."),
    ("dreamy", "Dreamy / Ethereal", 0.19, 0.11, 0.66, -5, 0.065, "soft", "Low-chroma atmospheric color, lifted values, misty transitions and luminous accents."),
    ("gouache", "Gouache", 0.15, 0.17, 0.73, 3, 0.005, "balanced", "Opaque-paint balance: controlled saturation, solid color masses and muted complements."),
    ("painterly", "Painterly Fantasy", 0.17, 0.19, 0.94, -2, -0.005, "balanced", "Rich painterly color with warm/cool midtone shifts, reflected light and deeper form shadows."),
    ("fairytale", "Fairytale", 0.18, 0.16, 1.04, 8, 0.025, "expressive", "Saturated fantasy accents, golden light, cool shadows and magical reflected color."),
    ("folk", "Folk Art", 0.13, 0.17, 1.02, 0, 0.005, "graphic", "Clear decorative color blocks, strong hue separation and saturated triadic accents."),
    ("retro", "Retro Storybook", 0.13, 0.18, 0.69, 6, 0.012, "muted", "Aged, muted colors with printed highlights, warm paper influence and soft complements."),
    ("cartoon", "Soft Cartoon Painterly", 0.18, 0.13, 0.81, 2, 0.025, "expressive", "Clean cartoon separation with softer highlights, ambient color and defined contour contrast."),
    ("botanical", "Botanical", 0.14, 0.15, 0.78, -7, 0.012, "natural", "Organic greens, natural earth notes, soft floral color and restrained chroma."),
    ("fairycore", "Fairycore", 0.19, 0.19, 0.92, 10, 0.035, "expressive", "Enchanted greens, bioluminescent lights, forest shadows and magical floral accents."),
    ("semireal", "Stylized Semi-Realism", 0.16, 0.18, 0.74, 1, 0.0, "balanced", "Naturalistic midtones, local light, reflected color and form-based shadows."),
    ("portrait", "Portrait", 0.15, 0.17, 0.72, 6, 0.018, "soft", "Controlled skin-friendly warmth, subtle blush influence and restrained cool shadows."),
    ("cottage", "Cottagecore", 0.15, 0.14, 0.65, 8, 0.025, "natural", "Soft sage, warm cream, gentle earth colors and muted floral accents."),
    ("pastel", "Pastel", 0.19, 0.075, 0.57, 3, 0.075, "soft", "High-key values, low chroma, pastel shadows and gentle warm/cool color separation."),
    ("anime", "Anime", 0.18, 0.18, 0.95, 3, 0.008, "expressive", "Crisp color separation, clear light/shadow structure, strong accents and controlled complementary contrast."),
    ("cinematic", "Cinematic", 0.19, 0.24, 0.88, -9, -0.035, "cinematic", "Deeper shadow range, controlled dominant colors, cooler ambient contrast and warm key-light influence."),
    ("vintage", "Vintage", 0.13, 0.16, 0.55, 5, 0.018, "muted", "Muted chroma, aged warmth, softer contrast and gently weathered supporting colors."),
    ("editorial", "Editorial", 0.15, 0.17, 0.90, 0, 0.006, "graphic", "Structured neutral balance, deliberate accents and high-clarity graphic contrast."),
    ("minimalist", "Minimalist", 0.12, 0.14, 0.53, 0, 0.018, "minimal", "Reduced chroma, restrained supporting colors, calm value spacing and one deliberate accent."),
    ("earthy", "Earthy", 0.13, 0.17, 0.59, 4, -0.008, "natural", "Low-to-mid chroma, clay and ochre warmth, mineral contrast and natural darks."),
    ("nocturne", "Nocturne", 0.20, 0.21, 0.78, -13, -0.075, "cinematic", "Cool blue-violet ambient color, compressed dark values, moonlit highlights and warm artificial accents."),
    ("monochrome", "Monochromatic", 0.18, 0.20, 1.00, 0, 0.0, "minimal", "Keeps the harmony colors on one hue family while varying value and chroma for tonal unity.", {"monochrome": True}),
    ("graphite", "Graphite", 0.18, 0.20, 0.00, 0, 0.005, "minimal", "Converts the harmony into a graphite-like neutral value range with no chromatic hue.", {"graphite": True}),
    ("jewel", "Jewel tones", 0.18, 0.20, 1.00, 8, -0.012, "dramatic", "Deep jewel-like color with saturated mineral accents and controlled rich values.", {"primaryHue": 145, "accentHue": 285, "targetChroma": 0.22, "level": 0.32}),
    ("neon", "Night neon", 0.18, 0.20, 1.00, 10, 0.018, "futuristic", "Electric cyan/blue and magenta accents with dark foundations and luminous chroma.", {"primaryHue": 190, "accentHue": 320, "targetChroma": 0.27, "level": 0.18}),
    ("marine", "Marine", 0.18, 0.20, 1.00, -8, -0.012, "natural", "Oceanic blue-green color, cool depth and balanced aquatic supporting hues.", {"primaryHue": 230, "accentHue": 175, "targetChroma": 0.13, "level": 0.55}),
    ("desert", "Desert", 0.18, 0.20, 1.00, 9, 0.012, "natural", "Sun-baked ochres, sand warmth, muted terracotta and restrained cool countertones.", {"primaryHue": 65, "accentHue": 315, "targetChroma": 0.12, "level": 0.68}),
    ("industrial", "Industrial", 0.18, 0.20, 1.00, -5, -0.025, "muted", "Low-chroma steel, concrete and oxidized-metal character with sparse warm accents.", {"primaryHue": 245, "accentHue": 55, "targetChroma": 0.035, "level": 0.46}),
    ("candy", "Candy", 0.18, 0.20, 1.00, 5, 0.085, "soft", "Bright candy pastels, sweet pink/coral warmth and clean playful secondary hues.", {"primaryHue": 350, "accentHue": 95, "targetChroma": 0.16, "level": 0.78}),
    ("stainedglass", "Stained glass", 0.18, 0.20, 1.00, 7, -0.005, "dramatic", "Bold jewel segmentation, luminous color panes and strongly separated accents.", {"primaryHue": 260, "accentHue": 25, "targetChroma": 0.23, "level": 0.48}),
    ("holographic", "Holographic", 0.18, 0.20, 1.00, 5, 0.045, "futuristic", "Iridescent hue travel, pearlescent highlights and shifting cool/warm reflections.", {"primaryHue": 200, "accentHue": 310, "targetChroma": 0.12, "level": 0.84}),
    ("aurora", "Aurora", 0.18, 0.20, 1.00, -7, 0.035, "futuristic", "Cool atmospheric greens and violets with luminous, soft-edged accent colors.", {"primaryHue": 160, "accentHue": 285, "targetChroma": 0.20, "level": 0.50}),
    ("volcanic", "Volcanic", 0.18, 0.20, 1.00, 13, -0.035, "dramatic", "Molten warm accents, dark mineral shadows and high-temperature color contrast.", {"primaryHue": 35, "accentHue": 15, "targetChroma": 0.19, "level": 0.40}),
    ("glacial", "Glacial", 0.18, 0.20, 1.00, -12, 0.055, "soft", "Cool blue/ice value range, pale highlights and restrained frozen blue-green accents.", {"primaryHue": 235, "accentHue": 190, "targetChroma": 0.075, "level": 0.82}),
    ("velvet", "Velvet", 0.18, 0.20, 1.00, 10, -0.025, "muted", "Deep, soft chroma with elegant purple/magenta undertones and subdued highlights.", {"primaryHue": 320, "accentHue": 285, "targetChroma": 0.15, "level": 0.35}),
    ("comic", "Comic", 0.18, 0.20, 1.00, 4, 0.015, "graphic", "Bold ink-like separation, energetic complementary color and punchy midtone contrast.", {"primaryHue": 25, "accentHue": 245, "targetChroma": 0.22, "level": 0.65}),
    ("sunset", "Sunset", 0.18, 0.20, 1.00, 15, 0.025, "dramatic", "Warm sunset progression with gold, coral and violet-leaning contrast.", {"sunset": True}),
    ("metal", "Metal", 0.22, 0.25, 0.45, -4, -0.02, "cinematic", "Low-chroma metallic values, strong dark/light separation and cool reflective accents.", {"metal": True}),
)


def _build_profiles() -> typing.Dict[str, typing.Dict[str, typing.Any]]:
    profiles: typing.Dict[str, typing.Dict[str, typing.Any]] = {}
    for row in STYLE_PROFILE_ROWS:
        (
            style_id,
            label,
            light,
            shadow,
            chroma,
            hue_bias,
            value_bias,
            ratio_mood,
            description,
        ) = row[:9]
        flags = dict(row[9]) if len(row) > 9 else {}
        profile: typing.Dict[str, typing.Any] = {
            "id": style_id,
            "label": label,
            "light": light,
            "shadow": shadow,
            "chroma": chroma,
            "hueBias": hue_bias,
            "valueBias": value_bias,
            "ratioWeights": RATIO_MOODS[ratio_mood],
            "description": description,
        }
        profile.update(flags)
        profiles[style_id] = profile
    return profiles


STYLE_PROFILES = _build_profiles()


def style_groups() -> typing.Tuple[typing.Tuple[str, typing.List[str]], ...]:
    illustration = [
        "whimsical", "storybook", "cozy", "dreamy", "gouache", "painterly",
        "fairytale", "folk", "retro", "cartoon", "botanical", "fairycore",
        "semireal", "portrait", "cottage", "pastel", "anime",
    ]
    mood = ["cinematic", "vintage", "editorial", "minimalist", "earthy", "nocturne"]
    material = [
        "monochrome", "graphite", "jewel", "neon", "marine", "desert",
        "industrial", "candy", "stainedglass", "holographic", "aurora",
        "volcanic", "glacial", "velvet", "comic", "sunset", "metal",
    ]
    return (
        ("Illustration styles", illustration),
        ("Mood and design styles", mood),
        ("Color and material styles", material),
    )


def _is_finite(value: typing.Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def apply_harmony_style(
    rgb: typing.Sequence[int],
    index: int,
    wheel_offset: float,
    base_hex: str,
    style_key: str,
) -> typing.Tuple[int, int, int]:
    profile = STYLE_PROFILES.get(style_key, STYLE_PROFILES["anime"])

    if style_key == "graphite":
        y = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
        value = js_round(y)
        return value, value, value

    if index == 0:
        return rgb[0], rgb[1], rgb[2]

    hex_value = rgb_to_hex(rgb[0], rgb[1], rgb[2])
    color = prop_hex_to_oklch(hex_value)
    base = prop_hex_to_oklch(base_hex)
    angle = abs(((wheel_offset % 360) + 540) % 360 - 180)
    is_complement = angle >= 145
    is_triadic = 75 <= angle < 145

    H = color["H"]
    C = color["C"] * profile["chroma"]

    if profile.get("monochrome"):
        H = base["H"]
        C = min(C, max(0.012, base["C"] * 0.78))
    else:
        hue_shift = profile["hueBias"] * (-0.42 if is_complement else 0.62 if is_triadic else 1)
        H = (H + hue_shift + 360) % 360
        if _is_finite(profile.get("primaryHue")) and _is_finite(profile.get("accentHue")):
            accent_target = (
                base["H"] + 180 + (profile["accentHue"] - profile["primaryHue"]) * 0.15 + 360
            ) % 360
            primary_target = (base["H"] + profile["primaryHue"] - 200 + 360) % 360
            H = circular_hue_blend(
                H,
                accent_target if is_complement else primary_target,
                0.22 if is_complement else 0.14,
            )
            C = C * 0.72 + profile["targetChroma"] * 0.28
        if profile.get("sunset"):
            warm_target = (35 + math.sin(base["H"] * math.pi / 180) * 24 + 360) % 360
            H = circular_hue_blend(H, warm_target, 0.18)
        if profile.get("metal"):
            C *= 0.82

    contrast_gain = clamp(
        1 + ((profile["light"] + profile["shadow"]) - 0.30) * 0.82,
        0.84,
        1.18,
    )
    value_delta = profile["valueBias"]
    if is_complement:
        value_delta -= profile["shadow"] * 0.12
    elif is_triadic:
        value_delta += (1 if index % 2 else -1) * profile["light"] * 0.085
    else:
        value_delta += profile["light"] * 0.045
    L = clamp(
        0.5 + (color["L"] - 0.5) * contrast_gain + value_delta,
        0.075,
        0.965,
    )

    if _is_finite(profile.get("level")):
        target_level = clamp(profile["level"] + (base["L"] - 0.6) * 0.22, 0.22, 0.88)
        L = L * 0.80 + target_level * 0.20
    if style_key in ("pastel", "dreamy", "candy", "glacial"):
        L = max(L, min(0.92, base["L"] + 0.035))
    if style_key in ("nocturne", "cinematic", "volcanic"):
        C = min(0.32, C * (1.04 if is_complement else 0.98))

    result = hex_to_rgb(prop_oklch_to_hex({"L": L, "C": C, "H": H}))
    return result or (0, 0, 0)
