"""An add-on for Anki, adding support for controllers and gamepads"""

from __future__ import annotations

from functools import partial
from typing import Any, Callable
from collections import defaultdict
import os

from aqt import gui_hooks
from aqt.qt import QAction, qconnect
from aqt.utils import current_window, tooltip
from aqt.webview import AnkiWebView

from .quick import QuickSelectMenu
from .icons import IconHighlighter
from .config import ContankiConfig
from .funcs import (
    get_config,
    get_custom_actions,
    get_state,
    move_mouse_build,
    scroll_build,
    focus_move,
)
from .utils import State, get_file, DEBUG, dbg
import time
from .overlay import ControlsOverlay
from .controller import identify_controller
from .profile import (
    Profile,
    get_profile,
    find_profile,
)
from .actions import button_actions, release_actions, update_actions

from aqt import mw as _mw

assert _mw is not None
mw = _mw

move_mouse = move_mouse_build()
scroll = scroll_build()


class Contanki(AnkiWebView):
    """Main add-on object. The webview contains JavaScript code that interfaces with
    the controller, and this class handles translating the controller's input into
    actions and managing other aspects of the add-on"""

    connected = False
    config = get_config()
    overlay: ControlsOverlay | None = None
    quick_select = QuickSelectMenu(None, {})
    buttons: list[bool] = []
    axes: list[bool] = []
    len_buttons = 0
    len_axes = 0
    icons = IconHighlighter()
    controllers: list[QAction] = list()
    debug_info: list[list[str]] = []
    custom_actions = get_custom_actions()
    _script = get_file("controller.js")
    if _script is None:
        raise FileNotFoundError("controller.js not found")
    script = _script
    scroll_up = False
    scroll_down = False
    config_dialog = None

    def __init__(self, parent):
        super().__init__(parent=parent)
        mw.addonManager.setConfigAction(__name__, self.on_config)
        self.menu_item = QAction("Controller Options", mw)
        qconnect(self.menu_item.triggered, self.on_config)
        gui_hooks.webview_did_receive_js_message.append(self.on_receive_message)
        gui_hooks.profile_will_close.append(self.suspend)
        gui_hooks.profile_did_open.append(self.resume)
        self.resume()
        self.profile = None
        self._focus_repeat: dict[int, float] = {}
        self._config_axis_keys: dict[int, int] = {}
        self._config_suppressed: set[int] = set()

        if DEBUG:
            self.mock_item = QAction("Mock Controller", mw)
            qconnect(self.mock_item.triggered, lambda: self.eval("mock_controller()"))
            mw.form.menuTools.addAction(self.mock_item)
            self.setFixedSize(10, 10)
            from .tests import run_tests  # pylint: disable=import-outside-toplevel

            run_tests()
        else:
            self.setFixedSize(0, 0)

    def suspend(self):
        """Suspends JS execution. Necessary to prevent crash when Anki exits."""
        self.stdHtml("")

    def resume(self):
        """Resumes the add-on"""
        self.stdHtml(f"""<script type="text/javascript">\n{self.script}\n</script>""")

    @property
    def profile(self) -> Profile | None:
        """Returns the profile object"""
        return self._profile

    @profile.setter
    def profile(self, profile: Profile | str | None) -> None:
        """Sets the profile object"""
        self.config = get_config()
        if isinstance(profile, str):
            profile = get_profile(profile)
        self._profile = profile
        if profile is None:
            return
        if self.overlay is not None:
            self.overlay.close()
        if self.quick_select is not None:
            self.quick_select.disappear()
        self.overlay = ControlsOverlay(mw, profile)
        self.quick_select = QuickSelectMenu(self, profile.quick_select)
        self.quick_select.update_icon(profile.controller)
        update_actions()
        globals()["move_mouse"] = move_mouse_build()
        globals()["scroll"] = scroll_build()
        self.custom_actions = get_custom_actions()

    def on_config(self) -> None:
        """Opens the config dialog"""
        if focus := current_window():
            self._config_suppressed.clear()
            ContankiConfig(focus, self, self.profile)

    def on_receive_message(
        self, handled: tuple[bool, Any], message: str, _
    ) -> tuple[bool, Any]:
        """Called when a message is received from the JavaScript interface"""
        funcs: dict[str, Callable] = {
            "on_connect": self.on_connect,
            "on_disconnect": self.on_disconnect,
            "poll": self.poll,
            "register": self.register_controllers,
            "initialise": self.on_initialise,
        }

        if message[:8] == "contanki":
            _, func, *args = message.split("::")
            if func == "message":
                tooltip(str("::".join(args)))
            else:
                funcs[func](*args)
            return (True, None)
        else:
            return handled

    def on_initialise(self, *args) -> None:
        """Called once the controller bridge script is ready."""
        self.update_debug_info()

    def on_error(self, _error: str) -> None:
        """Reinitialises the controller when an error occurs."""
        dbg(_error)
        self.eval("on_controller_disconnect()")

    def if_connected(func: Callable) -> Callable:  # pylint: disable=no-self-argument
        """Checks if the controller is connected before running a function."""

        def if_connected_wrapper(self, *args, **kwargs):
            if self.profile is None:
                self.on_error(f"Function '{func}' called with no profile loaded")
            elif not self.connected:
                self.on_error(f"Function '{func}' called when controller not connected")
            else:
                func(self, *args, **kwargs)

        return if_connected_wrapper

    @if_connected
    def poll(self, input_buttons: str, input_axes: str) -> None:
        """Handles the polling of the controller"""
        state = get_state()
        if state == "NoFocus":
            return

        buttons, axes = self.parse_controller_inputs(input_buttons, input_axes)

        if not buttons:
            self.on_error("No buttons")
            return

        if self.quick_select.is_shown:
            self.update_quick_select(state, buttons, axes)
            return

        while len(self.buttons) < len(buttons):
            self.buttons.append(False)
        changed = [(i, v) for i, v in enumerate(buttons) if v != self.buttons[i]]
        if changed:
            dbg(f"changed: {changed} axes={axes}")
        self.buttons = buttons

        consumed: set[int] = set()
        if state == "config":
            dialog = self.config_dialog
            was_capturing = bool(dialog is not None and dialog.capturing_input())
            consumed = self.handle_poll_in_config(axes, changed)
            if dialog is not None and (was_capturing or dialog.capturing_input()):
                return

        for i, value in changed:
            if state == "config" and (i >= 100 or i in consumed):
                continue
            self.do_action(state, i, not value)

        if any(axes) and not self.quick_select.is_shown:
            self.do_axes_actions(state, axes)

        assert self.overlay is not None
        if self.config["Overlays Always On"]:
            self.overlay.appear(state)

        if self.scroll_up:
            scroll(0, -0.5)
        elif self.scroll_down:
            scroll(0, 0.5)

    def parse_controller_inputs(
        self, input_buttons: str, input_axes: str
    ) -> tuple[list[bool], list[float]]:
        """Parses the controller inputs"""
        buttons = [button == "true" for button in input_buttons.split(",") if button]
        axes = [float(axis) for axis in input_axes.split(",") if axis]
        while len(self.buttons) < len(buttons):
            self.buttons.append(buttons[len(self.buttons)])
        while len(self.axes) < len(axes):
            self.axes.append(False)
        self.controller_specific_fixes(buttons, axes)
        return buttons, axes

    def controller_specific_fixes(self, buttons: list[bool], axes: list[float]):
        """Fixes for specific controllers"""
        assert self.profile is not None
        if (
            self.profile.controller.parent == "8BitDo Zero (X Input)"
            and len(axes) > 3
            and any(axes)
            and not any(buttons[12:16])
        ):
            while len(buttons) < 16:
                buttons.append(False)
            buttons[12] = axes[1] < -0.5 or axes[3] < -0.5
            buttons[13] = axes[1] > 0.5 or axes[3] > 0.5
            buttons[14] = axes[0] < -0.5 or axes[2] < -0.5
            buttons[15] = axes[0] > 0.5 or axes[2] > 0.5

        if (
            self.profile.controller.parent == "8BitDo Zero (D Input)"
            and any(axes)
            and len(axes) > 5
        ):
            axes[0] = axes[0] or axes[2]
            axes[1] = axes[1] or axes[5]

    def handle_poll_in_config(
        self, axes: list[float], changed: list[tuple[int, bool]]
    ) -> set[int]:
        """Highlights icons and forwards physical input to the config dialog."""
        dialog = self.config_dialog
        consumed: set[int] = set()
        button_changes = list(changed)
        for i, value in enumerate(axes):
            if i >= len(self.axes):
                self.axes.append(False)
            pressed = abs(value) > 0.5
            if pressed != self.axes[i]:
                if pressed:
                    key = 100 + i * 2 + (1 if value > 0 else 0)
                    self._config_axis_keys[i] = key
                    changed.append((key, True))
                    if dialog is not None:
                        dialog.on_controller_input(key, True)
                else:
                    key = self._config_axis_keys.pop(i, None)
                    if key is not None:
                        changed.append((key, False))
                        if dialog is not None:
                            dialog.on_controller_input(key, False)
                self.axes[i] = pressed
        for i, value in changed:
            if 0 <= i < 200:
                self.icons.set_highlight(i, value)
        if dialog is not None:
            for i, value in button_changes:
                if 0 <= i < 100:
                    if value:
                        if dialog.on_controller_input(i, True):
                            self._config_suppressed.add(i)
                            consumed.add(i)
                    else:
                        if i in self._config_suppressed:
                            self._config_suppressed.discard(i)
                            consumed.add(i)
                        dialog.on_controller_input(i, False)
        return consumed

    @if_connected
    def update_quick_select(
        self, state: State, buttons: list[bool], axes: list[float]
    ) -> None:
        """Update the quick select menu."""
        assert self.profile is not None
        assert self.overlay is not None
        if not self.quick_select.is_shown:
            return

        dpad = self.profile.controller.dpad_buttons
        if (
            self.quick_select.settings["Select with D-Pad"]
            and dpad is not None
            and len(buttons) > max(dpad)
            and any(buttons[index] for index in dpad)
        ):
            up, down, left, right = dpad
            dpad_status = buttons[up], buttons[down], buttons[left], buttons[right]
            self.quick_select.dpad_select(state, dpad_status)
            for index in self.profile.controller.dpad_buttons:
                self.buttons[index] = buttons[index]
        elif self.profile.controller.has_stick and len(axes) >= 2:
            self.quick_select.stick_select(state, axes[0], axes[1])

        if (
            (stick_button := self.profile.controller.stick_button) is not None
            and self.quick_select.settings["Do Action on Stick Press"]
            and buttons[stick_button]
        ):
            self.quick_select.disappear(True)
            self.buttons[stick_button] = buttons[stick_button]
        elif buttons[0]:
            self.quick_select.disappear(True)
            self.buttons[0] = buttons[0]

    @if_connected
    def show_quick_select(self, state: State) -> None:
        """Shows the quick select menu"""
        if not self.quick_select.is_shown:
            self.quick_select.appear(state)
        if (
            self.overlay is not None
            and self.config["Enable Control Overlays"]
            and self.config["Overlays in Quick Select"]
        ):
            self.overlay.appear(state)

    @if_connected
    def hide_quick_select(self) -> None:
        """Hides the quick select menu and the overlays if they are shown."""
        self.quick_select.disappear()
        self.axes = [True] * self.len_axes
        if self.overlay is not None:
            self.overlay.disappear()

    @if_connected
    def toggle_quick_select(self, state: State) -> None:
        """Toggles the quick select menu and overlays."""
        if self.quick_select.is_shown or (
            self.overlay is not None
            and self.overlay.is_shown
            and not self.config["Overlays Always On"]
        ):
            self.hide_quick_select()
        else:
            self.show_quick_select(state)

    @if_connected
    def do_action(self, state: State, button: int, release: bool = False) -> None:
        """Calls the appropriate function on button press."""
        assert self.profile is not None
        if release:
            return self.do_release_action(state, button)
        action = self.profile.get(state, button)
        dbg(f"action: state={state} button={button} action={action}")
        if action == "Toggle Quick Select":
            self.toggle_quick_select(state)
        elif action == "Show Quick Select":
            self.show_quick_select(state)
        else:
            try:
                if action in button_actions:
                    button_actions[action]()
                elif action in self.custom_actions:
                    self.custom_actions[action]()
            except Exception as err:  # pylint: disable=broad-except
                tooltip("Error: " + repr(err))

    @if_connected
    def do_release_action(self, state: State, button: int) -> None:
        """Calls the appropriate function on button release."""
        assert self.profile is not None
        action = self.profile.get(state, button)
        if action == "Show Quick Select":
            self.hide_quick_select()
        elif action in release_actions:
            try:
                release_actions[action]()
            except Exception as err:  # pylint: disable=broad-except
                tooltip("Error: " + repr(err))

    @if_connected
    def do_axes_actions(self, state: State, axes: list[float]) -> None:
        """Handles actions for axis movement."""
        assert self.profile is not None
        movements: dict[str, float] = defaultdict(float)
        for axis, value in enumerate(axes):
            if axis not in self.profile.axes_bindings:
                continue
            action = self.profile.axes_bindings[axis]
            if action == "Focus":
                signed = -value if self.profile.invert_axis[axis] else value
                if abs(signed) > 0.55:
                    now = time.monotonic()
                    last = self._focus_repeat.get(axis)
                    if last is None or now - last >= 0.35:
                        self._focus_repeat[axis] = now
                        name = self.profile.controller.axes[axis].lower()
                        vertical = "vertical" in name or (
                            "horizontal" not in name and axis % 2 == 1
                        )
                        if vertical:
                            direction = "down" if signed > 0 else "up"
                        else:
                            direction = "right" if signed > 0 else "left"
                        focus_move(direction)
                else:
                    self._focus_repeat.pop(axis, None)
            elif action == "Buttons":
                if abs(value) > 0.5 and not self.axes[axis]:
                    self.do_action(state, axis * 2 + (value > 0) + 100)
                self.axes[axis] = abs(value) > 0.5
            else:
                movements[action] += -value if self.profile.invert_axis[axis] else value
        try:
            move_mouse(movements["Cursor Horizontal"], movements["Cursor Vertical"])
            scroll(movements["Scroll Horizontal"], movements["Scroll Vertical"])
        except Exception as err:  # pylint: disable=broad-except
            tooltip("Error: " + str(err))

    def on_connect(self, buttons: str | int, axes: str | int, *con: str) -> None:
        """Called when a controller connects through the JavaScript interface"""
        dbg("on_connect", [buttons, axes, con])
        self.reset_controller()
        if len(con) > 1:
            controller_id = "::".join(con[:-1])
            mapping = con[-1]
        else:
            controller_id = "::".join(con)
            mapping = ""
        buttons, axes = int(buttons), int(axes)

        _controller = identify_controller(
            controller_id,
            buttons,
            axes,
            self.config["Detect 8BitDo Controllers"],
            mapping=mapping,
        )
        if _controller is None:
            dbg(
                f"identify_controller returned None for {controller_id}, {buttons}, {axes}"
            )
            return
        else:
            controller = _controller[0] or controller_id

        profile = find_profile(controller, buttons, axes)
        self.profile = get_profile(profile)

        if self.profile is None:
            dbg(f"Error: get_profile returned None for {profile}")
            tooltip(f"Error: Unable to load profile {profile}")
            return

        self.len_buttons, self.len_axes = buttons, axes
        self.buttons = [False] * self.len_buttons
        self.axes = [False] * self.len_axes
        self.controller_id = controller_id

        mw.form.menuTools.addAction(self.menu_item)
        self.update_debug_info()
        self.connected = True
        tooltip(f"{controller} Connected")

    def on_disconnect(self, err, *_) -> None:
        """Called when a controller is disconnected through the JavaScript interface"""
        assert mw is not None
        dbg(f"Disconnected: {err}")
        if self.controllers is not None:
            for controller in self.controllers:
                mw.form.menuTools.removeAction(controller)
        self.controllers = list()
        self.reset_controller()
        self.update_debug_info()
        tooltip("Controller Disconnected")
        self.connected = False

    def reset_controller(self) -> None:
        """Clears the current controller"""
        if self.overlay:
            self.overlay.disappear()
        self.quick_select.disappear()
        mw.form.menuTools.removeAction(self.menu_item)
        self.buttons = []
        self.axes = []
        self.profile = None
        self.update_debug_info()

    def register_controllers(self, *controllers) -> None:
        """
        When multiple controllers are detected, this function adds them to the menu.
        """
        assert mw is not None
        dbg("register_controllers", controllers)
        for controller_action in self.controllers:
            mw.form.menuTools.removeAction(controller_action)
        self.controllers.clear()
        to_connect = None
        preferred = os.environ.get("CONTANKI_PREFER_CONTROLLER", "").lower()
        preferred_index = None
        entries = []
        for i, controller in enumerate(controllers):
            parts = controller.split("%%%")
            id_, buttons, axes = parts[:3]
            mapping = parts[3] if len(parts) > 3 else ""
            con = identify_controller(
                id_,
                buttons,
                axes,
                self.config["Detect 8BitDo Controllers"],
                mapping=mapping,
            )
            if con is None:
                continue
            entries.append((i, con[0]))
            if preferred and preferred in id_.lower():
                preferred_index = i
            if to_connect is None:
                to_connect = i
            self.controllers.append(QAction(con[0], mw))
            qconnect(self.controllers[-1].triggered, partial(self.change_controller, i))
        if preferred_index is not None:
            to_connect = preferred_index
        if len(self.controllers) > 1:
            for controller in self.controllers:
                mw.form.menuTools.addAction(controller)
            tooltip(
                f"{len(self.controllers)} controllers detected - select from the Tools menu."
            )
        if to_connect is not None:
            self.change_controller(to_connect, None)
        else:
            dbg("register_controllers called but no valid controllers found")

    def change_controller(self, index: int, _) -> None:
        """Calls JavaScript to change the controller"""
        dbg(f"Changing controller to {index}")
        self._evalWithCallback(
            f"connect_controller(indices[{index}]);", None  # type: ignore
        )

    def update_debug_info(self):
        """Updates the debug info. View by pressing help in the config dialog."""
        self.evalWithCallback("get_controller_info()", self._update_debug_info)

    def _update_debug_info(self, controllers: str) -> None:
        """Callback to receive the controller info from the JavaScript interface"""
        if controllers is None:
            self.debug_info: list[list[str]] = []
        else:
            self.debug_info = [
                con.split("%") for con in controllers.split("%%%") if con
            ]
        dbg(self.debug_info)

    def smooth_scroll(self, direction: bool, scroll: bool):
        """Smoothly scrolls the page"""
        if direction:
            self.scroll_up = scroll
        else:
            self.scroll_down = scroll
