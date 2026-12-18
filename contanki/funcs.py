"""Contains various functions that are used in multiple places or as Anki actions."""

from __future__ import annotations

import re
import subprocess
from typing import Any, Callable
from functools import partial
from os.path import dirname, abspath

from aqt.deckoptions import display_options_for_deck_id
from aqt.qt import (
    QApplication,
    QCoreApplication,
    QKeySequence,
    QMouseEvent,
    QEvent,
    QPoint,
    QPointF,
    Qt,
)
from aqt.utils import current_window, tooltip, supportText
from anki.decks import DeckId

try:
    from anki.utils import is_mac  # pylint: disable=import-outside-toplevel
except ImportError:
    is_mac = False
try:
    from anki.utils import is_win  # pylint: disable=import-outside-toplevel
except ImportError:
    is_win = False

from .utils import State
from .pointer import active_webview, is_wayland, wayland_pointer
from .navigation import navigator

from aqt import mw as _mw
from PyQt6.QtTest import QTest

assert _mw is not None
mw = _mw

addon_path = dirname(abspath(__file__))

LeftButton = Qt.MouseButton.LeftButton
RightButton = Qt.MouseButton.RightButton
NoMod = Qt.KeyboardModifier.NoModifier
Ctrl = Qt.KeyboardModifier.ControlModifier
Shift = Qt.KeyboardModifier.ShiftModifier

# Internal


def get_config() -> dict:
    """Gets the config from ANki add-on config manager."""
    config = {
        "Flags": [1, 2, 3, 4, 5, 6, 7],
        "Scroll Speed": 10,
        "Cursor Speed": 10,
        "Cursor Acceleration": 10,
        "Stick Deadzone": 5,
        "Enable Control Overlays": True,
        "Large Overlays": False,
        "Overlays Always On": False,
        "Overlays in Quick Select": True,
        "Detect 8BitDo Controllers": False,
        "Custom Actions": {},
    }

    loaded_config = mw.addonManager.getConfig(__name__)

    if loaded_config is None:
        tooltip("Contanki was unable to load config, using defaults.")
    else:
        config.update(loaded_config)

    mw.addonManager.writeConfig(__name__, config)
    return config


def get_state() -> State:
    """
    Returns the current state of the Anki window.

    Note that 'question' or 'answer' is returned instead of 'review'.
    """
    if (focus := current_window()) is None:
        return "NoFocus"
    if (window := focus.objectName()) == "MainWindow":
        state = mw.state
        return mw.reviewer.state if state == "review" else state  # type: ignore
    elif window == "Contanki Options":
        return "config"
    else:
        return "dialog"


def for_states(states: list[State]) -> Callable:
    """
    Decorates functions to be called only when Anki is in one of the given states.
    """

    def decorater(func: Callable) -> Callable:
        def wrapped(*args, **kwargs) -> Any:
            if get_state() in states:
                return func(*args, **kwargs)
            else:
                tooltip("Action not available on this screen")

        return wrapped

    return decorater


def _pass() -> None:
    pass


def quad_curve(value: float, factor: int = 5) -> float:
    """Used to calculate cursor and scroll acceleration."""
    return ((value * factor) ** 2) * value


def _get_dark_mode() -> Callable[[], bool]:
    """Gets the current Anki dark mode setting."""
    # pylint: disable=import-outside-toplevel
    if is_win:
        from aqt.theme import get_windows_dark_mode

        return get_windows_dark_mode
    elif is_mac:
        from aqt.theme import get_macos_dark_mode

        return get_macos_dark_mode
    else:
        try:
            from aqt.theme import get_linux_dark_mode

            return get_linux_dark_mode
        except ImportError:
            return lambda: False


get_dark_mode = _get_dark_mode()


def get_custom_actions() -> dict[str, partial[None]]:
    """Gets custom actions from the config file."""
    config = get_config()
    custom_actions = config["Custom Actions"]
    actions = dict()
    # FIXME: Improve sanitisation
    for action, sequence in custom_actions.items():
        keys = QKeySequence(sequence)
        try:
            key = keys[0].key()
            modifier = keys[0].keyboardModifiers()
        except Exception:  # pylint: disable=broad-except
            key = keys[0]  # type: ignore
            modifier = NoMod

        func = partial(key_press, key, modifier)  # type: ignore
        actions[action] = func

    return actions


# Common


