# pylint: disable=missing-docstring

from ..controller import (
    BUTTON_ORDER,
    Controller,
    get_controller_list,
    parse_controller_id,
    identify_controller,
)
from . import test

@test
def test_controller():
    controller = Controller("DualShock 4")
    assert controller.name == "DualShock 4"
    assert controller[0] == "Cross"
    assert controller.button(0) == "Cross"
    assert controller.axis(0) == "Left Stick Horizontal"
    assert controller.axis_button(0) == "Left Stick Left"
    print(controller.get_dpad_buttons())
    assert controller.get_dpad_buttons() == (12, 13, 14, 15)
    assert controller.get_stick_button() == 10
    assert controller.num_buttons == 18
    assert controller.num_axes == 4
    assert controller.has_stick
    assert controller.has_dpad
    assert controller.supported

    controller = Controller("Xbox One")
    assert controller.name == "Xbox One"
    assert controller[0] == "A"
    assert controller.button(0) == "A"
    assert controller.axis(0) == "Left Stick Horizontal"
    assert controller.axis_button(0) == "Left Stick Left"
    assert controller.get_dpad_buttons() == (12, 13, 14, 15)
    assert controller.get_stick_button() == 10
    assert controller.num_buttons == 17
    assert controller.num_axes == 4
    assert controller.has_stick
    assert controller.has_dpad
    assert controller.supported

    controller = Controller("Super Nintendo")
    assert controller.name == "Super Nintendo"
    assert controller[0] == "X"
    assert controller.button(0) == "X"
    assert controller.axis(0) == "D-Pad Horizontal"
    assert controller.axis_button(0) == "D-Pad Up"
    # assert controller.get_dpad_buttons() == (4, 5, 6, 7)  # FIXME
    assert controller.num_buttons == 8
    assert controller.num_axes == 2
    assert not controller.has_stick
    assert controller.has_dpad
    assert controller.supported


test_ids = [
    "Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)",
    "Wireless controller (STANDARD GAMEPAD Vendor: 054c Product: 05c4)",
    "Pro Controller (STANDARD GAMEPAD Vendor: 057e Product: 2009)",
    "PS3 GamePad (Vendor: 054c Product: 0268)",
    "PLAYSTATION(R)3 Controller (Vendor: 054c Product: 0268)",
    "Unknown Gamepad (STANDARD GAMEPAD Vendor: 054c Product: 09cc)",
    "Wireless Controller (Vendor: 054c Product: 0ce6)",
    "PLAYSTATION(R)3 Controller (STANDARD GAMEPAD Vendor: 054c Product: 0268)",
    "DualShock 3",
    "Xbox 360 Controller",
    "Invalid Id",
]

test_ids_parsed = [
    ("054c", "0ce6"),
    ("054c", "05c4"),
    ("057e", "2009"),
    ("054c", "0268"),
    ("054c", "0268"),
    ("054c", "09cc"),
    ("054c", "0ce6"),
    ("054c", "0268"),
    (None, None),
    (None, None),
    (None, None),
]


@test
def test_parse_controller_id():
    for test_id, (vendor_id, device_id) in zip(test_ids, test_ids_parsed):
        assert (vendor_id, device_id) == parse_controller_id(test_id)


test_controllers = [
    "DualSense",
    "DualShock 4",
    "Switch Pro",
    "DualShock 3",
    "DualShock 3",
    "DualShock 4",
    "DualSense",
    "DualShock 3",
    "DualShock 3",
    "Xbox 360",
    "Invalid Id",
]


@test
def test_identify_controller():
    for test_id, controller in zip(test_ids, test_controllers):
        result = identify_controller(test_id, 17, 4)
        if controller == "Invalid Id":
            assert result is None or result[0].startswith("Generic Gamepad")
        else:
            assert result is not None
            assert result[0] == controller


