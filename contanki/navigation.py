"""Spatial focus navigation for Anki web views, Qt dialogs and popups.

Stick / D-pad navigation moves a visible selection between interactive
elements without moving the system pointer. Pointer control remains available
as a fallback.
"""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any, Callable

from aqt import mw
from aqt.qt import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QColor,
    QComboBox,
    QKeySequenceEdit,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPainter,
    QPen,
    QPoint,
    QPointF,
    QRectF,
    QSizeF,
    QSlider,
    Qt,
    QTextEdit,
    QWebEngineView,
    QWidget,
)
from aqt.utils import current_window
from PyQt6.QtTest import QTest

_FOCUS_JS = r"""
(function () {
  const S = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role="button"],[role="link"],[role="menuitem"],[tabindex]:not([tabindex="-1"]),[onclick],[contenteditable="true"],.collapse';
  function vis(el) {
    try {
      if (!el.isConnected) return false;
      if (el.disabled) return false;
      if (el.getAttribute('aria-disabled') === 'true') return false;
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse' || parseFloat(cs.opacity) === 0) return false;
      const r = el.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) return false;
      if (r.bottom <= 0 || r.top >= window.innerHeight || r.right <= 0 || r.left >= window.innerWidth) return false;
      return true;
    } catch (e) { return false; }
  }
  if (!document.getElementById('contanki-focus-style')) {
    const style = document.createElement('style');
    style.id = 'contanki-focus-style';
    style.textContent = '.contanki-focused{outline:3px solid #ffb300 !important;outline-offset:2px !important;box-shadow:0 0 0 4px rgba(255,179,0,.3) !important;border-radius:4px !important;}';
    (document.head || document.documentElement).appendChild(style);
  }
  let st = window.__contankiFocus;
  if (!st) {
    st = window.__contankiFocus = {cur: null, candidates: []};
  }
  const all = Array.from(document.querySelectorAll(S)).filter(vis);
  const set = new Set(all);
  const nodes = all.filter(function (el) {
    const inner = el.querySelectorAll(S);
    for (let i = 0; i < inner.length; i++) {
      if (set.has(inner[i]) && vis(inner[i])) return false;
    }
    return true;
  });
  st.candidates = nodes;
  let selected = -1;
  if (st.cur) {
    selected = nodes.indexOf(st.cur);
    if (selected < 0) {
      try { st.cur.classList.remove('contanki-focused'); } catch (e) {}
      st.cur = null;
    }
  }
  const items = nodes.map(function (el, i) {
    const r = el.getBoundingClientRect();
    const text = (el.innerText || el.value || el.getAttribute('aria-label') || el.title || el.id || el.tagName || '').replace(/\s+/g, ' ').trim().slice(0, 48);
    const cls = typeof el.className === 'string' ? el.className : '';
    return {i: i, x: r.left, y: r.top, w: r.width, h: r.height, t: text, id: el.id || '', cls: cls};
  });
  return JSON.stringify({iw: window.innerWidth, ih: window.innerHeight, selected: selected, items: items});
})()
"""

_SELECT_JS = r"""
(function (index) {
  const st = window.__contankiFocus;
  if (!st || !st.candidates || !st.candidates[index]) return false;
  if (st.cur) { try { st.cur.classList.remove('contanki-focused'); } catch (e) {} }
  st.cur = st.candidates[index];
  st.cur.classList.add('contanki-focused');
  try { st.cur.focus({preventScroll: true}); } catch (e) {}
  try { st.cur.scrollIntoView({block: 'nearest', inline: 'nearest'}); } catch (e) {}
  return true;
})(__INDEX__)
"""

_ACTIVATE_JS = r"""
(function () {
  const st = window.__contankiFocus;
  let el = st && st.cur;
  if (!el || !el.isConnected) {
    el = document.activeElement;
    if (!el || el === document.body || el === document.documentElement) return false;
  }
  try { el.click(); return true; } catch (e) {
    try { el.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, view: window})); return true; } catch (e2) { return false; }
  }
})()
"""

_CLEAR_JS = r"""
(function () {
  const st = window.__contankiFocus;
  if (st) {
    if (st.cur) { try { st.cur.classList.remove('contanki-focused'); } catch (e) {} }
    st.cur = null;
  }
  return true;
})()
"""


def _is_visible(widget: QWidget) -> bool:
    try:
        return widget.isVisible() and widget.isEnabled() and widget.width() > 1 and widget.height() > 1
    except RuntimeError:
        return False