def key_press(key: Qt.Key, mod=NoMod) -> None:
    """Simulates a key press and release on the focused Anki element."""
    target = QApplication.focusWidget() or QCoreApplication.focusObject() or mw
    if target is None:
        return
    if not isinstance(key, Qt.Key):
        try:
            key = Qt.Key(key)
        except (TypeError, ValueError):
            return
    QTest.keyClick(target, key, mod)


def focus_main_window() -> None:
    """Tries to bring the main Anki window to the front."""
    mw.activateWindow()
    mw.raise_()
    mw.web.setFocus()


def focus_move(direction: str) -> None:
    """Moves the on-screen selection in a direction or linearly."""
    navigator().move(direction)


def activate_focused(fallback: Any = None) -> bool:
    """Activates the currently selected webview or Qt element, if any."""
    return navigator().activate(fallback)


def select() -> None:
    """Activates the selected element or clicks the focused webview element."""

    def fallback() -> None:
        view = active_webview()
        if view is not None:
            view.eval("document.activeElement.click()")

    if activate_focused(fallback):
        return
    fallback()


def tab(value: float = 1) -> None:
    """Simulates pressing the tab key, or Shift-Tab."""
    if value < 0:
        key_press(Qt.Key.Key_Tab, Shift)
    elif value > 0:
        key_press(Qt.Key.Key_Tab)


def scroll_build() -> Callable[[float, float], None]:
    """Builds a function that simulates scrolling, accounting for user settings."""
    if mw is None:  # for out of anki profile tests
        return lambda x, y: None
    config = get_config()
    speed = config["Scroll Speed"] / 10
    deadzone = config["Stick Deadzone"] / 100

    def _scroll(x: float, y: float) -> None:  # pylint: disable=invalid-name
        if abs(x) + abs(y) < deadzone:
            return
        dx, dy = quad_curve(x * speed), quad_curve(y * speed)
        view = active_webview()
        if view is not None:
            view.page().runJavaScript(f"window.scrollBy({dx}, {dy})")

    return _scroll


def move_mouse_build() -> Callable[[float, float], None]:
    """Builds a function that moves the mouse, accounting for user settings."""
    if mw is None:  # for out of anki profile tests
        return lambda x, y: None
    config = get_config()
    assert config is not None
    speed = config["Cursor Speed"] / 2
    accel = config["Cursor Acceleration"] / 5
    deadzone = config["Stick Deadzone"] / 100
    multiple_screens = len(mw.app.screens()) > 1

    if is_wayland():
        pointer = wayland_pointer()

        def move_mouse_wayland(move_x: float, move_y: float) -> None:
            pointer.move(move_x, move_y, speed, accel, deadzone)

        return move_mouse_wayland

    def move_mouse(move_x: float, move_y: float) -> None:
        if abs(move_x) + abs(move_y) < deadzone:
            return
        cursor = mw.cursor()
        pos = cursor.pos()  # type: ignore
        if multiple_screens:
            for screen in mw.app.screens():
                if screen.geometry().contains(pos):
                    geom = screen.geometry()
                    break
            else:
                return
        else:
            main_screen = mw.screen()
            assert main_screen is not None
            geom = main_screen.geometry()

        x = pos.x() + ((abs(move_x) * speed) ** (accel + 1)) * move_x
        y = pos.y() + ((abs(move_y) * speed) ** (accel + 1)) * move_y
        x, y = int(x), int(y)

        if not geom.contains(QPoint(x, y)):
            if multiple_screens:
                for screen in mw.app.screens():
                    if screen.geometry().contains(QPoint(x, y)):
                        geom = screen.geometry()
                        break
            x = min(max(x, geom.x()), geom.width() + geom.x() - 1)
            y = min(max(y, geom.y()), geom.height() + geom.y() - 1)

        pos.setX(x)
        pos.setY(y)
        cursor.setPos(pos)

    return move_mouse


def hide_cursor() -> None:
    """Moves the cursor to the bottom left of the screen."""
    if is_wayland():
        wayland_pointer().hide()
        return
    screen = mw.screen()
    assert screen is not None
    geom = screen.geometry()
    mw.cursor().setPos(QPoint(geom.x(), geom.y() + geom.height() - 1))  # type: ignore


def _click(button=LeftButton, mod=NoMod, release=False) -> None:
    """Simulates a mouse click."""
    pos = mw.cursor().pos()  # type: ignore
    widget = mw.app.widgetAt(pos)  # type: ignore
    if not widget:
        return

    widget_position = widget.mapToGlobal(QPoint(0, 0))
    local_pos = QPointF(pos.x() - widget_position.x(), pos.y() - widget_position.y())
    QCoreApplication.postEvent(
        widget,
        QMouseEvent(
            QEvent.Type.MouseButtonRelease if release else QEvent.Type.MouseButtonPress,
            local_pos,
            button,
            button,
            mod,
        ),
    )

    if not release:
        mw.web.eval('document.querySelectorAll( ":hover" )[0].click()')