@test
def test_identify_generic_controller():
    raw = identify_controller(
        "Acme Gamepad (Vendor: 1234 Product: 5678)", 10, 4, mapping=""
    )
    assert raw is not None
    assert raw[0] == "Generic Gamepad Raw (10 Buttons 4 Axes)"
    standard = identify_controller(
        "Acme Gamepad (Vendor: 1234 Product: 5678)",
        17,
        4,
        mapping="standard",
    )
    assert standard is not None
    assert standard[0] == "Generic Gamepad (17 Buttons 4 Axes)"
    assert identify_controller("Invalid", 0, 0) is None


@test
def test_button_order_includes_all_buttons():
    buttons = list()
    for controller in get_controller_list():
        buttons.extend(list(Controller(controller).buttons.values()))
    for button in buttons:
        if button not in BUTTON_ORDER:
            print(f"Button {button} not in BUTTON_ORDER")
        assert button in BUTTON_ORDER


from ..controller import Controller as _Controller, generic_controller_name


@test
def test_all_controllers_have_consistent_layout():
    for name in get_controller_list():
        controller = _Controller(name)
        assert controller.name == name
        assert controller.num_buttons > 0 and controller.num_axes >= 0
        assert controller.buttons
        assert controller.parent == controller
        if controller.has_dpad and all(
            name in controller.buttons.values()
            for name in ("D-Pad Up", "D-Pad Down", "D-Pad Left", "D-Pad Right")
        ):
            assert controller.get_dpad_buttons() is not None
        assert len(controller.axis_buttons) <= controller.num_axes * 2


@test
def test_controller_json_roundtrip():
    import json

    for name in get_controller_list():
        controller = _Controller(name)
        data = json.loads(controller.to_json())
        assert data["name"] == name
        assert data["num_buttons"] == controller.num_buttons
        assert data["num_axes"] == controller.num_axes
        copy = controller.copy()
        assert copy == controller
        assert copy is not controller


@test
def test_generic_controller_layout():
    standard_name = generic_controller_name(17, 4, True)
    assert standard_name == "Generic Gamepad (17 Buttons 4 Axes)"
    standard = _Controller(standard_name)
    assert standard.num_buttons == 17
    assert standard.num_axes == 4
    assert standard.has_stick
    assert standard.has_dpad
    assert standard.buttons[0] == "A"
    assert standard.buttons[12] == "D-Pad Up"
    assert standard.axes[0] == "Left Stick Horizontal"
    assert standard.get_dpad_buttons() == (12, 13, 14, 15)

    raw_name = generic_controller_name(8, 2, False)
    assert raw_name == "Generic Gamepad Raw (8 Buttons 2 Axes)"
    raw = _Controller(raw_name)
    assert raw.num_buttons == 8
    assert raw.num_axes == 2
    assert raw.buttons[0] == "Button 0"
    assert raw.axes[1] == "Axis 1"
    assert raw.axis_buttons[0] == "Axis 0 -"
    assert raw.axis_buttons[1] == "Axis 0 +"
    assert not raw.has_dpad

    big = _Controller(generic_controller_name(20, 6, True))
    assert big.buttons[19] == "Button 19"
    assert big.axes[5] == "Axis 5"
    try:
        _Controller("Not A Controller")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown controller name should raise ValueError")


@test
def test_8bitdo_detection():
    assert identify_controller(
        "8BitDo Pro 2 (Vendor: 2dc8 Product: 6000)", 17, 4
    )[0] == "8BitDo Pro"
    assert identify_controller(
        "8BitDo Ultimate (Vendor: 2dc8 Product: 3106)", 18, 4
    )[0] == "8BitDo Ultimate"
    assert identify_controller(
        "8BitDo Zero 2 gamepad (Vendor: 045e Product: 02e0)", 15, 4
    )[0] in ("8BitDo Zero (X Input)", "8BitDo Zero (X Input, 2 Axis)")
    assert identify_controller(
        "Xbox 360 Controller (XInput STANDARD GAMEPAD Vendor: 045e Product: 028e)",
        17,
        4,
        ebd=True,
    )[0] == "8BitDo Pro"
