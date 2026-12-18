# Contanki Wayland fork

A minimal fork of [Contanki](https://github.com/roxgib/anki-contanki), an Anki
add-on for reviewing cards with a gamepad or other controller.

## What is different in this fork

- **Selection-first controller workflow.** Elements are selected with the
  left stick or D-pad (spatial focus navigation across the top toolbar, main
  web view, bottom bar and Qt dialogs) and activated with A/Enter. The right
  stick drives a virtual pointer as a fallback, with R3 clicking it. Default
  bindings in the Standard Gamepad profiles follow this workflow:
  - left stick / D-pad: `Focus Up/Down/Left/Right` (selection)
  - A / Enter: activate selection (review fallback: show answer / Good)
  - B / Back: go back; Escape in dialogs
  - RT / button 7: Quick Select; LT / button 6 and Back/View button 8:
    scroll up/down
  - right stick: virtual pointer; R3 / button 11: click
  - LB/RB: Undo/Redo; Start: Options; Guide: Sync
- **Native Linux Wayland support.** Wayland does not allow applications to move
  the system pointer, so pointer mode uses an in-app virtual cursor. It is
  drawn inside the active Anki window, Qt widgets are clicked through `QTest`,
  and web content is clicked through JavaScript at matching viewport
  coordinates. Scroll, dialogs/configuration, menus, combo popups, message
  boxes and quick select work natively on Wayland (tested on KDE Plasma / KWin,
  Anki 26.09, Qt 6.12).
- **Popup windows work.** Focus navigation, activation and the virtual pointer
  handle modal/non-modal Qt dialogs, `QMessageBox`, `QMenu` and `QComboBox`
  popups as well as Anki's Preferences and Contanki Options dialogs.
- **Generic controllers.** Any unrecognised gamepad gets a generated
  `Generic Gamepad (N Buttons M Axes)` profile. Devices reported with the
  standard W3C mapping use friendly standard button names; raw devices get
  `Button N` / `Axis N` names and can be remapped in the Controller tab.
- **Clearer configuration UI.** Options have plain-language descriptions and
  tooltips, axis roles explain Focus/Buttons/Cursor/Scroll, and bindings are
  shown as visual cards with the button icon, name, action dropdown, action
  tooltips and inherited-binding labels. Controller mapping has a dedicated
  instruction header.
- **Kenney input icons.** All button icons come from the CC0
  [Input Prompts](https://kenney-assets.itch.io/input-prompts) sprite sheets,
  replacing hundreds of per-controller image files.
- **Smaller codebase and dependencies.** No third-party Python packages, no
  TOML dependency, no telemetry/upload requests, unused icon folders and old
  reference images removed.
- **Tests and emulation.** 45 in-Anki unit tests plus an end-to-end suite that
  drives real Anki on Wayland using virtual uinput controllers (Xbox 360/XInput
  and generic raw devices) and checks focus selection, cursor fallback, click,
  scroll, quick select, overlay, popup windows/dialogs, settings saving and
  generic profile creation.
- **Bug fixes for current Anki.** Startup JS race fixed, key presses sent
  through Qt test events (Escape closes dialogs), all default profile actions
  mapped, scroll button jumps fixed, flag cycling fixed, profile validation no
  longer crashes, config dialog layouts fixed, generic controller profiles
  resized correctly.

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
generic fallbacks), profiles, config/settings reading and writing, option/action
description coverage, action and quick-select coverage, spatial focus
navigation maths, Qt focus activation, all Kenney icon mappings, graphical
gamepad hit-testing/mapping helpers, and virtual pointer/click behaviour.

### End-to-end Wayland tests

`tests/e2e/wayland_e2e.py` launches a real Anki on the `AI` profile, emulates
an Xbox 360 controller and a generic raw controller with uinput, focuses Anki
through a virtual tablet device, and verifies:

- focus selection with the left stick and D-pad, A activation and review flow;
- virtual pointer movement, click and quick select/overlay;
- long-card scrolling and card flip;
- generic raw controller creation and input;
- graphical gamepad mapping for generic controllers: slot-first and input-first
  rebinding, a mouse-only inline input picker, D-pad and axis-direction
  assignment, saving a custom controller and using the new bindings in Anki;
- popup windows: Qt dialog focus/activation, pointer click in a dialog, combo
  box popup, `QMenu`, `QMessageBox` and real Anki Preferences (opened and closed
  with the Escape binding);
- changing options/bindings in the config dialog, checking tooltips/help text
  and restoring everything afterwards.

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
