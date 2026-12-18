from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import defaultdict
from os.path import abspath, dirname, join
from weakref import WeakSet

from aqt.qt import (
    QColor,
    QFont,
    QGraphicsColorizeEffect,
    QLabel,
    QPainter,
    QPixmap,
    QSizePolicy,
    Qt,
    QWidget,
)
from aqt.theme import theme_manager
from .controller import Controller

ICON_DIR = join(dirname(abspath(__file__)), "icons")
_sheets: dict[str, tuple[QPixmap, dict[str, tuple[int, int, int, int]]]] = {}
_tinted: dict[tuple[str, str, bool], QPixmap] = {}


def controller_style(controller: Controller) -> str:
    name = str(controller.parent)
    if name.startswith(("DualShock", "DualSense")):
        return "playstation"
    if "Switch" in name or name.startswith("Joy-Con"):
        return "switch"
    if name == "Steam Deck":
        return "steamdeck"
    if name == "Steam Controller":
        return "steam"
    if name.startswith("Generic Gamepad Raw"):
        return "generic"
    if name.startswith(("8BitDo", "Xbox", "Generic Gamepad")) or name == "Super Nintendo":
        return "xbox"
    return "xbox"


def _sheet(style: str) -> tuple[QPixmap, dict[str, tuple[int, int, int, int]]]:
    if style not in _sheets:
        base = join(ICON_DIR, style)
        sheet = QPixmap(base + ".png")
        atlas: dict[str, tuple[int, int, int, int]] = {}
        try:
            root = ET.parse(base + ".xml").getroot()
            for node in root:
                atlas[node.attrib["name"]] = (
                    int(node.attrib["x"]),
                    int(node.attrib["y"]),
                    int(node.attrib["width"]),
                    int(node.attrib["height"]),
                )
        except (OSError, ET.ParseError):
            pass
        _sheets[style] = (sheet, atlas)
    return _sheets[style]


def _sprite(style: str, name: str) -> QPixmap | None:
    night = theme_manager.night_mode
    key = (style, name, night)
    if key in _tinted:
        return _tinted[key]
    sheet, atlas = _sheet(style)
    if name not in atlas or sheet.isNull():
        return None
    x, y, width, height = atlas[name]
    pixmap = sheet.copy(x, y, width, height)
    tinted = QPixmap(pixmap)
    painter = QPainter(tinted)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(tinted.rect(), QColor(255, 255, 255) if night else QColor(0, 0, 0))
    painter.end()
    _tinted[key] = tinted
    return tinted


_DIRECTIONS = {
    "Up": "up",
    "Down": "down",
    "Left": "left",
    "Right": "right",
    "Horizontal": "horizontal",
    "Vertical": "vertical",
}


def _direction(button: str, *prefixes: str) -> tuple[str, str] | None:
    for prefix in prefixes:
        if button.startswith(prefix + " "):
            tail = button[len(prefix) + 1 :]
            if tail in _DIRECTIONS:
                return prefix, _DIRECTIONS[tail]
    return None


