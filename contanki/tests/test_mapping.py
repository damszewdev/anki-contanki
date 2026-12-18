# pylint: disable=missing-docstring

from types import SimpleNamespace

from aqt.qt import QApplication, QPointF, QWidget

from ..config import ControllerPage
from ..controller import Controller
from ..gamepad_widget import (
    MAPPING_SLOTS,
    SLOT_BY_ID,
    SLOT_DEFAULT_ACTION,
    SLOTS,
    GamepadDiagram,
    canonical_slot,
    default_name_for_input,
    find_input_for_slot,
    input_label,
    input_name_at,
    set_input_name,
)
from ..profile import Profile, get_profile
from . import test


@test
def test_gamepad_diagram_layout_and_hit_testing():
    diagram = GamepadDiagram()
    diagram.resize(760, 420)
    diagram._fit()

    def widget_point(design_x: float, design_y: float) -> QPointF:
        return QPointF(
            diagram._ox + design_x * diagram._scale,
            diagram._oy + design_y * diagram._scale,
        )

    assert {slot.id for slot in SLOTS} == set(SLOT_BY_ID)
    assert MAPPING_SLOTS
    for slot in SLOTS:
        assert diagram.slot_at(widget_point(slot.center.x(), slot.center.y())) == slot.id, slot.id
    assert diagram.slot_at(QPointF(-5, -5)) is None
    # Overlapping D-pad arms pick the arm whose centre is closest.
    left = SLOT_BY_ID["D-Pad Left"].center
    assert diagram.slot_at(widget_point(left.x() + 4, left.y() - 4)) == "D-Pad Left"
    # The same conversion is used when drawing and hit-testing.
    assert diagram.slot_at(widget_point(295, 35)) == "Left Trigger"
    # Xbox-style layout: triggers above shoulders, Y above A, X left of B,
    # left stick above the D-pad and right stick below the face buttons.
    y = SLOT_BY_ID["Y"].center
    a = SLOT_BY_ID["A"].center
    x = SLOT_BY_ID["X"].center
    b = SLOT_BY_ID["B"].center
    assert y.y() < x.y() < a.y()
    assert x.x() < b.x() and abs(x.y() - b.y()) < 1
    assert SLOT_BY_ID["Left Trigger"].center.y() < SLOT_BY_ID["Left Shoulder"].center.y()
    assert SLOT_BY_ID["Right Trigger"].center.y() < SLOT_BY_ID["Right Shoulder"].center.y()
    assert SLOT_BY_ID["Left Stick"].center.y() < SLOT_BY_ID["D-Pad Up"].center.y()
    assert SLOT_BY_ID["Right Stick"].center.y() > a.y()
    for slot_id in ("A", "B", "X", "Y", "D-Pad Up", "D-Pad Down", "D-Pad Left", "D-Pad Right"):
        assert slot_id in SLOT_DEFAULT_ACTION


@test
def test_mapping_input_helpers():
    assert canonical_slot("Cross") == "A"
    assert canonical_slot("Circle") == "B"
    assert canonical_slot("Square") == "X"
    assert canonical_slot("Triangle") == "Y"
    assert canonical_slot("L1") == "Left Shoulder"
    assert canonical_slot("View") == "Back"
    assert canonical_slot("Xbox") == "Home"
    assert canonical_slot("Button 0") is None
    assert input_label(0) == "B0"
    assert input_label(11) == "B11"
    assert input_label(100) == "A0-"
    assert input_label(101) == "A0+"
    assert input_label(102) == "A1-"

    controller = Controller("Generic Gamepad Raw (8 Buttons 4 Axes)")
    assert default_name_for_input(controller, 0) == "Button 0"
    assert default_name_for_input(controller, 105) == "Axis 2 +"
    set_input_name(controller, 0, "A")
    set_input_name(controller, 100, "D-Pad Up")
    assert input_name_at(controller, 0) == "A"
    assert input_name_at(controller, 100) == "D-Pad Up"
    assert find_input_for_slot(controller, "A") == 0
    assert find_input_for_slot(controller, "D-Pad Up") == 100
    set_input_name(controller, 100, "")
    assert find_input_for_slot(controller, "D-Pad Up") is None


