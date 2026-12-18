"""Checks that changing settings in the config dialog is saved and applied."""

import json
import os
import traceback

from aqt.qt import QApplication, QTimer

from contanki.funcs import get_config
from contanki.utils import addon_path


def log(*args) -> None:
    print("SETTINGS:", *args, flush=True)


state = {}
attempts = [0]


def find_dialog():
    for widget in QApplication.topLevelWidgets():
        if widget.isVisible() and widget.objectName() == "Contanki Options":
            return widget
    return None


def run() -> None:
    c = mw.contanki
    if not c.connected or not mw.isActiveWindow():
        attempts[0] += 1
        if attempts[0] > 60:
            log("FAILED: controller not connected or window not focused")
            os._exit(1)
        QTimer.singleShot(300, run)
        return
    state["config"] = dict(get_config())
    state["profile"] = c.profile.copy()
    state["profile_name"] = c.profile.name
    c.on_config()
    QTimer.singleShot(700, modify)


def modify() -> None:
    try:
        dialog = find_dialog()
        if dialog is None:
            log("FAILED: config dialog not found")
            os._exit(1)
        options = dialog.options_page.options
        options["Cursor Speed"].setValue(20)
        options["Overlays Always On"].setChecked(False)
        options["Stick Deadzone"].setValue(7)
        tab = dialog.controls_page.tabs["deckBrowser"]
        combo = tab.combos[0]
        combo.setCurrentText("Sync")
        quick = dialog.options_page.quick_select._checkboxes["Select with D-Pad"]
        quick.setChecked(False)
        state["ui_help"] = bool(
            options["Cursor Speed"].toolTip()
            and options["Stick Deadzone"].toolTip()
            and options["Overlays Always On"].toolTip()
            and quick.toolTip()
            and combo.toolTip()
            and dialog.options_page.axis_roles.dropdowns[0].toolTip()
        )
        dialog.save()
        QTimer.singleShot(500, verify)
    except Exception:
        log("FAILED:", traceback.format_exc())
        os._exit(1)


def verify() -> None:
    try:
        config = get_config()
        profile = mw.contanki.profile
        assert config["Cursor Speed"] == 20
        assert config["Overlays Always On"] is False
        assert config["Stick Deadzone"] == 7
        assert profile.get("deckBrowser", 0) == "Sync"
        assert profile.quick_select["Select with D-Pad"] is False
        assert state.get("ui_help")
        log("PASS saved settings and bindings", json.dumps({
            "cursor_speed": config["Cursor Speed"],
            "deadzone": config["Stick Deadzone"],
            "binding": profile.get("deckBrowser", 0),
            "quick_select_dpad": profile.quick_select["Select with D-Pad"],
            "ui_help": state.get("ui_help"),
        }))
        restore()
    except Exception:
        log("FAILED:", traceback.format_exc())
        os._exit(1)


def restore() -> None:
    try:
        original = state.get("config")
        if original is not None:
            mw.addonManager.writeConfig("contanki", original)
        profile = state.get("profile")
        if profile is not None:
            profile.name = state["profile_name"]
            profile.save()
        log("DONE")
    except Exception:
        log("RESTORE_FAILED:", traceback.format_exc())
    os._exit(0)


QTimer.singleShot(1200, run)
QTimer.singleShot(20000, lambda: (log("FAILED: timeout"), os._exit(1)))