def _widget_label(widget: QWidget) -> str:
    for attr in ("text", "currentText", "placeholderText", "title", "toolTip"):
        try:
            value = getattr(widget, attr)
            if callable(value):
                value = value()
            if isinstance(value, str) and value.strip():
                return value.replace("&", "").strip()[:48]
        except Exception:
            pass
    if widget.objectName():
        return widget.objectName()
    return type(widget).__name__


def _widget_focusable(widget: QWidget, window: QWidget) -> bool:
    if widget is window or not _is_visible(widget):
        return False
    if widget.window() is not window:
        return False
    if getattr(widget, "_contanki_ignore", False) or widget.objectName().startswith("contanki-"):
        return False
    if widget.focusPolicy() == Qt.FocusPolicy.NoFocus:
        return False
    if isinstance(widget, (QAbstractSpinBox, QComboBox)) and isinstance(
        widget.parentWidget(), QWidget
    ):
        pass
    parent = widget.parentWidget()
    if isinstance(parent, QComboBox) or isinstance(parent, QAbstractSpinBox):
        return False
    if parent is not None and parent.objectName() == "qt_scrollarea_viewport":
        pass
    if isinstance(widget, QLineEdit) and isinstance(parent, (QComboBox, QAbstractSpinBox)):
        return False
    if isinstance(widget, QWebEngineView):
        return False
    ancestor = widget.parentWidget()
    while ancestor is not None and ancestor is not window:
        if isinstance(ancestor, QWebEngineView):
            return False
        ancestor = ancestor.parentWidget()
    interactive = (
        QAbstractButton,
        QComboBox,
        QAbstractSpinBox,
        QLineEdit,
        QTextEdit,
        QPlainTextEdit,
        QAbstractItemView,
        QSlider,
        QKeySequenceEdit,
    )
    return isinstance(widget, interactive)


