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
        self.tablet = Virtual("tablet")
        env = os.environ.copy()
        env["DEBUG"] = "1"
        env["CONTANKI_TEST_SCRIPT"] = str(agent)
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
        time.sleep(0.7)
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

    def focus(self) -> None:
        geometry = self.window_geometry() or (0, 0, 1080, 1920)
        x, y, w, _h = geometry
        self.tablet.cmd(f"c {int(x + w / 2)} {int(y + 15)}")
        time.sleep(0.35)

    def window_geometry(self) -> tuple[int, int, int, int] | None:
        if shutil.which("busctl") is None:
            return None
        script = f"""
        for (const c of workspace.windowList()) {{
            if (c.pid === {self.anki.pid} || (c.caption || "").includes("Anki")) {{
                const g = c.frameGeometry;
                console.error("E2EGEO " + JSON.stringify({{caption: c.caption, pid: c.pid, x: g.x, y: g.y, w: g.width, h: g.height}}));
            }}
        }}
        """
        path = "/tmp/contanki_e2e_geo.js"
        Path(path).write_text(script)
        subprocess.run(
            ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript", "s", path],
            capture_output=True,
        )
        subprocess.run(
            ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "start"],
            capture_output=True,
        )
        time.sleep(0.4)
        out = subprocess.run(
            ["journalctl", "--user", "--since", "2 sec ago", "--no-pager"],
            capture_output=True,
            text=True,
        ).stdout
        for line in reversed(out.splitlines()):
            if "E2EGEO " not in line:
                continue
            try:
                data = json.loads(line.split("E2EGEO ", 1)[1])
            except json.JSONDecodeError:
                continue
            if data.get("pid") == self.anki.pid or "Anki" in (data.get("caption") or ""):
                return int(data["x"]), int(data["y"]), int(data["w"]), int(data["h"])
        return None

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

    def connect(self, button: int = 5) -> dict | None:
        for _ in range(30):
            self.press(button, 0.06)
            state = self.wait_state(lambda s: s["connected"] and s["active"], timeout=0.4)
            if state and state["connected"]:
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
        self, target: tuple[int, int], axis_x: int, axis_y: int, center: int = 128
    ) -> dict | None:
        for iteration in range(150):
            state = self.latest()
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
        return self.latest()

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
        moved = e2e.move_pointer_to((104, 239), 3, 4)
        check(bool(moved and moved["visible"]), "virtual cursor moves with right stick")
        e2e.press(10)
        state = e2e.wait_state(lambda s: s["state"] == "overview", timeout=4)
        check(bool(state and state["state"] == "overview"), "click action opens deck overview")
        e2e.pulse_axis(0, 255, 128, 0.15)
        state = e2e.wait_state(lambda s: s["state"] == "review", timeout=4)
        check(bool(state and state["state"] == "review"), "axis button Forward enters review")
        state = e2e.wait_state(lambda s: s["scroll_height"] > s["viewport"], timeout=4)
        check(
            bool(state and state["scroll_height"] > state["viewport"]),
            "long card injected for scroll test",
        )
        e2e.pulse_axis(1, 255, 128, 0.25)
        state = e2e.wait_state(lambda s: s["scroll"] > 0, timeout=4)
        check(bool(state and state["scroll"] > 0), "left stick scrolls the card")
        e2e.press(0, 0.12)
        state = e2e.wait_state(lambda s: s["review"] == "answer", timeout=4)
        check(bool(state and state["review"] == "answer"), "A button flips card to answer")
        e2e.pulse_axis(5, 255, 0, 0.15)
        state = e2e.wait_state(lambda s: s["qs"], timeout=4)
        check(bool(state and state["qs"]), "right trigger opens quick select")
        check(bool(state and state["overlay"]), "control overlay is shown with quick select")
        e2e.pulse_axis(1, 0, 128, 0.15)
        state = e2e.wait_state(lambda s: bool(s["qs_action"]), timeout=3)
        check(bool(state and state["qs_action"]), "left stick selects a quick select action")
        e2e.pulse_axis(1, 128, 128, 0.05)
        e2e.wait_state(lambda s: s["qs_action"] == "", timeout=2)
        e2e.press(0, 0.12)
        state = e2e.wait_state(lambda s: not s["qs"], timeout=4)
        check(bool(state and not state["qs"]), "A button closes quick select without action")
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
        for scenario in (scenario_xbox_wayland, scenario_generic_wayland, scenario_settings):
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