@test
def test_controller_page_graphical_rebinding():
    controller = Controller("Generic Gamepad Raw (8 Buttons 4 Axes)")
    source = get_profile("Standard Gamepad (17 Buttons 4 Axes)")
    assert source is not None
    profile = Profile(source.to_dict())
    profile.controller = controller

    class _Parent(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.contanki = SimpleNamespace(
                len_buttons=controller.num_buttons, len_axes=controller.num_axes
            )

        def get_profile(self) -> Profile:
            return profile

        def reload(self) -> None:
            pass

    profile.update_binding("dialog", 1, "Escape")
    assert profile.get("config", 1) == "Escape"

    parent = _Parent()
    page = ControllerPage(parent, controller)
    c = page.controller
    assert page.is_generic

    # Slot-first mapping assigns the semantic name and default action.
    page.assign_slot("A", 0)
    assert c.buttons[0] == "A"
    assert profile.get("all", 0) == "Enter"
    page.assign_slot("B", 1)
    assert c.buttons[1] == "B"
    assert profile.get("all", 1) == "Back"

    # Mapping another physical button to an occupied slot swaps the old input
    # back to its generic name and removes its old action.
    page.assign_slot("A", 2)
    assert c.buttons[2] == "A"
    assert c.buttons[0] == "Button 0"
    assert profile.get("all", 2) == "Enter"
    assert profile.get("all", 0) == ""

    # Input-first mapping: select a detected input, then click a graphic slot.
    page.select_input(1)
    assert page.selected_input == 1
    page.on_slot_clicked("Left Shoulder")
    assert page.selected_input is None
    assert c.buttons[1] == "Left Shoulder"
    assert profile.get("all", 1) == "Undo"

    # Clicking an unmapped slot opens an inline mouse-only picker.
    page.on_slot_clicked("X")
    assert page.learning_slot == "X"
    assert not page.picker_row.isHidden()
    assert "Physical input for X" in page.picker_label.text()
    picker_index = page.picker_combo.findData(3)
    assert picker_index > 0
    page.picker_combo.setCurrentIndex(picker_index)
    page._on_picker_activated(picker_index)
    QApplication.processEvents()
    assert page.learning_slot is None
    assert page.picker_row.isHidden()
    assert c.buttons[3] == "X"

    # The picker for a D-pad slot also offers axis directions.
    page.on_slot_clicked("D-Pad Up")
    assert any(page.picker_combo.itemData(i) == 100 for i in range(page.picker_combo.count()))
    page._cancel_slot()
    assert page.learning_slot is None

    # D-pad buttons on a generic controller are recognised as a D-pad.
    for button, slot in zip((4, 5, 6, 7), ("D-Pad Up", "D-Pad Down", "D-Pad Left", "D-Pad Right")):
        page.assign_slot(slot, button)
    assert c.buttons[4] == "D-Pad Up"
    assert c.dpad_buttons == (4, 5, 6, 7)
    assert c.has_dpad

    # An axis direction can be mapped to a D-pad slot; the axis role becomes Focus.
    page.assign_slot("D-Pad Up", 100)
    assert c.axis_buttons[0] == "D-Pad Up"
    assert profile.axes_bindings[0] == "Focus"
    assert c.axes[0] == "D-Pad Vertical"
    assert c.buttons[4] == "Button 4"

    # Other axis mappings are rejected with a helpful hint.
    before = dict(c.axis_buttons)
    page.assign_slot("A", 101)
    assert dict(c.axis_buttons) == before
    assert "Axis inputs can only be mapped to D-pad slots" in page.hint.text()

    parent.deleteLater()
