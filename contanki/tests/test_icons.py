# pylint: disable=missing-docstring

from os.path import exists, join

from aqt.qt import QPixmap

from ..controller import Controller, get_controller_list
from ..icons import (
    ICON_DIR,
    ButtonIcon,
    _axis_name,
    _icon_name,
    _sheet,
    controller_style,
    get_button_icon,
)
from . import test


@test
def test_kenney_icon_sheets_exist():
    for style in ("generic", "playstation", "steam", "steamdeck", "switch", "xbox"):
        assert exists(join(ICON_DIR, style + ".png"))
        assert exists(join(ICON_DIR, style + ".xml"))
        sheet, atlas = _sheet(style)
        assert not sheet.isNull()
        assert atlas
    assert exists(join(ICON_DIR, "LICENSE-Kenney.txt"))


@test
def test_can_get_all_button_icons_from_kenney():
    for controller_name in get_controller_list():
        controller = Controller(controller_name)
        style = controller_style(controller)
        _, atlas = _sheet(style)
        names = (
            list(controller.buttons.values())
            + list(controller.axes.values())
            + list(controller.axis_buttons.values())
        )
        for button in names:
            stem = _icon_name(style, button) or _axis_name(style, button)
            assert stem in atlas, (controller_name, style, button, stem)
            pixmap = get_button_icon(controller, button)
            assert isinstance(pixmap, QPixmap) and not pixmap.isNull()
        ButtonIcon(None, next(iter(controller.buttons.values())), controller)


@test
def test_generic_raw_uses_text_fallback():
    controller = Controller("Generic Gamepad Raw (4 Buttons 2 Axes)")
    for button in ("Button 0", "Axis 0 -"):
        pixmap = get_button_icon(controller, button)
        assert isinstance(pixmap, QPixmap) and not pixmap.isNull()