def _icon_name(style: str, button: str) -> str | None:
    if style == "generic":
        return None
    if button in ("Button", ""):
        return None
    if button.startswith(("Button ", "Axis ")):
        return None

    if style == "xbox":
        prefix = "xbox"
        table = {
            "A": "xbox_button_a",
            "B": "xbox_button_b",
            "X": "xbox_button_x",
            "Y": "xbox_button_y",
            "Left Shoulder": "xbox_lb",
            "L1": "xbox_lb",
            "Right Shoulder": "xbox_rb",
            "R1": "xbox_rb",
            "Left Trigger": "xbox_lt",
            "L2": "xbox_lt",
            "Right Trigger": "xbox_rt",
            "R2": "xbox_rt",
            "Back": "xbox_button_view",
            "View": "xbox_button_view",
            "Select": "xbox_button_view",
            "Minus": "xbox_button_view",
            "Start": "xbox_button_menu",
            "Menu": "xbox_button_menu",
            "Plus": "xbox_button_menu",
            "L": "xbox_lb",
            "R": "xbox_rb",
            "Star": "xbox_button_share",
            "Xbox": "xbox_guide",
            "Home": "xbox_guide",
            "Share": "xbox_button_share",
            "Capture": "xbox_button_share",
            "Left Stick Click": "xbox_ls",
            "Right Stick Click": "xbox_rs",
            "Stick Click": "xbox_ls",
            "Left Stick": "xbox_stick_l",
            "Right Stick": "xbox_stick_r",
            "Stick": "xbox_stick_l",
            "Left Track": "xbox_stick_l",
            "Right Track": "xbox_stick_r",
            "D-Pad": "xbox_dpad",
        }
        stick = {"Left Stick": "l", "Right Stick": "r", "Stick": "l"}
        dpad_prefix = "xbox_dpad_"
    elif style == "playstation":
        table = {
            "Cross": "playstation_button_cross",
            "Circle": "playstation_button_circle",
            "Square": "playstation_button_square",
            "Triangle": "playstation_button_triangle",
            "Left Shoulder": "playstation_trigger_l1",
            "L1": "playstation_trigger_l1",
            "Right Shoulder": "playstation_trigger_r1",
            "R1": "playstation_trigger_r1",
            "Left Trigger": "playstation_trigger_l2",
            "L2": "playstation_trigger_l2",
            "Right Trigger": "playstation_trigger_r2",
            "R2": "playstation_trigger_r2",
            "Share": "playstation4_button_share",
            "Capture": "playstation4_button_share",
            "Options": "playstation4_button_options",
            "Start": "playstation3_button_start",
            "Select": "playstation3_button_select",
            "PS": "playstation_button_analog",
            "Home": "playstation_button_analog",
            "Pad": "playstation4_touchpad",
            "Left Stick Click": "playstation_button_l3",
            "Right Stick Click": "playstation_button_r3",
            "Stick Click": "playstation_button_l3",
            "Left Stick": "playstation_stick_l",
            "Right Stick": "playstation_stick_r",
            "Stick": "playstation_stick_l",
            "Left Track": "playstation_stick_l",
            "Right Track": "playstation_stick_r",
            "D-Pad": "playstation_dpad",
        }
        stick = {"Left Stick": "l", "Right Stick": "r", "Stick": "l"}
        dpad_prefix = "playstation_dpad_"
    elif style == "switch":
        table = {
            "A": "switch_button_a",
            "B": "switch_button_b",
            "X": "switch_button_x",
            "Y": "switch_button_y",
            "Left Shoulder": "switch_button_l",
            "L": "switch_button_l",
            "Right Shoulder": "switch_button_r",
            "R": "switch_button_r",
            "Left Trigger": "switch_button_zl",
            "ZL": "switch_button_zl",
            "Right Trigger": "switch_button_zr",
            "ZR": "switch_button_zr",
            "SL": "switch_button_sl",
            "SR": "switch_button_sr",
            "Minus": "switch_button_minus",
            "Select": "switch_button_minus",
            "Plus": "switch_button_plus",
            "Start": "switch_button_plus",
            "Home": "switch_button_home",
            "Capture": "switch_button_sync",
            "Share": "switch_button_sync",
            "Square": "switch_button_sync",
            "Left Stick Click": "switch_stick_l_press",
            "Right Stick Click": "switch_stick_r_press",
            "Stick Click": "switch_stick_l_press",
            "Left Stick": "switch_stick_l",
            "Right Stick": "switch_stick_r",
            "Stick": "switch_stick_l",
            "D-Pad": "switch_dpad",
        }
        stick = {"Left Stick": "l", "Right Stick": "r", "Stick": "l"}
        dpad_prefix = "switch_dpad_"
    elif style == "steamdeck":
        table = {
            "A": "steamdeck_button_a",
            "B": "steamdeck_button_b",
            "X": "steamdeck_button_x",
            "Y": "steamdeck_button_y",
            "Left Shoulder": "steamdeck_button_l1",
            "L1": "steamdeck_button_l1",
            "Right Shoulder": "steamdeck_button_r1",
            "R1": "steamdeck_button_r1",
            "Left Trigger": "steamdeck_button_l2",
            "L2": "steamdeck_button_l2",
            "Right Trigger": "steamdeck_button_r2",
            "R2": "steamdeck_button_r2",
            "View": "steamdeck_button_view",
            "Back": "steamdeck_button_view",
            "Menu": "steamdeck_button_options",
            "Options": "steamdeck_button_options",
            "Steam": "steamdeck_button_guide",
            "Home": "steamdeck_button_guide",
            "Share": "steamdeck_button_quickaccess",
            "Capture": "steamdeck_button_quickaccess",
            "Left Stick Click": "steamdeck_stick_l_press",
            "Right Stick Click": "steamdeck_stick_r_press",
            "Stick Click": "steamdeck_stick_l_press",
            "Left Stick": "steamdeck_stick_l",
            "Right Stick": "steamdeck_stick_r",
            "Stick": "steamdeck_stick_l",
            "Left Track": "steamdeck_trackpad_l",
            "Right Track": "steamdeck_trackpad_r",
            "D-Pad": "steamdeck_dpad",
        }
        stick = {"Left Stick": "l", "Right Stick": "r", "Stick": "l"}
        dpad_prefix = "steamdeck_dpad_"
    elif style == "steam":
        table = {
            "A": "steam_button_a",
            "B": "steam_button_b",
            "X": "steam_button_x",
            "Y": "steam_button_y",
            "Left Shoulder": "steam_lb",
            "L1": "steam_lb",
            "Right Shoulder": "steam_rb",
            "R1": "steam_rb",
            "Left Trigger": "steam_lt",
            "L2": "steam_lt",
            "Right Trigger": "steam_rt",
            "R2": "steam_rt",
            "Back": "steam_button_back_icon",
            "View": "steam_button_back_icon",
            "Select": "steam_button_back_icon",
            "Start": "steam_button_start_icon",
            "Menu": "steam_button_start_icon",
            "Options": "steam_button_start_icon",
            "Steam": "steam_button_start_icon",
            "Home": "steam_button_start_icon",
            "Left Grip": "steam_lg",
            "Right Grip": "steam_rg",
            "Left Track": "steam_pad",
            "Right Track": "steam_pad",
            "Left Stick": "steam_stick",
            "Right Stick": "steam_stick",
            "Stick": "steam_stick",
            "Stick Click": "steam_stick_l_press",
            "Left Stick Click": "steam_stick_l_press",
            "Right Stick Click": "steam_stick_l_press",
            "D-Pad": "steam_dpad",
        }
        stick = {"Left Stick": "s", "Right Stick": "s", "Stick": "s"}
        dpad_prefix = "steam_dpad_"
    else:
        return None

    if button in table:
        return table[button]

    if style == "steam" and button.startswith(("Left Track ", "Right Track ")):
        tail = button.rsplit(" ", 1)[-1].lower()
        if tail in _DIRECTIONS.values():
            return "steam_pad_" + tail
    if style == "steamdeck" and button.startswith(("Left Track ", "Right Track ")):
        value = "l" if button.startswith("Left") else "r"
        tail = button.rsplit(" ", 1)[-1].lower()
        if tail in _DIRECTIONS.values():
            return f"steamdeck_trackpad_{value}_{tail}"
    if button.startswith("Left D-Pad ") or button.startswith("Right D-Pad "):
        tail = button.rsplit(" ", 1)[-1].lower()
        if tail in _DIRECTIONS.values():
            return dpad_prefix + tail
    if button.startswith("D-Pad "):
        tail = button[len("D-Pad ") :]
        if tail in _DIRECTIONS:
            return dpad_prefix + _DIRECTIONS[tail]
    if button.endswith(" Arrow"):
        tail = button[: -len(" Arrow")]
        if tail in _DIRECTIONS:
            return dpad_prefix + _DIRECTIONS[tail]
    if style == "xbox" and button in _DIRECTIONS:
        return "xbox_dpad_" + _DIRECTIONS[button]
    if style == "switch" and button in _DIRECTIONS:
        return "switch_" + _DIRECTIONS[button]
    for prefix, side in stick.items():
        if button.startswith(prefix + " "):
            tail = button[len(prefix) + 1 :]
            if tail in _DIRECTIONS:
                direction = _DIRECTIONS[tail]
                return _stick_name(style, side, direction)
    return None


