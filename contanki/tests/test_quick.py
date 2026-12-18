# pylint: disable=missing-docstring

from math import pi

from ..quick import QuickSelectMenu
from . import test


@test
def test_quick_select_math():
    assert QuickSelectMenu.get_cart(0, 100) == (0, -100)
    x, y = QuickSelectMenu.get_cart(pi / 2, 100)
    assert abs(x - 100) <= 1
    assert abs(y) <= 1
    assert QuickSelectMenu.get_angle(0, 1) == 0.0
    assert abs(QuickSelectMenu.get_angle(1, 0) - pi / 2) < 1e-9
    assert QuickSelectMenu.get_angle_distance(0, 0) == 0
    assert abs(QuickSelectMenu.get_angle_distance(0, pi) - pi) < 1e-9
    assert QuickSelectMenu.get_size("Card Info")[0] > 0


@test
def test_quick_select_menu_interaction():
    settings = {
        "Select with Stick": True,
        "Select with D-Pad": True,
        "Do Action on Release": False,
        "Do Action on Stick Press": False,
        "Do Action on Stick Flick": False,
        "actions": {
            "review": ["Test Action", "Second Action"],
            "deckBrowser": [],
            "overview": [],
        },
    }

    class Dummy:
        overlay = None

    menu = QuickSelectMenu(Dummy(), settings)
    assert menu.positions["review"]
    assert len(menu.buttons["review"]) == 2
    menu.appear("question")
    assert menu.is_shown
    # Stick pushed up selects one of the configured actions.
    menu.stick_select("question", 0.0, -1.0)
    assert menu.current_action in ("Test Action", "Second Action")
    menu.stick_select("question", 0.0, 0.0)
    assert menu.current_action == ""
    menu.dpad_select("question", (True, False, False, False))
    assert menu.current_action in ("Test Action", "Second Action")
    menu.disappear()
    assert not menu.is_shown
    for button in menu.buttons["review"]:
        assert not button.isVisible()
