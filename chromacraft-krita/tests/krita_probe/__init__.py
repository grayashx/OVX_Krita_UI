"""Headless Krita test probe for ChromaCraft (test-only plugin)."""

from __future__ import annotations

import json
import os
import traceback
from pathlib import Path

from krita import Extension, Krita
from PyQt6.QtCore import QEvent, QTimer, Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDockWidget,
    QLabel,
    QListWidget,
    QSlider,
    QTableView,
    QTabWidget,
    QToolButton,
)

OUT_DIR = Path(os.environ.get("CC_TEST_OUT", "/tmp/chromacraft_test"))
RESULT_PATH = OUT_DIR / "results.json"
LOG_PATH = OUT_DIR / "probe.log"


def log(message: str):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(message + "\n")


def load_results():
    if RESULT_PATH.exists():
        try:
            return json.loads(RESULT_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"steps": {}, "errors": []}


def save_results(results):
    RESULT_PATH.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")


def record(results, name, data):
    results["steps"][name] = data
    save_results(results)
    log(f"STEP {name}: {json.dumps(data, default=str)[:500]}")


def record_error(results, name, exc):
    results["errors"].append({"step": name, "error": str(exc), "traceback": traceback.format_exc()})
    save_results(results)
    log(f"ERROR {name}: {exc}\n{traceback.format_exc()}")