def _stick_name(style: str, side: str, direction: str) -> str:
    if style == "xbox":
        return f"xbox_stick_{side}_{direction}"
    if style == "playstation":
        return f"playstation_stick_{side}_{direction}"
    if style == "switch":
        return f"switch_stick_{side}_{direction}"
    if style == "steamdeck":
        return f"steamdeck_stick_{side}_{direction}"
    return f"steam_stick_{direction}"


def _axis_name(style: str, button: str) -> str | None:
    if style == "generic":
        return None
    sides = {"Left Stick": "l", "Right Stick": "r", "Stick": "l"}
    for prefix, side in sides.items():
        if button.startswith(prefix + " "):
            tail = button[len(prefix) + 1 :]
            if tail in ("Horizontal", "Vertical"):
                direction = tail.lower()
                if style == "steam":
                    return f"steam_stick_{direction}"
                return _stick_name(style, side, direction)
    for prefix, value in (("Left D-Pad", "dpad"), ("Right D-Pad", "dpad"), ("D-Pad", "dpad")):
        if button.startswith(prefix + " "):
            tail = button[len(prefix) + 1 :]
            if tail in ("Horizontal", "Vertical"):
                return f"{_style_prefix(style)}dpad_{tail.lower()}"
    if button.startswith(("Left Track ", "Right Track ")):
        tail = button.rsplit(" ", 1)[-1].lower()
        if style == "steam":
            return f"steam_pad_{tail}"
        if style == "steamdeck":
            side = "l" if button.startswith("Left") else "r"
            return f"steamdeck_trackpad_{side}_{tail}"
    if button == "Left Track" or button == "Right Track":
        return "steam_pad" if style == "steam" else f"steamdeck_trackpad_{'l' if button.startswith('Left') else 'r'}"
    return None


