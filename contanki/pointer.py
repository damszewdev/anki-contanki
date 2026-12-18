"""Pointer, click, and scroll support that works on native Wayland.

Wayland does not let a client warp the system pointer or query global window
positions, so on Wayland we draw a small in-app cursor inside the active Anki
window. Clicks are dispatched to Qt widgets via QTest and to web content via
JavaScript at the matching viewport coordinates.
"""

from __future__ import annotations

from typing import Any

from aqt import mw
from aqt.qt import (
    QApplication,
    QColor,
    QLabel,
    QMenu,
    QPainter,
    QPen,
    QPixmap,
    QPoint,
    QPointF,
    QPolygonF,
    Qt,
    QWebEngineView,
    QWidget,
)
from aqt.utils import current_window
from PyQt6.QtTest import QTest


def is_wayland() -> bool:
    return QApplication.platformName().startswith("wayland")


_cursor_pixmap: QPixmap | None = None


def _get_cursor_pixmap() -> QPixmap:
    global _cursor_pixmap
    if _cursor_pixmap is None:
        pixmap = QPixmap(24, 24)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = QPolygonF(
            [
                QPointF(3, 2),
                QPointF(3, 19),
                QPointF(8, 14.5),
                QPointF(11.5, 22),
                QPointF(14.5, 20.5),
                QPointF(11, 13),
                QPointF(18, 13),
            ]
        )
        painter.setPen(QPen(QColor(0, 0, 0), 1.6))
        painter.setBrush(QColor(255, 255, 255))
        painter.drawPolygon(shape)
        painter.end()
        _cursor_pixmap = pixmap
    return _cursor_pixmap


_CLICK_JS = """
(function (x, y, button) {
    const el = document.elementFromPoint(x, y);
    if (!el) return false;
    const base = {
        bubbles: true, cancelable: true, clientX: x, clientY: y,
        button: button, buttons: button === 0 ? 1 : 2, view: window
    };
    try { el.dispatchEvent(new PointerEvent('pointerdown', base)); } catch (err) {}
    el.dispatchEvent(new MouseEvent('mousedown', base));
    if (button === 0) {
        if (typeof el.focus === 'function') {
            try { el.focus({preventScroll: true}); } catch (err) {}
        }
        el.dispatchEvent(new MouseEvent('mouseup', Object.assign({}, base, {buttons: 0})));
        if (typeof el.click === 'function') {
            el.click();
        } else {
            el.dispatchEvent(new MouseEvent('click', Object.assign({}, base, {buttons: 0})));
        }
    } else {
        el.dispatchEvent(new MouseEvent('mouseup', Object.assign({}, base, {buttons: 0})));
        el.dispatchEvent(new MouseEvent('contextmenu', base));
    }
    return true;
})(__X__, __Y__, __BUTTON__)
"""


