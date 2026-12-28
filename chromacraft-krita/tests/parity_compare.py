#!/usr/bin/env python3
"""Automated HTML-JavaScript vs Python parity comparison for ChromaCraft.

Extracts the authoritative script from the reference HTML, runs it in Node with
a minimal DOM stub, then feeds the same inputs to the Python engine and compares
the outputs field by field.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chromacraft import color_math  # noqa: E402
from chromacraft.harmonies import HARMONY_MODES, get_harmony_role_label, get_offsets_for_mode  # noqa: E402
from chromacraft.palette_generator import (  # noqa: E402
    DEFAULTS,
    PaletteGenerator,
    build_css_content,
    build_gpl_content,
    build_json_payload,
    format_tone_label,
    get_shifted_params,
)
from chromacraft.proportions import redistribute_palette_proportions  # noqa: E402
from chromacraft.style_engine import RATIO_MOODS, STYLE_PROFILE_ROWS, STYLE_PROFILES  # noqa: E402

HARNESS = Path(__file__).resolve().parent / "js_reference_harness.cjs"
DEFAULT_HTML = Path(__file__).resolve().parent / "fixtures" / "chromacraft-reference.html"
MODES = [mode for mode, _ in HARMONY_MODES]
STYLES = [row[0] for row in STYLE_PROFILE_ROWS]


def extract_script(html_path: Path) -> str:
    html = html_path.read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S)
    if not scripts:
        raise RuntimeError(f"No inline script found in {html_path}")
    return max(scripts, key=len)


def build_cases() -> dict:
    math_cases = []
    for h in range(0, 360, 13):
        for s in (0.0, 0.33, 0.5, 0.85, 1.0):
            for v in (0.0, 0.2, 0.5, 0.92, 1.0):
                math_cases.append({"kind": "hsv", "h": h, "s": s, "v": v})
    for r, g, b in itertools.product((0, 17, 64, 128, 200, 255), repeat=3):
        math_cases.append({"kind": "rgbhsv", "r": r, "g": g, "b": b})
    for hue in range(0, 360, 30):
        for s in (0.1, 0.5, 0.85, 1.0):
            for v in (0.1, 0.5, 0.8, 1.0):
                math_cases.append({"kind": "perceptual", "hue": hue, "s": s, "v": v})
    hex_samples = [
        "#000000", "#FFFFFF", "#2387EB", "#E32A2D", "#EFEC3C", "#3B82F6",
        "#B48C64", "#7F7F7F", "#010203", "#FEDCBA",
    ]
    for value in hex_samples:
        math_cases.append({"kind": "propToOklch", "hex": value})
    for L in (0.05, 0.2, 0.5, 0.72, 0.95):
        for C in (0.0, 0.05, 0.15, 0.3):
            for H in (0, 47, 120, 210, 300):
                math_cases.append({"kind": "propToHex", "oklch": {"L": L, "C": C, "H": H}})
    for values in (
        [58, 19, 12, 7, 4], [1, 1, 1], [0, 0, 0], [99, 1], [10, 20, 30, 40],
        [0.1, 0.2, 0.3, 0.4], [3, 3, 3, 1],
    ):
        math_cases.append({"kind": "percent", "values": values})
    for frm, to, amount in ((350, 10, 0.5), (10, 350, 0.5), (0, 180, 0.22), (300, 60, 1.0)):
        math_cases.append({"kind": "circular", "from": frm, "to": to, "amount": amount})
    for shift, s, v in ((-65, 0.85, 0.92), (-30, 1.0, 0.1), (0, 0.85, 0.92), (25, 0.2, 0.95), (80, 0.5, 0.5)):
        math_cases.append({"kind": "shifted", "shift": shift, "s": s, "v": v})
    for shift in (-65, -1, 0, 1, 80):
        math_cases.append({"kind": "formatTone", "shift": shift})

    offsets = []
    for mode in MODES:
        for spread in (10, 30, 45, 60):
            offsets.append({"mode": mode, "spread": spread})

    bases = [
        (210.0, 0.85, 0.92),
        (0.0, 1.0, 1.0),
        (359.0, 0.6, 0.7),
        (45.0, 0.3, 0.4),
        (180.0, 0.5, 0.95),
        (300.0, 0.9, 0.2),
    ]
    engines = [("rgb", "hsv"), ("rgb", "oklch"), ("ryb", "hsv"), ("ryb", "oklch")]
    tones = [-65, -31, 0, 25, 60, 80]
    palettes = []
    counter = 0

    # Core matrix: every mode, every spread, every engine, every tone, rotating
    # bases and styles.
    for mode in MODES:
        for spread in (10, 30, 60):
            for base_index, (hue, s, v) in enumerate(bases[:3]):
                for tone in tones:
                    for wheel_type, color_space in engines:
                        style = STYLES[counter % len(STYLES)]
                        case = {
                            "wheelHue": hue, "s": s, "v": v, "mode": mode,
                            "spread": spread, "toneShift": tone,
                            "wheelType": wheel_type, "colorSpace": color_space,
                            "style": style,
                        }
                        if counter % 47 == 0:
                            case.update(includeGpl=True, includeCss=True, includeJson=True)
                        palettes.append(case)
                        counter += 1

    # Every style against every harmony mode.
    for style_index, style in enumerate(STYLES):
        for mode_index, mode in enumerate(MODES):
            hue, s, v = bases[(style_index + mode_index) % len(bases)]
            wheel_type, color_space = engines[(style_index + mode_index) % len(engines)]
            palettes.append({
                "wheelHue": hue, "s": s, "v": v, "mode": mode, "spread": 30,
                "toneShift": tones[(style_index + mode_index) % len(tones)],
                "wheelType": wheel_type, "colorSpace": color_space, "style": style,
            })

    # Every style with light/dark tones and custom proportions.
    for style_index, style in enumerate(STYLES):
        for mode in ("complementary", "split_complementary", "analogous_5", "tetradic"):
            count = len(get_offsets_for_mode(mode, 30))
            proportions = None
            if count == 2:
                proportions = [70, 30]
            elif count == 3:
                proportions = [50, 30, 20]
            elif count == 4:
                proportions = [40, 30, 20, 10]
            elif count == 5:
                proportions = [30, 25, 20, 15, 10]
            palettes.append({
                "wheelHue": (style_index * 37) % 360,
                "s": 0.25 + (style_index % 7) * 0.1,
                "v": 0.35 + (style_index % 5) * 0.15,
                "mode": mode, "spread": 30,
                "toneShift": -40 if style_index % 2 else 40,
                "wheelType": "ryb" if style_index % 2 else "rgb",
                "colorSpace": "oklch" if style_index % 3 == 0 else "hsv",
                "style": style,
                "proportions": proportions,
                "includeGpl": style_index in (0, 16, 39),
            })

    # Locked colors.
    lock_zero = {
        "wheelHue": 12.0, "s": 0.6, "v": 0.7,
        "rgb": [180, 140, 100], "hex": "#B48C64",
    }
    lock_one = {
        "wheelHue": 120.0, "s": 0.5, "v": 0.8,
        "rgb": [102, 204, 102], "hex": "#66CC66",
    }
    for style in ("anime", "graphite", "pastel", "neon"):
        for mode in ("complementary", "split_complementary", "analogous_5"):
            for locks in ({"0": lock_zero}, {"1": lock_one}, {"0": lock_zero, "1": lock_one}):
                palettes.append({
                    "wheelHue": 210.0, "s": 0.85, "v": 0.92,
                    "mode": mode, "spread": 30, "toneShift": 20,
                    "wheelType": "rgb", "colorSpace": "hsv",
                    "style": style, "locks": locks,
                })

    redistributions = []
    for count in (2, 3, 4, 5):
        starts = [[100] + [0] * (count - 1), [round(100 / count)] * count]
        for start in starts:
            for index_seq in range(count):
                steps = [
                    {"index": index_seq, "value": 0},
                    {"index": index_seq, "value": 100},
                    {"index": index_seq, "value": 55},
                    {"index": (index_seq + 1) % count, "value": 30},
                    {"index": (index_seq + 2) % count, "value": 33},
                ]
                redistributions.append({"start": start, "steps": steps})

    hex_inputs = [
        {"hex": "#3B82F6"}, {"hex": "3b82f6"}, {"hex": "  #ffffff  "},
        {"hex": "#000000"}, {"hex": "#12345"}, {"hex": "#GGGGGG"},
        {"hex": ""}, {"hex": "#1234567"},
    ]
    return {
        "meta": True,
        "math": math_cases,
        "offsets": offsets,
        "palettes": palettes,
        "redistributions": redistributions,
        "hexInputs": hex_inputs,
    }


def run_reference(script_path: Path, cases: dict) -> dict:
    proc = subprocess.run(
        ["node", str(HARNESS), str(script_path)],
        input=json.dumps(cases),
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Node reference harness failed:\n{proc.stderr}\n{proc.stdout}")
    return json.loads(proc.stdout)


def approx_equal(a, b, tol=1e-9):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if isinstance(a, bool) or isinstance(b, bool):
            return a == b
        return math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol)
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a.keys()) == set(b.keys()) and all(approx_equal(a[k], b[k], tol) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(approx_equal(x, y, tol) for x, y in zip(a, b))
    return a == b


def normalize_profile(profile):
    return json.loads(json.dumps(profile))


def compare_all(cases: dict, ref: dict) -> dict:
    failures = []
    details = {}

    # Meta profiles.
    if not approx_equal(ref["meta"]["defaults"], DEFAULTS):
        failures.append(f"DEFAULTS mismatch: {ref['meta']['defaults']} != {DEFAULTS}")
    if not approx_equal(ref["meta"]["ratioMoods"], RATIO_MOODS):
        failures.append("RATIO_MOODS mismatch")
    if len(ref["meta"]["profileRows"]) != 40 or len(STYLE_PROFILE_ROWS) != 40:
        failures.append("Style profile count is not 40")
    ref_profiles = ref["meta"]["profiles"]
    if set(ref_profiles.keys()) != set(STYLE_PROFILES.keys()):
        failures.append(
            f"Style ids mismatch: ref={sorted(ref_profiles)} py={sorted(STYLE_PROFILES)}"
        )
    style_mismatches = 0
    for style_id in sorted(set(ref_profiles) & set(STYLE_PROFILES)):
        if not approx_equal(ref_profiles[style_id], normalize_profile(STYLE_PROFILES[style_id])):
            style_mismatches += 1
            failures.append(f"Style profile mismatch: {style_id}")
    details["style_profiles_compared"] = len(ref_profiles)

    # Math.
    math_mismatches = 0
    for index, (case, expected) in enumerate(zip(cases["math"], ref["math"])):
        kind = case["kind"]
        if kind == "hsv":
            actual = list(color_math.hsv_to_rgb(case["h"], case["s"], case["v"]))
        elif kind == "rgbhsv":
            actual = list(color_math.rgb_to_hsv(case["r"], case["g"], case["b"]))
        elif kind == "perceptual":
            actual = list(color_math.perceptual_hsv_to_rgb(case["hue"], case["s"], case["v"]))
        elif kind == "propToOklch":
            actual = color_math.prop_hex_to_oklch(case["hex"])
        elif kind == "propToHex":
            actual = color_math.prop_oklch_to_hex(case["oklch"])
        elif kind == "percent":
            actual = color_math.percent_array(case["values"])
        elif kind == "circular":
            actual = color_math.circular_hue_blend(case["from"], case["to"], case["amount"])
        elif kind == "shifted":
            actual = get_shifted_params(case["shift"], case["s"], case["v"])
        elif kind == "formatTone":
            actual = format_tone_label(case["shift"])
        else:
            raise ValueError(kind)
        if not approx_equal(actual, expected, tol=1e-7):
            math_mismatches += 1
            if math_mismatches <= 10:
                failures.append(f"Math mismatch [{index}] {case}: py={actual} ref={expected}")
    details["math_cases_compared"] = len(cases["math"])
    details["math_mismatches"] = math_mismatches

    # Offsets and labels.
    offset_mismatches = 0
    for case, expected in zip(cases["offsets"], ref["offsets"]):
        offsets = get_offsets_for_mode(case["mode"], case["spread"])
        labels = [get_harmony_role_label(o, i, len(offsets), case["mode"]) for i, o in enumerate(offsets)]
        if not approx_equal(offsets, expected["offsets"]) or labels != expected["labels"]:
            offset_mismatches += 1
            failures.append(
                f"Offset/label mismatch {case}: py=({offsets},{labels}) ref=({expected['offsets']},{expected['labels']})"
            )
    details["offset_cases_compared"] = len(cases["offsets"])
    details["offset_mismatches"] = offset_mismatches

    # Palettes.
    palette_mismatches = 0
    export_mismatches = 0
    for index, (case, expected) in enumerate(zip(cases["palettes"], ref["palettes"])):
        generator = PaletteGenerator()
        generator.wheel_hue = case["wheelHue"]
        generator.s = case["s"]
        generator.v = case["v"]
        generator.mode = case["mode"]
        generator.spread = case["spread"]
        generator.tone_shift = case["toneShift"]
        generator.wheel_type = case.get("wheelType", "rgb")
        generator.color_space = case.get("colorSpace", "hsv")
        generator.proportion_style = case.get("style", "anime")
        generator.locked_colors = {
            int(key): json.loads(json.dumps(value))
            for key, value in case.get("locks", {}).items()
        }
        if isinstance(case.get("proportions"), list):
            generator.proportion_values = list(case["proportions"])
            generator.current_proportion_count = len(case["proportions"])
        else:
            generator.proportion_values = []
            generator.current_proportion_count = 0
        palette = generator.generate_palette()
        actual_props = list(generator.proportion_values)
        adjustable, spread_label, spread_value = generator.spread_description()
        actual_spread = {
            "display": "flex" if adjustable else "none",
            "label": spread_label,
            "value": spread_value,
        }
        mismatch = False
        if not approx_equal(palette, expected["palette"], tol=1e-8):
            mismatch = True
            if palette_mismatches < 8:
                failures.append(
                    f"Palette mismatch [{index}] {case}:\npy={palette}\nref={expected['palette']}"
                )
        if actual_props != expected["proportions"]:
            mismatch = True
            failures.append(f"Proportions mismatch [{index}]: py={actual_props} ref={expected['proportions']}")
        if not approx_equal(actual_spread, expected["spread"]):
            mismatch = True
            failures.append(f"Spread text mismatch [{index}]: py={actual_spread} ref={expected['spread']}")
        if mismatch:
            palette_mismatches += 1
        if "gpl" in expected:
            actual_gpl = build_gpl_content(generator, palette)
            if actual_gpl != expected["gpl"]:
                export_mismatches += 1
                if export_mismatches <= 5:
                    failures.append(f"GPL mismatch [{index}]\npy={actual_gpl}\nref={expected['gpl']}")
        if "css" in expected:
            actual_css = build_css_content(generator, palette)
            if actual_css != expected["css"]:
                export_mismatches += 1
                if export_mismatches <= 5:
                    failures.append(f"CSS mismatch [{index}]\npy={actual_css}\nref={expected['css']}")
        if "jsonText" in expected:
            actual_json = json.dumps(build_json_payload(generator, palette), indent=2)
            if actual_json != expected["jsonText"]:
                export_mismatches += 1
                if export_mismatches <= 5:
                    failures.append(f"JSON mismatch [{index}]\npy={actual_json}\nref={expected['jsonText']}")
    details["palette_cases_compared"] = len(cases["palettes"])
    details["palette_mismatches"] = palette_mismatches
    details["export_mismatches"] = export_mismatches

    # Redistributions.
    redistribution_mismatches = 0
    for index, (case, expected) in enumerate(zip(cases["redistributions"], ref["redistributions"])):
        values = list(case["start"])
        steps = []
        for step in case["steps"]:
            values = redistribute_palette_proportions(values, step["index"], step["value"])
            steps.append(list(values))
        if steps != expected["steps"] or values != expected["final"]:
            redistribution_mismatches += 1
            if redistribution_mismatches <= 5:
                failures.append(
                    f"Redistribution mismatch [{index}] {case}: py={values} ref={expected['final']}"
                )
        if any(sum(step) != 100 for step in steps):
            failures.append(f"Redistribution total is not 100 for case {index}: {steps}")
    details["redistribution_cases_compared"] = len(cases["redistributions"])
    details["redistribution_mismatches"] = redistribution_mismatches

    # Hex input behavior.
    hex_mismatches = 0
    for index, (case, expected) in enumerate(zip(cases["hexInputs"], ref["hexInputs"])):
        generator = PaletteGenerator()
        rgb = color_math.hex_to_rgb(case["hex"])
        if rgb is None:
            actual = {
                "wheelHue": generator.wheel_hue,
                "s": generator.s,
                "v": generator.v,
                "toast": "Enter a valid 6-digit Hex code (e.g. #3B82F6)",
            }
        else:
            generator.apply_hex(rgb)
            actual = {
                "wheelHue": generator.wheel_hue,
                "s": generator.s,
                "v": generator.v,
                "toast": "Base color updated to " + color_math.rgb_to_hex(*rgb),
            }
        if not approx_equal(actual, expected, tol=1e-9):
            hex_mismatches += 1
            failures.append(f"Hex input mismatch [{index}] {case}: py={actual} ref={expected}")
    details["hex_input_cases_compared"] = len(cases["hexInputs"])
    details["hex_input_mismatches"] = hex_mismatches

    details["failures"] = failures
    details["passed"] = not failures
    return details


def harmony_options_from_html(html_path: Path):
    html = html_path.read_text(encoding="utf-8")
    match = re.search(r'<select[^>]*id="harmonySelect"[^>]*>(.*?)</select>', html, re.S)
    if not match:
        return None
    options = re.findall(r'<option[^>]*value="([^"]+)"[^>]*>(.*?)</option>', match.group(1), re.S)
    return [(value, re.sub(r"\s+", " ", label).strip()) for value, label in options]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, default=DEFAULT_HTML)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--skip-node", action="store_true")
    args = parser.parse_args()

    html_path = args.html
    if not html_path.exists():
        print(f"Reference HTML not found: {html_path}", file=sys.stderr)
        return 2
    options = harmony_options_from_html(html_path)
    if options is not None and options != list(HARMONY_MODES):
        print(f"Harmony option mismatch:\nHTML={options}\nPython={list(HARMONY_MODES)}", file=sys.stderr)
        return 1

    script = extract_script(html_path)
    with tempfile.TemporaryDirectory() as temp_dir:
        script_path = Path(temp_dir) / "chromacraft_reference.js"
        script_path.write_text(script, encoding="utf-8")
        cases = build_cases()
        ref = run_reference(script_path, cases)
    details = compare_all(cases, ref)
    details["harmony_options_compared"] = len(HARMONY_MODES)
    if args.report:
        args.report.write_text(json.dumps(details, indent=2), encoding="utf-8")
    summary = {k: v for k, v in details.items() if k != "failures"}
    print(json.dumps(summary, indent=2))
    if details["failures"]:
        print(f"\nFAILURES ({len(details['failures'])}):")
        for failure in details["failures"][:25]:
            print("-", failure)
        return 1
    print("\nAll HTML-JavaScript vs Python parity checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