def _style_prefix(style: str) -> str:
    return {
        "xbox": "xbox_",
        "playstation": "playstation_",
        "switch": "switch_",
        "steamdeck": "steamdeck_",
        "steam": "steam_",
    }.get(style, "")


def get_button_icon(controller: Controller, button: str) -> QPixmap:
    """Fetches the icon for a button from the Kenney input prompt sheets."""
    style = controller_style(controller)
    name = _icon_name(style, button) or _axis_name(style, button)
    if name is not None and (pixmap := _sprite(style, name)) is not None:
        return pixmap

    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor(255, 255, 255) if theme_manager.night_mode else QColor(0, 0, 0)
    painter.setPen(color)
    font = QFont()
    font.setBold(True)
    font.setPixelSize(20 if len(button) <= 6 else 14)
    painter.setFont(font)
    text = button.replace("Button ", "B").replace("Axis ", "A").replace("D-Pad", "Pad")
    if " " in text and len(text) > 8:
        text = "\n".join(text.split(" ", 1))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, text)
    painter.end()
    return pixmap


class ButtonIcon(QLabel):
    """A label that displays a button icon."""

    def __init__(
        self,
        parent: QWidget | None,
        button: str,
        controller: Controller,
        index: int | None = None,
        is_large: bool = False,
    ) -> None:
        super().__init__(parent)
        self.is_large = is_large
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Expanding)
        self.setMaximumHeight(120 if is_large else 60)
        self.setContentsMargins(0, 0, 0, 0)
        self._pixmap = get_button_icon(controller, button)
        if index is not None:
            IconHighlighter.register_icon(index, self)
        self.colorize_effect = QGraphicsColorizeEffect()
        self.colorize_effect.setColor(QColor(255, 255, 255, 128))
        self.setGraphicsEffect(self.colorize_effect)
        self.glow(False)
        self.resizeEvent(None)

    def glow(self, glow: bool = False):
        """Updates the icon for glow."""
        self.colorize_effect.setEnabled(glow)

    def resizeEvent(self, event):
        self.setPixmap(
            self._pixmap.scaled(
                self.height(),
                self.height(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )


class IconHighlighter:
    """Manages the highlighting of icons."""

    icons: defaultdict[int, WeakSet[ButtonIcon]] = defaultdict(WeakSet)

    @classmethod
    def register_icon(cls, index: int, icon: ButtonIcon) -> None:
        """Registers an icon to be highlighted when pressed."""
        cls.icons[index].add(icon)

    def set_highlight(self, index: int, highlight: bool) -> None:
        """Sets the highlight for an icon."""
        if index in self.icons:
            for icon in self.icons[index]:
                icon.glow(highlight)
