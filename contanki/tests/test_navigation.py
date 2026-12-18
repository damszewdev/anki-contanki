# pylint: disable=missing-docstring

from aqt.qt import (
    QApplication,
    QCheckBox,
    QDialog,
    QPushButton,
    QVBoxLayout,
    Qt,
)

from ..navigation import FocusNavigator
from . import test


def _entry(x, y, w=60, h=20, selected=False, label="", primary=False, kind="web"):
    from aqt.qt import QRectF

    return {
        "kind": kind,
        "rect": QRectF(x, y, w, h),
        "selected": selected,
        "label": label,
        "primary": primary,
        "area": 100 if primary else 10,
    }


@test
def test_spatial_focus_pick():
    nav = FocusNavigator()
    entries = [
        _entry(10, 10, selected=True, label="start"),
        _entry(140, 10, label="right"),
        _entry(10, 90, label="down"),
        _entry(140, 90, label="diag"),
    ]
    assert nav._pick(None, entries, "right")["label"] == "right"
    assert nav._pick(None, entries, "down")["label"] == "down"
    assert nav._pick(None, entries, "left")["label"] == "start"
    assert nav._pick(None, entries, "next")["label"] == "right"
    assert nav._pick(None, entries, "prev")["label"] == "diag"
    # Initial selection prefers the primary view / answer button.
    fresh = [
        _entry(10, 10, label="toolbar", primary=False),
        _entry(10, 50, label="main", primary=True),
        _entry(10, 120, label="bottom", primary=False),
    ]
    assert nav._pick(None, fresh, "down")["label"] == "main"
    special = [
        _entry(10, 10, label="Edit", primary=True),
        dict(_entry(80, 10, label="Show Answer", primary=True), id="ansbut"),
    ]
    assert nav._pick(None, special, "down")["id"] == "ansbut"


@test
def test_qt_focus_navigation_and_activation():
    dialog = QDialog()
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    layout = QVBoxLayout(dialog)
    checkbox = QCheckBox("Check me", dialog)
    button = QPushButton("Click me", dialog)
    layout.addWidget(checkbox)
    layout.addWidget(button)
    clicked = []
    button.clicked.connect(lambda: clicked.append(True))
    dialog.resize(240, 120)
    dialog.show()
    QApplication.processEvents()

    nav = FocusNavigator()
    original_window = nav._window
    nav._window = lambda: dialog  # type: ignore[method-assign]
    try:
        nav.clear_selection()
        nav.move("next")
        assert nav.selected_kind == "qt"
        assert nav.selected_widget is checkbox
        assert nav.activate()
        QApplication.processEvents()
        assert checkbox.isChecked()
        nav.move("next")
        assert nav.selected_widget is button
        assert nav.activate()
        QApplication.processEvents()
        assert clicked == [True]
    finally:
        nav._window = original_window  # type: ignore[method-assign]
        nav.clear_selection()
        dialog.close()
        dialog.deleteLater()
