"""Graphical Xbox-style gamepad diagram used in the configuration dialog.

The widget draws a controller silhouette with clickable slots for the standard
buttons. It is used both as a visual overview of button bindings and as a
drop target when mapping inputs of generic controllers.
"""

from __future__ import annotations

from dataclasses import dataclass

from aqt.qt import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPointF,
    QRectF,
    QSizePolicy,
    Qt,
    QWidget,
    pyqtSignal,
)
from aqt.theme import theme_manager

from .controller import Controller

DESIGN_W = 760
DESIGN_H = 420


@dataclass(frozen=True)
class Slot:
    id: str
    shape: str
    x: float
    y: float
    w: float
    h: float
    short: str
    mapping: bool = True
    color: str = ""

    @property
    def rect(self) -> QRectF:
        return QRectF(self.x, self.y, self.w, self.h)

    @property
    def center(self) -> QPointF:
        return QPointF(self.x + self.w / 2, self.y + self.h / 2)


SLOTS: list[Slot] = [
    Slot("Left Trigger", "rect", 232, 18, 126, 34, "LT"),
    Slot("Right Trigger", "rect", 402, 18, 126, 34, "RT"),
    Slot("Left Shoulder", "rect", 232, 56, 126, 28, "LB"),
    Slot("Right Shoulder", "rect", 402, 56, 126, 28, "RB"),
    Slot("Left Stick", "circle", 198, 126, 64, 64, "L", mapping=False),
    Slot("D-Pad Up", "dpad", 143, 231, 34, 44, "▲"),
    Slot("D-Pad Down", "dpad", 143, 275, 34, 44, "▼"),
    Slot("D-Pad Left", "dpad", 116, 258, 44, 34, "◀"),
    Slot("D-Pad Right", "dpad", 160, 258, 44, 34, "▶"),
    Slot("Back", "rect", 300, 166, 64, 26, "View"),
    Slot("Home", "circle", 362, 120, 38, 38, "Home"),
    Slot("Start", "rect", 400, 166, 64, 26, "Menu"),
    Slot("Y", "circle", 552, 104, 36, 36, "Y", color="#fbc02d"),
    Slot("X", "circle", 514, 142, 36, 36, "X", color="#1e88e5"),
    Slot("B", "circle", 590, 142, 36, 36, "B", color="#e53935"),
    Slot("A", "circle", 552, 180, 36, 36, "A", color="#43a047"),
    Slot("Right Stick", "circle", 548, 252, 64, 64, "R", mapping=False),
    Slot("Left Stick Click", "rect", 248, 198, 52, 22, "L3"),
    Slot("Right Stick Click", "rect", 548, 324, 64, 22, "R3"),
]

SLOT_BY_ID: dict[str, Slot] = {slot.id: slot for slot in SLOTS}
MAPPING_SLOTS: list[str] = [slot.id for slot in SLOTS if slot.mapping]
DPAD_SLOTS = {"D-Pad Up", "D-Pad Down", "D-Pad Left", "D-Pad Right"}

SLOT_ALIASES: dict[str, tuple[str, ...]] = {
    "A": ("A", "Cross"),
    "B": ("B", "Circle"),
    "X": ("X", "Square"),
    "Y": ("Y", "Triangle"),
    "Left Shoulder": ("Left Shoulder", "L1", "L"),
    "Right Shoulder": ("Right Shoulder", "R1", "R"),
    "Left Trigger": ("Left Trigger", "L2", "ZL"),
    "Right Trigger": ("Right Trigger", "R2", "ZR"),
    "Back": ("Back", "View", "Select", "Minus", "Share", "Capture"),
    "Start": ("Start", "Menu", "Options", "Plus"),
    "Home": ("Home", "Xbox", "PS", "Steam"),
    "Left Stick": ("Left Stick",),
    "Right Stick": ("Right Stick",),
    "Left Stick Click": ("Left Stick Click", "Stick Click", "Click Left Stick"),
    "Right Stick Click": ("Right Stick Click", "Click Right Stick"),
    "D-Pad Up": ("D-Pad Up", "Up", "Up Arrow", "Left D-Pad Up"),
    "D-Pad Down": ("D-Pad Down", "Down", "Down Arrow", "Left D-Pad Down"),
    "D-Pad Left": ("D-Pad Left", "Left", "Left Arrow", "Left D-Pad Left"),
    "D-Pad Right": ("D-Pad Right", "Right", "Right Arrow", "Left D-Pad Right"),
}