class WaylandPointer:
    """Software pointer confined to the active Anki window."""

    def __init__(self) -> None:
        self.window: QWidget | None = None
        self.widget: QLabel | None = None
        self.pos = QPoint(0, 0)
        self.visible = False
        self.pressed: tuple[QWidget, QPoint, Qt.MouseButton, Qt.KeyboardModifier] | None = None

    def _active_window(self) -> QWidget:
        popup = QApplication.activePopupWidget()
        if popup is not None and popup.isVisible():
            return popup
        window = current_window()
        if window is not None:
            return window.window()
        active = QApplication.activeWindow()
        return active if active is not None else mw

    def _alive(self) -> bool:
        if self.widget is None or self.window is None:
            return False
        try:
            self.widget.isVisible()
            self.window.isVisible()
        except RuntimeError:
            self.widget = None
            self.window = None
            return False
        return True

    def _attach(self, window: QWidget) -> None:
        if self._alive() and self.window is window:
            return
        self.widget = None
        self.window = window
        self.pos = QPoint(max(0, window.width() // 2), max(0, window.height() // 2))
        self.visible = False
        self.pressed = None
        widget = QLabel(window)
        widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        widget.setPixmap(_get_cursor_pixmap())
        widget.setFixedSize(24, 24)
        widget.hide()
        self.widget = widget

    def _clamp(self, window: QWidget, pos: QPoint) -> QPoint:
        return QPoint(
            min(max(pos.x(), 0), max(0, window.width() - 1)),
            min(max(pos.y(), 0), max(0, window.height() - 1)),
        )

    def _show(self) -> None:
        if self.widget is None or self.window is None:
            return
        self.widget.move(self.pos)
        if not self.visible:
            self.visible = True
        self.widget.show()
        self.widget.raise_()

    def move(
        self, dx: float, dy: float, speed: float, accel: float, deadzone: float
    ) -> None:
        if abs(dx) + abs(dy) < deadzone:
            return
        window = self._active_window()
        self._attach(window)
        if self.widget is None:
            return
        ddx = ((abs(dx) * speed) ** (accel + 1)) * dx
        ddy = ((abs(dy) * speed) ** (accel + 1)) * dy
        self.pos = self._clamp(
            window,
            QPoint(
                round(self.pos.x() + ddx),
                round(self.pos.y() + ddy),
            ),
        )
        self._show()

    def hide(self) -> None:
        if not self._alive():
            return
        self.visible = False
        if self.widget is not None:
            self.widget.hide()

    def _target_at(
        self, window: QWidget, pos: QPoint
    ) -> tuple[str, Any, QPoint] | None:
        if isinstance(window, QMenu):
            action = window.actionAt(pos)
            if action is not None and action.isEnabled() and action.isVisible():
                return ("menu", action, window.actionGeometry(action).center())
            return None
        widget = window.childAt(pos)
        candidate = widget
        while candidate is not None and candidate is not window:
            if isinstance(candidate, QWebEngineView):
                local = candidate.mapFrom(window, pos)
                return ("web", candidate, local)
            candidate = candidate.parentWidget()
        if widget is None:
            return None
        return ("qt", widget, widget.mapFrom(window, pos))

    def click(
        self, button: Qt.MouseButton, mod: Qt.KeyboardModifier, release: bool = False
    ) -> None:
        window = self._active_window()
        if release:
            if self.pressed is not None:
                widget, local, pressed_button, pressed_mod = self.pressed
                self.pressed = None
                try:
                    QTest.mouseRelease(widget, pressed_button, pressed_mod, local)
                except RuntimeError:
                    pass
            return
        self._attach(window)
        if self.widget is None:
            return
        self._show()
        target = self._target_at(window, self.pos)
        if target is None:
            return
        kind, widget, local = target
        if kind == "menu":
            menu: QMenu = window
            QTest.mouseMove(menu, local)
            QTest.mouseClick(menu, button, mod, local)
            return
        if kind == "web":
            view: QWebEngineView = widget
            width = max(1, view.width())
            height = max(1, view.height())
            script = (
                _CLICK_JS.replace("__X__", f"{local.x() / width * 100:.4f} * window.innerWidth / 100")
                .replace("__Y__", f"{local.y() / height * 100:.4f} * window.innerHeight / 100")
                .replace("__BUTTON__", "0" if button == Qt.MouseButton.LeftButton else "2")
            )
            page = view.page()
            if page is not None:
                page.runJavaScript(script)
            return
        try:
            QTest.mouseMove(widget, local)
            QTest.mousePress(widget, button, mod, local)
            self.pressed = (widget, local, button, mod)
        except RuntimeError:
            pass

    def target_view(self) -> QWebEngineView | None:
        """Return the visible web view in the active window, if any."""
        window = self._active_window()
        if isinstance(window, QWebEngineView):
            return window
        views = [
            view
            for view in window.findChildren(QWebEngineView)
            if view.isVisible() and view.width() > 1 and view.height() > 1
        ]
        if not views:
            return None
        # Prefer a web view containing the virtual cursor, otherwise the largest one.
        if self.visible:
            for view in views:
                local = view.mapFrom(window, self.pos)
                if view.rect().contains(local):
                    return view
        return max(views, key=lambda view: view.width() * view.height())


_wayland_pointer: WaylandPointer | None = None


def wayland_pointer() -> WaylandPointer:
    global _wayland_pointer
    if _wayland_pointer is None:
        _wayland_pointer = WaylandPointer()
    return _wayland_pointer


def active_webview() -> QWebEngineView | None:
    if is_wayland():
        return wayland_pointer().target_view()
    window = current_window()
    if window is None:
        return mw.web
    window = window.window()
    if isinstance(window, QWebEngineView):
        return window
    views = [
        view
        for view in window.findChildren(QWebEngineView)
        if view.isVisible() and view.width() > 1 and view.height() > 1
    ]
    if not views:
        return mw.web if mw.web.isVisible() else None
    return max(views, key=lambda view: view.width() * view.height())
