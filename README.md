# Contanki Wayland fork

A minimal fork of [Contanki](https://github.com/roxgib/anki-contanki), an Anki
add-on for reviewing cards with a gamepad or other controller.

## What is different in this fork

- **Native Linux Wayland support.** Wayland does not allow applications to move
  the system pointer, so cursor mode uses an in-app virtual cursor. It is drawn
  inside the active Anki window, Qt widgets are clicked through `QTest`, and
  web content is clicked through JavaScript at matching viewport coordinates.
  Scroll, media keys, dialogs/configuration and quick select work natively on
  Wayland (tested on KDE Plasma / KWin, Anki 26.09, Qt 6.12).
- **Generic controllers.** Any unrecognised gamepad gets a generated
  `Generic Gamepad (N Buttons M Axes)` profile. Devices reported with the
  standard W3C mapping use friendly standard button names; raw devices get
  `Button N` / `Axis N` names and can be remapped in the Controller tab.
- **Kenney input icons.** All button icons come from the CC0
  [Input Prompts](https://kenney-assets.itch.io/input-prompts) sprite sheets,
  replacing hundreds of per-controller image files.
- **Smaller codebase and dependencies.** No third-party Python packages, no
  TOML dependency, no telemetry/upload requests, unused icon folders and old
  reference images removed.
- **Tests and emulation.** 39 in-Anki unit tests plus an end-to-end suite that
  drives real Anki on Wayland using virtual uinput controllers (Xbox 360/XInput
  and generic raw devices) and checks cursor, click, scroll, quick select,
  overlay, settings saving and generic profile creation.
- **Bug fixes for current Anki.** Startup JS race fixed, all default profile
  actions mapped, scroll button jumps fixed, flag cycling fixed, profile
  validation no longer crashes, config dialog layouts fixed, generic
  controller profiles resized correctly.

## Features

- Review and navigate Anki with a gamepad.
- Fully customisable bindings per context (deck browser, overview, review,
  question, answer, dialogs) with inheritance from the global profile.
- Quick select radial menu with up to 8 actions per context.
- Optional control overlay showing current bindings, with large/always-on
  options.
- Analog stick cursor and scroll control, with configurable speed,
  acceleration and deadzone; sticks can also act as buttons.
- Custom actions mapped to keyboard shortcuts.
- Profiles: create, rename, copy, delete, import/export JSON, per-controller
  assignment.
- Supported controllers: DualShock 3/4, DualSense, Xbox 360/One/Series,
  Switch Pro, Joy-Con, Steam Controller, Steam Deck, 8BitDo family, Super
  Nintendo and generic gamepads.

## Installation (development)

Symlink or copy `contanki/` into Anki's add-ons folder:

```sh
ln -s "$PWD/contanki" ~/.local/share/Anki2/addons21/contanki
anki -p AI   # or your normal profile
```

To build an installable package:

```sh
./package.sh
# creates contanki.ankiaddon in the repository root
```

## Configuration and generic controllers

Open **Tools → Controller Options** (or use the add-on config button) to edit
bindings, axis roles/inversion, quick select actions, overlays, cursor/scroll
settings, flags, custom shortcuts and controller button layouts.

Unknown devices are identified automatically. With a standard-mapped gamepad
the profile uses button names like `A`, `B`, `X`, `Y`, `D-Pad Up`; with a raw
device the Controller tab lets you press each physical button and assign its
name. The profile is resized to the reported button/axis counts.

## Testing

### In-Anki tests

Run Anki with `DEBUG=1`; the test suite runs at startup and prints results:

```sh
DEBUG=1 anki -p AI
```

The suite covers controller identification (including 8BitDo, Joy-Con and
generic fallbacks), profiles, config/settings reading and writing, action and
quick-select coverage, all Kenney icon mappings, and virtual pointer/click
behaviour.

### End-to-end Wayland tests

`tests/e2e/wayland_e2e.py` launches a real Anki on the `AI` profile, emulates
an Xbox 360 controller and a generic raw controller with uinput, focuses Anki
through a virtual tablet device, and verifies:

- virtual cursor movement, click and quick select/overlay;
- review navigation, long-card scrolling and card flip;
- generic raw controller creation and input;
- changing options/bindings in the config dialog and restoring them.

Requirements: Linux Wayland with KDE KWin, Anki installed via pipx, system
`python3` with `python-evdev`, and access to `/dev/uinput`. The runner
snapshots and restores add-on config, profiles and `user_files` afterwards.

```sh
python3 tests/e2e/wayland_e2e.py
```

## Licenses

- Project code: GNU AGPL-3.0 (see `LICENSE`), inherited from upstream Contanki.
- Icons: Input Prompts by Kenney, CC0 1.0; see `contanki/icons/LICENSE-Kenney.txt`.
- Full third-party notice: `THIRD_PARTY_NOTICES.md`.
