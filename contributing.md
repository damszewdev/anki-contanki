# Contributing

## Architecture

- `contanki/controller.js` talks to the browser Gamepad API, polls the
  connected controller and sends button/axis state to Python.
- `contanki/contanki.py` handles connection, profiles, polling, actions and
  the JS bridge.
- `contanki/controller.py` identifies controllers, defines layouts and
  generates generic controllers.
- `contanki/profile.py` stores bindings in JSON and creates/assigns profiles.
- `contanki/funcs.py` and `contanki/actions.py` contain Anki actions and maps.
- `contanki/pointer.py` implements the Wayland in-app cursor/click fallback
  (including popup windows).
- `contanki/navigation.py` implements spatial focus selection across web views
  and Qt widgets/dialogs/popups (`Focus Up/Down/Left/Right`, activation).
- `contanki/config.py`, `quick.py`, `overlay.py`, `icons.py` are the config
  dialog and UI helpers.
- Icons are sprite sheets from Kenney Input Prompts (CC0) in `contanki/icons/`;
  add or fix mappings in `icons.py` instead of adding per-button PNG folders.

## Running tests

In-Anki tests (assertions are only active when Anki runs with debugging):

```sh
DEBUG=1 anki -p AI
```

End-to-end Wayland tests use virtual uinput devices and need no physical
controller:

```sh
python3 tests/e2e/wayland_e2e.py
```

See the main README for details and requirements.

## Adding a controller

Controllers are listed in `contanki/controllers.json`; controller IDs and
vendor/product mappings are in `contanki/controllerIDs.json`. When possible,
prefer adding a button/axis mapping or an ID entry rather than a one-off code
branch. Unrecognised and custom controllers automatically fall back to
`Generic Gamepad` profiles. Test the result with the in-Anki suite and, if
needed, add a virtual device layout to `tests/e2e/`.
