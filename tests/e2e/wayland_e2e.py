#!/usr/bin/env python3
"""End-to-end tests for the fork on Linux Wayland.

Runs a real Anki on the selected profile (default: AI), drives it with virtual
uinput controllers and checks the plugin through a small in-Anki agent.

Requirements: system python3 with python-evdev, /dev/uinput access, Anki
installed via pipx, a Wayland session (KDE KWin is used to locate the window;
clicking a title bar through a virtual tablet device gives Anki real focus).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADDON = ROOT / "contanki"
E2E_DIR = Path(__file__).resolve().parent
AGENT = E2E_DIR / "agent.py"
AGENT_SETTINGS = E2E_DIR / "agent_settings.py"
AGENT_POPUPS = E2E_DIR / "agent_popups.py"
AGENT_MAPPING = E2E_DIR / "agent_mapping.py"
VIRTUAL = E2E_DIR / "virtual_device.py"

ANKI_PYTHON = os.environ.get(
    "ANKI_PYTHON",
    "/home/bazzite-szyoso/.local/share/pipx/venvs/aqt/bin/python",
)
ANKI_BIN = os.environ.get("ANKI_BIN", "/home/bazzite-szyoso/.local/bin/anki")
PROFILE = os.environ.get("ANKI_PROFILE", "AI")

XINPUT = {
    "name": "Microsoft X-Box 360 pad",
    "vendor": "0x045e",
    "product": "0x028e",
    "buttons": 11,
    "axes": 8,
    "layout": "xinput",
}
GENERIC_RAW = {
    "name": "Acme Gamepad",
    "vendor": "0x1234",
    "product": "0x5678",
    "buttons": 12,
    "axes": 4,
}

failures: list[str] = []


def log(*args) -> None:
    print(*args, flush=True)


def check(condition: bool, message: str) -> None:
    if condition:
        log(f"  PASS: {message}")
    else:
        log(f"  FAIL: {message}")
        failures.append(message)


class Virtual:
    def __init__(self, mode: str, config: dict | None = None) -> None:
        args = [sys.executable, str(VIRTUAL), mode]
        if config is not None:
            args.append(json.dumps(config))
        self.proc = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        line = self.proc.stdout.readline().strip()
        if line != "READY":
            raise RuntimeError(f"virtual device failed: {line!r} {self.proc.stderr.read()}")

    def cmd(self, line: str) -> None:
        if self.proc.poll() is not None:
            return
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        self.proc.stdout.readline()

    def close(self) -> None:
        try:
            self.cmd("q")
        except Exception:
            pass
        self.proc.terminate()


class E2E:
    def __init__(self, config: dict, agent: Path, extra_env: dict | None = None) -> None:
        self.config = config
        self.gamepad = Virtual("gamepad", config)
        self.screen_geom = self._kwin_screens()[0] if self._kwin_screens() else (0, 0, 1080, 1920)
        self.tablet_max_x = max(1, int(self.screen_geom[2]) - 1)
        self.tablet_max_y = max(1, int(self.screen_geom[3]) - 1)
        self.tablet = Virtual(
            "tablet", {"max_x": self.tablet_max_x, "max_y": self.tablet_max_y}
        )
        env = os.environ.copy()
        env["DEBUG"] = "1"
        env["CONTANKI_TEST_SCRIPT"] = str(agent)
        env.setdefault("CONTANKI_PREFER_CONTROLLER", config.get("name", ""))
        if extra_env:
            env.update(extra_env)
        self.log_path = Path(tempfile.mkstemp(prefix="contanki_e2e_", suffix=".log")[1])
        self.log_handle = open(self.log_path, "w")
        self.anki = subprocess.Popen(
            [ANKI_PYTHON, "-u", ANKI_BIN, "-p", PROFILE],
            stdout=self.log_handle,
            stderr=subprocess.STDOUT,
            env=env,
            start_new_session=True,
        )
        self.wait_log("Starting main loop", timeout=40)
        for _ in range(15):
            time.sleep(0.2)
            if self.window_geometry() is not None:
                break
        time.sleep(0.3)
        self.focus()
        time.sleep(0.3)

    def read_log(self) -> str:
        try:
            return self.log_path.read_text()
        except OSError:
            return ""

    def wait_log(self, needle: str, timeout: float = 20) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if needle in self.read_log():
                return True
            time.sleep(0.1)
        return False

    def _kwin_script(self, code: str, marker: str) -> list[str]:
        if shutil.which("busctl") is None:
            return []
        path = f"/tmp/contanki_e2e_{time.time_ns()}.js"
        Path(path).write_text(code)
        subprocess.run(
            ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript", "s", path],
            capture_output=True,
        )
        subprocess.run(
            ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "start"],
            capture_output=True,
        )
        time.sleep(0.35)
        out = subprocess.run(
            ["journalctl", "--user", "--since", "1 sec ago", "--no-pager"],
            capture_output=True,
            text=True,
        ).stdout
        lines = []
        for line in out.splitlines():
            if marker in line:
                lines.append(line.split(marker, 1)[1].strip())
        try:
            Path(path).unlink()
        except OSError:
            pass
        return lines

    def _kwin_screens(self) -> list[tuple[int, int, int, int]]:
        lines = self._kwin_script(
            "for (const s of workspace.screens) { const g = s.geometry; console.error('E2ESC ' + JSON.stringify({x:g.x,y:g.y,w:g.width,h:g.height})); }",
            "E2ESC ",
        )
        screens = []
        for line in lines:
            try:
                data = json.loads(line)
                screens.append((int(data["x"]), int(data["y"]), int(data["w"]), int(data["h"])))
            except Exception:
                continue
        return screens

    def screen_for_point(self, x: int, y: int) -> tuple[int, int, int, int] | None:
        for screen in self._kwin_screens():
            sx, sy, sw, sh = screen
            if sx <= x < sx + sw and sy <= y < sy + sh:
                return screen
        return None

    def focus(self) -> None:
        self._kwin_script(
            f"""
            for (const c of workspace.windowList()) {{
                if (c.pid === {self.anki.pid}) {{
                    try {{ c.minimized = false; }} catch(e) {{}}
                    try {{ workspace.activeWindow = c; }} catch(e) {{}}
                    try {{ if (typeof c.activate === "function") c.activate(); }} catch(e) {{}}
                }}
            }}
            """,
            "E2EACT ",
        )
        geometry = self.window_geometry()
        if geometry is not None:
            x, y, w, h = geometry
            screen = self.screen_for_point(int(x + w / 2), int(y + h / 2))
            if screen is None:
                screen = (0, 0, self.tablet_max_x + 1, self.tablet_max_y + 1)
            sx, sy, sw, sh = screen
            local_x = (x + w / 2 - sx) * self.tablet_max_x / max(1, sw)
            local_y = (y + 15 - sy) * self.tablet_max_y / max(1, sh)
            self.tablet.cmd(f"c {int(round(local_x))} {int(round(local_y))}")
        else:
            self.tablet.cmd(
                f"c {self.tablet_max_x // 2} {min(15, self.tablet_max_y)}"
            )
        time.sleep(0.35)

    def window_geometry(self) -> tuple[int, int, int, int] | None:
        lines = self._kwin_script(
            f"""
            for (const c of workspace.windowList()) {{
                if (c.pid === {self.anki.pid} || (c.caption || "").includes("Anki")) {{
                    const g = c.frameGeometry;
                    console.error("E2EGEO " + JSON.stringify({{caption: c.caption, pid: c.pid, x: g.x, y: g.y, w: g.width, h: g.height}}));
                }}
            }}
            """,
            "E2EGEO ",
        )
        candidates = []
        for line in lines:
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            if data.get("pid") == self.anki.pid or "Anki" in (data.get("caption") or ""):
                candidates.append(data)
        if not candidates:
            return None
        data = max(candidates, key=lambda d: int(d["w"]) * int(d["h"]))
        return int(data["x"]), int(data["y"]), int(data["w"]), int(data["h"])

    def latest(self) -> dict | None:
        for line in reversed(self.read_log().splitlines()):
            if line.startswith("E2E: "):
                try:
                    return json.loads(line[len("E2E: "):])
                except json.JSONDecodeError:
                    pass
        return None

    def wait_state(self, predicate, timeout: float = 8) -> dict | None:
        end = time.time() + timeout
        while time.time() < end:
            state = self.latest()
            if state is not None and predicate(state):
                return state
            time.sleep(0.1)
        return self.latest()

    def press(self, button: int, hold: float = 0.1) -> None:
        self.gamepad.cmd(f"p {button} {hold}")

    def pulse_axis(self, index: int, value: int, center: int, hold: float = 0.1) -> None:
        self.gamepad.cmd(f"a {index} {value}")
        time.sleep(hold)
        self.gamepad.cmd(f"a {index} {center}")
        time.sleep(0.08)

    def dpad(self, direction: str, hold: float = 0.08) -> None:
        if self.config.get("layout") == "xinput":
            index, value = {
                "left": (6, -1),
                "right": (6, 1),
                "up": (7, -1),
                "down": (7, 1),
            }[direction]
            self.gamepad.cmd(f"a {index} {value}")
            time.sleep(hold)
            self.gamepad.cmd(f"a {index} 0")
            time.sleep(0.25)
        else:
            # Raw virtual devices use a D-pad-like axis layout; navigation via
            # the left stick (Focus role) is covered by the controller axes.
            pass

    def focus_text(self, state: dict | None) -> str:
        if not state:
            return ""
        return " | ".join(str(entry.get("t", "")) for entry in state.get("focus", []))

    def connect(self, button: int = 5) -> dict | None:
        for _ in range(30):
            state = self.latest()
            if not (state and state.get("active")):
                self.focus()
            self.press(button, 0.06)
            state = self.wait_state(lambda s: s["connected"] and s["active"], timeout=0.4)
            if state and state["connected"] and state.get("active"):
                # The JS poller starts 500 ms after the connection handshake.
                time.sleep(0.7)
                self.center_axes()
                return self.latest()
        return self.latest()

    def center_axes(self) -> None:
        if self.config.get("layout") == "xinput":
            # Sticks centered, triggers released, hat/D-pad neutral.
            for index in (0, 1, 3, 4):
                self.gamepad.cmd(f"a {index} 128")
            for index in (2, 5, 6, 7):
                self.gamepad.cmd(f"a {index} 0")
        else:
            for index in range(self.config.get("axes", 4)):
                self.gamepad.cmd(f"a {index} 128")
        time.sleep(0.15)

    def move_pointer_to(
        self,
        target: tuple[int, int],
        axis_x: int,
        axis_y: int,
        center: int = 128,
        state_getter=None,
    ) -> dict | None:
        getter = state_getter or self.latest
        for iteration in range(150):
            state = getter()
            if state is None:
                time.sleep(0.1)
                continue
            x, y = state["ptr"]
            dx, dy = target[0] - x, target[1] - y
            if abs(dx) <= 6 and abs(dy) <= 8:
                log(f"  pointer reached {x},{y}")
                return state
            def raw(delta: int) -> int:
                dist = abs(delta)
                if dist > 120:
                    magnitude = 1.0
                elif dist > 60:
                    magnitude = 0.75
                elif dist > 25:
                    magnitude = 0.6
                elif dist > 8:
                    magnitude = 0.45
                else:
                    magnitude = 0.35
                value = magnitude if delta > 0 else -magnitude
                return max(0, min(255, round(center + value * 127)))

            ax = raw(dx) if abs(dx) > 6 else center
            ay = raw(dy) if abs(dy) > 8 else center
            self.gamepad.cmd(f"a {axis_x} {ax}")
            self.gamepad.cmd(f"a {axis_y} {ay}")
            time.sleep(0.055)
            self.gamepad.cmd(f"a {axis_x} {center}")
            self.gamepad.cmd(f"a {axis_y} {center}")
            time.sleep(0.22)
        log("  pointer movement timed out")
        return getter()

    def popup_state(self) -> dict | None:
        for line in reversed(self.read_log().splitlines()):
            if line.startswith("POPUP: "):
                try:
                    return json.loads(line[len("POPUP: "):])
                except json.JSONDecodeError:
                    pass
        return None

    def wait_popup(self, predicate, timeout: float = 8) -> dict | None:
        end = time.time() + timeout
        while time.time() < end:
            state = self.popup_state()
            if state is not None and predicate(state):
                return state
            time.sleep(0.1)
        return self.popup_state()

    def map_state(self) -> dict | None:
        for line in reversed(self.read_log().splitlines()):
            if line.startswith("MAP: "):
                try:
                    return json.loads(line[len("MAP: "):])
                except json.JSONDecodeError:
                    pass
        return None

    def wait_map(self, predicate, timeout: float = 8) -> dict | None:
        end = time.time() + timeout
        while time.time() < end:
            state = self.map_state()
            if state is not None and predicate(state):
                return state
            time.sleep(0.1)
        return self.map_state()

    def contains_traceback(self) -> bool:
        text = self.read_log()
        return any(
            needle in text
            for needle in ("NameError", "AttributeError", "ImportError", "TypeError")
        )

    def close(self) -> None:
        try:
            if self.anki.poll() is None:
                os.killpg(self.anki.pid, signal.SIGTERM)
                try:
                    self.anki.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(self.anki.pid, signal.SIGKILL)
        except Exception:
            pass
        self.gamepad.close()
        self.tablet.close()
        self.log_handle.close()
        try:
            self.log_path.unlink()
        except OSError:
            pass


def scenario_xbox_wayland() -> None:
    log("Scenario: Xbox 360 controller on Wayland")
    e2e = E2E(XINPUT, AGENT, {"E2E_LONG_CARD": "1"})
    try:
        state = e2e.connect()
        check(bool(state and state["connected"]), "controller connected")
        check(bool(state and state["profile"] == "Xbox 360"), "Xbox 360 profile selected")

        # Pointer fallback: move the virtual cursor with the right stick and click.
        target = state.get("deck_target") if state else None
        check(bool(target), "deck link target located")
        moved = e2e.move_pointer_to(tuple(target), 3, 4) if target else None
        check(bool(moved and moved["visible"]), "virtual cursor moves with right stick")
        e2e.press(10)
        state = e2e.wait_state(lambda s: s["state"] == "overview", timeout=4)
        check(bool(state and state["state"] == "overview"), "pointer click opens deck overview")

        # Focus workflow: the left stick (Focus axis role) selects Study Now,
        # D-pad moves the selection and A activates it.
        e2e.pulse_axis(1, 255, 128, 0.12)
        state = e2e.wait_state(lambda s: bool(s["focus"]), timeout=3)
        focus = e2e.focus_text(state)
        check(bool(state and state["focus"]), f"left stick selects element ({focus[:40]})")
        e2e.press(0, 0.12)
        state = e2e.wait_state(lambda s: s["state"] == "review", timeout=4)
        check(bool(state and state["state"] == "review"), "A activates focused Study Now -> review")

        state = e2e.wait_state(lambda s: s["scroll_height"] > s["viewport"], timeout=4)
        check(
            bool(state and state["scroll_height"] > state["viewport"]),
            "long card injected for scroll test",
        )
        e2e.press(6, 0.15)
        state = e2e.wait_state(lambda s: s["scroll"] > 0, timeout=4)
        check(bool(state and state["scroll"] > 0), "scroll down button scrolls the card")

        e2e.dpad("down")
        state = e2e.wait_state(
            lambda s: any(
                entry.get("id") == "ansbut" for entry in s.get("focus", [])
            ),
            timeout=3,
        )
        check(
            bool(
                state
                and any(entry.get("id") == "ansbut" for entry in state["focus"])
            ),
            "focus selects Show Answer button",
        )
        e2e.press(0, 0.12)
        state = e2e.wait_state(lambda s: s["review"] == "answer", timeout=4)
        check(bool(state and state["review"] == "answer"), "A activates Show Answer")

        # Quick select still uses the left stick and works from the answer view.
        e2e.pulse_axis(5, 255, 0, 0.15)
        state = e2e.wait_state(lambda s: s["qs"], timeout=4)
        check(bool(state and state["qs"]), "right trigger opens quick select")
        check(bool(state and state["overlay"]), "control overlay is shown with quick select")
        e2e.gamepad.cmd("a 1 0")
        state = e2e.wait_state(lambda s: bool(s["qs_action"]), timeout=3)
        check(
            bool(state and state["qs_action"]),
            f"left stick selects a quick select action ({state['qs_action'] if state else ''})",
        )
        e2e.gamepad.cmd("a 1 128")
        e2e.wait_state(lambda s: s["qs_action"] == "", timeout=2)
        e2e.press(0, 0.12)
        state = e2e.wait_state(lambda s: not s["qs"], timeout=4)
        check(bool(state and not state["qs"]), "A closes quick select without action")
        check(not e2e.contains_traceback(), "no Python errors in Anki log")
    finally:
        e2e.close()


def scenario_generic_wayland() -> None:
    log("Scenario: generic raw controller on Wayland")
    e2e = E2E(GENERIC_RAW, AGENT)
    try:
        state = e2e.connect()
        check(bool(state and state["connected"]), "generic controller connected")
        check(
            bool(state and state["profile"] == "Generic Gamepad Raw (12 Buttons 4 Axes)"),
            "generic raw profile selected automatically",
        )
        check(bool(state and len(state["buttons"]) == 12 and len(state["axes"]) == 4),
              "reported button and axis counts are used")
        initial = state["ptr"] if state else [0, 0]
        e2e.pulse_axis(2, 255, 128, 0.25)
        state = e2e.wait_state(lambda s: s["ptr"][0] > initial[0] or s["visible"], timeout=4)
        check(bool(state and state["visible"] and state["ptr"][0] > initial[0]),
              "generic axis moves the virtual cursor")
        e2e.gamepad.cmd("d 0")
        state = e2e.wait_state(lambda s: any(s["buttons"]), timeout=3)
        check(bool(state and any(state["buttons"])), "generic button input reaches Contanki")
        e2e.gamepad.cmd("u 0")
        check(not e2e.contains_traceback(), "no Python errors in Anki log")
    finally:
        e2e.close()




def scenario_graphical_mapping() -> None:
    def input_label(index: int) -> str:
        return f"B{index}"

    log("Scenario: graphical gamepad mapping for a generic controller")
    e2e = E2E(GENERIC_RAW, AGENT_MAPPING)
    try:
        state = None
        for _ in range(80):
            state = e2e.map_state()
            if (
                state
                and state.get("connected")
                and state.get("phase") == "config"
                and state.get("dialog_visible")
                and state.get("targets")
            ):
                break
            if not (state and state.get("connected")):
                e2e.press(5, 0.06)
            elif state.get("active") is None:
                e2e.focus()
            time.sleep(0.15)
        check(bool(state and state["dialog_visible"]), "config dialog opened")
        check(bool(state and state.get("is_generic")), "generic controller mapping page active")
        check(bool(state and state.get("targets")), "graphical gamepad exposes clickable slots")
        e2e.center_axes()
        time.sleep(0.4)

        mappings = [
            ("A", 0),
            ("B", 1),
            ("X", 2),
            ("Y", 3),
            ("D-Pad Up", 4),
            ("D-Pad Down", 5),
            ("D-Pad Left", 6),
            ("D-Pad Right", 7),
            ("Start", 8),
            ("Back", 9),
        ]

        def point_to_slot(slot_name: str) -> None:
            current = e2e.wait_map(
                lambda s: s["dialog_visible"] and slot_name in s.get("targets", {}),
                timeout=3,
            )
            time.sleep(0.15)
            target = current["targets"][slot_name]
            e2e.move_pointer_to(
                (int(target[0]), int(target[1])),
                2,
                3,
                state_getter=e2e.map_state,
            )

        def click_slot(slot_name: str) -> None:
            point_to_slot(slot_name)
            e2e.press(11, 0.12)
            e2e.wait_map(lambda s: s.get("learning") == slot_name, timeout=3)

        for slot_name, physical_index in mappings:
            click_slot(slot_name)
            state = e2e.wait_map(lambda s: s.get("learning") == slot_name, timeout=3)
            ok_select = bool(state and state.get("learning") == slot_name)
            e2e.press(physical_index, 0.15)
            state = e2e.wait_map(
                lambda s: s.get("learning") is None
                and s.get("slots", {}).get(slot_name) == input_label(physical_index),
                timeout=3,
            )
            ok_map = bool(
                state
                and state.get("learning") is None
                and state.get("slots", {}).get(slot_name) == input_label(physical_index)
            )
            check(ok_select and ok_map, f"{slot_name} mapped from physical button {physical_index}")

        # Input-first rebinding: press a physical input, then click its graphic slot.
        e2e.press(10, 0.15)
        state = e2e.wait_map(lambda s: s.get("selected_input") == 10, timeout=3)
        check(
            bool(state and state.get("selected_input") == 10 and state.get("dialog_visible")),
            "physical button press selects the detected input without closing dialog",
        )
        point_to_slot("Left Shoulder")
        e2e.press(11, 0.12)
        state = e2e.wait_map(
            lambda s: s.get("selected_input") is None
            and s.get("learning") is None
            and s.get("slots", {}).get("Left Shoulder") == "B10",
            timeout=3,
        )
        check(
            bool(
                state
                and state.get("selected_input") is None
                and state.get("slots", {}).get("Left Shoulder") == "B10"
            ),
            "detected input rebound to clicked graphic slot",
        )

        # Map an axis direction to a D-pad slot as well.
        click_slot("D-Pad Up")
        e2e.gamepad.cmd("a 1 0")
        time.sleep(0.15)
        state = e2e.wait_map(
            lambda s: s.get("learning") is None
            and s.get("slots", {}).get("D-Pad Up") == "A1-",
            timeout=3,
        )
        e2e.gamepad.cmd("a 1 128")
        check(
            bool(state and state.get("slots", {}).get("D-Pad Up") == "A1-"),
            "axis direction mapped to D-Pad Up slot",
        )
        check(
            bool(
                state
                and state.get("profile_axes", {}).get("1") == "Focus"
                and state.get("axis_names", {}).get("1") == "D-Pad Vertical"
            ),
            "axis role switched to Focus and axis named D-Pad Vertical",
        )

        # Save the configuration with the virtual pointer.
        state = e2e.wait_map(lambda s: bool(s.get("save_target")), timeout=2)
        target = state["save_target"]
        e2e.move_pointer_to(
            (int(target[0]), int(target[1])), 2, 3, state_getter=e2e.map_state
        )
        e2e.press(11, 0.12)
        state = e2e.wait_map(
            lambda s: not s["dialog_visible"] and s["phase"] == "live", timeout=5
        )
        check(bool(state and not state["dialog_visible"]), "Save closes config dialog")
        check(
            bool(state and state.get("profile_controller", "").endswith("(Custom)")),
            f"mapped generic controller saved as custom ({state.get('profile_controller') if state else ''})",
        )
        built_in_dir = ADDON / "user_files" / "custom_controllers"
        saved_files = [p for p in built_in_dir.glob("*.json")]
        check(bool(saved_files), "custom controller JSON written to disk")

        # Use the newly mapped rule: physical button 5 = D-Pad Down selects a deck,
        # physical button 0 = A opens it.
        e2e.press(5, 0.15)
        state = e2e.wait_map(lambda s: bool(s.get("focus")), timeout=3)
        check(bool(state and state.get("focus")), "mapped D-pad moves focus in Anki")
        e2e.press(0, 0.15)
        state = e2e.wait_map(lambda s: s.get("app_state") == "overview", timeout=4)
        check(bool(state and state.get("app_state") == "overview"), "mapped A activates focused deck")
        check(not e2e.contains_traceback(), "no Python errors in Anki log")
    finally:
        e2e.close()


def scenario_popups() -> None:
    log("Scenario: popup windows, Qt dialogs and pointer fallback")
    e2e = E2E(XINPUT, AGENT_POPUPS)
    try:
        state = None
        for _ in range(30):
            e2e.press(5, 0.06)
            state = e2e.wait_popup(
                lambda s: s["connected"] and s["phase"] == "dialog", timeout=0.5
            )
            if state and state["connected"] and state["phase"] == "dialog":
                break
        check(bool(state and state["connected"]), "controller connected for popup test")
        check(
            bool(state and state["phase"] == "dialog" and state["dialog_visible"]),
            "Qt dialog opened",
        )

        state = e2e.wait_popup(
            lambda s: s["active"] == "Contanki Popup Test", timeout=3
        )
        time.sleep(0.35)

        def seek(target: str, directions: list[str], tries: int = 10):
            current = e2e.popup_state()
            for _ in range(tries):
                if current and current.get("sel") == target:
                    return current
                for direction in directions:
                    e2e.dpad(direction)
                    time.sleep(0.25)
                    current = e2e.popup_state()
                    if current and current.get("sel") == target:
                        return current
            return e2e.popup_state()

        # Focus-navigate to the checkbox (initial focus starts at the combo box).
        state = seek("Enable feature", ["up"], tries=4)
        check(bool(state and state["sel"] == "Enable feature"), "focus reaches checkbox")
        e2e.press(0, 0.12)
        state = e2e.wait_popup(lambda s: s["checked"], timeout=3)
        check(bool(state and state["checked"]), "A activates checkbox with Space")

        # Pointer fallback inside the dialog.
        state = e2e.wait_popup(lambda s: s["target"] is not None, timeout=2)
        target = state["target"] if state else None
        if target:
            e2e.move_pointer_to(
                (int(target[0]), int(target[1])), 3, 4, state_getter=e2e.popup_state
            )
            e2e.press(10, 0.12)
        state = e2e.wait_popup(lambda s: s["pointer_clicked"], timeout=3)
        check(bool(state and state["pointer_clicked"]), "virtual pointer clicks dialog button")

        # Focus-navigate to the combo box.
        state = seek("Alpha", ["down"], tries=4)
        check(bool(state and state["sel"] == "Alpha"), "focus reaches combo box")
        e2e.press(0, 0.12)
        state = e2e.wait_popup(lambda s: s["popup"] is not None, timeout=3)
        check(bool(state and state["popup"]), "A opens combo popup")
        e2e.dpad("down")
        state = e2e.wait_popup(lambda s: s["popup_index"] == 1, timeout=3)
        e2e.press(0, 0.12)
        state = e2e.wait_popup(lambda s: s["combo"] == "Beta", timeout=3)
        check(bool(state and state["combo"] == "Beta"), "popup selection changes combo to Beta")

        state = seek("Accept", ["down", "right"], tries=5)
        check(bool(state and state["sel"] == "Accept"), "focus reaches Accept button")
        e2e.press(0, 0.12)
        state = e2e.wait_popup(lambda s: s["phase"] == "menu", timeout=4)
        check(bool(state and state["phase"] == "menu"), "A accepts dialog and menu opens")
        state = e2e.wait_popup(lambda s: s["popup"] == "QMenu", timeout=3)
        check(bool(state and state["popup"] == "QMenu"), "QMenu popup is active")
        e2e.dpad("down")
        state = e2e.wait_popup(lambda s: s["popup_index"] == 0, timeout=2)
        e2e.dpad("down")
        state = e2e.wait_popup(lambda s: s["popup_index"] == 1, timeout=2)
        check(bool(state and state["popup_index"] == 1), "D-pad moves menu selection")
        e2e.press(0, 0.12)
        state = e2e.wait_popup(lambda s: s["menu_hit"] == "second", timeout=4)
        check(bool(state and state["menu_hit"] == "second"), "A triggers selected QMenu action")
        state = e2e.wait_popup(lambda s: s["phase"] == "message", timeout=4)
        check(bool(state and state["phase"] == "message"), "message box opens")
        e2e.dpad("down")
        state = e2e.wait_popup(
            lambda s: s["sel_type"] == "QPushButton"
            and s["sel"] not in (None, "Accept", "Pointer target"),
            timeout=3,
        )
        e2e.press(0, 0.12)
        state = e2e.wait_popup(lambda s: bool(s["message_result"]), timeout=4)
        check(
            bool(state and state["message_result"]),
            f"A clicks message button ({state['message_result'] if state else ''})",
        )
        state = e2e.wait_popup(lambda s: s["phase"] == "prefs_open", timeout=5)
        check(
            bool(state and state["prefs_visible"]),
            "real Anki Preferences dialog opens",
        )
        e2e.press(1, 0.12)
        state = e2e.wait_popup(lambda s: s["done"], timeout=4)
        check(bool(state and state["done"]), "Escape binding closes Preferences")
        check(not e2e.contains_traceback(), "no Python errors in Anki log")
    finally:
        e2e.close()


def scenario_settings() -> None:
    log("Scenario: config dialog saves settings and bindings")
    e2e = E2E(XINPUT, AGENT_SETTINGS)
    try:
        for _ in range(30):
            e2e.press(5, 0.06)
            if "SETTINGS: PASS" in e2e.read_log() or "SETTINGS: FAILED" in e2e.read_log():
                break
            time.sleep(0.3)
        passed = e2e.wait_log("SETTINGS: PASS", timeout=12)
        done = e2e.wait_log("SETTINGS: DONE", timeout=5)
        log_lines = [l for l in e2e.read_log().splitlines() if l.startswith("SETTINGS:")]
        for line in log_lines:
            log(" ", line)
        check(passed, "modified options, bindings and quick select settings were saved")
        check(done, "original settings were restored")
        check(not any("FAILED" in l for l in log_lines), "settings scenario had no failures")
    finally:
        e2e.close()


class Snapshot:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        for relative in ("contanki/meta.json", "contanki/config.json", "contanki/user_files/controllers"):
            path = ROOT / relative
            if path.exists():
                self.files[relative] = path.read_bytes()
        directory = ADDON / "user_files" / "profiles"
        self.profile_files = {
            p.name: p.read_bytes() for p in directory.iterdir() if p.is_file() and p.name != "placeholder"
        }
        controllers = ADDON / "user_files" / "custom_controllers"
        self.custom_controllers = {
            p.name: p.read_bytes() for p in controllers.iterdir() if p.is_file() and p.name != "placeholder"
        }

    def restore(self) -> None:
        for relative, content in self.files.items():
            path = ROOT / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        if "contanki/meta.json" not in self.files:
            (ROOT / "contanki/meta.json").unlink(missing_ok=True)
        directory = ADDON / "user_files" / "profiles"
        for path in list(directory.iterdir()):
            if path.name == "placeholder":
                continue
            if path.name not in self.profile_files:
                path.unlink()
        for name, content in self.profile_files.items():
            (directory / name).write_bytes(content)
        controllers = ADDON / "user_files" / "custom_controllers"
        for path in list(controllers.iterdir()):
            if path.name == "placeholder":
                continue
            if path.name not in self.custom_controllers:
                path.unlink()
        for name, content in self.custom_controllers.items():
            (controllers / name).write_bytes(content)


def main() -> int:
    if not Path(ANKI_PYTHON).exists():
        log(f"Anki python not found: {ANKI_PYTHON}; set ANKI_PYTHON")
        return 2
    snapshot = Snapshot()
    try:
        for scenario in (
            scenario_xbox_wayland,
            scenario_generic_wayland,
            scenario_graphical_mapping,
            scenario_popups,
            scenario_settings,
        ):
            try:
                scenario()
            except Exception as exc:
                check(False, f"{scenario.__name__} crashed: {exc!r}")
    finally:
        snapshot.restore()
    if failures:
        log(f"\n{len(failures)} failure(s):")
        for failure in failures:
            log(" -", failure)
        return 1
    log("\nAll end-to-end Wayland tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
