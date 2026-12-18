"""Drives graphical gamepad mapping for a generic controller in the real config dialog."""

import json

from aqt.qt import (
    QApplication,
    QPoint,
    QPointF,
    QPushButton,
    QTimer,
    QWebEngineView,
)

from contanki.gamepad_widget import SLOTS, find_input_for_slot, input_label
from contanki.navigation import navigator
from contanki.pointer import wayland_pointer

state: dict = {"phase": "waiting", "started": False}
_focus: dict[str, str] = {}


def log_state() -> None:
    try:
        entry: dict = {
            "phase": state["phase"],
            "connected": bool(mw.contanki.connected),
            "active": QApplication.activeWindow().windowTitle()
            if QApplication.activeWindow() is not None
            else None,
            "dialog_visible": False,
            "ptr": [wayland_pointer().pos.x(), wayland_pointer().pos.y()],
            "ptr_visible": wayland_pointer().visible,
            "ptr_window": wayland_pointer().window.windowTitle()
            if wayland_pointer().window is not None
            else None,
            "focus_widget": QApplication.focusWidget().windowTitle()
            if QApplication.focusWidget() is not None
            else None,
            "focus": list(_focus.values()),
            "deck": mw.col.decks.current().get("name") if mw.col else None,
            "app_state": mw.state,
            "review": getattr(mw.reviewer, "state", None),
        }
        profile = mw.contanki.profile
        if profile is not None:
            entry["profile_controller"] = profile.controller.name
            entry["profile_actions"] = {
                str(i): profile.get("deckBrowser", i) for i in range(12)
            }
            entry["profile_axes"] = {
                str(k): v for k, v in profile.axes_bindings.items()
            }
        dialogs = [
            w
            for w in QApplication.topLevelWidgets()
            if w.isVisible() and w.objectName() == "Contanki Options"
        ]
        dialog = dialogs[0] if dialogs else None
        entry["dialog_visible"] = dialog is not None
        if dialog is not None:
            if state["phase"] == "waiting":
                state["phase"] = "config"
            page = getattr(dialog, "controller_page", None)
            if page is not None:
                entry["controller_name"] = page.controller.name
                entry["is_generic"] = page.is_generic
                entry["learning"] = page.learning_slot
                entry["selected_input"] = page.selected_input
                entry["slots"] = {
                    slot.id: input_label(source)
                    if (source := find_input_for_slot(page.controller, slot.id)) is not None
                    else None
                    for slot in SLOTS
                    if slot.mapping
                }
                entry["names"] = {
                    str(idx): name for idx, name in page.controller.buttons.items()
                }
                entry["axis_names"] = {
                    str(idx): name for idx, name in page.controller.axes.items()
                }
                entry["axis_buttons"] = {
                    str(key): name for key, name in page.controller.axis_buttons.items()
                }
                diagram = page.diagram
                diagram._fit()
                targets = {}
                for slot in SLOTS:
                    if not slot.mapping:
                        continue
                    center = slot.center
                    wx = diagram._ox + center.x() * diagram._scale
                    wy = diagram._oy + center.y() * diagram._scale
                    point = diagram.mapTo(
                        dialog, QPoint(int(round(wx)), int(round(wy)))
                    )
                    targets[slot.id] = [point.x(), point.y()]
                entry["targets"] = targets
                save = None
                for button in dialog.findChildren(QPushButton):
                    if button.isVisible() and button.text() == "Save" and button is not getattr(page, "save_button", None):
                        save = button
                if save is not None:
                    point = save.mapTo(dialog, save.rect().center())
                    entry["save_target"] = [point.x(), point.y()]
            if dialog.tab_bar.currentIndex() != 2:
                dialog.tab_bar.setCurrentIndex(2)
        elif state["phase"] == "config":
            state["phase"] = "live"
            entry["phase"] = "live"
        print("MAP: " + json.dumps(entry), flush=True)
    except Exception as exc:
        print("MAP_ERROR: " + repr(exc), flush=True)


def read_focus() -> None:
    try:
        for view in mw.findChildren(QWebEngineView):
            if not view.isVisible() or type(view).__name__ == "Contanki":
                continue
            view.page().runJavaScript(
                "(() => { const e = document.querySelector('.contanki-focused');"
                " return e ? (e.innerText || e.value || e.title || e.id || e.tagName || '').replace(/\\s+/g, ' ').trim().slice(0, 48) : null; })()",
                lambda result, name=type(view).__name__: _store_focus(name, result),
            )
    except Exception:
        pass


def _store_focus(name: str, result) -> None:
    if result:
        _focus[name] = str(result)
    else:
        _focus.pop(name, None)


def tick() -> None:
    read_focus()
    log_state()
    QTimer.singleShot(120, tick)


def start_watch() -> None:
    if not state["started"]:
        if mw.contanki.connected and QApplication.activeWindow() is not None:
            state["started"] = True
            state["phase"] = "config"
            mw.contanki.on_config()
        else:
            QTimer.singleShot(200, start_watch)


QTimer.singleShot(900, start_watch)
QTimer.singleShot(900, tick)
QTimer.singleShot(45000, lambda: state.update(phase="timeout"))
