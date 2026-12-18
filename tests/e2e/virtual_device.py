#!/usr/bin/env python3
"""Virtual uinput controllers used by the end-to-end tests.

Requires the system python-evdev package and access to /dev/uinput.
"""

from __future__ import annotations

import json
import sys
import time

from evdev import AbsInfo, UInput, ecodes as e

RAW_BUTTON_CODES = [
    e.BTN_SOUTH,
    e.BTN_EAST,
    e.BTN_NORTH,
    e.BTN_WEST,
    e.BTN_TL,
    e.BTN_TR,
    e.BTN_SELECT,
    e.BTN_START,
    e.BTN_MODE,
    e.BTN_THUMBL,
    e.BTN_THUMBR,
    e.BTN_TRIGGER_HAPPY1,
    e.BTN_TRIGGER_HAPPY2,
    e.BTN_TRIGGER_HAPPY3,
    e.BTN_TRIGGER_HAPPY4,
]

XINPUT_AXES = [
    (e.ABS_X, 0, 255),
    (e.ABS_Y, 0, 255),
    (e.ABS_Z, 0, 255),
    (e.ABS_RX, 0, 255),
    (e.ABS_RY, 0, 255),
    (e.ABS_RZ, 0, 255),
    (e.ABS_HAT0X, -1, 1),
    (e.ABS_HAT0Y, -1, 1),
]

RAW_AXES = [
    (e.ABS_X, 0, 255),
    (e.ABS_Y, 0, 255),
    (e.ABS_RX, 0, 255),
    (e.ABS_RY, 0, 255),
    (e.ABS_HAT0X, -1, 1),
    (e.ABS_HAT0Y, -1, 1),
]


def gamepad(config: dict) -> None:
    buttons = RAW_BUTTON_CODES[: config.get("buttons", 11)]
    if config.get("layout") == "xinput":
        axes = XINPUT_AXES[: config.get("axes", len(XINPUT_AXES))]
    else:
        axes = RAW_AXES[: config.get("axes", 4)]
    caps = {
        e.EV_KEY: buttons,
        e.EV_ABS: [(code, AbsInfo(0, mn, mx, 0, 0, 0)) for code, mn, mx in axes],
    }
    device = UInput(
        caps,
        name=config.get("name", "Generic Test Pad"),
        vendor=int(config.get("vendor", "0x1234"), 0),
        product=int(config.get("product", "0x5678"), 0),
        version=0x0100,
        bustype=e.BUS_USB,
    )
    print("READY", flush=True)

    def write_button(index: int, value: int) -> None:
        device.write(e.EV_KEY, buttons[index], value)

    for line in sys.stdin:
        parts = line.split()
        if not parts:
            continue
        command = parts[0]
        if command == "q":
            break
        if command in ("d", "u", "p"):
            index = int(parts[1])
            if command == "d":
                write_button(index, 1)
                device.syn()
            elif command == "u":
                write_button(index, 0)
                device.syn()
            else:
                hold = float(parts[2]) if len(parts) > 2 else 0.08
                write_button(index, 1)
                device.syn()
                time.sleep(hold)
                write_button(index, 0)
                device.syn()
            print("OK", flush=True)
        elif command == "a":
            index, value = int(parts[1]), int(parts[2])
            device.write(e.EV_ABS, axes[index][0], value)
            device.syn()
            print("OK", flush=True)


def tablet(max_x: int = 1079, max_y: int = 1919) -> None:
    caps = {
        e.EV_ABS: [
            (e.ABS_X, AbsInfo(0, 0, max_x, 0, 0, 10)),
            (e.ABS_Y, AbsInfo(0, 0, max_y, 0, 0, 10)),
            (e.ABS_PRESSURE, AbsInfo(0, 0, 255, 0, 0, 0)),
        ],
        e.EV_KEY: [e.BTN_TOOL_PEN, e.BTN_TOUCH, e.BTN_STYLUS, e.BTN_STYLUS2],
    }
    device = UInput(
        caps,
        name="VirtualTablet",
        vendor=0x056A,
        product=0x0000,
        version=1,
        bustype=e.BUS_USB,
    )
    print("READY", flush=True)

    def move(x: int, y: int) -> None:
        device.write(e.EV_ABS, e.ABS_X, x)
        device.write(e.EV_ABS, e.ABS_Y, y)
        device.write(e.EV_KEY, e.BTN_TOOL_PEN, 1)
        device.syn()

    def click(x: int, y: int) -> None:
        move(x, y)
        time.sleep(0.05)
        device.write(e.EV_ABS, e.ABS_PRESSURE, 200)
        device.write(e.EV_KEY, e.BTN_TOUCH, 1)
        device.syn()
        time.sleep(0.05)
        device.write(e.EV_ABS, e.ABS_PRESSURE, 0)
        device.write(e.EV_KEY, e.BTN_TOUCH, 0)
        device.syn()

    for line in sys.stdin:
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "q":
            break
        if parts[0] == "c":
            click(int(parts[1]), int(parts[2]))
            print("OK", flush=True)
        elif parts[0] == "m":
            move(int(parts[1]), int(parts[2]))
            print("OK", flush=True)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "gamepad":
        gamepad(json.loads(sys.argv[2]))
    elif mode == "tablet":
        config = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
        tablet(int(config.get("max_x", 1079)), int(config.get("max_y", 1919)))
    else:
        raise SystemExit(f"unknown mode: {mode}")