class ProbeExtension(Extension):
    def __init__(self, parent):
        super().__init__(parent)
        self._started = False

    def setup(self):
        log("probe setup called")
        if self._started:
            return
        self._started = True
        QTimer.singleShot(5000, self.run)

    def createActions(self, window):
        pass

    def _find_dock(self, window):
        docks = []
        try:
            docks.extend(window.dockers())
        except Exception:
            pass
        for dock in docks:
            if not isinstance(dock, QDockWidget):
                continue
            title = (dock.windowTitle() or "").lower()
            name = (dock.objectName() or "").lower()
            if "palette" in title or "palette" in name:
                return dock
        return None

    def _custom_bar_scan(self, results):
        try:
            from canvasstudio.core import custom_bar as csb
        except Exception as exc:
            record(results, "custom_bars", {"import_err": repr(exc)})
            return
        from PyQt6.QtWidgets import QApplication, QWidget
        app = QApplication.instance()
        bars = []
        seen = set()

        def add(w):
            if w is None or id(w) in seen:
                return
            seen.add(id(w))
            try:
                if isinstance(w, csb.CustomBar):
                    bars.append(w)
            except Exception:
                pass

        for w in app.topLevelWidgets():
            add(w)
        try:
            win = app.activeWindow()
            if win is not None:
                for w in win.findChildren(QWidget):
                    add(w)
        except Exception:
            pass
        out = []
        for b in bars:
            try:
                items = []
                for k, e in (getattr(b, "_borrowed", {}) or {}).items():
                    label = None
                    if isinstance(e, dict):
                        label = e.get("label")
                    items.append({"key": k, "label": label})
                targets = []
                try:
                    for t in (b.icon_targets() or []):
                        targets.append([t[0], t[1]])
                except Exception:
                    pass
                out.append({"bar_id": b.bar_id, "label": b.bar_label(), "items": items, "targets": targets})
            except Exception as exc:
                out.append({"err": repr(exc)})
        try:
            from canvasstudio.core import bar_settings as bs
            dbg_ids = list(bs.load_custom_bars())
        except Exception as exc:
            dbg_ids = ["err:%s" % exc]
        record(results, "custom_bars", {"count": len(out), "bars": out, "custom_bar_ids": dbg_ids})

    def run(self):
        results = load_results()
        app = Krita.instance()
        try:
            window = app.activeWindow() or (app.windows()[0] if app.windows() else None)
            app_data_location = ""
            try:
                from krita import Krita as KritaClass
                app_data_location = str(KritaClass.getAppDataLocation() or "")
            except Exception:
                pass
            record(results, "krita_start", {
                "version": app.version(),
                "has_window": window is not None,
                "window_count": len(app.windows()),
                "resources_palette_count": len(app.resources("palette") or {}),
                "app_data_location": app_data_location,
            })
            doc = None
            if window is not None:
                try:
                    doc = app.createDocument(320, 240, "ChromaCraft Test", "RGBA", "U8", "", 72.0)
                    window.addView(doc)
                    QApplication.processEvents()
                    import time
                    time.sleep(0.2)
                    QApplication.processEvents()
                    record(results, "test_document", {"created": doc is not None, "name": doc.name() if doc else None})
                except Exception as exc:
                    record_error(results, "test_document", exc)
            dock = self._find_dock(window) if window is not None else None
            record(results, "find_palette_dock", {
                "found": dock is not None,
                "object_name": dock.objectName() if dock else None,
                "window_title": dock.windowTitle() if dock else None,
                "dock_names": [
                    {"object": d.objectName(), "title": d.windowTitle()}
                    for d in (window.dockers() if window else [])
                    if isinstance(d, QDockWidget)
                ][:30],
            })
            if dock is not None:
                dock.show()
                dock.raise_()
                QApplication.processEvents()

            import chromacraft
            from chromacraft import chromacraft_window
            from chromacraft.palette_generator import PaletteGenerator, build_css_content, build_gpl_content, build_json_payload
            from chromacraft.style_engine import STYLE_PROFILES

            ext = getattr(chromacraft, "_instance", None)
            record(results, "plugin_loaded", {
                "extension": ext is not None,
                "desktop_plugin_loaded": True,
            })
            if ext is not None:
                ext.setup()
                QApplication.processEvents()

            self._custom_bar_scan(results)
            # + button checks -------------------------------------------------
            import time as _time
            for _ in range(30):
                QApplication.processEvents()
                _time.sleep(0.1)
            plus_info = {"colour_button_found": False, "button_count": 0}
            buttons = []
            color_btn = None
            for top in QApplication.topLevelWidgets():
                for candidate in top.findChildren(QToolButton):
                    try:
                        if candidate.property("role") == "color":
                            color_btn = candidate
                            break
                    except Exception:
                        continue
                if color_btn is not None:
                    break
            if color_btn is not None:
                plus_info["colour_button_found"] = True
                try:
                    color_btn.click()
                except Exception as exc:
                    record_error(results, "color_click", exc)
                for _ in range(12):
                    QApplication.processEvents()
                    _time.sleep(0.05)
            for top in QApplication.topLevelWidgets():
                for candidate in top.findChildren(QToolButton):
                    try:
                        if candidate.objectName() == "chromacraftOpenButton":
                            buttons.append(candidate)
                    except Exception:
                        continue
            panel = None
            panel_tabs = None
            for candidate in QApplication.topLevelWidgets():
                try:
                    tabs = candidate.findChild(QTabWidget)
                    if tabs is None:
                        continue
                    labels = [tabs.tabText(i) for i in range(tabs.count())]
                    joined = " ".join(labels).lower()
                    if "wide gamut" in joined and "palette" in joined:
                        panel = candidate
                        panel_tabs = tabs
                        break
                except Exception:
                    continue
            plus_info["panel_found"] = panel is not None
            if panel_tabs is not None:
                plus_info["tabs"] = [panel_tabs.tabText(i) for i in range(panel_tabs.count())]
                corner = panel_tabs.cornerWidget(Qt.Corner.TopRightCorner)
                plus_info["corner_is_plus"] = bool(
                    corner is not None and corner.objectName() == "chromacraftOpenButton")
            in_docker = 0
            if dock is not None and dock.widget() is not None:
                for candidate in dock.widget().findChildren(QToolButton):
                    try:
                        if candidate.objectName() == "chromacraftOpenButton":
                            in_docker += 1
                    except Exception:
                        pass
            plus_info["in_palette_docker"] = in_docker
            in_bar = 0
            for top in QApplication.topLevelWidgets():
                for widget in top.findChildren(QWidget):
                    lay = getattr(widget, "body_layout", None)
                    if lay is None:
                        continue
                    for idx in range(lay.count()):
                        item = lay.itemAt(idx)
                        child = item.widget() if item is not None else None
                        try:
                            if child is not None and child.objectName() == "chromacraftOpenButton":
                                in_bar += 1
                        except Exception:
                            pass
            plus_info["in_bar_body_layout"] = in_bar
            button = buttons[0] if buttons else None
            if button is not None:
                plus_info.update({
                    "button_count": len(buttons),
                    "text": button.text(),
                    "tooltip": button.toolTip(),
                    "accessible_name": button.accessibleName(),
                    "is_visible": button.isVisible(),
                    "is_enabled": button.isEnabled(),
                    "initial_palette_name": "",
                })
            record(results, "plus_button", plus_info)

            if button is not None:
                try:
                    button.click()
                except Exception as exc:
                    record_error(results, "open_click", exc)
                QApplication.processEvents()
                _time.sleep(0.15)
                QApplication.processEvents()
                windows = [
                    w for w in QApplication.topLevelWidgets()
                    if isinstance(w, chromacraft_window.ChromaCraftWindow)
                ]
                win = windows[0] if windows else None
                ancestors_dock = False
                if win is not None:
                    node = win.parentWidget()
                    while node is not None:
                        if isinstance(node, QDockWidget):
                            ancestors_dock = True
                            break
                        node = node.parentWidget()
                record(results, "open_first", {
                    "window_count": len(windows),
                    "visible": win.isVisible() if win else None,
                    "is_separate_window": bool(win.isWindow()) if win else None,
                    "is_inside_dock": ancestors_dock,
                    "size": [win.width(), win.height()] if win else None,
                    "title": win.windowTitle() if win else None,
                })
                if win is not None:
                    win.grab().save(str(OUT_DIR / "chromacraft_default.png"))
                    first_id = id(win)
                    button.click()
                    QApplication.processEvents()
                    _time.sleep(0.1)
                    QApplication.processEvents()
                    windows2 = [
                        w for w in QApplication.topLevelWidgets()
                        if isinstance(w, chromacraft_window.ChromaCraftWindow)
                    ]
                    record(results, "open_second", {
                        "window_count": len(windows2),
                        "same_window": bool(windows2) and id(windows2[0]) == first_id,
                        "visible": windows2[0].isVisible() if windows2 else None,
                    })
                    self.run_ui_tests(results, win, chromacraft_window, STYLE_PROFILES)
                    win.close()
                    QApplication.processEvents()
                    QApplication.sendPostedEvents(None, int(QEvent.Type.DeferredDelete))
                    QApplication.processEvents()
                    _time.sleep(0.1)
                    button.click()
                    QApplication.processEvents()
                    _time.sleep(0.15)
                    QApplication.processEvents()
                    windows3 = [
                        w for w in QApplication.topLevelWidgets()
                        if isinstance(w, chromacraft_window.ChromaCraftWindow)
                    ]
                    record(results, "close_reopen_window", {
                        "window_count": len(windows3),
                        "new_instance": bool(windows3) and id(windows3[0]) != first_id,
                        "visible": windows3[0].isVisible() if windows3 else None,
                    })
                    if windows3:
                        windows3[0].close()
                        QApplication.processEvents()
            dock_plus = 0
            if dock is not None and dock.widget() is not None:
                for candidate in dock.widget().findChildren(QToolButton):
                    try:
                        if candidate.objectName() == "chromacraftOpenButton":
                            dock_plus += 1
                    except Exception:
                        pass
            record(results, "dock_lifecycle", {
                "plus_buttons_in_dock": dock_plus,
                "plus_buttons_in_color_panel": len(buttons),
            })

        except Exception as exc:
            record_error(results, "fatal", exc)
        finally:
            record(results, "completed", True)
            log("PROBE COMPLETE")
            QTimer.singleShot(300, QApplication.quit)
            QTimer.singleShot(3000, lambda: os._exit(0))

    def run_ui_tests(self, results, win, chromacraft_window, STYLE_PROFILES):
        import time
        from chromacraft.palette_generator import build_gpl_content

        # Controls and defaults
        style_select = win.style_select
        enabled_styles = []
        for i in range(style_select.count()):
            item = style_select.model().item(i)
            if item is not None and item.isEnabled() and style_select.itemData(i):
                enabled_styles.append(style_select.itemData(i))
        record(results, "ui_controls", {
            "harmony_count": win.harmony_select.count(),
            "harmony_options": [win.harmony_select.itemData(i) for i in range(win.harmony_select.count())],
            "style_enabled_count": len(enabled_styles),
            "style_ids": enabled_styles,
            "initial_palette": [item["hex"] for item in win.generator.generate_palette()],
            "initial_proportions": list(win.generator.proportion_values),
            "readout": win.readout_label.text(),
            "engine_badge": win.engine_badge.text(),
            "initial_tiles": len(win._tiles),
            "initial_fields": len(win._fields),
        })

        # Harmony mode -> dynamic controls
        idx = win.harmony_select.findData("triadic")
        win.harmony_select.setCurrentIndex(idx)
        QApplication.processEvents()
        time.sleep(0.05)
        QApplication.processEvents()
        triadic = win.generator.generate_palette()
        record(results, "harmony_triadic", {
            "mode": win.generator.mode,
            "tile_count": len(win._tiles),
            "field_count": len(win._fields),
            "palette_len": len(triadic),
            "roles": [i["role"]["label"] for i in triadic],
            "pct": [i["role"]["pct"] for i in triadic],
            "pct_sum": sum(i["role"]["pct"] for i in triadic),
            "proportion_total_text": win.proportion_total.text(),
            "spread_visible": win.spread_group.isVisible(),
        })

        # Style changes palette
        before_style = [i["hex"] for i in triadic]
        idx = win.style_select.findData("neon")
        win.style_select.setCurrentIndex(idx)
        QApplication.processEvents()
        neon_palette = win.generator.generate_palette()
        record(results, "style_neon", {
            "style": win.generator.proportion_style,
            "description": win.style_description.text(),
            "before": before_style,
            "after": [i["hex"] for i in neon_palette],
            "proportions": list(win.generator.proportion_values),
            "changed_description": win.style_description.text() == STYLE_PROFILES["neon"]["description"],
        })

        # Spread visibility/labels
        win.harmony_select.setCurrentIndex(win.harmony_select.findData("split_complementary"))
        QApplication.processEvents()
        win.spread_slider.setValue(45)
        QApplication.processEvents()
        spread_split = {
            "visible": win.spread_group.isVisible(),
            "label": win.spread_label.text(),
            "value": win.spread_value.text(),
            "spread": win.generator.spread,
        }
        win.harmony_select.setCurrentIndex(win.harmony_select.findData("tetradic"))
        QApplication.processEvents()
        spread_tetradic = {
            "visible": win.spread_group.isVisible(),
            "label": win.spread_label.text(),
            "value": win.spread_value.text(),
        }
        win.harmony_select.setCurrentIndex(win.harmony_select.findData("complementary"))
        QApplication.processEvents()
        spread_comp = {"visible": win.spread_group.isVisible()}
        record(results, "spread_controls", {
            "split": spread_split, "tetradic": spread_tetradic, "complementary": spread_comp,
        })

        # Back to split, test tone and proportions
        win.harmony_select.setCurrentIndex(win.harmony_select.findData("split_complementary"))
        QApplication.processEvents()
        base_before_tone = [i["hex"] for i in win.generator.generate_palette()]
        win.tone_slider.setValue(40)
        QApplication.processEvents()
        tone_palette = win.generator.generate_palette()
        record(results, "tone_slider", {
            "tone": win.generator.tone_shift,
            "tone_label": win.tone_value.text(),
            "before": base_before_tone,
            "after": [i["hex"] for i in tone_palette],
        })
        win.reset_tone_btn.click()
        QApplication.processEvents()
        record(results, "tone_reset", {
            "tone": win.generator.tone_shift,
            "label": win.tone_value.text(),
            "toast": win.toast.text(),
        })

        # Proportion slider at index 0 to 70
        field = win._fields[0]
        field.slider.setValue(70)
        QApplication.processEvents()
        time.sleep(0.05)
        QApplication.processEvents()
        prop_palette = win.generator.generate_palette()
        preview_hex = [item["hex"] for item in win.vertical_preview._items]
        record(results, "proportion_slider", {
            "values": list(win.generator.proportion_values),
            "sum": sum(win.generator.proportion_values),
            "pct": [i["role"]["pct"] for i in prop_palette],
            "vertical_preview_matches": preview_hex == [i["hex"] for i in prop_palette],
            "preview_pct": [item["role"]["pct"] for item in win.vertical_preview._items],
            "ratio_summary": win.ratio_summary.text(),
            "field_outputs": [f.output.text() for f in win._fields],
        })

        # Lock behavior
        before_lock = win.generator.generate_palette()
        win._tiles[1].lock_button.click()
        QApplication.processEvents()
        locked_after = win.generator.generate_palette()
        win.generator.wheel_hue = 10.0
        win.render_all()
        QApplication.processEvents()
        after_move = win.generator.generate_palette()
        record(results, "lock_behavior", {
            "locked_idx": [i for i in range(len(locked_after)) if locked_after[i]["isLocked"]],
            "locked_base_hex_before": locked_after[1]["baseHex"],
            "locked_base_hex_after_wheel_move": after_move[1]["baseHex"],
            "primary_base_hex_after_wheel_move": after_move[0]["baseHex"],
            "locked_label": win._tiles[1].lock_button.text(),
        })
        # unlock
        win._tiles[1].lock_button.click()
        QApplication.processEvents()

        # Hex input invalid & valid
        win.hex_input.setText("#12345")
        win.apply_hex_btn.click()
        QApplication.processEvents()
        invalid_toast = win.toast.text()
        win.hex_input.setText("#3B82F6")
        win.apply_hex_btn.click()
        QApplication.processEvents()
        valid_palette = win.generator.generate_palette()
        record(results, "hex_input", {
            "invalid_toast": invalid_toast,
            "valid_toast": win.toast.text(),
            "palette_primary": valid_palette[0]["hex"],
            "hex_input_value": win.hex_input.text(),
        })

        # Exports (builders + UI button feedback). Offscreen Qt has no
        # system clipboard, so clipboard text itself is checked by the
        # standalone Qt test and the parity harness.
        from chromacraft.palette_generator import build_css_content, build_json_payload
        win.copy_css_btn.click()
        QApplication.processEvents()
        css_toast = win.toast.text()
        css_content = build_css_content(win.generator, valid_palette)
        win.copy_json_btn.click()
        QApplication.processEvents()
        json_toast = win.toast.text()
        json_payload = build_json_payload(win.generator, valid_palette)
        record(results, "exports", {
            "css_starts": css_content.startswith(":root {"),
            "css_lines": len(css_content.splitlines()),
            "css_toast": css_toast,
            "json_valid": isinstance(json_payload, dict),
            "json_mode": json_payload.get("mode"),
            "json_colors": len(json_payload.get("colors", [])),
            "json_toast": json_toast,
            "gpl_builder_lines": len(build_gpl_content(win.generator, valid_palette).splitlines()),
        })

        # Saved palettes
        win.save_palette_btn.click()
        QApplication.processEvents()
        saved_count_text = win.saved_count.text()
        win._load_saved(0)
        QApplication.processEvents()
        load_toast = win.toast.text()
        win._delete_saved(0)
        QApplication.processEvents()
        record(results, "saved_palettes", {
            "after_save_count": saved_count_text,
            "after_load_toast": load_toast,
            "after_delete_count": win.saved_count.text(),
            "after_delete_rows": win.saved_layout.count(),
        })

        # Toggles
        win.wheel_type_toggle._select("ryb", True)
        QApplication.processEvents()
        win.space_toggle._select("oklch", True)
        QApplication.processEvents()
        toggled = win.generator.generate_palette()
        record(results, "toggles", {
            "wheel_type": win.generator.wheel_type,
            "color_space": win.generator.color_space,
            "readout": win.readout_label.text(),
            "badge": win.engine_badge.text(),
            "palette": [i["hex"] for i in toggled],
        })
        win.wheel_type_toggle._select("rgb", True)
        win.space_toggle._select("hsv", True)
        QApplication.processEvents()

        # Randomize (call button)
        before_random = [i["hex"] for i in win.generator.generate_palette()]
        win.randomize_btn.click()
        QApplication.processEvents()
        after_random = [i["hex"] for i in win.generator.generate_palette()]
        record(results, "randomize", {
            "changed": before_random != after_random,
            "wheel_hue": win.generator.wheel_hue,
        })

        # Reset all
        win.style_select.setCurrentIndex(win.style_select.findData("neon"))
        QApplication.processEvents()
        win.reset_all_btn.click()
        QApplication.processEvents()
        reset_palette = win.generator.generate_palette()
        record(results, "reset_all", {
            "mode": win.generator.mode,
            "spread": win.generator.spread,
            "tone": win.generator.tone_shift,
            "style": win.generator.proportion_style,
            "proportions": list(win.generator.proportion_values),
            "palette": [i["hex"] for i in reset_palette],
            "toast": win.toast.text(),
            "locks": list(win.generator.locked_colors.keys()),
        })

        # Responsive layout
        win.resize(880, 820)
        QApplication.processEvents()
        q1 = (win._main_narrow, win._header_narrow, win._workspace_narrow)
        win.resize(700, 820)
        QApplication.processEvents()
        q2 = (win._main_narrow, win._header_narrow, win._workspace_narrow)
        win.resize(1320, 880)
        QApplication.processEvents()
        q3 = (win._main_narrow, win._header_narrow, win._workspace_narrow)
        record(results, "responsive", {
            "width_880": q1, "width_700": q2, "width_1320": q3,
        })
        win.grab().save(str(OUT_DIR / "chromacraft_reset.png"))


probe_instance = None


def register_probe():
    global probe_instance
    try:
        log("probe register called")
        app = Krita.instance()
        if probe_instance is None:
            probe_instance = ProbeExtension(app)
            app.addExtension(probe_instance)
    except Exception as exc:
        log(f"register probe failed: {exc}")


register_probe()