SLOT_DEFAULT_ACTION: dict[str, str] = {
    "A": "Enter",
    "B": "Back",
    "X": "",
    "Y": "",
    "Left Shoulder": "Undo",
    "Right Shoulder": "Redo",
    "Left Trigger": "Scroll Up",
    "Right Trigger": "Toggle Quick Select",
    "Back": "Scroll Down",
    "Start": "Options",
    "Home": "Sync",
    "Left Stick Click": "Select",
    "Right Stick Click": "Click",
    "D-Pad Up": "Focus Up",
    "D-Pad Down": "Focus Down",
    "D-Pad Left": "Focus Left",
    "D-Pad Right": "Focus Right",
}

_REVERSE_ALIASES: dict[str, str] = {}
for _slot, _names in SLOT_ALIASES.items():
    for _name in _names:
        _REVERSE_ALIASES.setdefault(_name, _slot)


def canonical_slot(name: str) -> str | None:
    return _REVERSE_ALIASES.get(name)


def input_label(input_index: int) -> str:
    """Short physical input label: B11 for buttons, A0- / A0+ for axes."""
    if input_index < 100:
        return f"B{input_index}"
    key = input_index - 100
    return f"A{key // 2}{'+' if key % 2 else '-'}"


def input_name_at(controller: Controller, input_index: int) -> str:
    if input_index < 100:
        return controller.buttons.get(input_index, "")
    key = input_index - 100
    return controller.axis_buttons.get(key, "")


def set_input_name(controller: Controller, input_index: int, name: str) -> None:
    if input_index < 100:
        if name:
            controller.buttons[input_index] = name
        elif input_index in controller.buttons:
            del controller.buttons[input_index]
    else:
        key = input_index - 100
        if name:
            controller.axis_buttons[key] = name
        elif key in controller.axis_buttons:
            del controller.axis_buttons[key]


def find_input_for_slot(controller: Controller, slot_id: str) -> int | None:
    for idx, name in controller.buttons.items():
        if canonical_slot(name) == slot_id:
            return idx
    if slot_id in DPAD_SLOTS:
        for key, name in controller.axis_buttons.items():
            if canonical_slot(name) == slot_id:
                return 100 + key
    return None


def default_name_for_input(controller: Controller, input_index: int) -> str:
    if input_index < 100:
        return f"Button {input_index}"
    key = input_index - 100
    axis = key // 2
    sign = "+" if key % 2 else "-"
    return f"Axis {axis} {sign}"


