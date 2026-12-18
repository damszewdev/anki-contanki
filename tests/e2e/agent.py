"""In-Anki monitor agent used by the Wayland end-to-end tests.

Loaded through CONTANKI_TEST_SCRIPT when DEBUG=1 is set.
"""

import os

from aqt.qt import QPoint, QTimer, QWebEngineView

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
        "focus": [entry for entry in _focus.values() if entry],
        "deck_target": _deck_target,
    }


_scroll = [0, 0, 0]
_focus: dict[str, dict | None] = {}
_deck_target: list[int] | None = None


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


def read_deck_target() -> None:
    try:
        view = mw.web
        if view is None:
            return
        js = (
            "(() => { const a = document.querySelector('.deck a');"
            " if (!a) return null;"
            " const r = a.getBoundingClientRect();"
            " return JSON.stringify([r.x + r.width / 2, r.y + r.height / 2,"
            " window.innerWidth, window.innerHeight]); })()"
        )
        view.page().runJavaScript(js, lambda result: _store_deck_target(result, view))
    except Exception:
        pass


def _store_deck_target(result, view) -> None:
    global _deck_target
    try:
        import json

        values = json.loads(result) if result else None
        if not values:
            _deck_target = None
            return
        cx, cy, inner_w, inner_h = values
        local_x = int(cx * view.width() / max(1, inner_w))
        local_y = int(cy * view.height() / max(1, inner_h))
        point = view.mapTo(view.window(), QPoint(local_x, local_y))
        _deck_target = [point.x(), point.y()]
    except Exception:
        _deck_target = None


def read_focus() -> None:
    try:
        for view in mw.findChildren(QWebEngineView):
            if not view.isVisible() or type(view).__name__ == "Contanki":
                continue
            view.page().runJavaScript(
                "(() => { const e = document.querySelector('.contanki-focused');"
                " if (!e) return null; return JSON.stringify({t: (e.innerText || e.value || e.title || e.id || e.tagName || '').replace(/\\s+/g, ' ').trim().slice(0, 48), id: e.id || ''}); })()",
                lambda result, name=type(view).__name__: _store_focus(name, result),
            )
    except Exception:
        pass


def _store_focus(name, result) -> None:
    try:
        import json

        _focus[name] = json.loads(result) if result else None
    except Exception:
        _focus[name] = None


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
        read_focus()
        if mw.state == "deckBrowser":
            read_deck_target()
        if mw.contanki.connected:
            print("E2E:", __import__("json").dumps(state()), flush=True)
    except Exception as exc:
        print("E2E_ERROR:", repr(exc), flush=True)
    QTimer.singleShot(150, tick)


QTimer.singleShot(800, tick)
