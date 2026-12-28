"""Side bar slider rules, ported from ProCraft's desktop side_slider module.

Values run from 0 at the bottom to 1 at the top. Nothing here talks to Qt or
Krita: these are the plain rules the side bar and its slider tracks use for a
tap, a drag, a notch and the shown percentage.
"""

import math

#: Within this far of a slider's middle line (points) a drag moves the thumb
#: with the finger.
FULL_REACH = 52.0
#: The least share of the finger's move a drag passes on.
FINEST = 0.01
#: How far from the thumb's middle a touch lands for the thumb to jump there.
LAND_REACH_FINGER = 25.0
LAND_REACH_PEN = 17.0
#: How far along the slider a touch goes before it moves the thumb.
DRAG_SLOP = 5.0
#: How long (seconds) a touch may stay down and still be a tap.
TAP_SECONDS = 0.15
#: A slider held still this long brings up its panel.
HOLD_SECONDS = 0.40
#: How near a slider value pulls onto a notch, and how many notches it holds.
NOTCH_NEAR = 0.04
NOTCH_MOST = 4
#: The brush size curve: the size slider's share goes as its value to this.
SIZE_CURVE = 2.2
#: The least and most brush size (pixels) the size slider maps onto.
SIZE_MIN = 1.0
SIZE_MAX = 1000.0


def drag_share(across):
    """Share of the finger's move along a slider that moves its thumb."""
    d = abs(across)
    if not math.isfinite(d):
        return FINEST
    if d <= FULL_REACH:
        return 1.0
    return max(FINEST, (FULL_REACH / d) ** 2)


def drags(along):
    """True once a touch has gone far enough along the slider to drag."""
    return abs(along) >= DRAG_SLOP


def notch_at(notches, value):
    """The notch `value` is on (within NOTCH_NEAR), or None."""
    near = [n for n in notches if abs(n - value) < NOTCH_NEAR]
    if not near:
        return None
    return min(near, key=lambda n: abs(n - value))


def land(at, from_thumb, pen, thumb, notches):
    """Where a touch landing on a slider sends the thumb, or None to keep it.

    Farther from the thumb than a finger's (or a pen's) reach, the thumb jumps
    under the finger at once, onto a saved notch it lands as close to.
    """
    if not (math.isfinite(at) and math.isfinite(from_thumb)):
        return None
    reach = LAND_REACH_PEN if pen else LAND_REACH_FINGER
    if abs(from_thumb) <= reach:
        return None
    near = [n for n in notches if abs(n - at) <= thumb]
    chosen = min(near, key=lambda n: abs(n - at)) if near else at
    return max(0.0, min(1.0, chosen))


def lift(at, value, thumb, jumped, dragged, seconds, panel_up):
    """What a lifted touch does: 'panel', 'close', 'fade' or None."""
    if dragged:
        return "fade"
    quick = isinstance(seconds, (int, float)) and math.isfinite(seconds) \
        and seconds < TAP_SECONDS
    on_thumb = abs(at - value) <= thumb
    if jumped or not quick or not on_thumb:
        return None
    return "close" if panel_up else "panel"


def shown_percent(size, value):
    """The percent a slider's panel shows for its value (0..1)."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(v):
        v = 0.0
    v = max(0.0, min(1.0, v))
    shown = v ** SIZE_CURVE if size else v
    return int(round(shown * 100.0))


def size_to_pixels(value):
    """The brush size in pixels for a 0..1 size slider value."""
    v = max(0.0, min(1.0, float(value)))
    return SIZE_MIN + (SIZE_MAX - SIZE_MIN) * (v ** SIZE_CURVE)


def pixels_to_size(pixels):
    """The 0..1 size slider value for a brush size in pixels."""
    span = max(1e-6, SIZE_MAX - SIZE_MIN)
    share = max(0.0, min(1.0, (float(pixels) - SIZE_MIN) / span))
    return share ** (1.0 / SIZE_CURVE)
