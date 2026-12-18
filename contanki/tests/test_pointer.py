# pylint: disable=missing-docstring

from aqt.qt import (
    QApplication,
    QCheckBox,
    QPoint,
    QPushButton,
    QVBoxLayout,
    QWidget,
    Qt,
)

from ..pointer import WaylandPointer
from . import test


@test
def test_wayland_pointer_move_and_qt_click():
    window = QWidget()
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    layout = QVBoxLayout(window)
    button = QPushButton("Press me", window)
    checkbox = QCheckBox("Check me", window)
    layout.addWidget(button)
    layout.addWidget(checkbox)
    clicked = []
    button.clicked.connect(lambda: clicked.append(True))
    window.resize(240, 120)
    window.show()
    QApplication.processEvents()

    pointer = WaylandPointer()
    pointer._active_window = lambda: window  # type: ignore[method-assign]
    pointer.move(0.2, 0.0, speed=2, accel=1, deadzone=0.05)
    assert pointer.visible
    assert pointer.widget is not None
    pointer.move(10.0, 10.0, speed=2, accel=1, deadzone=0.05)
    assert pointer.pos.x() <= window.width() - 1
    assert pointer.pos.y() <= window.height() - 1

    button_pos = button.mapTo(window, button.rect().center())
    pointer.pos = button_pos
    pointer.click(Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, False)
    pointer.click(Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, True)
    QApplication.processEvents()
    assert clicked == [True]

    # QCheckBox only toggles when its indicator/label is hit.
    box_pos = checkbox.mapTo(window, QPoint(8, checkbox.height() // 2))
    pointer.pos = box_pos
    before = checkbox.isChecked()
    pointer.click(Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, False)
    pointer.click(Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, True)
    QApplication.processEvents()
    assert checkbox.isChecked() != before

    pointer.hide()
    assert not pointer.visible
    assert not pointer.widget.isVisible()
    window.close()
    window.deleteLater()