def click(button=LeftButton, mod=NoMod) -> None:
    """Simulates a mouse click."""
    if is_wayland():
        wayland_pointer().click(button, mod, False)
        return
    _click(button, mod)


def click_release(button=LeftButton, mod=NoMod) -> None:
    """Simulates a mouse click release."""
    if is_wayland():
        wayland_pointer().click(button, mod, True)
        return
    _click(button, mod, True)


def on_enter() -> None:
    """Activates the focused/selected element, with Anki's Enter fallback."""

    def fallback() -> None:
        if mw.state == "deckBrowser" or mw.state == "overview":
            select()
        elif mw.state == "review":
            if mw.reviewer.state == "question":
                mw.reviewer.onEnterKey()
            else:
                mw.reviewer._answerCard(3)
        else:
            key_press(Qt.Key.Key_Enter)

    if activate_focused(fallback):
        return
    fallback()


@for_states(["deckBrowser", "overview", "question", "answer"])
def forward() -> None:
    """Takes the user from deck browser to overview to review"""
    if mw.state == "deckBrowser":
        mw.moveToState("overview")
    elif mw.state == "overview":
        mw.moveToState("review")


@for_states(["deckBrowser", "overview", "question", "answer"])
def back() -> None:
    """Takes the user from review to overview to deckBrowser"""
    if mw.state == "review":
        mw.moveToState("overview")
    else:
        mw.moveToState("deckBrowser")


@for_states(["deckBrowser", "overview", "question", "answer"])
def on_options() -> None:
    """Shows the deck options or main preferences depending on context."""

    def deck_options(did: str) -> None:
        try:
            display_options_for_deck_id(DeckId(int(did)))
        except Exception:  # pylint: disable=broad-except
            mw.onPrefs()

    if mw.state == "review":
        mw.reviewer.onOptions()
    elif mw.state == "deckBrowser":
        mw.web.evalWithCallback(
            "document.activeElement.parentElement.parentElement.id", deck_options
        )
    elif mw.state == "overview":
        col = mw.col
        if col is None:
            return
        display_options_for_deck_id(col.decks.get_current_id())


@for_states(["deckBrowser", "overview", "question", "answer"])
def toggle_fullscreen() -> None:
    """Toggles the fullscreen mode."""
    window = current_window()
    if window is None:
        return
    window = window.window()
    if window is None:
        return
    if window.isFullScreen():
        window.showNormal()
    else:
        window.showFullScreen()


def undo():
    """Triggers Anki's undo action."""
    if mw.undo_actions_info().can_undo:
        mw.undo()
    else:
        tooltip("Nothing to undo")


def redo():
    """Triggers Anki's redo action."""
    if mw.undo_actions_info().can_redo:
        mw.redo()
    else:
        tooltip("Nothing to redo")


def change_volume(direction=True):
    """Changes the system volume by a small amount."""
    step = 5 if direction else -5
    if is_mac:
        current_volume = re.search(
            r"volume:(\d\d)",
            subprocess.run(
                ["osascript", "-e", "get volume settings"],
                capture_output=True,
                text=True,
                check=False,
            ).stdout,
        )
        if current_volume:
            volume = int(current_volume.group(1)) / 14
            volume += -0.5 + int(direction)
            subprocess.run(["osascript", "-e", f"set volume {volume}"], check=False)
    elif is_win:
        return
    else:
        for cmd in (
            [
                "wpctl",
                "set-volume",
                "@DEFAULT_AUDIO_SINK@",
                f"{step}%+" if direction else f"{-step}%-",
            ],
            ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{step}%"],
        ):
            try:
                if subprocess.run(cmd, capture_output=True, check=True).returncode == 0:
                    return
            except (FileNotFoundError, subprocess.CalledProcessError):
                continue


### Review


def build_cycle_flag() -> Callable:
    """Builds a function that cycles through the configured flags."""
    config = get_config()
    flags: list[int] = config["Flags"]
    flags.insert(0, 0)

    @for_states(["question", "answer"])
    def _cycle_flag():
        """Cycles through the configured flags."""
        card = mw.reviewer.card
        if card is None:
            return
        flag = card.user_flag()
        new_flag = flags[(flags.index(flag) + 1) % len(flags)] if flag in flags else 0
        mw.reviewer.setFlag(new_flag)

    return _cycle_flag