class GamepadDiagram(QWidget):
    """Clickable drawing of a gamepad with standard button slots."""

    slotClicked = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(560, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(340)
        self.setMouseTracking(True)
        self.slot_info: dict[str, dict] = {}
        self.learning_slot: str | None = None
        self._scale = 1.0
        self._ox = 0.0
        self._oy = 0.0
        self._hover: str | None = None

    def set_slot_info(
        self, info: dict[str, dict], learning_slot: str | None = None
    ) -> None:
        self.slot_info = info
        self.learning_slot = learning_slot
        self.update()

    def _fit(self) -> None:
        w, h = self.width(), self.height()
        self._scale = min(w / DESIGN_W, h / DESIGN_H)
        self._ox = (w - DESIGN_W * self._scale) / 2
        self._oy = (h - DESIGN_H * self._scale) / 2

    def _to_design(self, pos: QPointF) -> QPointF:
        self._fit()
        return QPointF(
            (pos.x() - self._ox) / self._scale,
            (pos.y() - self._oy) / self._scale,
        )

    def slot_at(self, pos: QPointF) -> str | None:
        p = self._to_design(pos)
        matches: list[tuple[float, str]] = []
        for slot in SLOTS:
            c = slot.center
            distance = (p.x() - c.x()) ** 2 + (p.y() - c.y()) ** 2
            if slot.shape == "circle":
                r = max(slot.w, slot.h) / 2 + 4
                if distance <= r * r:
                    matches.append((distance, slot.id))
            elif slot.rect.adjusted(-3, -3, 3, 3).contains(p):
                matches.append((distance, slot.id))
        if not matches:
            return None
        matches.sort(key=lambda item: item[0])
        return matches[0][1]

    def mousePressEvent(self, event) -> None:
        slot = self.slot_at(event.position())
        if slot is not None:
            self.slotClicked.emit(slot)

    def mouseMoveEvent(self, event) -> None:
        slot = self.slot_at(event.position())
        if slot != self._hover:
            self._hover = slot
            if slot is None:
                self.setToolTip("")
            else:
                info = self.slot_info.get(slot, {})
                self.setToolTip(str(info.get("tooltip") or slot))
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover = None
        self.update()

    def _colors(self) -> dict[str, QColor]:
        if theme_manager.night_mode:
            return {
                "body_top": QColor("#343941"),
                "body_bottom": QColor("#24282e"),
                "body_edge": QColor("#88919c"),
                "slot": QColor("#3d434c"),
                "slot_empty": QColor("#30353c"),
                "text": QColor("#f2f4f6"),
                "muted": QColor("#89919c"),
                "accent": QColor("#ffb300"),
                "custom": QColor("#6cb6ff"),
                "learning": QColor("#ff8a3d"),
                "pressed": QColor("#66bb6a"),
            }
        return {
            "body_top": QColor("#ffffff"),
            "body_bottom": QColor("#e8ecf1"),
            "body_edge": QColor("#8c96a3"),
            "slot": QColor("#ffffff"),
            "slot_empty": QColor("#eef1f5"),
            "text": QColor("#1f2328"),
            "muted": QColor("#808892"),
            "accent": QColor("#d98e00"),
            "custom": QColor("#0969da"),
            "learning": QColor("#d9480f"),
            "pressed": QColor("#2e7d32"),
        }

    def _slot_palette(
        self, slot: Slot, state: str, colors: dict[str, QColor]
    ) -> tuple[QColor, QColor, QColor]:
        if state == "empty":
            return colors["slot_empty"], colors["body_edge"], colors["muted"]
        if state == "learning":
            return colors["slot"], colors["learning"], colors["text"]
        if state == "selected":
            return colors["slot"], colors["accent"], colors["text"]
        if state == "custom":
            return colors["slot"], colors["custom"], colors["text"]
        if state == "pressed":
            return colors["slot"], colors["pressed"], colors["text"]
        return colors["slot"], colors["body_edge"], colors["text"]

    def _draw_text(
        self,
        painter: QPainter,
        rect: QRectF,
        title: str,
        subtitle: str,
        color: QColor,
        sub_color: QColor,
        small: bool = False,
    ) -> None:
        font = QFont()
        font.setBold(True)
        if len(title) <= 2:
            font.setPixelSize(19 if not small else 14)
        elif len(title) <= 4:
            font.setPixelSize(12 if not small else 10)
        else:
            font.setPixelSize(10 if not small else 9)
        painter.setFont(font)
        painter.setPen(color)
        if subtitle:
            title_rect = QRectF(
                rect.x() + 1, rect.y() + 1, rect.width() - 2, rect.height() * 0.55
            )
            sub_rect = QRectF(
                rect.x() + 1,
                rect.y() + rect.height() * 0.52,
                rect.width() - 2,
                rect.height() * 0.45,
            )
            painter.drawText(title_rect, Qt.AlignmentFlag.AlignCenter, title)
            sub_font = QFont()
            sub_font.setPixelSize(9)
            painter.setFont(sub_font)
            painter.setPen(sub_color)
            metrics = painter.fontMetrics()
            text = metrics.elidedText(
                subtitle, Qt.TextElideMode.ElideRight, int(sub_rect.width())
            )
            painter.drawText(sub_rect, Qt.AlignmentFlag.AlignCenter, text)
        else:
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, title)

    def paintEvent(self, event) -> None:
        self._fit()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self._ox, self._oy)
        painter.scale(self._scale, self._scale)
        colors = self._colors()

        # Controller body silhouette (Xbox-style grips).
        body = QPainterPath()
        body.moveTo(380, 76)
        body.cubicTo(460, 76, 535, 80, 590, 90)
        body.cubicTo(665, 102, 716, 146, 716, 218)
        body.cubicTo(716, 282, 690, 352, 628, 394)
        body.cubicTo(584, 424, 536, 408, 506, 362)
        body.cubicTo(486, 331, 468, 312, 438, 306)
        body.lineTo(322, 306)
        body.cubicTo(292, 312, 274, 331, 254, 362)
        body.cubicTo(224, 408, 176, 424, 132, 394)
        body.cubicTo(70, 352, 44, 282, 44, 218)
        body.cubicTo(44, 146, 95, 102, 170, 90)
        body.cubicTo(225, 80, 300, 76, 380, 76)
        body.closeSubpath()

        gradient = QLinearGradient(0, 70, 0, 410)
        gradient.setColorAt(0.0, colors["body_top"])
        gradient.setColorAt(1.0, colors["body_bottom"])
        painter.setPen(QPen(colors["body_edge"], 2.4))
        painter.setBrush(gradient)
        painter.drawPath(body)

        # Draw stick wells.
        for slot_id in ("Left Stick", "Right Stick"):
            slot = SLOT_BY_ID[slot_id]
            c = slot.center
            painter.setPen(QPen(colors["body_edge"], 1.6))
            painter.setBrush(colors["slot_empty"])
            painter.drawEllipse(c, 35, 35)
            painter.setBrush(colors["slot"])
            painter.drawEllipse(c, 23, 23)

        # D-pad cross backing.
        cross = QPainterPath()
        cross.addRoundedRect(QRectF(143, 226, 34, 98), 8, 8)
        cross.addRoundedRect(QRectF(111, 258, 98, 34), 8, 38)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(colors["slot_empty"])
        painter.drawPath(cross)

        # D-pad arms highlight + arrow triangles.
        dpad_info = {
            sid: self.slot_info.get(sid, {}) for sid in DPAD_SLOTS
        }
        dpad_arrow = {
            "D-Pad Up": QPointF(0, -1),
            "D-Pad Down": QPointF(0, 1),
            "D-Pad Left": QPointF(-1, 0),
            "D-Pad Right": QPointF(1, 0),
        }
        for slot in SLOTS:
            if slot.shape != "dpad":
                continue
            info = dpad_info[slot.id]
            state = info.get("state", "empty")
            fill, edge, text_color = self._slot_palette(slot, state, colors)
            hover = self._hover == slot.id
            if hover and state == "empty":
                edge, text_color = colors["accent"], colors["text"]
            if state != "empty" or hover:
                painter.save()
                painter.setClipPath(cross)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fill if state != "empty" else colors["slot"])
                painter.drawRect(slot.rect)
                painter.restore()
            direction = dpad_arrow[slot.id]
            center = slot.center
            arrow = QPainterPath()
            if direction.x() == 0:
                tip = QPointF(center.x(), center.y() + direction.y() * 9)
                left = QPointF(center.x() - 7, center.y() - direction.y() * 4)
                right = QPointF(center.x() + 7, center.y() - direction.y() * 4)
            else:
                tip = QPointF(center.x() + direction.x() * 9, center.y())
                left = QPointF(center.x() - direction.x() * 4, center.y() - 7)
                right = QPointF(center.x() - direction.x() * 4, center.y() + 7)
            arrow.moveTo(tip)
            arrow.lineTo(left)
            arrow.lineTo(right)
            arrow.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(text_color)
            painter.drawPath(arrow)
            subtitle = info.get("subtitle") or ""
            if len(subtitle) > 4 and " " in subtitle:
                subtitle = subtitle.rsplit(" ", 1)[-1]
            if subtitle and state != "empty":
                sub_font = QFont()
                sub_font.setPixelSize(7)
                painter.setFont(sub_font)
                painter.setPen(colors["muted"] if state == "mapped" else text_color)
                sub_rect = (
                    QRectF(slot.rect.x(), slot.rect.bottom() - 11, slot.rect.width(), 10)
                    if direction.y() == 0
                    else QRectF(slot.rect.x(), slot.rect.bottom() - 10, slot.rect.width(), 9)
                )
                text = painter.fontMetrics().elidedText(
                    subtitle, Qt.TextElideMode.ElideRight, int(sub_rect.width()) - 2
                )
                painter.drawText(sub_rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.setPen(QPen(colors["body_edge"], 1.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(cross)
        # Highlight outline for D-pad hover / selected / learning.
        for slot in SLOTS:
            if slot.shape != "dpad":
                continue
            info = dpad_info[slot.id]
            state = info.get("state", "empty")
            if self._hover == slot.id or state in ("learning", "selected"):
                if state == "learning":
                    pen_color = colors["learning"]
                elif state == "selected":
                    pen_color = colors["accent"]
                else:
                    pen_color = colors["accent"]
                painter.setPen(QPen(pen_color, 2.4))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(slot.rect.adjusted(1, 1, -1, -1), 5, 5)

        # Draw non-dpad slots.
        for slot in SLOTS:
            if slot.shape == "dpad":
                continue
            info = self.slot_info.get(slot.id, {})
            state = info.get("state", "empty")
            title = info.get("title") or slot.short
            subtitle = info.get("subtitle") or ""
            rect = slot.rect
            fill, edge, text_color = self._slot_palette(slot, state, colors)
            if state == "empty":
                text_color = colors["muted"]
            if self._hover == slot.id or state == "selected":
                edge = colors["accent"]
            width = (
                3
                if slot.id == self.learning_slot
                or self._hover == slot.id
                or state == "selected"
                else 1.6
            )
            if slot.id in ("A", "B", "X", "Y"):
                if state != "empty" and slot.color:
                    fill = QColor(slot.color)
                    text_color = QColor("#ffffff") if slot.id != "Y" else QColor("#1b1b1b")
                elif state == "empty" and slot.color:
                    fill = QColor(slot.color)
                    fill.setAlpha(55 if not theme_manager.night_mode else 85)
            painter.setPen(QPen(edge, width))
            painter.setBrush(fill)
            if slot.shape == "circle":
                painter.drawEllipse(rect)
            else:
                painter.drawRoundedRect(rect, 8, 8)
            sub_color = colors["muted"] if state == "empty" else text_color
            if slot.shape == "circle" and len(title) > 2:
                self._draw_text(
                    painter, rect, title, "", text_color, sub_color, small=True
                )
            else:
                self._draw_text(
                    painter,
                    rect,
                    title,
                    subtitle,
                    text_color,
                    sub_color,
                    small=slot.h < 30,
                )

        if self.learning_slot:
            painter.setFont(QFont("Sans", 9))
            painter.setPen(colors["learning"])
            label = f"Press a controller input for {self.learning_slot}"
            painter.drawText(
                QRectF(0, DESIGN_H - 16, DESIGN_W, 16),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()
