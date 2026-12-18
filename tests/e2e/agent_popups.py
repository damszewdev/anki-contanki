"""Exercises popup windows (Qt dialog, combo popup, menu, message box, Preferences)."""

import json

from aqt.qt import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QTimer,
    Qt,
    QVBoxLayout,
)

from contanki.navigation import navigator
from contanki.pointer import wayland_pointer

state: dict = {
    "phase": "waiting",
    "pointer_clicked": False,
    "menu_hit": "",
    "message_result": "",
    "checked": False,
    "combo": "",
    "dialog_visible": False,
    "prefs_visible": False,
    "done": False,
    "target": None,
}
dialog: QDialog | None = None
menu: QMenu | None = None
box: QMessageBox | None = None
started = False


def log_state() -> None:
    try:
        n = navigator()
        widget = n.selected_widget
        popup = QApplication.activePopupWidget()
        active = QApplication.activeWindow()
        pointer = wayland_pointer()
        entry = {
            "phase": state["phase"],
            "connected": bool(mw.contanki.connected),
            "active": active.windowTitle() if active is not None else None,
            "sel_kind": n.selected_kind,
            "sel": None,
            "sel_type": type(widget).__name__ if widget is not None else None,
            "popup": type(popup).__name__ if popup is not None else None,
            "popup_index": n.popup_index,
            "pointer_clicked": state["pointer_clicked"],
            "menu_hit": state["menu_hit"],
            "message_result": state["message_result"],
            "checked": state["checked"],
            "combo": state["combo"],
            "dialog_visible": state["dialog_visible"],
            "prefs_visible": state["prefs_visible"],
            "done": state["done"],
            "target": state["target"],
            "ptr": [pointer.pos.x(), pointer.pos.y()],
            "ptr_visible": pointer.visible,
        }
        if widget is not None:
            for attr in ("text", "currentText"):
                try:
                    value = getattr(widget, attr)()
                    if value:
                        entry["sel"] = str(value)
                        break
                except Exception:
                    pass
            if entry["sel"] is None:
                entry["sel"] = widget.objectName() or type(widget).__name__
        print("POPUP: " + json.dumps(entry), flush=True)
    except Exception as exc:
        print("POPUP_ERROR: " + repr(exc), flush=True)


def setup_dialog() -> None:
    global dialog
    state["phase"] = "dialog"
    dlg = QDialog(mw)
    dlg.setWindowTitle("Contanki Popup Test")
    dlg.setObjectName("ContankiPopupTest")
    layout = QVBoxLayout(dlg)
    layout.addWidget(QLabel("Popup test dialog", dlg))
    checkbox = QCheckBox("Enable feature", dlg)
    checkbox.toggled.connect(lambda value: state.update(checked=bool(value)))
    layout.addWidget(checkbox)
    combo = QComboBox(dlg)
    combo.addItems(["Alpha", "Beta", "Gamma"])
    combo.currentTextChanged.connect(lambda value: state.update(combo=value))
    state["combo"] = combo.currentText()
    layout.addWidget(combo)
    row = QHBoxLayout()
    pointer_button = QPushButton("Pointer target", dlg)
    pointer_button.clicked.connect(lambda: state.update(pointer_clicked=True))
    accept_button = QPushButton("Accept", dlg)
    accept_button.clicked.connect(dlg.accept)
    row.addWidget(pointer_button)
    row.addWidget(accept_button)
    layout.addLayout(row)
    dlg.accepted.connect(on_dialog_done)
    dialog = dlg
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    combo.setFocus(Qt.FocusReason.OtherFocusReason)
    state["dialog_visible"] = True
    center = pointer_button.mapTo(dlg, pointer_button.rect().center())
    state["target"] = [center.x(), center.y()]


def on_dialog_done() -> None:
    state["phase"] = "menu"
    state["dialog_visible"] = False
    QTimer.singleShot(250, setup_menu)


def setup_menu() -> None:
    global menu
    menu = QMenu(mw)
    menu.addAction("Menu one")
    second = menu.addAction("Menu two")
    second.triggered.connect(on_menu_second)
    menu.popup(mw.mapToGlobal(mw.rect().center()))


def on_menu_second() -> None:
    state["menu_hit"] = "second"
    QTimer.singleShot(250, setup_message)


def setup_message() -> None:
    global box, menu
    menu = None
    box = QMessageBox(
        QMessageBox.Icon.Question,
        "Contanki Popup Message",
        "Select an answer with the controller",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        mw,
    )
    box.setDefaultButton(QMessageBox.StandardButton.Yes)
    box.buttonClicked.connect(on_message_clicked)
    box.show()
    box.raise_()
    box.activateWindow()
    state["phase"] = "message"


def on_message_clicked(button) -> None:
    global box
    state["message_result"] = button.text().replace("&", "")
    state["phase"] = "prefs"
    if box is not None:
        box.close()
        box = None
    QTimer.singleShot(350, setup_prefs)


def setup_prefs() -> None:
    mw.onPrefs()
    QTimer.singleShot(700, check_prefs)


def prefs_windows():
    return [
        w
        for w in QApplication.topLevelWidgets()
        if w.isVisible() and w.objectName() == "Preferences"
    ]


def check_prefs() -> None:
    wins = prefs_windows()
    state["prefs_visible"] = bool(wins)
    state["phase"] = "prefs_open" if wins else "done"
    if not wins:
        state["done"] = True


def tick() -> None:
    if state["phase"] == "prefs_open" and not prefs_windows():
        state["prefs_visible"] = False
        state["phase"] = "done"
        state["done"] = True
    log_state()
    QTimer.singleShot(120, tick)


def start_watch() -> None:
    global started
    if not started:
        if mw.contanki.connected and QApplication.activeWindow() is not None:
            started = True
            setup_dialog()
        QTimer.singleShot(200, start_watch)


QTimer.singleShot(900, start_watch)
QTimer.singleShot(900, tick)
QTimer.singleShot(20000, lambda: state.update(phase="timeout"))