class FocusRing(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._contanki_ignore = True
        self.setObjectName("contanki-focus-ring")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._rect = QRectF()

    def show_rect(self, rect: QRectF) -> None:
        self._rect = rect
        margin = 4
        self.setGeometry(
            int(rect.left()) - margin,
            int(rect.top()) - margin,
            int(rect.width()) + margin * 2,
            int(rect.height()) + margin * 2,
        )
        self.raise_()
        self.show()
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#ffb300"), 3)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 6, 6)
        painter.end()


class FocusNavigator:
    def __init__(self) -> None:
        self.busy = False
        self.seq = 0
        self.selected_kind: str | None = None
        self.selected_view: QWebEngineView | None = None
        self.selected_widget: QWidget | None = None
        self.selected_popup: QWidget | None = None
        self.popup_index: int | None = None
        self._ring: FocusRing | None = None
        self._ring_window: QWidget | None = None
        self._ring_rect = QRectF()
        self._last_web_selected: tuple[QWebEngineView, int] | None = None

    # ------------------------------------------------------------------ helpers
    def _popup(self) -> QWidget | None:
        try:
            popup = QApplication.activePopupWidget()
            if popup is not None and popup.isVisible():
                return popup
        except Exception:
            pass
        return None

    def _window(self) -> QWidget | None:
        window = current_window()
        if window is not None:
            return window.window()
        active = QApplication.activeWindow()
        if active is not None:
            return active.window()
        return mw

    def _views(self, window: QWidget) -> list[QWebEngineView]:
        views = []
        for view in window.findChildren(QWebEngineView):
            if type(view).__name__ == "Contanki" or view.objectName() == "Contanki":
                continue
            if view.isVisible() and view.width() > 20 and view.height() > 20:
                views.append(view)
        return views

    def _primary_view(self, window: QWidget) -> QWebEngineView | None:
        views = self._views(window)
        if not views:
            return None
        return max(views, key=lambda view: view.width() * view.height())

    def _ring_for(self, window: QWidget) -> FocusRing | None:
        try:
            if (
                self._ring is not None
                and self._ring_window is window
                and self._ring.isVisible()
            ):
                return self._ring
        except RuntimeError:
            self._ring = None
            self._ring_window = None
        self._ring = None
        self._ring_window = window
        try:
            ring = FocusRing(window)
            self._ring = ring
            return ring
        except RuntimeError:
            return None

    def _show_ring(self, window: QWidget, rect: QRectF) -> None:
        ring = self._ring_for(window)
        if ring is not None:
            ring.show_rect(rect)
            self._ring_rect = rect

    def _hide_ring(self) -> None:
        if self._ring is not None:
            try:
                self._ring.hide()
            except RuntimeError:
                pass

    def _clear_web_selection(self, except_view: QWebEngineView | None = None) -> None:
        window = self._window()
        for view in self._views(window or mw):
            if view is except_view:
                continue
            try:
                view.page().runJavaScript(_CLEAR_JS)
            except RuntimeError:
                pass

    def clear_selection(self) -> None:
        for view in self._views(self._window() or mw):
            try:
                view.page().runJavaScript(_CLEAR_JS)
            except RuntimeError:
                pass
        self.selected_kind = None
        self.selected_view = None
        self.selected_widget = None
        self.selected_popup = None
        self.popup_index = None
        self._last_web_selected = None
        self._hide_ring()

    # -------------------------------------------------------------- popup logic
    def _menu_actions(self, menu: QMenu) -> list[Any]:
        return [
            action
            for action in menu.actions()
            if action.isVisible() and action.isEnabled() and not action.isSeparator()
        ]

    def _popup_items(self, popup: QWidget) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if isinstance(popup, QMenu):
            for action in self._menu_actions(popup):
                rect = popup.actionGeometry(action)
                items.append(
                    {
                        "kind": "menu",
                        "action": action,
                        "rect": QRectF(rect),
                        "label": action.text().replace("&", ""),
                        "selected": popup.activeAction() is action,
                    }
                )
            return items
        view = popup.findChild(QAbstractItemView)
        if view is not None and view.model() is not None:
            model = view.model()
            current = view.currentIndex()
            for row in range(model.rowCount(view.rootIndex())):
                index = model.index(row, 0, view.rootIndex())
                rect = view.visualRect(index)
                if rect.isEmpty():
                    continue
                top_left = view.viewport().mapTo(popup, rect.topLeft())
                items.append(
                    {
                        "kind": "combo_row",
                        "view": view,
                        "index": index,
                        "rect": QRectF(
                            QPointF(top_left.x(), top_left.y()),
                            QSizeF(rect.width(), rect.height()),
                        ),
                        "label": str(model.data(index) or ""),
                        "selected": current.isValid() and current.row() == row,
                    }
                )
            return items
        return items

    def _select_popup_item(self, popup: QWidget, item: dict[str, Any]) -> None:
        if item["kind"] == "menu":
            popup.setActiveAction(item["action"])
        elif item["kind"] == "combo_row":
            view: QAbstractItemView = item["view"]
            view.setCurrentIndex(item["index"])
            view.scrollTo(item["index"])
        self._show_ring(popup, item["rect"])

    def _move_popup(self, popup: QWidget, direction: str) -> None:
        items = self._popup_items(popup)
        if not items:
            return
        current = next((i for i, item in enumerate(items) if item["selected"]), None)
        delta = -1 if direction in ("prev", "left", "up") else 1
        if current is None:
            index = 0 if delta > 0 else len(items) - 1
        else:
            index = (current + delta) % len(items)
        self._select_popup_item(popup, items[index])
        self.selected_kind = "popup"
        self.selected_popup = popup
        self.popup_index = index

    def _activate_popup(self, popup: QWidget) -> bool:
        items = self._popup_items(popup)
        item = None
        if self.popup_index is not None and 0 <= self.popup_index < len(items):
            item = items[self.popup_index]
        if item is None:
            item = next((i for i in items if i["selected"]), None)
        if item is None:
            return False
        if item["kind"] == "menu":
            action = item["action"]
            if action.menu() is not None:
                popup.setActiveAction(action)
                action.menu().popup(popup.mapToGlobal(popup.actionGeometry(action).bottomLeft()))
                return True
            action.trigger()
            popup.close()
            return True
        if item["kind"] == "combo_row":
            view: QAbstractItemView = item["view"]
            rect = view.visualRect(item["index"])
            QTest.mouseClick(
                view.viewport(),
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                rect.center(),
            )
            return True
        return False

    def _activate_widget(self, widget: QWidget) -> bool:
        if widget is None:
            return False
        try:
            if isinstance(widget, QComboBox):
                widget.showPopup()
                self.selected_popup = QApplication.activePopupWidget()
                self.popup_index = None
                return True
            if isinstance(widget, QAbstractSpinBox):
                widget.setFocus(Qt.FocusReason.OtherFocusReason)
                return True
            if isinstance(widget, QAbstractButton):
                QTest.keyClick(widget, Qt.Key.Key_Space)
                return True
            if isinstance(widget, QAbstractItemView):
                index = widget.currentIndex()
                if index.isValid():
                    rect = widget.visualRect(index)
                    QTest.mouseClick(
                        widget.viewport(),
                        Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.NoModifier,
                        rect.center(),
                    )
                    return True
                return False
            if isinstance(widget, QLineEdit):
                widget.setFocus(Qt.FocusReason.OtherFocusReason)
                widget.selectAll()
                return True
            widget.setFocus(Qt.FocusReason.OtherFocusReason)
            return False
        except RuntimeError:
            return False

    # ------------------------------------------------------------- move logic
    def move(self, direction: str) -> None:
        popup = self._popup()
        if popup is not None:
            self._move_popup(popup, direction)
            return
        if self.selected_kind == "popup":
            self.selected_kind = "qt" if self.selected_widget is not None else None
        window = self._window()
        if window is None:
            return
        if self.busy:
            return
        views = self._views(window)
        if not views and not self._qt_widgets(window):
            return
        primary_view = self._primary_view(window)
        self.busy = True
        seq = self.seq + 1
        self.seq = seq
        entries: list[dict[str, Any]] = []
        entries.extend(self._qt_candidates(window))
        pending = [len(views)]
        if not pending[0]:
            self.busy = False
            self._finish_move(window, entries, direction)
            return

        def on_web(data: Any, view: QWebEngineView, seq: int = seq) -> None:
            if seq != self.seq:
                return
            try:
                if isinstance(data, str) and data:
                    payload = json.loads(data)
                    iw = max(1, int(payload.get("iw", 1)))
                    ih = max(1, int(payload.get("ih", 1)))
                    origin = view.mapTo(window, QPoint(0, 0))
                    w, h = view.width(), view.height()
                    primary = view is primary_view
                    area = view.width() * view.height()
                    for item in payload.get("items", []):
                        rect = QRectF(
                            origin.x() + float(item["x"]) * w / iw,
                            origin.y() + float(item["y"]) * h / ih,
                            float(item["w"]) * w / iw,
                            float(item["h"]) * h / ih,
                        )
                        entries.append(
                            {
                                "kind": "web",
                                "view": view,
                                "index": int(item["i"]),
                                "rect": rect,
                                "label": item.get("t", ""),
                                "id": item.get("id", ""),
                                "classes": item.get("cls", ""),
                                "selected": int(payload.get("selected", -1))
                                == int(item["i"]),
                                "primary": primary,
                                "area": area,
                            }
                        )
            except Exception:
                pass
            pending[0] -= 1
            if pending[0] <= 0 and seq == self.seq:
                self.busy = False
                self._finish_move(window, entries, direction)

        for view in views:
            try:
                view.page().runJavaScript(
                    _FOCUS_JS, lambda data, view=view: on_web(data, view)
                )
            except RuntimeError:
                pending[0] -= 1
        if pending[0] <= 0:
            self.busy = False
            self._finish_move(window, entries, direction)

    def _qt_widgets(self, window: QWidget) -> list[QWidget]:
        widgets = []
        for widget in window.findChildren(QWidget):
            if _widget_focusable(widget, window):
                if isinstance(widget, QLineEdit) and isinstance(
                    widget.parentWidget(), (QComboBox, QAbstractSpinBox)
                ):
                    continue
                widgets.append(widget)
        return widgets

    def _rect_of_widget(self, window: QWidget, widget: QWidget) -> QRectF:
        pos = widget.mapTo(window, QPoint(0, 0))
        return QRectF(pos.x(), pos.y(), widget.width(), widget.height())

    def _qt_candidates(self, window: QWidget) -> list[dict[str, Any]]:
        entries = []
        focus = QApplication.focusWidget()
        for widget in self._qt_widgets(window):
            rect = self._rect_of_widget(window, widget)
            selected = False
            if self.selected_kind == "qt" and self.selected_widget is widget:
                selected = True
            elif focus is widget and self.selected_kind in (None, "qt"):
                selected = True
            entries.append(
                {
                    "kind": "qt",
                    "widget": widget,
                    "rect": rect,
                    "label": _widget_label(widget),
                    "selected": selected,
                }
            )
        return entries

    @staticmethod
    def _center(rect: QRectF) -> tuple[float, float]:
        return rect.center().x(), rect.center().y()

    def _reading_order(self, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(
            entries,
            key=lambda e: (
                round(e["rect"].top() / 12),
                e["rect"].left(),
            ),
        )

    def _pick(
        self,
        window: QWidget,
        entries: list[dict[str, Any]],
        direction: str,
    ) -> dict[str, Any] | None:
        if not entries:
            return None
        selected = next((e for e in entries if e.get("selected")), None)
        if selected is None:
            ordered = self._reading_order(entries)
            special = [
                e
                for e in ordered
                if e.get("id") in ("ansbut", "defease")
                or "answer-btn" in str(e.get("classes", ""))
            ]
            if special:
                return special[0]
            web = [e for e in ordered if e.get("kind") == "web"]
            if web:
                max_area = max(e.get("area", 0) for e in web)
                pool = [e for e in web if e.get("area", 0) == max_area]
            else:
                pool = ordered
            if direction in ("next", "down", "right"):
                return pool[0]
            if direction in ("prev", "up", "left"):
                return pool[-1]
            return pool[0]
        if direction == "next":
            ordered = self._reading_order(entries)
            index = ordered.index(selected)
            return ordered[(index + 1) % len(ordered)]
        if direction == "prev":
            ordered = self._reading_order(entries)
            index = ordered.index(selected)
            return ordered[(index - 1) % len(ordered)]
        cx, cy = self._center(selected["rect"])
        best = None
        best_score = None
        for entry in entries:
            if entry is selected:
                continue
            ex, ey = self._center(entry["rect"])
            dx, dy = ex - cx, ey - cy
            if direction == "right":
                primary, secondary = dx, abs(dy)
            elif direction == "left":
                primary, secondary = -dx, abs(dy)
            elif direction == "down":
                primary, secondary = dy, abs(dx)
            else:
                primary, secondary = -dy, abs(dx)
            if primary <= 3:
                continue
            if primary < secondary * 0.15:
                continue
            score = primary + secondary * 2.5
            if best_score is None or score < best_score:
                best_score = score
                best = entry
        if best is not None:
            return best
        # No element strictly in that direction: keep current.
        return selected

    def _finish_move(
        self,
        window: QWidget,
        entries: list[dict[str, Any]],
        direction: str,
    ) -> None:
        target = self._pick(window, entries, direction)
        if target is None:
            return
        if target["kind"] == "web":
            view: QWebEngineView = target["view"]
            if self.selected_kind != "web" or self.selected_view is not view:
                self._clear_web_selection(except_view=view)
            self._hide_ring()
            self.selected_kind = "web"
            self.selected_view = view
            self.selected_widget = None
            self.selected_popup = None
            self._last_web_selected = (view, target["index"])
            try:
                view.page().runJavaScript(
                    _SELECT_JS.replace("__INDEX__", str(target["index"]))
                )
                view.setFocus(Qt.FocusReason.OtherFocusReason)
            except RuntimeError:
                pass
        elif target["kind"] == "qt":
            widget: QWidget = target["widget"]
            self._clear_web_selection()
            self.selected_kind = "qt"
            self.selected_view = None
            self.selected_widget = widget
            self.selected_popup = None
            self._last_web_selected = None
            widget.setFocus(Qt.FocusReason.OtherFocusReason)
            self._show_ring(window, self._rect_of_widget(window, widget))

    # ---------------------------------------------------------------- activate
    def activate(self, on_failed: Callable[[], None] | None = None) -> bool:
        popup = self._popup()
        if popup is not None:
            return self._activate_popup(popup)
        if self.selected_kind == "popup":
            self.selected_kind = None
        if self.selected_kind == "web" and self.selected_view is not None:
            view = self.selected_view

            def callback(result: Any) -> None:
                if result:
                    return
                if self.selected_view is view:
                    self.selected_kind = None
                    self.selected_view = None
                if on_failed is not None:
                    on_failed()

            try:
                view.page().runJavaScript(_ACTIVATE_JS, callback)
                return True
            except RuntimeError:
                return False
        if self.selected_kind == "qt" and self.selected_widget is not None:
            try:
                return self._activate_widget(self.selected_widget)
            except RuntimeError:
                return False
        return False


_navigator: FocusNavigator | None = None


def navigator() -> FocusNavigator:
    global _navigator
    if _navigator is None:
        _navigator = FocusNavigator()
    return _navigator
