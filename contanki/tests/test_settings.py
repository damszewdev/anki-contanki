# pylint: disable=missing-docstring

from aqt import mw

from .. import funcs
from ..actions import (
    ACTION_HELP,
    button_actions,
    release_actions,
    STATE_ACTIONS,
    QUICK_SELECT_ACTIONS,
)
from ..config import (
    AXIS_ROLE_HELP,
    OPTION_INFO,
    QUICK_SELECT_HELP,
    STATE_HELP,
)
from ..controller import Controller, get_controller_list
from ..funcs import (
    build_cycle_flag,
    change_volume,
    for_states,
    get_config,
    get_custom_actions,
    get_state,
    quad_curve,
)
from ..profile import get_profile
from ..utils import get_file
from . import test


@test
def test_get_config_defaults_and_restore():
    original = dict(get_config())
    changed = dict(original)
    changed["Scroll Speed"] = 42
    changed["Overlays Always On"] = True
    changed["Stick Deadzone"] = 9
    try:
        mw.addonManager.writeConfig("contanki", changed)
        loaded = get_config()
        assert loaded["Scroll Speed"] == 42
        assert loaded["Overlays Always On"] is True
        assert loaded["Stick Deadzone"] == 9
        assert loaded["Flags"] == original["Flags"]
    finally:
        mw.addonManager.writeConfig("contanki", original)
    restored = get_config()
    assert restored == original


@test
def test_custom_actions_from_config():
    original = dict(get_config())
    changed = dict(original)
    changed["Custom Actions"] = {"My Action": "Ctrl+T"}
    try:
        mw.addonManager.writeConfig("contanki", changed)
        actions = get_custom_actions()
        assert "My Action" in actions
        assert callable(actions["My Action"])
    finally:
        mw.addonManager.writeConfig("contanki", original)


@test
def test_quad_curve():
    assert quad_curve(0) == 0
    assert quad_curve(1) == 25
    assert quad_curve(-1) == -25
    assert quad_curve(0.5) > 0


@test
def test_get_file_and_resources():
    assert get_file("manifest.json") is not None
    assert get_file("missing-file") is None
    assert get_file("controller.js") is not None
    assert get_file("icons/xbox.xml") is not None


@test
def test_all_profile_actions_are_mapped():
    special = {"", "Show Quick Select", "Toggle Quick Select"}
    for filename in ("Standard Gamepad (17 Buttons 4 Axes)", "Standard Gamepad (18 Buttons 4 Axes)"):
        profile = get_profile(filename)
        assert profile is not None
        for state in profile.states:
            if state not in STATE_ACTIONS:
                continue
            for index in range(profile.len_buttons):
                action = profile.get(state, index)
                if action:
                    assert action in button_actions or action in special or action in profile.quick_select["actions"].get(state, []), action


@test
def test_action_tables_cover_profiles_and_quick_select():
    special = {"", "Show Quick Select", "Toggle Quick Select"}
    for controller in get_controller_list():
        c = Controller(controller)
        assert c.parent == c
    for action in STATE_ACTIONS["all"]:
        assert action in button_actions or action in special
    for actions in QUICK_SELECT_ACTIONS.values():
        for action in actions:
            assert action in button_actions
    for state, action_list in STATE_ACTIONS.items():
        assert state in ("all", "review", "question", "answer", "deckBrowser", "overview", "dialog")
        for action in action_list:
            assert action == "" or action in button_actions, (state, action)
    assert "Click" in release_actions
    assert "Scroll Up" in button_actions
    assert "Scroll Down" in button_actions


@test
def test_build_cycle_flag_is_callable():
    action = build_cycle_flag()
    assert callable(action)


@test
def test_for_states_decorator():
    @for_states(["deckBrowser"])
    def action() -> str:
        return "ran"

    original = funcs.get_state
    try:
        funcs.get_state = lambda: "deckBrowser"  # type: ignore[assignment]
        assert action() == "ran"
        funcs.get_state = lambda: "overview"  # type: ignore[assignment]
        assert action() is None
    finally:
        funcs.get_state = original


@test
def test_change_volume_is_callable():
    assert callable(change_volume)


@test
def test_config_descriptions_cover_ui():
    for key in ("Scroll Speed", "Cursor Speed", "Cursor Acceleration", "Stick Deadzone",
                "Enable Control Overlays", "Large Overlays", "Overlays Always On",
                "Overlays in Quick Select", "Detect 8BitDo Controllers"):
        assert key in OPTION_INFO, key
        title, description = OPTION_INFO[key]
        assert title and len(description) > 10
    for action in set(STATE_ACTIONS["all"] + STATE_ACTIONS["review"] + STATE_ACTIONS["dialog"]):
        if action:
            assert action in ACTION_HELP and ACTION_HELP[action], action
    for option in ("Select with Stick", "Select with D-Pad", "Do Action on Release",
                   "Do Action on Stick Press", "Do Action on Stick Flick"):
        assert QUICK_SELECT_HELP.get(option)
    for state in ("all", "deckBrowser", "overview", "review", "question", "answer", "dialog"):
        assert STATE_HELP.get(state)
    for role in ("Focus", "Buttons", "Cursor Horizontal", "Scroll Vertical", "Unassigned"):
        assert AXIS_ROLE_HELP.get(role)