def build_previous_card_info() -> Callable[[], None]:
    """Builds a function that returns the previous card's info."""
    try:
        _previous_card_info = mw.reviewer.on_previous_card_info
    except NameError:
        # for Anki <= 2.1.49
        return lambda: tooltip("This action is only available in Anki 2.1.50+")
    return for_states(["question", "answer"])(_previous_card_info)


card_info = for_states(["question", "answer"])(mw.reviewer.on_card_info)
previous_card_info = build_previous_card_info()


### Deck Browser


def _build_deck_list() -> tuple[list[DeckId], list[bool]]:
    """
    Builds a list of deck ids and a list showing whether the decks have due cards.
    """

    def _build_node(node):
        decks = [
            (node.deck_id, node.review_count or node.learn_count or node.new_count)
        ]
        if node.children:
            if not node.collapsed:
                for child in node.children:
                    decks.extend(_build_node(child))
        return decks

    decks = list()
    col = mw.col
    if col is None:
        raise Exception("No collection")
    tree = col.sched.deck_due_tree()
    assert tree is not None
    for child in tree.children:
        decks.extend(_build_node(child))

    decks, dues = zip(*decks)
    return decks, dues


def _select_deck(did) -> None:
    mw.web.eval(
        f"document.getElementById({did}).getElementsByClassName('deck')[0].focus()"
    )


def _choose_deck(c_deck_input: DeckId | str, direction: bool, due: bool) -> None:
    c_deck: DeckId | None = DeckId(int(c_deck_input)) if c_deck_input else None
    decks, dues = _build_deck_list()
    len_decks = len(decks)

    if not len_decks:
        return
    candidates = [i for i in range(len_decks) if dues[i]] if due else list(range(len_decks))
    if not candidates:
        return

    if c_deck in decks and decks.index(c_deck) in candidates:
        current = candidates.index(decks.index(c_deck))
        target = candidates[(current + (1 if direction else -1)) % len(candidates)]
    elif direction:
        target = candidates[0]
    else:
        target = candidates[-1]

    if mw.state == "deckBrowser":
        _select_deck(decks[target])
    else:
        col = mw.col
        if col is None:
            return
        col.decks.select(decks[target])
        mw.moveToState("overview")


@for_states(["deckBrowser", "overview"])
def choose_deck(direction: bool, due: bool = False) -> None:
    """Change the selected deck in either the deck browser or the overview."""
    mw.web.setFocus()

    if mw.state == "deckBrowser":
        mw.web.evalWithCallback(
            "document.activeElement.parentElement.parentElement.id",
            lambda c_deck: _choose_deck(c_deck, direction, due),
        )
    else:
        col = mw.col
        if col is None:
            return
        _choose_deck(col.decks.get_current_id(), direction, due)


@for_states(["deckBrowser"])
def collapse_deck() -> None:
    """Collapses the currently selected deck."""
    mw.web.eval(
        "document.activeElement.parentElement.getElementsByClassName('collapse')[0].click()"  # pylint: disable=line-too-long
    )


DEBUG_STRING = """Contanki controller diagnostics. Please include the following information when reporting an issue: <a href="https://github.com/damszewdev/anki-contanki/issues">https://github.com/damszewdev/anki-contanki/issues</a>.<br><br>Please copy and paste the following information:<br><br>"""  # pylint: disable=line-too-long


def get_debug_str() -> str:
    """Returns a string with debug information."""
    result = DEBUG_STRING
    result += supportText().replace("\n", "<br>")
    debug_info = mw.contanki.debug_info  # type: ignore
    count = len(debug_info)
    result += f"<br>{count} controller{'' if count == 1 else 's'} detected:<br>"
    for con_id, num_buttons, num_axes in debug_info:
        result += f"{con_id}<br>Buttons: {num_buttons}<br>Axes: {num_axes}<br><br>"
    return result


def toggle_image_occlusion_masks() -> None:
    """Toggles the image occlusion masks."""
    mw.web.eval("toggle()")


def zoom_in() -> None:
    """Zooms in the page."""
    mw.web.setZoomFactor(mw.web.zoomFactor() + 0.1)

def zoom_out() -> None:
    """Zooms out the page."""
    mw.web.setZoomFactor(mw.web.zoomFactor() - 0.1)

def reset_zoom() -> None:
    mw.web.setZoomFactor(1)