# pylint: disable=missing-docstring

from os.path import join
import shutil

from ..controller import Controller
from ..utils import user_files_path, user_profile_path, tests_path
from . import test

# pylint: disable=unused-import
from ..profile import (
    Profile,
    get_profile,
    get_profile_list,
    copy_profile,
    find_profile,
    profile_is_valid,
    rename_profile,
    delete_profile,
    update_assigned_profiles,
)


@test
def test_get_profile():
    profile = get_profile("Standard Gamepad (16 Buttons 4 Axes)")
    assert profile is not None
    assert profile.name == "Standard Gamepad (16 Buttons 4 Axes)"
    assert profile.len_buttons == 16
    assert profile.len_axes == 4
    assert isinstance(profile.quick_select, dict)
    assert isinstance(profile.quick_select["actions"]["review"], list)
    assert profile.quick_select["actions"]["review"] == [
        "Suspend Card",
        "Suspend Note",
        "Bury Card",
        "Bury Note",
        "Card Info",
    ]


@test
def test_delete_profile():
    profile = get_profile("Standard Gamepad (16 Buttons 4 Axes)")
    assert profile is not None
    profile.name = "test"
    profile.save()
    profile = get_profile("test")
    assert profile is not None
    delete_profile("test")
    assert get_profile("test") is None
    profile.save()
    delete_profile(profile)
    assert get_profile("test") is None


@test
def test_profile_bindings():
    profile = get_profile("Standard Gamepad (16 Buttons 4 Axes)")
    assert profile is not None
    assert profile.get("all", 0) == "Enter"
    assert profile.get("deckBrowser", 0) == "Enter"
    assert profile.get("deckBrowser", 12) == "Focus Up"
    assert profile.get("all", 50) == ""


@test
def test_update_binding():
    profile = get_profile("Standard Gamepad (16 Buttons 4 Axes)")
    assert profile is not None
    profile.update_binding("all", 0, "Sync")
    profile.update_binding("deckBrowser", 0, "")
    assert profile.get("all", 0) == "Sync"
    assert profile.get("deckBrowser", 0) == "Sync"


@test
def test_save():
    profile = get_profile("Standard Gamepad (16 Buttons 4 Axes)")
    assert profile is not None
    profile.update_binding("all", 0, "Sync")
    profile.name = r"Test \/ % :"
    profile.save()
    print(profile.name)
    assert profile_is_valid(r"Test \/ % :")
    assert profile_is_valid("Test")
    profile = get_profile("Test")
    assert profile is not None
    assert profile.get("all", 0) == "Sync"
    profile = get_profile(r"Test \/ % :")
    assert profile is not None
    assert profile.get("all", 0) == "Sync"
    delete_profile("Test")


@test
def test_copy_profile():
    profile = get_profile("Standard Gamepad (16 Buttons 4 Axes)")
    assert profile is not None
    profile.name = "test"
    profile.save()
    copy_profile(profile, "test2")
    assert get_profile("test2") is not None
    delete_profile("test2")


@test
def test_profile_controller():
    profile = get_profile("Standard Gamepad (16 Buttons 4 Axes)")
    assert profile is not None
    assert profile.controller == Controller("DualShock 4")
    profile.controller = "Xbox 360"
    assert isinstance(profile.controller, Controller)
    assert profile.controller == Controller("Xbox 360")


@test
def test_rename_profile():
    profile = get_profile("Standard Gamepad (16 Buttons 4 Axes)")
    assert profile is not None
    profile.name = "test"
    profile.save()
    rename_profile("test", "test2")
    assert get_profile("test") is None
    profile = get_profile("test2")
    assert profile is not None
    assert profile.name == "test2"
    delete_profile(profile)


@test
def test_find_profile():
    with open(join(user_files_path, "controllers"), "r", encoding="utf8") as file:
        controllers = file.read()
    print(find_profile("DualShock 4", 18, 4))
    profile = find_profile("DualShock 4", 18, 4)
    assert profile == "DualShock 4"
    profile = get_profile(profile)
    assert profile is not None
    profile.name = "test"
    profile.save()
    update_assigned_profiles("DualShock 4", "test")
    profile = find_profile("DualShock 4", 18, 4)
    assert profile == "test"
    delete_profile("test")
    profile = find_profile("DualShock 4", 18, 4)
    assert profile == "DualShock 4"
    delete_profile("DualShock 4")
    with open(join(user_files_path, "controllers"), "w", encoding="utf8") as file:
        file.write(controllers)


