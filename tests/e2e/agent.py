"""In-Anki monitor agent used by the Wayland end-to-end tests.

Loaded through CONTANKI_TEST_SCRIPT when DEBUG=1 is set.
"""

import os

from aqt.qt import QTimer

from contanki.pointer import wayland_pointer

LONG_CARD = os.environ.get("E2E_LONG_CARD") == "1"


def state():
    c = mw.contanki
    p = wayland_pointer()
    qs = c.quick_select
    return {
        "connected": bool(c.connected),
        "profile": str(c.profile) if c.profile else None,
        "buttons": list(c.buttons),
        "axes": list(c.axes),
        "state": mw.state,
        "review": getattr(mw.reviewer, "state", None),
        "deck": mw.col.decks.current().get("name") if mw.col else None,
        "active": bool(mw.isActiveWindow()),
        "ptr": [p.pos.x(), p.pos.y()],
        "visible": bool(p.visible),
        "qs": bool(qs.is_shown),
        "qs_action": qs.current_action,
        "overlay": bool(c.overlay.is_shown) if c.overlay else False,
        "scroll": _scroll[0],
        "scroll_height": _scroll[1],
        "viewport": _scroll[2],
    }


_scroll = [0, 0, 0]


def read_scroll() -> None:
    try:
        view = mw.web
        if view is None:
            return
        view.page().runJavaScript(
            "JSON.stringify([window.scrollY, document.documentElement.scrollHeight, window.innerHeight])",
            lambda result: _store_scroll(result),
        )
    except Exception:
        pass


def _store_scroll(result) -> None:
    try:
        import json

        values = json.loads(result)
        _scroll[:] = [int(values[0]), int(values[1]), int(values[2])]
    except Exception:
        pass


def inject_long_card() -> None:
    if not LONG_CARD or mw.state != "review":
        return
    mw.web.page().runJavaScript(
        "(() => { const q = document.getElementById('qa');"
        " if (q) { q.style.minHeight = '4000px'; } })()"
    )


def tick() -> None:
    try:
        inject_long_card()
        read_scroll()
        if mw.contanki.connected:
            print("E2E:", __import__("json").dumps(state()), flush=True)
    except Exception as exc:
        print("E2E_ERROR:", repr(exc), flush=True)
    QTimer.singleShot(150, tick)


QTimer.singleShot(800, tick)
