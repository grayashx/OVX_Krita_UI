"""OmniColor Studio palette + material-response engine (pure Python port).

The math and the built-in material profiles come from the attached
OmniColor_Studio_Offline.html. The engine keeps the original style recipes and
Spanish internal role names; display text is translated through
omnicolor_strings.json.
"""

from __future__ import annotations

import inspect
import json
import math
from pathlib import Path
import typing

_HERE = Path(__file__).resolve().parent


def _load_json(name: str) -> typing.Any:
    return json.loads((_HERE / name).read_text(encoding="utf-8"))


_STRINGS = _load_json("omnicolor_strings.json")


def translate(value: str) -> str:
    return _STRINGS.get(value, value)


# ---------------------------------------------------------------------------
# Color math
# ---------------------------------------------------------------------------

def clamp(n: float, a: float = 0.0, b: float = 1.0) -> float:
    return min(b, max(a, n))


def hue(n: float) -> float:
    return (n % 360 + 360) % 360


def js_round(n: float) -> int:
    return int(math.floor(n + 0.5))


def cbrt(x: float) -> float:
    return math.copysign(abs(x) ** (1.0 / 3.0), x)


def hex_rgb(value: typing.Any):
    import re

    m = re.match(r"^#?([0-9a-f]{6})$", str(value or "").strip(), re.I)
    if not m:
        return None
    s = m.group(1)
    return [int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]


def rgb_hex(rgb: typing.Sequence[float]) -> str:
    return "#" + "".join(
        format(max(0, min(255, js_round(clamp(x) * 255))), "02X") for x in rgb
    )