@test
def test_profile_is_valid():
    profile = get_profile("Standard Gamepad (16 Buttons 4 Axes)")
    assert profile is not None
    profile.name = "test"
    profile.save()
    assert profile_is_valid("test")
    assert not profile_is_valid("test2")
    delete_profile("test")


@test
def test_profile_bindings_inheritance_and_axes():
    profile = get_profile("Standard Gamepad (17 Buttons 4 Axes)")
    assert profile is not None
    assert profile.get("review", 0) == "Enter"
    assert profile.get("question", 0) == "Enter"
    assert profile.get("deckBrowser", 0) == "Enter"
    assert profile.get("deckBrowser", 12) == "Focus Up"
    inherited = profile.get_inherited_bindings()
    assert inherited["deckBrowser"][0] == "Enter"
    assert inherited["review"][0] == "Enter"
    profile_copy = profile.copy()
    profile_copy.update_binding("all", 6, "Sync")
    profile_copy.update_binding("deckBrowser", 6, "Expand/Collapse")
    assert profile_copy.get("deckBrowser", 6) == "Expand/Collapse"
    assert profile_copy.get("overview", 6) == "Sync"
    profile_copy.remove_binding("deckBrowser", 6)
    assert profile_copy.get("deckBrowser", 6) == "Sync"
    profile_copy.axes_bindings[2] = "Cursor Horizontal"
    profile_copy.invert_axis[2] = True
    reloaded = Profile.from_json(profile_copy.to_json())
    assert reloaded is not None
    assert reloaded.axes_bindings[2] == "Cursor Horizontal"
    assert reloaded.invert_axis[2] is True
    try:
        profile_copy.update_binding("bogus", 0, "Sync")  # type: ignore[arg-type]
    except ValueError:
        pass
    else:
        raise AssertionError("invalid state should raise ValueError")


@test
def test_profile_validation_rejects_broken_profiles():
    assert not profile_is_valid(None)
    assert not profile_is_valid("does-not-exist")
    assert Profile.from_json("{not json}") is None
    assert Profile.from_json("{}") is None


@test
def test_generic_profile_creation_and_resize():
    with open(join(user_files_path, "controllers"), "r", encoding="utf8") as file:
        controllers = file.read()
    raw_name = "Generic Gamepad Raw (12 Buttons 4 Axes)"
    std_name = "Generic Gamepad (17 Buttons 4 Axes)"
    try:
        profile_name = find_profile(raw_name, 12, 4)
        assert profile_name == raw_name
        profile = get_profile(profile_name)
        assert profile is not None
        assert profile.len_buttons == 12
        assert profile.len_axes == 4
        assert profile.controller.name == raw_name
        assert profile.controller.buttons[0] == "Button 0"
        assert set(profile.axes_bindings) == {0, 1, 2, 3}
        assert all(not (isinstance(k, tuple) and k[1] < 100 and k[1] >= 12) for k in profile.bindings)
        assert profile_is_valid(profile)

        std = find_profile(std_name, 17, 4)
        assert std == std_name
        std_profile = get_profile(std)
        assert std_profile is not None
        assert std_profile.controller.name == std_name
        assert std_profile.controller.get_dpad_buttons() == (12, 13, 14, 15)
        assert std_profile.axes_bindings[2] == "Cursor Horizontal"
        # A second lookup reuses the assigned profile.
        assert find_profile(raw_name, 12, 4) == raw_name
    finally:
        delete_profile(raw_name)
        delete_profile(std_name)
        with open(join(user_files_path, "controllers"), "w", encoding="utf8") as file:
            file.write(controllers)


@test
def test_profile_list_roundtrip():
    profile = get_profile("Standard Gamepad (17 Buttons 4 Axes)")
    assert profile is not None
    temp_name = "contanki-test-profile"
    try:
        profile.name = temp_name
        profile.save()
        assert temp_name in get_profile_list(defaults=False)
        assert profile_is_valid(temp_name)
        loaded = get_profile(temp_name)
        assert loaded is not None
        assert loaded.name == temp_name
    finally:
        delete_profile(temp_name)