def srgb_to_linear_channel(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb_channel(c: float) -> float:
    c = clamp(c)
    return 12.92 * c if c <= 0.0031308 else 1.055 * math.pow(c, 1.0 / 2.4) - 0.055


def srgb_to_linear(rgb: typing.Sequence[float]) -> typing.List[float]:
    return [srgb_to_linear_channel(x) for x in rgb]


def linear_to_srgb(rgb: typing.Sequence[float]) -> typing.List[float]:
    return [linear_to_srgb_channel(x) for x in rgb]


def linear_to_oklab(rgb: typing.Sequence[float]) -> typing.List[float]:
    r, g, b = rgb
    l = cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m = cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s = cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return [
        0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
    ]


def oklab_to_linear(lab: typing.Sequence[float]) -> typing.List[float]:
    L, a, b = lab
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
    return [
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ]


def to_oklch(rgb: typing.Sequence[float]) -> typing.List[float]:
    lin = srgb_to_linear(rgb)
    L, a, b = linear_to_oklab(lin)
    return [L, math.hypot(a, b), 0.0 if abs(a) + abs(b) < 1e-8 else hue(math.atan2(b, a) * 180 / math.pi)]


def linear_to_oklch(rgb: typing.Sequence[float]) -> typing.List[float]:
    L, a, b = linear_to_oklab(rgb)
    return [L, math.hypot(a, b), 0.0 if abs(a) + abs(b) < 1e-8 else hue(math.atan2(b, a) * 180 / math.pi)]


def raw_rgb(L: float, C: float, H: float) -> typing.List[float]:
    a = C * math.cos(H * math.pi / 180)
    b = C * math.sin(H * math.pi / 180)
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
    rgb = [
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ]
    return [12.92 * x if x <= 0.0031308 else 1.055 * math.pow(x, 1 / 2.4) - 0.055 for x in rgb]


def ok_hex(L: float, C: float, H: float) -> str:
    L = clamp(L, 0.08, 0.97)
    C = clamp(C, 0.0, 0.34)
    rgb = raw_rgb(L, C, H)
    if any(x < 0 or x > 1 for x in rgb):
        lo, hi = 0.0, C
        for _ in range(22):
            mid = (lo + hi) / 2
            t = raw_rgb(L, mid, H)
            if all(0 <= x <= 1 for x in t):
                lo = mid
            else:
                hi = mid
        rgb = raw_rgb(L, lo, H)
    return rgb_hex(rgb)


def mix_hex(a: str, b: str, t: float) -> str:
    A = hex_rgb(a)
    B = hex_rgb(b)
    if A is None or B is None:
        return a
    return rgb_hex([A[i] * (1 - t) + B[i] * t for i in range(3)])


def mix_hex_linear(a: str, b: str, t: float) -> str:
    A = hex_rgb(a)
    B = hex_rgb(b)
    if A is None or B is None:
        return a
    w = clamp(float(t))

    def decode(c):
        return c / 12.92 if c <= 0.04045 else math.pow((c + 0.055) / 1.055, 2.4)

    def encode(c):
        return 12.92 * c if c <= 0.0031308 else 1.055 * math.pow(max(0.0, c), 1 / 2.4) - 0.055

    return rgb_hex([
        encode(decode(A[i]) * (1 - w) + decode(B[i]) * w) for i in range(3)
    ])


# ---------------------------------------------------------------------------
# Styles and recipes (names are the original Spanish role names)
# ---------------------------------------------------------------------------

STYLE_LABELS: typing.List[typing.Tuple[str, str]] = [
    ("whimsical", "Whimsical"),
    ("storybook", "Storybook"),
    ("cozy", "Cozy Fantasy"),
    ("dreamy", "Dreamy / Ethereal"),
    ("gouache", "Gouache"),
    ("painterly", "Painterly Fantasy"),
    ("fairytale", "Fairytale"),
    ("folk", "Folk Art"),
    ("retro", "Retro Storybook"),
    ("cartoon", "Soft Cartoon Painterly"),
    ("botanical", "Botanical"),
    ("fairycore", "Fairycore"),
    ("semireal", "Stylized Semi-Realism"),
    ("portrait", "Portrait"),
    ("cottage", "Cottagecore"),
    ("pastel", "Pastel"),
    ("anime", "Anime"),
    ("cinematic", "Cinematic"),
    ("vintage", "Vintage"),
    ("editorial", "Editorial"),
    ("minimalist", "Minimalist"),
    ("earthy", "Earthy"),
    ("nocturne", "Nocturne"),
    ("monochrome", "Monochromatic"),
    ("graphite", "Graphite"),
    ("jewel", "Jewel tones"),
    ("neon", "Night neon"),
    ("marine", "Marine"),
    ("desert", "Desert"),
    ("industrial", "Industrial"),
    ("candy", "Candy"),
    ("stainedglass", "Stained glass"),
    ("holographic", "Holographic"),
    ("aurora", "Aurora"),
    ("volcanic", "Volcanic"),
    ("glacial", "Glacial"),
    ("velvet", "Velvet"),
    ("comic", "Comic"),
    ("sunset", "Sunset"),
    ("metal", "Metal"),
]
STYLE_LABEL_BY_ID = dict(STYLE_LABELS)

STYLES: typing.Dict[str, typing.Dict[str, float]] = {
    "whimsical": {"light": .16, "shadow": .11, "chroma": 1.03, "reflect": .56},
    "pastel": {"light": .19, "shadow": .075, "chroma": .57, "reflect": .38},
    "storybook": {"light": .16, "shadow": .13, "chroma": .78, "reflect": .4},
    "cozy": {"light": .15, "shadow": .11, "chroma": .8, "reflect": .42},
    "dreamy": {"light": .19, "shadow": .11, "chroma": .66, "reflect": .48},
    "gouache": {"light": .15, "shadow": .17, "chroma": .73, "reflect": .36},
    "painterly": {"light": .17, "shadow": .19, "chroma": .94, "reflect": .55},
    "fairytale": {"light": .18, "shadow": .16, "chroma": 1.04, "reflect": .66},
    "folk": {"light": .13, "shadow": .17, "chroma": 1.02, "reflect": .45},
    "retro": {"light": .13, "shadow": .18, "chroma": .69, "reflect": .36},
    "cartoon": {"light": .18, "shadow": .13, "chroma": .81, "reflect": .48},
    "botanical": {"light": .14, "shadow": .15, "chroma": .78},
    "fairycore": {"light": .19, "shadow": .19, "chroma": .92},
    "semireal": {"light": .16, "shadow": .18, "chroma": .74},
    "portrait": {"light": .15, "shadow": .17, "chroma": .72},
    "cottage": {"light": .15, "shadow": .14, "chroma": .65},
    "anime": {"light": .18, "shadow": .18, "chroma": .95},
    "cinematic": {"light": .19, "shadow": .24, "chroma": .88},
    "vintage": {"light": .13, "shadow": .16, "chroma": .55},
    "editorial": {"light": .15, "shadow": .17, "chroma": .9},
    "minimalist": {"light": .12, "shadow": .14, "chroma": .53},
    "earthy": {"light": .13, "shadow": .17, "chroma": .59},
    "nocturne": {"light": .2, "shadow": .21, "chroma": .78},
}

VOLUME_ROLES: typing.Dict[str, typing.Dict[str, typing.Any]] = {
    "storybook": {"deep": "Sombra profunda", "soft": "Sombra suave", "light": "Luz cálida", "high": "Luz crema", "bounce": "Color secundario"},
    "cozy": {"deep": "Sombra profunda", "soft": "Sombra suave cálida", "light": "Luz cálida", "high": "Luz dorada", "bounce": "Contraste frío"},
    "dreamy": {"deep": "Sombra profunda", "soft": "Sombra atmosférica", "light": "Tono de niebla", "high": "Glow", "bounce": "Reflejo pastel", "reflection": True, "ambient": "Luz ambiental"},
    "gouache": {"deep": "Base oscura", "soft": "Base oscura", "light": "Base clara", "high": "Claro neutro", "bounce": "Complementario apagado"},
    "painterly": {"deep": "Sombra profunda", "soft": "Sombra de forma", "light": "Luz ambiental", "high": "Luz principal", "bounce": "Luz reflejada", "reflection": True, "ambient": "Luz ambiental"},
    "fairytale": {"deep": "Sombra profunda", "soft": "Sombra fría", "light": "Luz dorada", "high": "Luz mágica", "bounce": "Reflejo mágico", "reflection": True},
    "folk": {"deep": "Base oscura", "soft": "Base oscura", "light": "Base clara", "high": "Base clara", "bounce": "Secundario análogo", "decorative": True},
    "retro": {"deep": "Tinta", "soft": "Oscuro de base", "light": "Claro impreso", "high": "Papel envejecido", "bounce": "Complementario apagado"},
    "cartoon": {"deep": "Sombra profunda", "soft": "Sombra suave", "light": "Luz suave", "high": "Highlight", "bounce": "Luz reflejada", "reflection": True, "ambient": "Color ambiental"},
    "pastel": {"deep": "Sombra pastel", "soft": "Sombra pastel", "light": "Claro cálido", "high": "Claro frío", "bounce": "Complementario pastel"},
    "botanical": {"deep": "Oscuro vegetal", "soft": "Variación natural", "light": "Claro vegetal", "high": "Floral cálido", "bounce": "Verde follaje"},
    "fairycore": {"deep": "Sombra bosque", "soft": "Verde profundo", "light": "Luz bioluminiscente", "high": "Glow mágico", "bounce": "Floral mágico"},
    "semireal": {"deep": "Sombra profunda", "soft": "Sombra de forma", "light": "Luz ambiental", "high": "Luz local", "bounce": "Luz reflejada", "reflection": True, "ambient": "Luz ambiental"},
    "portrait": {"deep": "Sombra profunda", "soft": "Sombra suave", "light": "Piel iluminada", "high": "Highlight de piel", "bounce": "Luz reflejada", "reflection": True},
    "cottage": {"deep": "Tierra oscura", "soft": "Base suavizada", "light": "Tierra clara", "high": "Crema", "bounce": "Floral suave"},
    "anime": {"deep": "Sombra profunda", "soft": "Sombra principal", "light": "Luz", "high": "Highlight", "bounce": "Luz reflejada", "reflection": True, "ambient": "Color ambiental"},
    "cinematic": {"deep": "Sombra profunda", "soft": "Sombra ambiental", "light": "Luz de relleno", "high": "Luz principal", "bounce": "Luz de borde", "ambient": "Sombra ambiental"},
    "vintage": {"deep": "Oscuro apagado", "soft": "Medio tono cálido", "light": "Claro cálido", "high": "Crema envejecido", "bounce": "Complementario envejecido"},
    "editorial": {"deep": "Oscuro gráfico", "soft": "Neutro oscuro", "light": "Claro editorial", "high": "Neutro claro", "bounce": "Acento principal", "decorative": True},
    "minimalist": {"deep": "Neutro oscuro", "soft": "Base oscura", "light": "Base clara", "high": "Neutro cálido claro", "bounce": "Acento", "decorative": True},
    "earthy": {"deep": "Tierra oscura", "soft": "Arcilla", "light": "Arena", "high": "Crema natural", "bounce": "Contraste mineral"},
    "nocturne": {"deep": "Oscuro cromático", "soft": "Sombra profunda", "light": "Luz ambiental fría", "high": "Luz lunar", "bounce": "Glow / acento"},
}

FALLBACK_ROLE_IDS = ["base", "midtone", "light", "high", "soft", "deep", "bounce", "complementary", "accent_a", "accent_b"]
ROLE_HINT_LABELS = {
    "base": "Selected color",
    "midtone": "Base variation",
    "light": "Lighting and value",
    "high": "Lighting and value",
    "soft": "Depth",
    "deep": "Depth",
    "bounce": "Environmental light",
    "ambient": "Environmental light",
    "complementary": "Detail and contrast",
    "accent_a": "Detail and contrast",
    "accent_b": "Detail and contrast",
    "support": "Supporting color",
}


def role_id_for(index: int, style_id: str, legacy_name: str = "") -> str:
    table = VOLUME_ROLES.get(style_id)
    if table:
        for role_id in ("deep", "soft", "light", "high", "bounce", "ambient"):
            if table.get(role_id) and table.get(role_id) == legacy_name:
                return role_id
    return FALLBACK_ROLE_IDS[index] if index < len(FALLBACK_ROLE_IDS) else "support"


def _recipe_args(base, L, C, H, angle, up, down, c):
    def v(delta, mult, offset):
        return ok_hex(L + delta, c * mult, hue(H + offset))

    return {"base": base, "L": L, "C": C, "H": H, "angle": angle, "up": up, "down": down, "c": c, "v": v}


def _r_botanical(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Variación natural", v(.035, .75, angle)), ("Claro vegetal", v(up, .59, angle * .6)), ("Oscuro vegetal", v(-down * 1.25, .7, -angle * .7)), ("Verde follaje", ok_hex(clamp(L + .02, .43, .77), .11, 145)), ("Verde profundo", ok_hex(clamp(L - down * 1.2, .2, .51), .09, 155)), ("Tierra", ok_hex(clamp(L - .04, .35, .71), .075, 62)), ("Floral cálido", ok_hex(clamp(L + .09, .51, .85), .14, 18)), ("Floral frío", ok_hex(clamp(L + .06, .46, .82), .12, 290)), ("Neutro natural", ok_hex(clamp(L + .13, .58, .9), .027, 90))]


def _r_fairycore(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Variación orgánica", v(.04, .74, angle)), ("Verde encantado", ok_hex(clamp(L + .13, .59, .87), .14, 155)), ("Verde profundo", ok_hex(clamp(L - down * 1.35, .18, .52), .1, 162)), ("Luz bioluminiscente", ok_hex(clamp(L + up * .65, .67, .92), .11, 175)), ("Glow mágico", ok_hex(clamp(L + up * .47, .61, .88), .19, 188)), ("Sombra bosque", ok_hex(clamp(L - down * 1.5, .15, .45), .12, 218)), ("Floral mágico", ok_hex(clamp(L + .1, .57, .88), .16, 303)), ("Hongo / tierra", ok_hex(clamp(L - .025, .41, .75), .12, 40)), ("Contraste feérico", v(.095, 1.08, 160))]


def _r_semireal(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Medio tono cálido", v(.035, .82, angle * .5)), ("Medio tono frío", v(-.025, .78, -angle * .5)), ("Luz local", v(up, .7, angle * .45)), ("Luz ambiental", v(up * .65, .53, -angle * .85)), ("Sombra de forma", v(-down * .75, .78, -angle * .65)), ("Sombra profunda", v(-down * 1.45, .7, -angle)), ("Luz reflejada", v(-down * .25, .65, -angle * 1.25)), ("Acento de temperatura", v(.025, .8, angle * 1.6)), ("Oscuro cromático", v(-down * 1.8, .54, -angle * .6))]


def _r_portrait(base, L, C, H, angle, up, down, c, v):
    warm = hue(H + angle * .55)
    cool = hue(H - angle * .65)

    def skin(d, m, h):
        return ok_hex(clamp(L + d, .11, .95), clamp(c * m, .012, .19), h)

    temperature = "neutral" if C < .04 else ("warm" if 25 <= H <= 125 else ("cool" if H >= 325 or H < 15 else "neutral"))
    blush_target = (31 if L < .52 else 39) if temperature == "warm" else ((350 if L < .52 else 358) if temperature == "cool" else 10)
    hue_distance = (blush_target - H + 540) % 360 - 180
    blush_hue = hue(H + hue_distance * (.9 if temperature == "neutral" else .72))
    blush_L = clamp(L + (-.065 if L > .75 else (-.04 if L > .55 else (0 if L > .4 else .045))), .2, .91)
    blush_C = clamp(max(C * 1.3, .1), .1, .17)
    blush = mix_hex(base, ok_hex(blush_L, blush_C, blush_hue), .85)
    return [("Piel base", base), ("Piel iluminada", skin(up * .75, .83, warm)), ("Highlight de piel", skin(up * 1.4, .48, warm)), ("Medio tono cálido", skin(.015, 1.16, warm)), ("Medio tono frío", skin(-.03, .87, cool)), ("Sombra suave", skin(-down * .75, .9, cool)), ("Sombra profunda", skin(-down * 1.45, .95, hue(H - angle * .9))), ("Rubor", blush), ("Luz reflejada", skin(-down * .3, .78, hue(H - angle * 1.1))), ("Oscuro de rasgos", skin(-down * 1.75, 1.02, hue(H - angle * .5)))]


def _r_cottage(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Base suavizada", v(.04, .59, angle * .3)), ("Crema", ok_hex(clamp(L + up * 1.6, .78, .95), .029, 83)), ("Tierra clara", ok_hex(clamp(L + .09, .57, .86), .07, 68)), ("Tierra oscura", ok_hex(clamp(L - down * 1.35, .21, .51), .074, 51)), ("Verde salvia", ok_hex(clamp(L + .04, .48, .78), .075, 145)), ("Verde profundo", ok_hex(clamp(L - down * 1.15, .22, .5), .08, 148)), ("Floral suave", ok_hex(clamp(L + .12, .61, .86), .09, 350)), ("Acento cálido", ok_hex(clamp(L + .015, .46, .77), .12, 43)), ("Neutro rústico", ok_hex(clamp(L + .045, .49, .82), .035, 72))]


def _r_anime(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Base secundaria", v(.035, .88, angle * .65)), ("Luz", v(up, .72, angle * .5)), ("Highlight", v(up * 1.55, .48, angle * .75)), ("Sombra principal", v(-down * .95, .98, -angle * 1.1)), ("Sombra profunda", v(-down * 1.6, .9, -angle * 1.25)), ("Luz reflejada", v(-down * .22, .85, 165)), ("Color ambiental", v(.045, .62, -75)), ("Acento complementario", v(.035, .94, 180)), ("Oscuro de línea", v(-down * 1.9, .61, -angle * .8))]


def _r_cinematic(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Color dominante", v(-.04, .8, -angle * .55)), ("Color secundario", v(.025, .77, angle * 2.2)), ("Luz principal", v(up * 1.2, .85, angle * 2.1)), ("Luz de relleno", v(up * .7, .6, -angle * 2)), ("Sombra ambiental", v(-down * .8, .73, -angle * 1.2)), ("Sombra profunda", v(-down * 1.5, .79, -angle * 1.5)), ("Luz de borde", v(up * 1.55, .92, 155)), ("Acento complementario", v(.05, .93, 180)), ("Negro cromático", v(-down * 1.95, .7, -angle * .8))]


def _r_vintage(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Variación apagada", v(.035, .52, angle * .6)), ("Claro cálido", ok_hex(clamp(L + up, .67, .91), .035, 75)), ("Medio tono cálido", v(.02, .59, angle * .7)), ("Oscuro apagado", v(-down * 1.2, .47, -angle * .5)), ("Complementario envejecido", v(-.025, .42, 180)), ("Mostaza / ocre", ok_hex(clamp(L - .02, .45, .76), .11, 83)), ("Terracota", ok_hex(clamp(L - .055, .4, .69), .11, 42)), ("Verde / azul vintage", ok_hex(clamp(L - .05, .39, .71), .08, 190)), ("Crema envejecido", ok_hex(clamp(L + up * 1.55, .75, .93), .025, 79))]


def _r_editorial(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Secundario", v(.03, .83, angle * 2.7)), ("Análogo", v(-.02, .8, -angle * 1.35)), ("Complementario", v(-.025, .8, 180)), ("Acento principal", v(.12, 1.08, 120)), ("Acento secundario", v(.06, .95, 240)), ("Claro editorial", v(up * 1.5, .31, angle * .4)), ("Neutro claro", ok_hex(clamp(L + .22, .76, .94), .019, H)), ("Neutro oscuro", ok_hex(clamp(L - down * 1.15, .22, .47), .031, H)), ("Oscuro gráfico", ok_hex(clamp(L - down * 1.9, .13, .32), .05, H))]


def _r_minimalist(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Base clara", v(up, .51, angle * .1)), ("Base oscura", v(-down, .56, -angle * .1)), ("Análogo suave", v(.035, .5, angle * 1.4)), ("Secundario apagado", v(-.025, .39, -angle * 2)), ("Acento", v(.075, .92, 180)), ("Neutro cálido claro", ok_hex(clamp(L + .22, .74, .93), .018, 72)), ("Neutro frío claro", ok_hex(clamp(L + .14, .67, .9), .018, 235)), ("Neutro medio", ok_hex(clamp(L - .025, .37, .72), .018, H)), ("Neutro oscuro", ok_hex(clamp(L - down * 1.45, .19, .4), .032, H))]


def _r_earthy(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Base apagada", v(.025, .53, angle * .3)), ("Arena", ok_hex(clamp(L + up * .68, .64, .89), .045, 77)), ("Arcilla", ok_hex(clamp(L - .02, .45, .76), .091, 48)), ("Terracota", ok_hex(clamp(L - .07, .38, .7), .12, 37)), ("Ocre", ok_hex(clamp(L + .02, .47, .78), .11, 82)), ("Oliva", ok_hex(clamp(L - .05, .34, .69), .075, 119)), ("Tierra oscura", ok_hex(clamp(L - down * 1.5, .19, .43), .061, 57)), ("Contraste mineral", ok_hex(clamp(L - .035, .36, .69), .07, 218)), ("Crema natural", ok_hex(clamp(L + up * 1.05, .72, .92), .028, 84))]


def _r_nocturne(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Medio tono oscuro", v(-down * .9, .66, -angle * .3)), ("Azul / violeta ambiental", ok_hex(clamp(L - .1, .25, .55), .1, 265)), ("Sombra profunda", v(-down * 1.5, .72, -angle * .8)), ("Oscuro cromático", ok_hex(clamp(L - down * 2, .1, .28), .085, 257)), ("Luz lunar", ok_hex(clamp(L + up * .65, .62, .91), .055, 240)), ("Luz ambiental fría", ok_hex(clamp(L + up * .43, .49, .83), .11, 212)), ("Luz cálida artificial", ok_hex(clamp(L + up * .8, .62, .92), .12, 76)), ("Glow / acento", ok_hex(clamp(L + up, .68, .95), .17, hue(H + 145))), ("Contraste nocturno", v(.025, .9, 180))]


TAILORED = {
    "botanical": _r_botanical, "fairycore": _r_fairycore, "semireal": _r_semireal,
    "portrait": _r_portrait, "cottage": _r_cottage, "anime": _r_anime,
    "cinematic": _r_cinematic, "vintage": _r_vintage, "editorial": _r_editorial,
    "minimalist": _r_minimalist, "earthy": _r_earthy, "nocturne": _r_nocturne,
}


def _r_storybook(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Variación de base", v(.04, .8, angle * .3)), ("Luz cálida", mix_hex(v(up, .65, angle * .5), "#FFE8B2", .32)), ("Luz crema", mix_hex(v(up * 1.55, .31, angle), "#FFF3DB", .38)), ("Sombra suave", v(-down * .65, .78, -angle * .5)), ("Sombra profunda", v(-down * 1.35, .66, -angle)), ("Color secundario", v(.015, .7, angle * 2)), ("Acento cálido", ok_hex(clamp(L + .075, .52, .84), .15, 55)), ("Acento frío", ok_hex(clamp(L - .01, .43, .78), .13, 225)), ("Neutro coloreado", ok_hex(clamp(L + .08, .42, .86), .045, hue(H + 25)))]


def _r_cozy(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Variación cálida", v(.04, .79, angle * .6)), ("Luz cálida", mix_hex(v(up, .66, angle * .5), "#FFE0A5", .42)), ("Luz dorada", ok_hex(clamp(L + up * 1.4, .65, .93), .095, 83)), ("Sombra suave cálida", v(-down * .7, .75, angle * .4)), ("Sombra profunda", v(-down * 1.4, .66, angle * .8)), ("Neutro terroso", ok_hex(clamp(L - .1, .32, .67), .065, 55)), ("Natural / vegetal", ok_hex(clamp(L + .015, .46, .77), .105, 145)), ("Acento mágico", ok_hex(clamp(L + .11, .63, .86), .16, hue(H + 165))), ("Contraste frío", ok_hex(L - .035, c * .75, 230))]


def _r_dreamy(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Base suavizada", v(.055, .63, angle * .2)), ("Tono de niebla", v(up * 1.6, .19, angle * .5)), ("Glow", v(up * 1.35, .52, angle * 1.2)), ("Luz ambiental", v(up * .7, .39, -angle * 2)), ("Sombra atmosférica", v(-down * .72, .52, -angle * .8)), ("Sombra profunda", v(-down * 1.5, .65, -angle * 1.4)), ("Reflejo pastel", v(.05, .55, 160)), ("Acento luminoso", ok_hex(clamp(L + .2, .72, .94), .105, hue(H + 120))), ("Contraste profundo", v(-down * 1.8, .76, 175))]


def _r_gouache(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Base clara", v(up * .65, .69, angle * .1)), ("Base oscura", v(-down * .75, .76, -angle * .1)), ("Variación cálida", v(.025, .72, angle)), ("Variación fría", v(-.025, .72, -angle)), ("Complementario apagado", v(-.025, .42, 180)), ("Acento cálido", ok_hex(clamp(L + .035, .5, .79), .12, 51)), ("Acento frío", ok_hex(clamp(L - .02, .42, .75), .11, 225)), ("Claro neutro", ok_hex(clamp(L + up * 1.4, .73, .93), .027, 80)), ("Oscuro cromático", v(-down * 1.55, .61, -angle * .8))]


def _r_painterly(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Medio tono cálido", v(.04, .85, angle * .55)), ("Medio tono frío", v(-.03, .84, -angle * .55)), ("Luz principal", v(up, .81, angle * .4)), ("Luz ambiental", v(up * .77, .59, -angle * .75)), ("Sombra de forma", v(-down * .7, .88, -angle * .55)), ("Sombra profunda", v(-down * 1.45, .74, -angle * 1.15)), ("Luz reflejada", v(-down * .25, .83, 175)), ("Temperatura opuesta", v(-.01, .79, 180)), ("Oscuro cromático", v(-down * 1.8, .77, -angle * 1.3))]


def _r_fairytale(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Color secundario", v(.05, .83, angle * 1.7)), ("Luz dorada", mix_hex(v(up, .68, angle * .5), "#FFD88A", .3)), ("Luz mágica", v(up * 1.5, .67, 135)), ("Sombra fría", v(-down * .75, .88, -angle * 1.6)), ("Sombra profunda", v(-down * 1.45, .84, -angle * 1.3)), ("Reflejo mágico", v(.045, 1.03, 180)), ("Complementario", v(-.01, .9, 180)), ("Acento floral", ok_hex(clamp(L + .1, .58, .86), .15, 355)), ("Acento fantástico", v(.08, 1.05, 120))]


def _r_folk(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Secundario análogo", v(.025, .94, angle * 2)), ("Complementario", v(-.015, .94, 180)), ("Base clara", v(up * 1.2, .72, angle * .15)), ("Base oscura", v(-down * 1.2, .82, -angle * .15)), ("Tríada A", v(.035, .99, 120)), ("Tríada B", v(.035, .99, 240)), ("Acento cálido", ok_hex(clamp(L + .06, .53, .82), .17, 55)), ("Acento frío", ok_hex(clamp(L + .015, .45, .8), .15, 230)), ("Neutro decorativo", ok_hex(clamp(L + .09, .55, .86), .04, hue(H + 30)))]


def _r_retro(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Base envejecida", v(.03, .66, angle * .2)), ("Secundario apagado", v(.01, .62, angle * 2)), ("Complementario apagado", v(-.025, .43, 180)), ("Claro impreso", v(up * 1.25, .34, angle * .4)), ("Oscuro de base", v(-down * .9, .66, -angle * .4)), ("Acento cálido retro", ok_hex(clamp(L + .03, .5, .79), .11, 50)), ("Acento frío retro", ok_hex(clamp(L - .01, .39, .74), .1, 220)), ("Tinta", ok_hex(clamp(L - down * 1.8, .17, .38), .055, hue(H - 25))), ("Papel envejecido", mix_hex(ok_hex(clamp(L + up * 1.45, .75, .93), .025, 85), "#F4E7C8", .5))]


def _r_cartoon(base, L, H, angle, up, down, c, v):
    return [("Base", base), ("Medio tono", v(.04, .78, angle * .2)), ("Luz suave", v(up, .57, angle * .55)), ("Highlight", v(up * 1.5, .39, angle)), ("Sombra suave", v(-down * .65, .77, -angle * .6)), ("Sombra profunda", v(-down * 1.35, .72, -angle * 1.2)), ("Luz reflejada", v(-down * .22, .73, 175)), ("Color ambiental", v(.075, .45, -75)), ("Acento complementario", v(-.01, .79, 180)), ("Oscuro de contorno", v(-down * 1.75, .62, -angle * .8))]


def _r_pastel(base, L, H, angle, up, down, c, v):
    return [("Base pastel", base), ("Análogo cálido", v(.035, .53, angle * 1.4)), ("Análogo frío", v(.025, .5, -angle * 1.4)), ("Claro cálido", v(up, .33, angle * .6)), ("Claro frío", v(up * 1.3, .29, -angle * .8)), ("Sombra pastel", v(-down * .9, .51, -angle * .65)), ("Complementario pastel", v(.025, .43, 180)), ("Acento rosa / coral", ok_hex(clamp(L + .09, .58, .87), .09, 18)), ("Acento azul / verde", ok_hex(clamp(L + .04, .55, .83), .09, 190)), ("Neutro pastel", ok_hex(clamp(L + .15, .66, .91), .025, H))]


REFINED = {
    "storybook": _r_storybook, "cozy": _r_cozy, "dreamy": _r_dreamy,
    "gouache": _r_gouache, "painterly": _r_painterly, "fairytale": _r_fairytale,
    "folk": _r_folk, "retro": _r_retro, "cartoon": _r_cartoon, "pastel": _r_pastel,
}

ADDED_STYLE_PROFILES = {
    "jewel": (145, 285, .22, .32), "neon": (190, 320, .27, .18), "marine": (230, 175, .13, .55),
    "desert": (65, 315, .12, .68), "industrial": (245, 55, .035, .46), "candy": (350, 95, .16, .78),
    "stainedglass": (260, 25, .23, .48), "holographic": (200, 310, .12, .84), "aurora": (160, 285, .20, .50),
    "volcanic": (35, 15, .19, .40), "glacial": (235, 190, .075, .82), "velvet": (320, 285, .15, .35),
    "comic": (25, 245, .22, .65),
}

NEW_STYLE_ROLES = ["Base", "Medio tono", "Luz suave", "Luz intensa", "Sombra suave", "Sombra profunda", "Reflejo", "Complementario", "Tríada A", "Tríada B"]


def _themed(fn):
    def recipe(base, L, C, H, angle, up, down, c, v):
        return list(zip(NEW_STYLE_ROLES, fn(base, L, C, H, up, down)))
    return recipe


def _added_recipe(primary, accent, chroma, level):
    def fn(base, L, C, H, up, down):
        main = hue(H + primary - 200)
        secondary = hue(H + 180 + (accent - primary) * .15)
        accent_level = clamp(level + (L - .6) * .22, .22, .88)
        return [base, ok_hex(clamp(L + .045, .22, .87), chroma * .72, H),
                ok_hex(clamp(L + up, .55, .93), chroma * .45, H), ok_hex(clamp(L + up * 1.6, .8, .98), chroma * .16, H),
                ok_hex(clamp(L - down, .18, .58), chroma * .65, H), ok_hex(clamp(L - down * 1.7, .08, .3), chroma * .4, H),
                ok_hex(clamp(accent_level + .12, .35, .9), chroma * .7, main), ok_hex(accent_level, chroma, secondary),
                ok_hex(clamp(accent_level + .15, .4, .92), chroma, hue(H + 120)), ok_hex(clamp(accent_level - .12, .2, .8), chroma * .7, hue(H + 240))]
    return _themed(fn)


def _r_metal(base, L, C, H, up, down):
    chroma = min(C * .48, .085)
    return [base, ok_hex(clamp(L + .035, .3, .75), chroma, H),
            ok_hex(clamp(L + up, .7, .9), chroma * .45, H), ok_hex(.985, chroma * .08, H),
            ok_hex(clamp(L - down, .18, .45), chroma * .65, H), ok_hex(.075, chroma * .35, H),
            ok_hex(clamp(L + .2, .6, .87), chroma * .7, hue(H + 25)),
            ok_hex(clamp(L - .08, .28, .65), chroma * .8, hue(H + 180)),
            ok_hex(clamp(L + .1, .48, .8), chroma * .5, hue(H - 30)),
            ok_hex(clamp(L - .18, .16, .4), chroma * .6, hue(H + 35))]


def _r_neon(base, L, C, H, up, down):
    shift = (L - .55) * .08
    return [base, ok_hex(.58 + shift, .2, H), ok_hex(.78 + shift, .25, hue(H + 22)), ok_hex(.88, .16, hue(H - 18)), ok_hex(.27, .11, H), ok_hex(.12, .065, hue(H - 25)), ok_hex(.76, .22, hue(H + 65)), ok_hex(.72, .25, hue(H + 180)), ok_hex(.8, .22, hue(H + 120)), ok_hex(.68, .24, hue(H + 240))]


def _r_candy(base, L, C, H, up, down):
    shift = (L - .65) * .12
    return [base, ok_hex(.76 + shift, .095, H), ok_hex(.87, .065, hue(H + 15)), ok_hex(.96, .022, H), ok_hex(.55 + shift, .075, hue(H - 12)), ok_hex(.36, .065, H), ok_hex(.84 + shift, .09, hue(H + 40)), ok_hex(.83 + shift, .065, hue(H + 180)), ok_hex(.79 + shift, .105, hue(H + 90)), ok_hex(.88 + shift, .075, hue(H - 70))]


def _r_holographic(base, L, C, H, up, down):
    offsets = [0, 35, 80, -25, -70, 125, 180, 235, 295]
    lights = [.78, .88, .96, .65, .44, .84, .81, .9, .75]
    return [base] + [ok_hex(clamp(lights[i] + (L - .65) * .08, .3, .97), .035 if i == 2 else .095 + (i % 3) * .02, hue(H + offsets[i])) for i in range(9)]


def _r_sunset(base, L, C, H, up, down):
    warm = hue(35 + math.sin(H * math.pi / 180) * 24)
    shift = (L - .6) * .13
    return [base, ok_hex(.7 + shift, .13, warm), ok_hex(.85, .105, hue(warm + 25)), ok_hex(.96, .035, hue(warm + 45)), ok_hex(.43 + shift, .11, hue(H - 35)), ok_hex(.22, .065, hue(H - 60)), ok_hex(.76 + shift, .15, hue(warm - 20)), ok_hex(.58 + shift, .12, hue(H + 180)), ok_hex(.68 + shift, .14, hue(warm - 55)), ok_hex(.48 + shift, .1, hue(H + 90))]


STYLES.update({
    "monochrome": {"light": .18, "shadow": .2, "chroma": 1},
    "graphite": {"light": .18, "shadow": .2, "chroma": 0},
    "sunset": {"light": .18, "shadow": .2, "chroma": 1},
    "metal": {"light": .22, "shadow": .25, "chroma": .45},
})
for _id, (_p, _a, _c, _l) in ADDED_STYLE_PROFILES.items():
    STYLES[_id] = {"light": .18, "shadow": .2, "chroma": 1}
    TAILORED[_id] = _added_recipe(_p, _a, _c, _l)
TAILORED["metal"] = _themed(_r_metal)
TAILORED["neon"] = _themed(_r_neon)
TAILORED["candy"] = _themed(_r_candy)
TAILORED["holographic"] = _themed(_r_holographic)
TAILORED["sunset"] = _themed(_r_sunset)


def _find(items, name):
    for item in items:
        if item[0] == name:
            return item
    return None


def balance_palette(items, roles):
    find = lambda name: _find(items, name)
    lch = lambda hexv: to_oklch(hex_rgb(hexv))

    def color_at(hexv, L):
        _, C, H = lch(hexv)
        return ok_hex(L, C, H)

    light = find(roles.get("light")) if roles else None
    high = find(roles.get("high")) if roles else None
    soft = find(roles.get("soft")) if roles else None
    deep = find(roles.get("deep")) if roles else None
    baseL = lch(items[0][2])[0]
    if light and high and light is not high:
        a = lch(light[2])[0]
        b = lch(high[2])[0]
        if b < a + .045:
            if a > .92:
                light[2] = color_at(light[2], .92)
                a = lch(light[2])[0]
            high[2] = color_at(high[2], min(.97, a + .05))
    if soft and deep and soft is not deep:
        a = lch(soft[2])[0]
        b = lch(deep[2])[0]
        if b > a - .04:
            if a < .13:
                soft[2] = color_at(soft[2], .14)
                a = lch(soft[2])[0]
            deep[2] = color_at(deep[2], max(.08, a - .05))

    def point(hexv):
        L, C, H = lch(hexv)
        r = H * math.pi / 180
        return [L, C * math.cos(r), C * math.sin(r)]

    def distance(a, b):
        return math.sqrt(sum((a[k] - b[k]) ** 2 for k in range(3)))

    def valid(item, hexv):
        L = lch(hexv)[0]
        if item is light and high and light is not high:
            return L <= lch(high[2])[0] - .035 and (baseL >= .94 or L >= baseL + .008)
        if item is high and light and light is not high:
            return L >= lch(light[2])[0] + .035
        if item is soft and deep and soft is not deep:
            return L >= lch(deep[2])[0] + .035 and (baseL <= .12 or L <= baseL - .008)
        if item is deep and soft and soft is not deep:
            return L <= lch(soft[2])[0] - .035
        return True

    for i in range(1, len(items)):
        item = items[i]
        current = item[2]
        prior = [point(p[2]) for p in items[:i]]

        def separation(hexv):
            return min(distance(point(hexv), p) for p in prior)

        if separation(current) >= .03:
            continue
        L, C, H = lch(current)
        candidates = []
        for d in (-.09, -.065, -.04, .04, .065, .09):
            candidates.append(ok_hex(L + d, C, H))
        for d in (-36, -20, 20, 36):
            candidates.append(ok_hex(L, C, hue(H + d)))
        for d in (-.04, .04):
            for h in (-18, 18):
                candidates.append(ok_hex(L + d, C, hue(H + h)))
        for factor in (.55, 1.3):
            candidates.append(ok_hex(L, C * factor, H))
        choices = [
            {"hex": hx, "d": separation(hx), "shift": distance(point(hx), point(current))}
            for hx in candidates if valid(item, hx)
        ]
        qualified = sorted([x for x in choices if x["d"] >= .03], key=lambda x: x["shift"])
        selected = qualified[0] if qualified else (sorted(choices, key=lambda x: x["d"], reverse=True)[0] if choices else None)
        if selected and selected["d"] > separation(current):
            item[2] = selected["hex"]
    return items


def generate_base_palette(
    base_hex: str,
    style_id: str = "whimsical",
    light_power: int = 40,
    depth_value: int = 28,
    shift_value: int = 30,
    use_light: bool = False,
    light_color: str = "#FFE3A1",
    use_ambient: bool = False,
    ambient_color: str = "#4EC9BD",
) -> typing.List[typing.Dict[str, typing.Any]]:
    """Port of Swatch Tool computePalette with no locks/edits."""
    style_id = style_id if style_id in STYLES else "whimsical"
    rgb = hex_rgb(base_hex)
    if rgb is None:
        return []
    base_hex = rgb_hex(rgb)
    L, C, H = to_oklch(rgb)
    style = STYLES[style_id]
    angle = float(shift_value)
    depth = float(depth_value) / 100.0
    light_power = float(light_power) / 100.0
    down = style["shadow"] * (.45 + depth * 1.35)
    up = style["light"] * (.45 + light_power * 1.35)
    c = max(C, .055) * style["chroma"]
    if style_id == "whimsical":
        light_factor = clamp((L - .18) / .55, 0, 1)
        reflection_L = clamp(.30 + L * .62, .40, .84)
        reflection_C = clamp(.018 + C * (.18 + .42 * light_factor) + .035 * light_factor, .025, .20)
        reflection = ok_hex(reflection_L, reflection_C, hue(H + 180))
    else:
        reflection = ok_hex(L - down * .36, c * style.get("reflect", .55), hue(H + 180))

    items = [
        ["Base", "Color elegido", base_hex],
        ["Medio tono", "Transición", ok_hex(L + .055, c * .9, hue(H + angle * .25))],
        ["Luz suave", "Análoga cálida", ok_hex(L + up, c * .75, hue(H + angle * .65))],
        ["Luz intensa", "Análoga cálida", ok_hex(L + up * 1.5, c * .48, hue(H + angle * 1.4))],
        ["Sombra suave", "Análoga fría", ok_hex(L - down * .65, c * .96, hue(H - angle * .75))],
        ["Sombra profunda", "Análoga fría", ok_hex(L - down * 1.3, c * .92, hue(H - angle * 1.55))],
        ["Reflejo", ("Complementario suave" if L < .45 else "Complementario vibrante") if style_id == "whimsical" else "Complementario suave", reflection],
        ["Complementario", "Contraste", ok_hex(L - .025, c * .96, hue(H + 180))],
        ["Tríada A", "Acento", ok_hex(L + .02, c * .95, hue(H + 120))],
        ["Tríada B", "Acento", ok_hex(L + .02, c * .95, hue(H + 240))],
    ]

    roles = VOLUME_ROLES.get(style_id)

    def v(delta, mult, offset):
        return ok_hex(L + delta, c * mult, hue(H + offset))

    recipe = TAILORED.get(style_id) or REFINED.get(style_id)
    if recipe:
        args = _recipe_args(base_hex, L, C, H, angle, up, down, c)
        accepted = inspect.signature(recipe).parameters
        call_args = {key: value for key, value in args.items() if key in accepted}
        items = [[name, "", hx] for name, hx in recipe(**call_args)]

    tonal = style_id in ("monochrome", "graphite")
    if tonal:
        tonal_base = rgb_hex([.2126 * rgb[0] + .7152 * rgb[1] + .0722 * rgb[2]] * 3) if style_id == "graphite" else base_hex
        brightness = sum(hex_rgb(tonal_base)) / 3
        levels = [math.pow(i / 9, .8 + depth - light_power * .5) for i in range(10)]
        nearest = 0
        for i, value in enumerate(levels):
            if abs(value - brightness) < abs(levels[nearest] - brightness):
                nearest = i
        expanded = [["Base", "Color elegido", tonal_base]]
        for i, value in enumerate(levels):
            if i == nearest:
                continue
            if value > brightness:
                expanded.append([
                    "Luz " + str(i + 1), "Luz",
                    mix_hex(tonal_base, "#FFFFFF", (value - brightness) / (1 - brightness)),
                ])
            else:
                expanded.append([
                    "Sombra " + str(i + 1), "Sombra",
                    mix_hex(tonal_base, "#000000", (1 - value / brightness) if brightness else 0),
                ])
        items = expanded

    items = [
        [name, ROLE_HINT_LABELS.get(role_id_for(index, style_id, name), "Supporting color"), hx]
        for index, (name, _relation, hx) in enumerate(items)
    ]

    if use_light and not tonal:
        for item in items:
            if roles:
                if item[0] in (roles.get("light"), roles.get("high")):
                    item[2] = mix_hex_linear(item[2], light_color, .34 if item[0] == "Luz intensa" else .25)
                if item[0] in (roles.get("soft"), roles.get("deep")):
                    item[2] = mix_hex_linear(item[2], light_color, .045)
            else:
                if item[0].startswith("Luz"):
                    item[2] = mix_hex_linear(item[2], light_color, .34 if item[0] == "Luz intensa" else .25)
                if item[0].startswith("Sombra"):
                    item[2] = mix_hex_linear(item[2], light_color, .045)

    if use_ambient and not (roles and roles.get("decorative")) and not tonal:
        if roles and roles.get("ambient"):
            slot = _find(items, roles["ambient"])
            if slot is not None:
                slot[2] = mix_hex_linear(slot[2], ambient_color, .36)
        if not roles or roles.get("reflection"):
            target_name = roles.get("bounce") if roles else "Reflejo"
            target = _find(items, target_name)
            if target is not None:
                target[2] = mix_hex_linear(ambient_color, target[2], .22)

    if not tonal:
        items = balance_palette(items, roles or {
            "deep": "Sombra profunda", "soft": "Sombra suave",
            "light": "Luz suave", "high": "Luz intensa",
        })

    if style_id == "whimsical":
        reflected = _find(items, "Reflejo")
        if reflected is not None:
            rL, rC, rH = to_oklch(hex_rgb(reflected[2]))
            light_factor = clamp((L - .18) / .55, 0, 1)
            max_reflection_c = .04 + .13 * light_factor
            reflected[2] = ok_hex(rL, min(rC, max_reflection_c), rH)

    result = []
    for index, (name, relation, hx) in enumerate(items):
        role_id = role_id_for(index, style_id, name)
        result.append({
            "name": translate(name),
            "name_es": name,
            "relation": relation,
            "hex": hx,
            "role_id": role_id,
            "role_id_index": index,
        })
    return result


# ---------------------------------------------------------------------------
# OmniColor material layer
# ---------------------------------------------------------------------------

PROFILE_DATA = _load_json("omnicolor_profiles.json")
BUILTINS: typing.Dict[str, typing.Dict[str, typing.Any]] = PROFILE_DATA.get("profiles", {})

FAMILIES = [
    ("metal", "Metals"), ("organic", "Organic"), ("fabric", "Fabrics"),
    ("mineral", "Minerals"), ("transparent_translucent", "Transparent & translucent"),
    ("liquid", "Liquids"), ("ceramic", "Ceramics"), ("synthetic", "Synthetics"),
    ("paper_coated", "Paper & coated surfaces"),
]

LKEY = [math.sin(math.radians(35)), 0.0, math.cos(math.radians(35))]
V = [0.0, 0.0, 1.0]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _norm(a):
    n = math.sqrt(_dot(a, a)) or 1.0
    return [x / n for x in a]


def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


B = _norm(_sub(LKEY, [x * _dot(V, LKEY) for x in V]))
H = _norm([LKEY[i] + V[i] for i in range(3)])

SAMPLES = [
    ("base", 17.5, .45, 0, 0), ("midtone", 55, .60, .55, .18),
    ("soft_light", 29, .40, .70, .10), ("strong_light", 17.5, .30, 1, .06),
    ("soft_shadow", 88, .90, .85, .20), ("deep_shadow", 105, 1, .90, .32),
    ("reflection", 94, 1, .90, .30), ("complementary", 62, .65, .20, .20),
    ("triad_a", 48, .55, .20, .16), ("triad_b", 72, .75, .20, .24),
]


def geometry(theta: float, anisotropy_angle: float = 0.0):
    t = math.radians(theta)
    N = _norm([math.cos(t) * x + math.sin(t) * B[i] for i, x in enumerate(LKEY)])
    noL = max(0.0, _dot(N, LKEY))
    noV = max(0.0, _dot(N, V))
    noH = max(0.0, _dot(N, H))
    voH = max(0.0, _dot(V, H))
    T0 = _sub([0.0, 1.0, 0.0], [x * N[1] for x in N])
    if _dot(T0, T0) < 1e-8:
        T0 = _sub([1.0, 0.0, 0.0], [x * N[0] for x in N])
    T0 = _norm(T0)
    B0 = _norm([
        N[1] * T0[2] - N[2] * T0[1],
        N[2] * T0[0] - N[0] * T0[2],
        N[0] * T0[1] - N[1] * T0[0],
    ])
    a = math.radians(anisotropy_angle)
    ca, sa = math.cos(a), math.sin(a)
    T = [T0[i] * ca + B0[i] * sa for i in range(3)]
    Bt = [B0[i] * ca - T0[i] * sa for i in range(3)]

    def local(w):
        return [_dot(w, T), _dot(w, Bt), _dot(w, N)]

    return {"N": N, "noL": noL, "noV": noV, "noH": noH, "voH": voH,
            "Llocal": local(LKEY), "Vlocal": local(V), "Hlocal": local(H)}


def dielectric_fresnel(cosI: float, ior: float) -> float:
    ci = clamp(cosI)
    etaI, etaT = 1.0, clamp(ior, 1.0001, 4.0)
    sin2 = (etaI / etaT) ** 2 * max(0.0, 1 - ci * ci)
    if sin2 >= 1:
        return 1.0
    ct = math.sqrt(max(0.0, 1 - sin2))
    rs = ((etaI * ci - etaT * ct) / max(1e-10, etaI * ci + etaT * ct)) ** 2
    rp = ((etaT * ci - etaI * ct) / max(1e-10, etaT * ci + etaI * ct)) ** 2
    return clamp((rs + rp) * .5)


def conductor_fresnel(n, k, cosI: float):
    c = clamp(cosI)
    out = []
    for i in range(3):
        ni = clamp(n[i], 0, 10)
        ki = clamp(k[i], 0, 20)
        n2 = ni * ni + ki * ki
        rs = (n2 - 2 * ni * c + c * c) / max(1e-10, n2 + 2 * ni * c + c * c)
        rp = (n2 * c * c - 2 * ni * c + 1) / max(1e-10, n2 * c * c + 2 * ni * c + 1)
        out.append(clamp((rs + rp) * .5))
    return out


def material_fresnel(p, cosI: float):
    iors = p.get("ior_rgb") if isinstance(p.get("ior_rgb"), list) else [p.get("ior", 1.5)] * 3
    dielectric = [dielectric_fresnel(cosI, n) for n in iors]
    conductor = list(dielectric)
    if isinstance(p.get("conductor_n"), list) and isinstance(p.get("conductor_k"), list):
        conductor = conductor_fresnel(p["conductor_n"], p["conductor_k"], cosI)
    elif isinstance(p.get("f0_linear"), list):
        conductor = [
            clamp(f) + (1 - clamp(f)) * math.pow(1 - clamp(cosI), 5)
            for f in p["f0_linear"]
        ]
    return [dielectric[i] * (1 - clamp(p.get("metalness", 0))) + conductor[i] * clamp(p.get("metalness", 0)) for i in range(3)]


def anisotropic_alphas(roughness: float, anisotropy: float):
    alpha = max(.001, clamp(roughness, .02, 1) ** 2)
    a = clamp(anisotropy, -.95, .95)
    aspect = math.sqrt(max(.05, 1 - .9 * abs(a)))
    return (alpha / aspect, alpha * aspect) if a >= 0 else (alpha * aspect, alpha / aspect)


def ggx_anisotropic_d(h, alphaX: float, alphaY: float) -> float:
    if h[2] <= 0:
        return 0.0
    q = (h[0] / alphaX) ** 2 + (h[1] / alphaY) ** 2 + h[2] * h[2]
    return 1.0 / max(1e-12, math.pi * alphaX * alphaY * q * q)


def smith_g1_anisotropic(w, alphaX: float, alphaY: float) -> float:
    z = abs(w[2])
    if z <= 1e-8:
        return 0.0
    tan2 = (alphaX * alphaX * w[0] * w[0] + alphaY * alphaY * w[1] * w[1]) / (z * z)
    return 2.0 / (1.0 + math.sqrt(1.0 + tan2))


def oren_nayar(noL: float, noV: float, Llocal, Vlocal, roughness: float) -> float:
    if noL <= 0 or noV <= 0:
        return 0.0
    sigma = clamp(roughness) * math.pi * .5
    s2 = sigma * sigma
    A = 1 - .5 * s2 / (s2 + .33)
    Bv = .45 * s2 / (s2 + .09)
    thetaI = math.acos(clamp(noL))
    thetaR = math.acos(clamp(noV))
    alpha = max(thetaI, thetaR)
    beta = min(thetaI, thetaR)
    phiI = math.atan2(Llocal[1], Llocal[0])
    phiR = math.atan2(Vlocal[1], Vlocal[0])
    C = max(0.0, math.cos(phiI - phiR))
    return max(0.0, (A + Bv * math.sin(alpha) * math.tan(beta) * C) / math.pi)


def beer_lambert(absorption, thickness: float):
    if not isinstance(absorption, list):
        return [1.0, 1.0, 1.0]
    d = clamp(thickness, 0, 1000)
    return [math.exp(-clamp(x, 0, 1000) * d) for x in absorption]


def dipole_diffusion(profile, rMm: float):
    mua = profile.get("absorption_mm_inv")
    musp = profile.get("scattering_mm_inv")
    if not isinstance(mua, list) or not isinstance(musp, list):
        return [0.0, 0.0, 0.0]
    iors = profile.get("ior_rgb") if isinstance(profile.get("ior_rgb"), list) else [profile.get("ior")] * 3
    r = max(0.0, rMm if math.isfinite(rMm) else 0.0)
    raw = []
    for c in range(3):
        sa = max(1e-8, mua[c] if math.isfinite(mua[c]) else 0.0)
        ss = max(1e-8, musp[c] if math.isfinite(musp[c]) else 0.0)
        sigmaT = sa + ss
        D = 1 / (3 * sigmaT)
        sigmaTr = math.sqrt(sa / D)
        n = clamp(iors[c] or 1.4, 1.01, 2.5)
        Fdr = clamp(-1.440 / (n * n) + .710 / n + .6681 + .0636 * n, .01, .99)
        A = (1 + Fdr) / (1 - Fdr)
        zr = 1 / sigmaT
        zv = zr + 4 * A * D
        dr = math.sqrt(r * r + zr * zr)
        dv = math.sqrt(r * r + zv * zv)
        rd = (zr * (1 + sigmaTr * dr) * math.exp(-sigmaTr * dr) / (dr * dr * dr)
              + zv * (1 + sigmaTr * dv) * math.exp(-sigmaTr * dv) / (dv * dv * dv)) / (4 * math.pi)
        dr0, dv0 = zr, zv
        rd0 = (zr * (1 + sigmaTr * dr0) * math.exp(-sigmaTr * dr0) / (dr0 * dr0 * dr0)
               + zv * (1 + sigmaTr * dv0) * math.exp(-sigmaTr * dv0) / (dv0 * dv0 * dv0)) / (4 * math.pi)
        raw.append(clamp(rd / max(1e-20, rd0)))
    return raw


def charlie_sheen_d(noH: float, roughness: float) -> float:
    alpha = clamp(roughness, .02, 1)
    sinTheta = math.sqrt(max(0.0, 1 - noH * noH))
    return (2 + 1 / alpha) * math.pow(sinTheta, 1 / alpha) / (2 * math.pi)


def response(baseLinear, sample, p, lighting):
    role, theta, ambientFactor, roleWeight, rMm = sample
    g = geometry(theta, float(p.get("anisotropy_angle_degrees", 0) or 0))
    noL, noV, noH, voH = g["noL"], g["noV"], g["noH"], g["voH"]
    Llocal, Vlocal, Hlocal = g["Llocal"], g["Vlocal"], g["Hlocal"]
    key = lighting["key"] if lighting["keyEnabled"] else [1.0, 1.0, 1.0]
    ambient = lighting["ambient"] if lighting["ambientEnabled"] else [1.0, 1.0, 1.0]
    keyStrength = .55 + 1.15 * lighting["power"]
    ambientStrength = .055 + (.20 if lighting["ambientEnabled"] else 0)
    fill = max(.08, 1 - .82 * lighting["depth"]) * ambientFactor
    metal = clamp(p.get("metalness", 0))
    transW = clamp(p.get("transmission_weight", 0))
    fresnelV = material_fresnel(p, max(0.0, noV))
    fresnelH = material_fresnel(p, voH)
    alphaPair = anisotropic_alphas(float(p.get("roughness", .5)), float(p.get("anisotropy", 0)))
    D = ggx_anisotropic_d(Hlocal, alphaPair[0], alphaPair[1])
    G = smith_g1_anisotropic(Vlocal, alphaPair[0], alphaPair[1]) * smith_g1_anisotropic(Llocal, alphaPair[0], alphaPair[1])
    specular = [
        fresnelH[i] * D * G / (4 * max(1e-8, noV)) * clamp(p.get("specular_weight", 0), 0, 1) * keyStrength * key[i]
        if noL > 0 and noV > 0 else 0.0
        for i in range(3)
    ]
    kd = [(1 - metal) * (1 - transW) * (1 - fresnelV[i]) for i in range(3)]
    diffuseFactor = oren_nayar(noL, noV, Llocal, Vlocal, float(p.get("diffuse_roughness", 0))) * max(0.0, noL) * keyStrength
    diffuse = [baseLinear[i] * clamp(p.get("diffuse_weight", 0)) * kd[i] * diffuseFactor * key[i] for i in range(3)]
    ambientColorMix = [1 + (ambient[i] - 1) * (.72 if lighting["ambientEnabled"] else 0) for i in range(3)]
    ambientTerm = [baseLinear[i] * clamp(p.get("diffuse_weight", 0)) * kd[i] * ambientStrength * fill * ambientColorMix[i] for i in range(3)]

    sss = [0.0, 0.0, 0.0]
    sssW = clamp(p.get("subsurface_weight", 0))
    if sssW > 0 and isinstance(p.get("absorption_mm_inv"), list) and isinstance(p.get("scattering_mm_inv"), list):
        Rd = dipole_diffusion(p, rMm)
        tint = p.get("subsurface_color_linear") or [1, 1, 1]
        for i in range(3):
            sss[i] = baseLinear[i] * Rd[i] * tint[i] * sssW * keyStrength * key[i]

    transmission = [0.0, 0.0, 0.0]
    if transW > 0 and role in ("soft_shadow", "deep_shadow", "reflection"):
        tint = p.get("transmission_color_linear") or [1, 1, 1]
        att = beer_lambert(p.get("absorption_mm_inv"), p.get("thickness_mm") if p.get("thickness_mm") is not None else 1)
        for i in range(3):
            transmission[i] = tint[i] * att[i] * transW * (1 - fresnelV[i]) * .12 * ambientFactor

    coat = [0.0, 0.0, 0.0]
    coatW = clamp(p.get("coat_weight", 0))
    coatAtten = [1.0, 1.0, 1.0]
    if coatW > 0:
        ca = anisotropic_alphas(float(p.get("coat_roughness", .2)), 0)
        cf = dielectric_fresnel(voH, float(p.get("coat_ior", 1.5)))
        cd = ggx_anisotropic_d(Hlocal, ca[0], ca[1])
        cg = smith_g1_anisotropic(Vlocal, ca[0], ca[1]) * smith_g1_anisotropic(Llocal, ca[0], ca[1])
        cc = p.get("coat_color_linear") or [1, 1, 1]
        coatAtten = [1 - coatW * cf for _ in range(3)]
        for i in range(3):
            coat[i] = cc[i] * coatW * cf * cd * cg / (4 * max(1e-8, noV)) * keyStrength * key[i] if noL > 0 and noV > 0 else 0.0

    sheen = [0.0, 0.0, 0.0]
    sheenW = clamp(p.get("sheen_weight", 0))
    if sheenW > 0 and noL > 0 and noV > 0:
        sd = charlie_sheen_d(noH, float(p.get("sheen_roughness", .5)))
        visibility = 1 / max(1e-5, 4 * (noL + noV - noL * noV))
        sc = p.get("sheen_color_linear") or [1, 1, 1]
        for i in range(3):
            sheen[i] = sc[i] * sheenW * sd * visibility * noL * keyStrength * key[i]

    emission = [0.0, 0.0, 0.0]
    emW = clamp(p.get("emission_weight", 0))
    if emW > 0 and role in ("strong_light", "reflection", "triad_a", "triad_b"):
        ec = p.get("emission_color_linear") or [1, 1, 1]
        for i in range(3):
            emission[i] = ec[i] * emW * .25
    return [
        max(1e-10, coatAtten[i] * (diffuse[i] + specular[i] + ambientTerm[i]) + sss[i] + transmission[i] + coat[i] + sheen[i] + emission[i])
        for i in range(3)
    ]


def neutral_response(baseLinear, sample, lighting):
    _, theta, ambientFactor, _, _ = sample
    g = geometry(theta)
    noL, noV, Llocal, Vlocal = g["noL"], g["noV"], g["Llocal"], g["Vlocal"]
    key = lighting["key"] if lighting["keyEnabled"] else [1.0, 1.0, 1.0]
    ambient = lighting["ambient"] if lighting["ambientEnabled"] else [1.0, 1.0, 1.0]
    keyStrength = .55 + 1.15 * lighting["power"]
    ambientStrength = .055 + (.20 if lighting["ambientEnabled"] else 0)
    fill = max(.08, 1 - .82 * lighting["depth"]) * ambientFactor
    ac = [1 + (ambient[i] - 1) * (.72 if lighting["ambientEnabled"] else 0) for i in range(3)]
    diffuse = oren_nayar(noL, noV, Llocal, Vlocal, 0) * max(0.0, noL) * keyStrength
    return [baseLinear[i] * (diffuse * key[i] + ambientStrength * fill * ac[i]) for i in range(3)]


ROLE_SAMPLE_INDEX = {
    "base": 0, "midtone": 1, "light": 2, "high": 3, "soft": 4, "deep": 5,
    "bounce": 6, "ambient": 6, "complementary": 7, "accent_a": 8, "accent_b": 9, "support": 1,
}

STYLE_SENSITIVITY = {
    "anime": .72, "cartoon": .78, "pastel": .68, "minimalist": .58, "monochrome": .35,
    "graphite": .25, "editorial": .72, "neon": .65, "comic": .75, "stainedglass": .65,
}


def in_gamut(rgb) -> bool:
    return all(-1e-10 <= x <= 1 + 1e-10 for x in rgb)


def oklch_to_linear(L: float, C: float, Hv: float):
    h = math.radians(Hv)
    return oklab_to_linear([clamp(L), clamp(C, 0, .5) * math.cos(h), clamp(C, 0, .5) * math.sin(h)])


def gamut_map(L: float, C: float, Hv: float):
    L = clamp(L)
    C = clamp(C, 0, .5)
    rgb = oklch_to_linear(L, C, Hv)
    if not in_gamut(rgb):
        lo, hi = 0.0, C
        for _ in range(28):
            mid = (lo + hi) / 2
            if in_gamut(oklch_to_linear(L, mid, Hv)):
                lo = mid
            else:
                hi = mid
        rgb = oklch_to_linear(L, lo, Hv)
    return [clamp(x) for x in rgb]


def linear_rgb_to_display_hex(rgb) -> str:
    if in_gamut(rgb):
        return rgb_hex(linear_to_srgb(rgb))
    L, C, Hv = linear_to_oklch(rgb)
    return rgb_hex(linear_to_srgb(gamut_map(L, C, Hv)))


def get_lighting(light_color="#FFE3A1", ambient_color="#4EC9BD", use_light=False, use_ambient=False,
                 light_power=40, depth_value=28):
    return {
        "keyEnabled": bool(use_light),
        "key": srgb_to_linear(hex_rgb(light_color) or [1, 1, 1]),
        "ambientEnabled": bool(use_ambient),
        "ambient": srgb_to_linear(hex_rgb(ambient_color) or [1, 1, 1]),
        "power": clamp(float(light_power) / 100.0),
        "depth": clamp(float(depth_value) / 100.0),
    }


def sample_for(item, index: int, style_id: str):
    role_id = item.get("role_id") or role_id_for(index, style_id, item.get("name_es", ""))
    return SAMPLES[ROLE_SAMPLE_INDEX.get(role_id, index if index < len(SAMPLES) else 1)]


def adjust_one(item, sample, profile, lighting, baseLinear, style_id):
    if sample[0] == "base":
        return dict(item)
    scaffoldLinear = srgb_to_linear(hex_rgb(item["hex"]) or [0, 0, 0])
    q = response(baseLinear, sample, profile, lighting)
    n = neutral_response(baseLinear, sample, lighting)
    ratio = [clamp(q[i] / max(1e-9, n[i]), .05, 12) for i in range(3)]
    weight = sample[3] * STYLE_SENSITIVITY.get(style_id, 1.0)
    mapped = [clamp(scaffoldLinear[i] * math.exp(math.log(ratio[i]) * weight)) for i in range(3)]
    out = dict(item)
    out["hex"] = linear_rgb_to_display_hex(mapped)
    return out


def apply_material_palette(items, profile_id="neutral-diffuse", base_hex=None, style_id="whimsical",
                           lighting=None, custom_profiles=None):
    if not items:
        return items or []
    profiles = dict(BUILTINS)
    if custom_profiles:
        for pid, entry in custom_profiles.items():
            profiles[pid] = entry
    entry = profiles.get(profile_id) or next(iter(profiles.values()))
    profile = entry["profile"] if "profile" in entry else entry
    if profile.get("id") == "neutral-diffuse":
        return [dict(x) for x in items]
    if base_hex is None:
        base_hex = items[0]["hex"]
    baseLinear = srgb_to_linear(hex_rgb(base_hex) or [0, 0, 0])
    if lighting is None:
        lighting = get_lighting()
    return [
        adjust_one(item, sample_for(item, index, style_id), profile, lighting, baseLinear, style_id)
        for index, item in enumerate(items)
    ]


def all_profiles(custom_profiles=None):
    out = []
    for pid, entry in BUILTINS.items():
        out.append({
            "id": pid, "label": entry.get("label", pid),
            "family": entry.get("profile", {}).get("family", "synthetic"),
            "profile": entry.get("profile", {}), "custom": False,
        })
    if custom_profiles:
        for pid, entry in custom_profiles.items():
            out.append({
                "id": pid, "label": entry.get("label", pid),
                "family": entry.get("profile", {}).get("family", "synthetic"),
                "profile": entry.get("profile", {}), "custom": True,
            })
    return out


FAMILIES: typing.List[typing.Tuple[str, str]] = [
    ("metal", "Metals"),
    ("organic", "Organic"),
    ("fabric", "Fabrics"),
    ("mineral", "Minerals"),
    ("transparent_translucent", "Transparent & translucent"),
    ("liquid", "Liquids"),
    ("ceramic", "Ceramics"),
    ("synthetic", "Synthetics"),
    ("paper_coated", "Paper & coated surfaces"),
]
FAMILY_LABELS = dict(FAMILIES)

_RANGE_KEYS = {
    "roughness": (0.0, 1.0), "diffuse_weight": (0.0, 1.0),
    "diffuse_roughness": (0.0, 1.0), "specular_weight": (0.0, 1.0),
    "ior": (1.0001, 4.0), "metalness": (0.0, 1.0),
    "subsurface_weight": (0.0, 1.0), "transmission_weight": (0.0, 1.0),
    "micro_relief": (0.0, 1.0), "sheen_weight": (0.0, 1.0),
    "sheen_roughness": (0.0, 1.0), "anisotropy": (-0.99, 0.99),
    "anisotropy_angle_degrees": (0.0, 360.0), "coat_weight": (0.0, 1.0),
    "coat_roughness": (0.0, 1.0), "coat_ior": (1.0001, 4.0),
    "emission_weight": (0.0, 1.0),
}
_TRIPLET_KEYS = ("f0_linear", "conductor_n", "conductor_k",
                 "absorption_mm_inv", "scattering_mm_inv", "ior_rgb")
_COLOR_KEYS = ("subsurface_color_linear", "transmission_color_linear",
               "sheen_color_linear", "coat_color_linear",
               "emission_color_linear")


def valid_profile(p: typing.Mapping[str, typing.Any]) -> bool:
    """Same validation as OmniColor's validProfile(); raises ValueError."""
    if not isinstance(p, dict):
        raise ValueError("Material profile must be an object.")
    for key, (lo, hi) in _RANGE_KEYS.items():
        if key in p and p[key] is not None:
            try:
                v = float(p[key])
            except (TypeError, ValueError):
                raise ValueError(f"{key} must be between {lo:g} and {hi:g}.")
            if not math.isfinite(v) or v < lo or v > hi:
                raise ValueError(f"{key} must be between {lo:g} and {hi:g}.")
    for key in _TRIPLET_KEYS:
        value = p.get(key)
        if value is not None:
            if (not isinstance(value, (list, tuple)) or len(value) != 3
                    or any(not _is_finite(x) or float(x) < 0 for x in value)):
                raise ValueError(
                    f"{key} must be a three-channel non-negative array.")
    if p.get("ior_rgb") is not None:
        values = p["ior_rgb"]
        if (not isinstance(values, (list, tuple)) or len(values) != 3
                or any(not _is_finite(x) or float(x) <= 1
                       or float(x) > 4 for x in values)):
            raise ValueError(
                "ior_rgb must contain three refractive-index values between 1 and 4.")
    for key in _COLOR_KEYS:
        value = p.get(key)
        if value is not None:
            if (not isinstance(value, (list, tuple)) or len(value) != 3
                    or any(not _is_finite(x) or float(x) < 0
                           or float(x) > 1 for x in value)):
                raise ValueError(
                    f"{key} must contain three channels between 0 and 1.")
    if p.get("family") not in FAMILY_LABELS:
        raise ValueError("Choose a valid material family.")
    return True


def _is_finite(value: typing.Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def default_custom_profile() -> typing.Dict[str, typing.Any]:
    """The starting profile the HTML editor fills for a new material."""
    p = {
        "family": "synthetic", "subtype": "generic",
        "variant": "artist-default", "diffuse_weight": 1,
        "diffuse_roughness": 0, "roughness": .5, "specular_weight": .5,
        "ior": 1.5, "f0_linear": None, "metalness": 0,
        "conductor_n": None, "conductor_k": None,
        "absorption_mm_inv": None, "scattering_mm_inv": None,
        "subsurface_weight": 0, "subsurface_color_linear": [1, .55, .43],
        "mean_free_path_mm": .5, "transmission_weight": 0,
        "transmission_color_linear": [1, 1, 1], "thickness_mm": 1,
        "micro_relief": 0, "surface_texture": "smooth",
        "sheen_weight": 0, "sheen_color_linear": [1, 1, 1],
        "sheen_roughness": .5, "anisotropy": 0,
        "anisotropy_angle_degrees": 0, "coat_weight": 0,
        "coat_roughness": .2, "coat_ior": 1.5,
        "coat_color_linear": [1, 1, 1], "emission_weight": 0,
        "emission_color_linear": [1, 1, 1],
        "thin_film_thickness_nm": None,
        "optical_channel_wavelengths_nm": [610, 550, 460],
        "optical_channel_order": ["R", "G", "B"],
    }
    return p


def classify_material_name(name: str) -> typing.Dict[str, typing.Any]:
    """Deterministic family suggestion shown under the material name field."""
    import re

    s = str(name or "").lower()
    tests = [
        ("metal", r"gold|silver|copper|iron|steel|aluminium|aluminum|brass|bronze|chrome|metal|rust"),
        ("organic", r"skin|hair|fur|feather|wood|bark|leaf|leaves|petal|bone|horn"),
        ("fabric", r"cotton|wool|silk|linen|velvet|satin|denim|leather|suede|fabric|cloth|lace"),
        ("mineral", r"granite|marble|limestone|sandstone|slate|stone|clay|soil|sand|chalk|quartz|gem|crystal"),
        ("transparent_translucent", r"glass|water|ice|resin|transparent|translucent|frosted"),
        ("ceramic", r"ceramic|porcelain|earthenware|terracotta|glaze"),
        ("synthetic", r"rubber|plastic|acrylic|silicone|polymer|synthetic"),
        ("paper_coated", r"paper|canvas|cardboard|parchment|coating|coated"),
    ]
    for family, pattern in tests:
        if re.search(pattern, s):
            return {"family": family, "confidence": .84,
                    "reason": "Name matched a deterministic material keyword."}
    return {"family": "synthetic", "confidence": .25,
            "reason": "No confident keyword match; choose the family manually."}


def generate_palette(base_hex="#E86E85", style_id="whimsical", profile_id="neutral-diffuse",
                     light_power=40, depth_value=28, shift_value=30,
                     use_light=False, light_color="#FFE3A1",
                     use_ambient=False, ambient_color="#4EC9BD", custom_profiles=None):
    base = generate_base_palette(
        base_hex, style_id, light_power, depth_value, shift_value,
        use_light, light_color, use_ambient, ambient_color,
    )
    lighting = get_lighting(light_color, ambient_color, use_light, use_ambient, light_power, depth_value)
    return apply_material_palette(base, profile_id, base_hex=base_hex, style_id=style_id,
                                  lighting=lighting, custom_profiles=custom_profiles)
