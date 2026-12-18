"""
Contanki's configuration dialog and associated classes.
"""

from __future__ import annotations

import os
import json
from functools import partial
from typing import Any, Callable, Iterable, Type


from aqt import QIcon, qconnect
from aqt.qt import (
    QTableWidget,
    QTableWidgetItem,
    QComboBox,
    QFormLayout,
    QHeaderView,
    QDialog,
    QWidget,
    QPushButton,
    QCheckBox,
    QHBoxLayout,
    QVBoxLayout,
    QTabWidget,
    QInputDialog,
    QKeySequenceEdit,
    QSpinBox,
    QLabel,
    QGridLayout,
    QGroupBox,
    QFrame,
    QScrollArea,
    QTimer,
    Qt,
    QKeySequence,
    QLayout,
    QSizePolicy,
    QFileDialog,
    QTextEdit,
)
from aqt.theme import theme_manager
from aqt.utils import showInfo, getText
from aqt import mw as _mw

from .controller import get_updated_controller_list, Controller, DEFAULT_CONTROLLERS
from .funcs import get_config, get_debug_str
from .profile import (
    Profile,
    create_profile,
    delete_profile,
    get_profile,
    get_profile_list,
    update_assigned_profiles,
)
from .actions import ACTION_HELP, QUICK_SELECT_ACTIONS, STATE_ACTIONS
from .gamepad_widget import (
    MAPPING_SLOTS,
    SLOTS,
    SLOT_BY_ID,
    SLOT_DEFAULT_ACTION,
    GamepadDiagram,
    canonical_slot,
    default_name_for_input,
    find_input_for_slot,
    input_label,
    input_name_at,
    set_input_name,
)
from .icons import ButtonIcon, get_button_icon
from .utils import State, slugify, user_files_path, dbg

assert _mw is not None
mw = _mw


Alignment = Qt.AlignmentFlag

states: dict[State, str] = {
    "all": "Default",
    "deckBrowser": "Deck Browser",
    "overview": "Overview",
    "review": "Review",
    "question": "Question",
    "answer": "Answer",
    "dialog": "Dialogs",
}


STATE_HELP: dict[str, str] = {
    "all": "Default bindings used everywhere unless a screen below defines its own binding.",
    "deckBrowser": "The deck list (main screen). Focus a deck and press Enter to open it.",
    "overview": "Deck overview: study, custom study and filtered deck actions.",
    "review": "Fallback bindings used during review (both question and answer).",
    "question": "Bindings used while the question side of a card is shown.",
    "answer": "Bindings used while the answer side of a card is shown.",
    "dialog": "Dialogs, Preferences, Browser and other pop-up windows.",
}

OPTION_INFO: dict[str, tuple[str, str]] = {
    "Scroll Speed": (
        "Scroll speed",
        "How fast scrolling moves the page (1–100). Higher is faster. Default: 10.",
    ),
    "Cursor Speed": (
        "Pointer speed",
        "How fast the virtual pointer moves with the right stick (1–100). Default: 10.",
    ),
    "Cursor Acceleration": (
        "Pointer acceleration",
        "Higher values make the pointer accelerate more at full stick tilt (1–100). Default: 10.",
    ),
    "Stick Deadzone": (
        "Stick deadzone (%)",
        "How much stick movement is ignored to prevent drift (0–100). Default: 5.",
    ),
    "Enable Control Overlays": (
        "Show control overlays",
        "Display button icons and their assigned actions over the Anki window.",
    ),
    "Large Overlays": (
        "Large overlay icons",
        "Use bigger icons and labels for the control overlay.",
    ),
    "Overlays Always On": (
        "Always show overlays",
        "Keep the control overlay visible all the time, not only in Quick Select.",
    ),
    "Overlays in Quick Select": (
        "Overlay in Quick Select",
        "Show the control overlay together with the Quick Select menu.",
    ),
    "Detect 8BitDo Controllers": (
        "Force 8BitDo detection",
        "Treat controllers that pretend to be Xbox/PlayStation as 8BitDo devices.",
    ),
}

QUICK_SELECT_HELP: dict[str, str] = {
    "Select with Stick": "Move the Quick Select highlight with the left stick.",
    "Select with D-Pad": "Move the Quick Select highlight with the D-pad.",
    "Do Action on Release": "Run the highlighted action when Quick Select closes.",
    "Do Action on Stick Press": "Run the highlighted action when pressing the left stick.",
    "Do Action on Stick Flick": "Run the highlighted action when flicking the stick back to center.",
}

AXIS_ROLE_HELP: dict[str, str] = {
    "Unassigned": "Ignore this axis.",
    "Focus": "Move the on-screen selection with the stick (push in a direction).",
    "Buttons": "Turn stick directions into button presses (useful for D-pads).",
    "Cursor Horizontal": "Move the virtual pointer horizontally (pointer fallback).",
    "Cursor Vertical": "Move the virtual pointer vertically (pointer fallback).",
    "Scroll Horizontal": "Scroll horizontally.",
    "Scroll Vertical": "Scroll the page vertically.",
}


def _muted_label(text: str, parent: QWidget | None = None) -> QLabel:
    label = QLabel(text, parent)
    label.setWordWrap(True)
    muted = "#b8bcc2" if theme_manager.night_mode else "#5f6368"
    label.setStyleSheet(f"color: {muted}; font-size: 11px;")
    return label


def _card_style(highlight: bool = False) -> str:
    bg = "#2a2c2f" if theme_manager.night_mode else "#f7f8fa"
    border = "#4a4f57" if theme_manager.night_mode else "#d6dae0"
    if highlight:
        border = "#ffb300" if theme_manager.night_mode else "#d98e00"
        width = 2
    else:
        width = 1
    return (
        f"QFrame#bindingCard, QFrame#controllerCard, QFrame#pickerRow {{ background: {bg};"
        f" border: {width}px solid {border}; border-radius: 6px; }}"
    )


class ContankiConfig(QDialog):
    """Contanki's config dialog.

    Allows the user to change the profile, settings, and bindings."""

    def __init__(self, parent: QWidget, contanki, profile: Profile | None) -> None:
        if profile is None:
            showInfo(
                "Controller not detected. "
                "Connect your controller and press any button to initialise."
            )
            return
        self.loaded = False

        # Initialise internal variables
        self._profile = profile.copy()  # replaced when ProfileBar initializes
        self.config = get_config()
        self.to_delete: list[str] = list()
        self.profile_hash = hash(profile)

        from .contanki import Contanki

        self.contanki: Contanki = contanki
        contanki.config_dialog = self

        # Initialise dialog
        super().__init__(parent)
        self.setWindowTitle("Contanki Options")
        self.setObjectName("Contanki Options")
        layout = QVBoxLayout(self)
        layout.setAlignment(Alignment.AlignTop)
        layout.setContentsMargins(10, 10, 10, 10)

        # Initialise main tabs (Options, Controls, Controller)
        self.tab_bar = QTabWidget()
        self.tab_bar.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.options_page = OptionsPage(self)
        self.tab_bar.addTab(self.options_page, "Options")
        self.controls_page = ControlsPage(self)
        self.tab_bar.addTab(self.controls_page, "Controls")
        self.controller_page = ControllerPage(self, profile.controller)
        self.tab_bar.addTab(self.controller_page, "Controller")
        layout.addWidget(self.tab_bar)

        # Add buttons
        _buttons = [
            Button(self, "Save", self.save),
            Button(self, "Cancel", self.close),
            Button(self, "Help", self.help),
        ]
        _buttons[0].setDefault(True)
        _buttons[0].setToolTip("Save settings, bindings and profile changes.")
        _buttons[1].setToolTip("Close without saving changes.")
        _buttons[2].setToolTip("Show diagnostics to include in a bug report.")
        buttons = Container(self, QHBoxLayout, _buttons)
        buttons.layout().setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        buttons.layout().setAlignment(Alignment.AlignRight)
        layout.addWidget(buttons)

        # Open
        self.setMinimumWidth(940)
        self.setMaximumHeight(860)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)
        self.resize(980, min(820, self.sizeHint().height()))
        self.loaded = True
        self.show()

    def closeEvent(self, event) -> None:
        if getattr(self.contanki, "config_dialog", None) is self:
            self.contanki.config_dialog = None
        super().closeEvent(event)

    def on_controller_input(self, input_index: int, pressed: bool) -> bool:
        page = getattr(self, "controller_page", None)
        if page is None or self.tab_bar.currentIndex() != 2:
            return False
        return page.on_controller_input(input_index, pressed)

    def capturing_input(self) -> bool:
        page = getattr(self, "controller_page", None)
        return bool(page is not None and page.learning_slot is not None)

    def save(self) -> None:
        """Save changes, and load them. Used on close."""
        for profile in self.to_delete:
            delete_profile(profile)
        if getattr(self, "controller_page", None) is not None:
            self.controller_page.apply_changes()
        self.config.update(self.options_page.get())
        self.options_page.profile_bar.save_all()
        mw.addonManager.writeConfig(__name__, self.config)
        update_assigned_profiles(self._profile.controller, self._profile.name)
        mw.contanki.profile = self._profile  # type: ignore
        self.close()

    def help(self) -> None:
        """Open the Contanki help page."""
        showInfo(get_debug_str(), textFormat="rich")

    def change_profile(self, profile: Profile) -> None:
        """Changes which profile is targeted by the config window."""
        self._profile = profile
        self.reload()

    def get_profile(self) -> Profile:
        """Get the currrent profile."""
        return self._profile

    def get_custom_actions(self) -> list[str]:
        """Get the names of custom actions."""
        return self.options_page.custom_actions.get_actions()

    def update_binding(self, state: State, button: int, action: str) -> None:
        """Update the binding for the given button."""
        if self.loaded:
            self._profile.update_binding(state, button, action)
            if state in ("all", "review"):
                self.controls_page.update_inheritance()

    def reload(self):
        """Updates the page."""
        if not self.loaded:
            return
        self.loaded = False  # avoid infinite recursion
        current_tab = self.tab_bar.currentIndex()
        self.tab_bar.removeTab(2)
        del self.controller_page
        self.options_page.update()
        self.controls_page.update_tabs()
        self.controller_page = ControllerPage(self, self._profile.controller)
        self.tab_bar.addTab(self.controller_page, "Controller")
        self.tab_bar.setCurrentIndex(current_tab)
        self.loaded = True

    def update_controls_page(self):
        """Update the controls page."""
        if self.loaded:
            self.controls_page.update_tabs()


class Button(QPushButton):
    """A button connected to a function."""

    def __init__(self, parent: QWidget, name: str, func: Callable) -> None:
        super().__init__(parent)
        self.setText(name)
        self.setObjectName(name.lower().replace(" ", "_"))
        qconnect(self.clicked, func)


class ClickableFrame(QFrame):
    """A card that runs a callback when clicked outside its child controls."""

    def __init__(self, parent: QWidget | None, on_click: Callable) -> None:
        super().__init__(parent)
        self._on_click = on_click
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_click()
        super().mousePressEvent(event)


class Container(QWidget):
    """
    A container for other objects. Abstracts away the need to add
    widgets to a layout and apply the layout to a container widget.
    """

    def __init__(
        self,
        parent: QWidget,
        layout: Type[QLayout],
        widgets: Iterable[QWidget | QPushButton],
    ) -> None:
        super().__init__(parent)
        self._layout = layout(self)
        for widget in widgets:
            self._layout.addWidget(widget)
        self.setLayout(self._layout)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Minimum)
        self.setFixedSize(self.sizeHint())

    def layout(self) -> QLayout:
        """Returns the layout of the container."""
        return self._layout

    def add_widget(self, widget: QWidget) -> None:
        """Add a widget to the container."""
        self._layout.addWidget(widget)


class OptionsPage(QWidget):
    """A widget containing the main options."""

    def __init__(self, parent: ContankiConfig) -> None:
        super().__init__(parent)
        self._parent = parent
        self.get_profile = parent.get_profile
        self.reload = parent.reload
        self.options: dict[str, Any] = dict()
        config = get_config()
        assert config is not None
        self.config = config
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(10)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # Profile and controller selection bar
        self.profile_bar = self.ProfileBar(parent)
        root.addWidget(self.profile_bar)

        columns = QHBoxLayout()
        columns.setSpacing(12)
        left_column = QVBoxLayout()
        right_column = QVBoxLayout()
        left_column.setSpacing(10)
        right_column.setSpacing(10)
        columns.addLayout(left_column, 1)
        columns.addLayout(right_column, 1)
        root.addLayout(columns)

        # Main options
        form = QGroupBox("Navigation, pointer and overlays", self)
        form_layout = QVBoxLayout(form)
        form_layout.setSpacing(6)
        for key, value in self.config.items():
            if key in ("Flags", "Custom Actions"):
                continue
            title, description = OPTION_INFO.get(key, (key, ""))
            if isinstance(value, bool):
                widget: QCheckBox | QSpinBox = QCheckBox(title, form)
                widget.setChecked(bool(self.config[key]))
                widget.setToolTip(description)
                widget.setStyleSheet("font-weight: 600;")
                row = QHBoxLayout()
                row.addWidget(widget)
                row.addWidget(_muted_label(description, form), 1)
                form_layout.addLayout(row)
            elif isinstance(value, int):
                widget = QSpinBox(form)
                widget.setRange(0, 100)
                widget.setMinimumWidth(60)
                widget.setValue(value)
                widget.setToolTip(description)
                row = QHBoxLayout()
                title_label = QLabel(title, form)
                title_label.setStyleSheet("font-weight: 600;")
                title_label.setMinimumWidth(150)
                title_label.setToolTip(description)
                row.addWidget(title_label)
                row.addWidget(widget)
                row.addWidget(_muted_label(description, form), 1)
                form_layout.addLayout(row)
            else:
                continue
            self.options[key] = widget
        left_column.addWidget(form, alignment=Alignment.AlignTop)

        # Quick Select
        self.quick_select = self.QuickSelectSettings(parent)
        left_column.addWidget(self.quick_select, alignment=Alignment.AlignTop)

        # Axes, flags and custom shortcuts
        self.axis_roles = self.AxisRoleSelector(parent)
        right_column.addWidget(self.axis_roles, alignment=Alignment.AlignTop)
        self.flags = self.FlagsSelector(self._parent)
        right_column.addWidget(self.flags, alignment=Alignment.AlignTop)
        self.custom_actions = self.CustomActions(parent, self.config["Custom Actions"])
        right_column.addWidget(self.custom_actions, alignment=Alignment.AlignTop)

    def get(self) -> dict:
        """Returns the currently selected options."""
        options = dict()
        for key, option in self.options.items():
            if isinstance(self.config[key], bool):
                options[key] = option.isChecked()
            elif isinstance(self.config[key], int):
                options[key] = option.value()
        options["Custom Actions"] = {
            k: v for k, v in self.custom_actions.get().items() if v
        }
        options["Flags"] = self.flags.get()
        return options

    def update(self):
        """Updates page to reflect user changes, such as the selected controller."""
        self.profile_bar.refresh_controllers()
        self.axis_roles.setup()
        self.quick_select.setup()

    class ProfileBar(QWidget):
        """A widget allowing the user to change, rename, or delete profiles."""

        profile: Profile

        def __init__(self, parent: ContankiConfig) -> None:
            super().__init__(parent)
            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(6)
            self.profile = parent.get_profile()

            self.to_delete = parent.to_delete
            profiles = get_profile_list(None, False)
            profiles = [p for p in profiles if p not in self.to_delete]
            self.profiles = [
                profile
                for name in profiles
                if (profile := get_profile(name)) is not None
            ]
            self.reload = parent.reload
            self._change_profile = parent.change_profile

            profile_row = QHBoxLayout()
            profile_label = QLabel("Profile:", self)
            profile_label.setToolTip(
                "Profiles store button bindings, axis roles and Quick Select actions. "
                "A profile is created automatically for each detected controller."
            )
            self.profile_combo = QComboBox(self)
            self.profile_combo.addItems([profile.name for profile in self.profiles])
            if self.profiles:
                self.profile_combo.setCurrentIndex(
                    max(0, [p.name for p in self.profiles].index(self.profile.name))
                )
                self.change_profile(self.profile_combo.currentIndex())
            self.profile_combo.setToolTip(profile_label.toolTip())
            qconnect(self.profile_combo.currentIndexChanged, self.change_profile)

            buttons = [
                ("Add Profile", self.add_profile, "Create a new profile by copying an existing one."),
                ("Rename", self.rename_profile, "Rename the selected profile."),
                ("Delete", self.delete_profile, "Delete the selected profile."),
                ("Import", self.import_profile, "Import a profile from a .contanki JSON file."),
                ("Export", self.export_profile, "Export the selected profile to a .contanki JSON file."),
            ]
            profile_row.addWidget(profile_label)
            profile_row.addWidget(self.profile_combo)
            for name, func, tip in buttons:
                button = Button(self, name, func)
                button.setToolTip(tip)
                profile_row.addWidget(button)
            outer.addLayout(profile_row)

            controller_row = QHBoxLayout()
            controller_label = QLabel("Controller layout:", self)
            controller_label.setToolTip(
                "Which controller's button names and icons are used for this profile. "
                "Choose Generic Gamepad for an unknown device."
            )
            self.controller_row = controller_row
            self.controller_combo = self.controller_selection()
            self.controller_combo.setToolTip(controller_label.toolTip())
            controller_row.addWidget(controller_label)
            controller_row.addWidget(self.controller_combo)
            controller_row.addWidget(
                _muted_label(
                    "Icons and button names come from this controller layout; mappings are edited in Controls and Controller tabs.",
                    self,
                ),
                1,
            )
            outer.addLayout(controller_row)

        def refresh_controllers(self) -> None:
            combo = self.controller_selection()
            combo.setToolTip(self.controller_combo.toolTip())
            self.controller_row.replaceWidget(self.controller_combo, combo)
            self.controller_combo.deleteLater()
            self.controller_combo = combo

        def controller_selection(self) -> QComboBox:
            controller_combo = QComboBox(self)
            controllers = get_updated_controller_list()
            current = self.profile.controller.name
            if current not in controllers:
                controllers.append(current)
            controller_combo.addItems(controllers)
            controller_combo.setCurrentText(current)
            qconnect(controller_combo.currentTextChanged, self.update_controller)
            return controller_combo

        def add_profile(self) -> None:
            """Add a new profile."""
            old, okay1 = QInputDialog().getItem(
                self,
                "Create New Profile",
                "Select an existing profile to copy:",
                get_profile_list(),
                editable=False,
            )
            if not (old and okay1):
                return
            name, okay2 = QInputDialog().getText(
                self, "Create New Profile", "Enter the new profile name:"
            )
            if not (name and okay2):
                return
            try:
                new_profile = create_profile(old, name)
            except FileExistsError as err:
                showInfo(str(err))
                return
            if new_profile is None:
                return
            self.profiles.append(new_profile)
            self.profile_combo.addItem(new_profile.name)
            self.profile_combo.setCurrentText(new_profile.name)

        def delete_profile(self) -> None:
            """Delete the current profile."""
            if len(self.profiles) <= 1:
                showInfo("You can't delete the last profile")
                return
            index = self.profile_combo.currentIndex()
            self.to_delete.append(self.profile.name)
            del self.profiles[index]
            self.profile_combo.removeItem(index)
            if self.profile_combo.count():
                self.change_profile(self.profile_combo.currentIndex())

        def rename_profile(self) -> None:
            """Rename the current profile."""
            old_name = self.profile.name
            new_name, success = getText(
                "Please enter a new profile name", self, title="New Name"
            )
            if not success or not new_name:
                return
            if new_name == old_name:
                return
            self.profile_combo.setItemText(self.profile_combo.currentIndex(), new_name)
            self.profile.name = new_name
            self.to_delete.append(old_name)

        def import_profile(self) -> None:
            filename = QFileDialog().getOpenFileName(
                self,
                "Import Profile",
                "",
                "Contanki Profiles (*.contanki)",
            )
            if filename and filename[0]:
                with open(filename[0], "r", encoding="utf8") as file:
                    profile = Profile.from_json(file.read())
                if profile is None:
                    showInfo("Invalid profile")
                    return
                self.profiles.append(profile)
                self.profile_combo.addItem(profile.name)
                self.profile_combo.setCurrentText(profile.name)

        def export_profile(self) -> None:
            filename = QFileDialog().getSaveFileName(
                self,
                "Export Profile",
                f"{self.profile.name}.contanki",
                "Contanki Profiles (*.contanki)",
            )
            if filename and filename[0]:
                with open(filename[0], "w", encoding="utf8") as file:
                    file.write(self.profile.to_json())

        def get_profile(self) -> Profile:
            """Returns the currently selected profile."""
            return self.profiles[self.profile_combo.currentIndex()]

        def get_controller(self) -> str:
            """Returns the currently selected controller."""
            return self.controller_combo.currentText()

        def update_controller(self, controller: str) -> None:
            """Updates the dialog to reflect the chosen controller."""
            try:
                self.profile.controller = Controller(controller)
            except ValueError:
                dbg(f"Controller {controller} not found.")
                return
            self.reload()

        def change_profile(self, index: int) -> None:
            """Changes the current profile."""
            if index < 0 or index >= len(self.profiles):
                return
            self.profile = self.profiles[index]
            self._change_profile(self.profile)

        def save_all(self) -> None:
            """Saves all profiles."""
            for profile in self.profiles:
                profile.save()

    class CustomActions(QGroupBox):
        """A widget allowing the user to modify custom actions."""

        def __init__(self, parent: ContankiConfig, actions: dict[str, str]) -> None:
            super().__init__("Custom shortcuts", parent)
            layout = QGridLayout(self)
            self.get_profile = parent.get_profile
            self.config = parent.config
            self.reload = parent.reload

            explanation = _muted_label(
                "Create a named shortcut and assign it to any button like a normal action. "
                "The shortcut is sent as a key press to the focused Anki element.",
                self,
            )
            layout.addWidget(explanation, 0, 0, 1, 2)

            # Table
            self.table = QTableWidget(len(actions), 2, self)
            self.table.setColumnWidth(0, 150)
            self.table.setColumnWidth(1, 110)
            self.table.setHorizontalHeaderLabels(["Action name", "Keyboard shortcut"])
            self.table.setMinimumHeight(170)
            hheader = self.table.horizontalHeader()
            if hheader is None:
                raise RuntimeError(
                    "Couldn't get horizontal table header for custom actions widget"
                )
            hheader.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            vheader = self.table.verticalHeader()
            if vheader is None:
                raise RuntimeError(
                    "Couldn't get vertical table header for custom actions widget"
                )
            vheader.hide()
            self.key_edits = list()
            for row, (action, key_sequence) in enumerate(actions.items()):
                self.table.setItem(row, 0, QTableWidgetItem(action, 0))
                key_edit = QKeySequenceEdit(QKeySequence(key_sequence))
                key_edit.setToolTip("Click and press the keyboard shortcut to send.")
                self.key_edits.append(key_edit)
                self.table.setCellWidget(row, 1, key_edit)
            layout.addWidget(self.table, 1, 0, 1, 2)
            qconnect(self.table.cellChanged, self.update_config)

            # Buttons
            add_button = Button(self, "Add", self.add_row)
            add_button.setToolTip("Add a new custom shortcut row.")
            delete_button = Button(self, "Delete", self.remove_row)
            delete_button.setToolTip("Remove the selected custom shortcut.")
            layout.addWidget(add_button, 2, 0)
            layout.addWidget(delete_button, 2, 1)

        def add_row(self):
            """Add a row for a new custom action."""
            if self.table.selectedIndexes():
                current_row = self.table.currentRow() + 1
            else:
                current_row = self.table.rowCount()
            key_edit = QKeySequenceEdit(QKeySequence(""))
            self.key_edits.insert(current_row, key_edit)
            self.table.insertRow(current_row)
            self.table.setItem(current_row, 0, QTableWidgetItem("New Action", 0))
            self.table.setCellWidget(current_row, 1, key_edit)
            self.table.setCurrentCell(current_row, 0)
            self.update_config()

        def remove_row(self):
            """Remove the selected row, or the last one."""
            if not self.table.rowCount():
                return
            if self.table.selectedIndexes():
                self.key_edits.pop(self.table.currentRow())
                self.table.removeRow(self.table.currentRow())
            else:
                self.key_edits.pop()
                self.table.removeRow(self.table.rowCount() - 1)
            self.update_config()

        def get_row(self, row: int) -> tuple[str, str]:
            """Return the custom action name and key sequence at a given row."""
            if row > (num_rows := self.table.rowCount()):
                raise IndexError(f"Index {row} given but table has {num_rows} rows")
            item = self.table.item(row, 0)
            if item is None:
                raise RuntimeError(
                    f"Couldn't get item at row {row} in custom actions widget"
                )
            return (
                item.text(),
                self.key_edits[row].keySequence().toString(),
            )

        def get_actions(self) -> list[str]:
            """Return the custom action names as a list."""
            if not self.table.rowCount():
                return []
            result = []
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item is None:
                    raise RuntimeError(
                        f"Couldn't get item at row {row} in custom actions widget"
                    )
                result.append(item.text())
            return result

        def get_keys(self) -> list[str]:
            """Return the custom action key sequences as a list."""
            if not self.table.rowCount():
                return []
            return [
                self.key_edits[row].keySequence().toString()
                for row in range(self.table.rowCount())
            ]

        def get(self) -> dict[str, str]:
            """Return the custom actions and key sequences as a dict."""
            if not self.table.rowCount():
                return {}
            return {k: v for k, v in zip(self.get_actions(), self.get_keys())}

        def update_config(self) -> None:
            """Update the profile with the custom actions."""
            self.config["Custom Actions"] = self.get()
            self.reload()

    class FlagsSelector(QGroupBox):
        """Lets the user select which flags are cycled when reviewing."""

        def __init__(self, parent: ContankiConfig):
            super().__init__("Flags cycled by the Flag action", parent)
            self.config = parent.config
            layout = QVBoxLayout(self)
            layout.addWidget(
                _muted_label(
                    "Choose which flags are included when the Flag action cycles "
                    "through flags during review.",
                    self,
                )
            )
            self.checkboxes: list[QCheckBox] = list()
            for flag in mw.flags.all():
                checkbox = QCheckBox(flag.label, self)
                checkbox.setIcon(theme_manager.icon_from_resources(flag.icon))
                checkbox.setChecked(flag.index in self.config["Flags"])
                checkbox.setToolTip(f"Include {flag.label} when cycling flags.")
                layout.addWidget(checkbox)
                self.checkboxes.append(checkbox)

            for checkbox in self.checkboxes:
                qconnect(checkbox.stateChanged, self.update_flags)

        def update_flags(self):
            """Update the config with the selected flags."""
            self.config["Flags"] = self.get()

        def get(self) -> list[int]:
            """Returns the list of checked flags."""
            return [i + 1 for i, cbox in enumerate(self.checkboxes) if cbox.isChecked()]

    class AxisRoleSelector(QGroupBox):
        """Allows the user to select the role for each axis."""

        items = (
            "Unassigned",
            "Focus",
            "Buttons",
            "Cursor Horizontal",
            "Cursor Vertical",
            "Scroll Horizontal",
            "Scroll Vertical",
        )

        def __init__(self, parent: ContankiConfig) -> None:
            super().__init__("Stick and axis roles", parent)
            self.get_profile = parent.get_profile
            self.dropdowns: list[QComboBox] = list()
            self.update_controls_page = parent.update_controls_page
            self._outer = QVBoxLayout(self)
            self._layout = QFormLayout()
            self._outer.addWidget(
                _muted_label(
                    "Focus: move the selection with the stick. Buttons: stick directions "
                    "act as buttons. Cursor: virtual pointer fallback. Scroll: scroll the page. "
                    "Invert reverses the axis direction.",
                    self,
                )
            )
            self._outer.addLayout(self._layout)
            self._layout.setFieldGrowthPolicy(
                QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
            )
            self._layout.setLabelAlignment(
                Alignment.AlignRight | Alignment.AlignVCenter
            )
            self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Minimum)
            self.setup()

        def update_binding(self, axis: int, role: str) -> None:
            """Update the binding for the given axis."""
            self.get_profile().axes_bindings[axis] = role
            self.update_controls_page()

        def update_invert_axis(self, axis: int, invert: bool) -> None:
            """Update the binding for the given axis."""
            self.get_profile().invert_axis[axis] = invert

        def setup(self) -> None:
            """Refresh for the current controller."""
            while self._layout.count():
                item = self._layout.takeAt(0)
                if item.widget() is not None:
                    item.widget().deleteLater()
                elif item.layout() is not None:
                    sub = item.layout()
                    while sub.count():
                        child = sub.takeAt(0)
                        if child.widget() is not None:
                            child.widget().deleteLater()
            self.dropdowns.clear()
            profile = self.get_profile()
            for axis, name in profile.controller.axes.items():
                dropdown = QComboBox()
                dropdown.setSizePolicy(
                    QSizePolicy.Policy.MinimumExpanding,
                    QSizePolicy.Policy.MinimumExpanding,
                )
                dropdown.addItems(self.items)
                for i, role in enumerate(self.items):
                    dropdown.setItemData(
                        i, AXIS_ROLE_HELP.get(role, ""), Qt.ItemDataRole.ToolTipRole
                    )
                current = profile.axes_bindings[axis]
                dropdown.setCurrentText(current)
                dropdown.setToolTip(AXIS_ROLE_HELP.get(current, ""))
                qconnect(
                    dropdown.currentTextChanged,
                    partial(self.update_binding, axis),
                )
                qconnect(
                    dropdown.currentTextChanged,
                    lambda role, combo=dropdown: combo.setToolTip(
                        AXIS_ROLE_HELP.get(role, "")
                    ),
                )
                label = QLabel()
                pixmap = get_button_icon(profile.controller, name)
                label.setPixmap(
                    pixmap.scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatio)
                )
                label.setToolTip(f"{name} ({profile.controller.axes[axis]})")
                name_label = QLabel(f"{axis}: {name}", self)
                for widget in (label, name_label, dropdown):
                    widget.setToolTip(f"{name} — {AXIS_ROLE_HELP.get(current, '')}")
                invert = QCheckBox("Invert", self)
                invert.setChecked(profile.invert_axis[axis])
                invert.setToolTip("Reverse the direction of this axis.")
                qconnect(
                    invert.stateChanged,
                    partial(self.update_invert_axis, axis),
                )
                sublayout = QVBoxLayout()
                sublayout.addWidget(name_label)
                sublayout.addWidget(dropdown)
                sublayout.addWidget(invert)
                sublayout.setSpacing(3)
                self._layout.addRow(label, sublayout)
                self.dropdowns.append(dropdown)

        def __getitem__(self, item: int) -> str:
            return self.dropdowns[item].currentText()

    class QuickSelectSettings(QGroupBox):
        """Settings for the Quick Select radial menu."""

        def __init__(self, parent: ContankiConfig):
            super().__init__("Quick Select behaviour", parent)
            self.get_profile = parent.get_profile
            self.config = parent.config
            self._layout = QVBoxLayout(self)
            self._checkboxes: dict[str, QCheckBox] = {}
            self._layout.addWidget(
                _muted_label(
                    "Choose how the radial Quick Select menu is controlled. "
                    "Pick the actions that appear in it on the Controls tab → Quick Select.",
                    self,
                )
            )
            self.setup()

        def setup(self) -> None:
            """Setup the Quick Select settings."""
            while self._layout.count() > 1:
                item = self._layout.takeAt(1)
                if item.widget() is not None:
                    item.widget().deleteLater()
                elif item.layout() is not None:
                    sub = item.layout()
                    while sub.count():
                        child = sub.takeAt(0)
                        if child.widget() is not None:
                            child.widget().deleteLater()
            self._checkboxes.clear()
            profile = self.get_profile()
            for option, value in profile.quick_select.items():
                if option == "actions":
                    continue
                description = QUICK_SELECT_HELP.get(option, "")
                row = QHBoxLayout()
                checkbox = QCheckBox(option, self)
                checkbox.setChecked(bool(value))
                checkbox.setToolTip(description)
                checkbox.setStyleSheet("font-weight: 600;")
                qconnect(checkbox.stateChanged, partial(self.update_option, option))
                row.addWidget(checkbox)
                row.addWidget(_muted_label(description, self), 1)
                self._layout.addLayout(row)
                if (
                    option == "Select with Stick"
                    and not profile.controller.has_stick
                ) or (
                    option == "Select with D-Pad"
                    and not profile.controller.has_dpad
                ):
                    checkbox.setChecked(False)
                    checkbox.setEnabled(False)
                    checkbox.setToolTip("Not supported by this controller.")
                self._checkboxes[option] = checkbox

        def update_option(self, option: str, value: bool) -> None:
            """Update the given option."""
            self.get_profile().quick_select[option] = bool(value)


class ControlsPage(QTabWidget):
    """A widget allowing the user to modify the bindings."""

    style_sheet = "QTabWidget::pane { border: 0px; }"

    def __init__(self, parent: ContankiConfig) -> None:
        super().__init__(parent)
        self.tabs: dict[str, Any] = dict()
        self.combos: dict[State, dict[int, QComboBox]] = dict()
        self.setStyleSheet(self.style_sheet)
        self._parent = parent
        self.get_profile = parent.get_profile
        self._update_binding = parent.update_binding
        self.get_custom_actions = parent.get_custom_actions
        self.setObjectName("controls_page")
        self.setTabPosition(QTabWidget.TabPosition.South)
        self.update_tabs()

    def update_inheritance(self):
        """Updates action selection dropdowns to reflect inherited values."""
        combos_iter = [
            (state, index, combo)
            for state, state_combos in self.combos.items()
            if state != "all"
            for index, combo in state_combos.items()
        ]

        all_bindings = {
            i: action
            for (state, i), action in self.get_profile().bindings.items()
            if state == "all"
        }

        review_bindings = {
            i: action
            for (state, i), action in self.get_profile().bindings.items()
            if state == "review"
        }

        for index, combo in self.combos.get("all", {}).items():
            combo.setItemText(0, "Unassigned")
            combo.setItemData(
                0, "No action is assigned to this button.", Qt.ItemDataRole.ToolTipRole
            )
        for state, i, combo in combos_iter:
            inherited = "Inherit: none"
            if action := all_bindings.get(i, ""):
                inherited = f"Inherit: {action}"
            if state in ("question", "answer") and (action := review_bindings.get(i, "")):
                inherited = f"Inherit: {action}"
            combo.setItemText(0, inherited)
            combo.setItemData(0, "Use the inherited binding.", Qt.ItemDataRole.ToolTipRole)
        self.refresh_diagrams()

    def update_tabs(self):
        """Redraws each tab to reflect the chosen options."""
        self.custom_actions = self.get_custom_actions()
        for _ in range(self.count()):
            self.removeTab(0)
        self.tabs.clear()
        self.combos.clear()
        for state, state_name in states.items():
            self.tabs[state] = state_tab = self.ControlsTab(self, state)
            state_tab.setObjectName("state_tab")
            self.combos[state] = state_tab.combos
            self.addTab(state_tab, state_name)
        self.tabs["quick_select"] = self.QuickSelectActions(self._parent)
        self.addTab(self.tabs["quick_select"], "Quick Select")
        self.update_inheritance()

    def update_binding(self, state: State, button: int, action: str) -> None:
        """Updates the binding for the given state and button index."""
        if "inherit" in action.lower() or action.lower() in ("unassigned", "none"):
            action = ""
        self._update_binding(state, button, action)
        tab = self.tabs.get(state)
        if tab is not None and hasattr(tab, "refresh_diagram"):
            tab.refresh_diagram()

    def refresh_diagrams(self) -> None:
        for tab in self.tabs.values():
            if hasattr(tab, "refresh_diagram"):
                tab.refresh_diagram()

    class ControlsTab(QWidget):
        """Shows a graphical gamepad and binding cards for a single state."""

        def __init__(self, parent: ControlsPage, state: State) -> None:
            super().__init__()
            self.state = state
            self._page_ref = parent
            self.combos: dict[int, QComboBox] = dict()
            self.cards: dict[int, QFrame] = dict()
            profile = parent.get_profile()
            controller = profile.controller
            axes_bindings = profile.axes_bindings
            self.controller = controller
            self.slot_sources = self._compute_slot_sources(controller)

            outer = QVBoxLayout(self)
            outer.setContentsMargins(6, 6, 6, 6)
            outer.setSpacing(6)
            header = _muted_label(STATE_HELP.get(state, ""), self)
            outer.addWidget(header)

            self.diagram = GamepadDiagram(self)
            self.diagram.slotClicked.connect(self.on_slot_clicked)
            outer.addWidget(self.diagram)

            scroll = QScrollArea(self)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            content = QWidget()
            grid = QGridLayout(content)
            grid.setSpacing(8)
            grid.setAlignment(Alignment.AlignTop)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            scroll.setWidget(content)
            outer.addWidget(scroll, 1)
            self.scroll = scroll

            buttons = controller.buttons.copy()
            buttons.update(
                {index + 100: action for index, action in controller.axis_buttons.items()}
            )
            choices = list(
                dict.fromkeys(sorted(STATE_ACTIONS[state]) + list(parent.custom_actions))
            )
            current_bindings = profile.bindings
            col = 0
            row = 0
            for index, button in sorted(buttons.items()):
                if index >= 100:
                    axis = (index - 100) // 2
                    if axis not in axes_bindings or axes_bindings[axis] != "Buttons":
                        continue
                card = QFrame(content)
                card.setObjectName("bindingCard")
                card.setStyleSheet(_card_style())
                card_layout = QHBoxLayout(card)
                card_layout.setContentsMargins(8, 6, 8, 6)
                card_layout.setSpacing(10)
                icon = ButtonIcon(card, button, controller, index)
                icon.setFixedSize(48, 48)
                icon.resizeEvent(None)
                text_layout = QVBoxLayout()
                text_layout.setSpacing(3)
                name_label = QLabel(button or f"Button {index}", card)
                name_label.setStyleSheet("font-weight: 600;")
                combo = QComboBox(card)
                card_choices = list(choices)
                current = current_bindings[(state, index)]
                if current and current not in card_choices:
                    card_choices.append(current)
                combo.addItems(card_choices)
                for i, choice in enumerate(card_choices):
                    combo.setItemData(
                        i, ACTION_HELP.get(choice, ""), Qt.ItemDataRole.ToolTipRole
                    )
                combo.setCurrentText(current)
                combo.setToolTip(
                    ACTION_HELP.get(current, "Select an action for this button.")
                )
                combo.setMaximumWidth(260)
                qconnect(
                    combo.currentTextChanged,
                    partial(self._on_combo_changed, index),
                )
                text_layout.addWidget(name_label)
                text_layout.addWidget(combo)
                card_layout.addWidget(icon)
                card_layout.addLayout(text_layout, 1)
                grid.addWidget(card, row, col)
                self.combos[index] = combo
                self.cards[index] = card
                col += 1
                if col == 2:
                    col = 0
                    row += 1
            self.refresh_diagram()

        def _on_combo_changed(self, index: int, text: str) -> None:
            combo = self.combos.get(index)
            if combo is not None:
                combo.setToolTip(ACTION_HELP.get(text, "Select an action for this button."))
            parent = self.parentWidget()
            page = self._controls_page()
            if page is not None:
                page.update_binding(self.state, index, text)

        def _controls_page(self) -> ControlsPage | None:
            return getattr(self, "_page_ref", None)

        @staticmethod
        def _compute_slot_sources(controller: Controller) -> dict[str, tuple]:
            sources: dict[str, tuple] = {}
            for idx, name in sorted(controller.buttons.items()):
                slot = canonical_slot(name)
                if slot and slot not in sources:
                    sources[slot] = ("button", idx)
            for key, name in sorted(controller.axis_buttons.items()):
                slot = canonical_slot(name)
                if slot and slot not in sources:
                    sources[slot] = ("axis", key, key // 2)
            return sources

        def _slot_info(self) -> dict[str, dict]:
            profile = self._parent_profile()
            info: dict[str, dict] = {}
            for slot in SLOTS:
                source = self.slot_sources.get(slot.id)
                if source is None:
                    info[slot.id] = {
                        "title": slot.short,
                        "subtitle": "",
                        "state": "empty",
                        "tooltip": f"{slot.id}: not mapped on this controller.",
                    }
                    continue
                if source[0] == "button":
                    idx = source[1]
                    name = self.controller.buttons.get(idx, "")
                    action = profile.get(self.state, idx) if profile is not None else ""
                    overridden = bool(
                        profile is not None and profile.bindings.get((self.state, idx))
                    )
                else:
                    key, axis = source[1], source[2]
                    name = self.controller.axis_buttons.get(key, "")
                    role = profile.axes_bindings.get(axis, "") if profile is not None else ""
                    if role == "Buttons":
                        action = profile.get(self.state, 100 + key) if profile is not None else ""
                        overridden = bool(
                            profile is not None and profile.bindings.get((self.state, 100 + key))
                        )
                    elif role == "Focus":
                        action = "Focus " + slot.id.replace("D-Pad ", "")
                        overridden = False
                    else:
                        action = role
                        overridden = False
                if action:
                    state = "custom" if overridden else "mapped"
                else:
                    state = "empty"
                title = name if 0 < len(name) <= 6 else slot.short
                subtitle = action or "Unassigned"
                help_text = ACTION_HELP.get(action, "")
                source_label = input_label(source[1] if source[0] == "button" else 100 + source[1])
                tooltip = (
                    f"{slot.id} — {name} ({source_label})\n"
                    f"Action: {action or 'Unassigned'}\n"
                    f"{help_text}\n"
                    + ("Overridden on this screen" if overridden else "Inherited" if action else "")
                )
                info[slot.id] = {
                    "title": title,
                    "subtitle": subtitle,
                    "state": state,
                    "tooltip": tooltip,
                }
            return info

        def _parent_profile(self):
            page = self._controls_page()
            if page is not None:
                return page.get_profile()
            return None

        def refresh_diagram(self) -> None:
            self.diagram.set_slot_info(self._slot_info())

        def _reset_card_highlight(self, index: int) -> None:
            card = self.cards.get(index)
            if card is not None:
                try:
                    card.setStyleSheet(_card_style())
                except RuntimeError:
                    pass

        def on_slot_clicked(self, slot_id: str) -> None:
            source = self.slot_sources.get(slot_id)
            if source is None:
                return
            if source[0] == "button":
                index = source[1]
            else:
                key = source[1]
                page = self._controls_page()
                profile = page.get_profile() if page is not None else None
                role = profile.axes_bindings.get(source[2], "") if profile is not None else ""
                if role != "Buttons":
                    return
                index = 100 + key
            card = self.cards.get(index)
            if card is None:
                return
            self.scroll.ensureWidgetVisible(card)
            self.cards[index].setStyleSheet(_card_style(highlight=True))
            QTimer.singleShot(
                700,
                lambda index=index: self._reset_card_highlight(index),
            )
            combo = self.combos.get(index)
            if combo is not None:
                combo.setFocus(Qt.FocusReason.OtherFocusReason)

    class QuickSelectActions(QWidget):
        """Contains checkboxes to add actions to quick select for a state."""

        column_count = 3

        def __init__(self, parent: ContankiConfig) -> None:
            super().__init__(parent)
            self.get_profile = parent.get_profile
            self.custom_actions = parent.get_custom_actions()
            layout = QVBoxLayout(self)
            layout.setContentsMargins(6, 6, 6, 6)
            layout.addWidget(
                _muted_label(
                    "Tick up to 8 actions for each screen. They appear in the radial "
                    "Quick Select menu, opened by the Toggle/Show Quick Select action.",
                    self,
                )
            )
            scroll = QScrollArea(self)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            content = QWidget()
            content_layout = QVBoxLayout(content)
            content_layout.setSpacing(10)
            scroll.setWidget(content)
            layout.addWidget(scroll, 1)
            self.checkboxes: dict[State, list[QCheckBox]] = dict()
            state_list: list[State] = ["deckBrowser", "overview", "review"]
            for state in state_list:
                content_layout.addWidget(self.setup_group(state, content))
            content_layout.addStretch(1)

        def setup_group(self, state: State, parent: QWidget) -> QGroupBox:
            """Adds all the checkboxes to the groupbox."""
            group = QGroupBox(states[state], parent)
            combos = []
            actions = list(
                dict.fromkeys(QUICK_SELECT_ACTIONS[state] + list(self.custom_actions))
            )
            selected = self.get_profile().quick_select["actions"][state]
            for action in actions:
                checkbox = QCheckBox(action, group)
                checkbox.setChecked(action in selected)
                help_text = ACTION_HELP.get(action, "")
                if help_text:
                    checkbox.setToolTip(help_text)
                qconnect(checkbox.stateChanged, partial(self.on_change, action, state))
                combos.append(checkbox)
            self.checkboxes[state] = combos

            layout = QGridLayout(group)
            for i, action_check in enumerate(combos):
                layout.addWidget(
                    action_check, i // self.column_count, i % self.column_count
                )
            self._update_enabled(state)
            return group

        def _update_enabled(self, state: State) -> None:
            actions = self.get_profile().quick_select["actions"][state]
            for combo in self.checkboxes[state]:
                combo.setEnabled(len(actions) < 8 or combo.text() in actions)

        def on_change(self, action: str, state: State, checked: bool) -> None:
            """Updates the profile with actions to include in the quick select menu."""
            actions = self.get_profile().quick_select["actions"][state]
            if checked and action not in actions:
                if len(actions) >= 8:
                    sender = self.sender()
                    if isinstance(sender, QCheckBox):
                        sender.setChecked(False)
                    return
                actions.append(action)
            elif not checked and action in actions:
                actions.remove(action)
            self._update_enabled(state)


class ControllerPage(QWidget):
    """Controller layout / mapping page with a graphical gamepad."""

    info = (
        "Use this page to give physical buttons clear names and bind them to the "
        "standard gamepad layout. Press a button to see where it is mapped. For a "
        "generic gamepad click a button on the drawing and pick its physical input "
        "from the picker below, or press a physical button and then click its place "
        "on the drawing. Everything can be done with the mouse alone."
    )
    GRID_WIDTH = 2

    def __init__(self, parent: ContankiConfig, controller: Controller) -> None:
        super().__init__(parent)
        self._parent = parent
        self.get_profile = parent.get_profile
        self.setObjectName("controller_page")
        self.controller = controller.copy()
        self.is_generic = controller.name.startswith("Generic Gamepad")
        self.learning_slot: str | None = None
        self.selected_input: int | None = None
        self._picker_slot: str | None = None
        self._pressed_slot: str | None = None
        self._dirty = False
        self.cards: dict[int, QFrame] = {}
        self.icons: dict[int, ButtonIcon] = {}
        self.combos: dict[int, QComboBox] = {}
        contanki = getattr(parent, "contanki", None)
        self.num_buttons = max(
            int(getattr(contanki, "len_buttons", 0) or 0),
            (max(self.controller.buttons) + 1) if self.controller.buttons else 0,
        )
        self.num_axes = max(
            int(getattr(contanki, "len_axes", 0) or 0),
            (max(self.controller.axes) + 1) if self.controller.axes else 0,
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)
        self._init_top_bar(layout)

        self.summary = _muted_label(self.info, self)
        layout.addWidget(self.summary)

        self.diagram = GamepadDiagram(self)
        self.diagram.slotClicked.connect(self.on_slot_clicked)
        layout.addWidget(self.diagram)

        hint_row = QHBoxLayout()
        self.hint = _muted_label("", self)
        hint_row.addWidget(self.hint, 1)
        self.clear_button = Button(self, "Clear selected slot", self.clear_selected_slot)
        self.clear_button.setToolTip(
            "Unmap the slot selected on the drawing (restores the generic input name)."
        )
        hint_row.addWidget(self.clear_button)
        layout.addLayout(hint_row)

        self.picker_row = QFrame(self)
        self.picker_row.setObjectName("pickerRow")
        self.picker_row.setStyleSheet(_card_style())
        picker_layout = QHBoxLayout(self.picker_row)
        picker_layout.setContentsMargins(10, 8, 10, 8)
        picker_layout.setSpacing(8)
        self.picker_label = QLabel("Physical input:", self.picker_row)
        self.picker_label.setStyleSheet("font-weight: 600;")
        picker_layout.addWidget(self.picker_label)
        self.picker_combo = QComboBox(self.picker_row)
        self.picker_combo.setMinimumWidth(280)
        self.picker_combo.setToolTip(
            "Pick the physical button or axis direction that should act as the "
            "selected button on the gamepad drawing."
        )
        self.picker_combo.activated.connect(self._on_picker_activated)
        picker_layout.addWidget(self.picker_combo, 1)
        self.picker_cancel = Button(self.picker_row, "Cancel", self._cancel_slot)
        self.picker_cancel.setToolTip("Cancel slot mapping.")
        picker_layout.addWidget(self.picker_cancel)
        self.picker_row.setVisible(False)
        layout.addWidget(self.picker_row)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        grid = QGridLayout(content)
        grid.setSpacing(8)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self.scroll = scroll
        self.fill_grid(grid)
        self.refresh_all()

    def _init_top_bar(self, page_layout: QVBoxLayout) -> None:
        row = QHBoxLayout()
        controller_name = self.controller.name
        if controller_name in DEFAULT_CONTROLLERS:
            controller_name += " (Custom)"
        self.controller_name = QTextEdit(controller_name, self)
        self.controller_name.setFixedHeight(32)
        self.controller_name.setToolTip(
            "Name saved for this controller layout. Change it to keep a custom copy."
        )
        row.addWidget(self.controller_name, 1)
        self.save_button = Button(self, "Save", self.save)
        self.save_button.setToolTip("Save this controller mapping as a custom controller.")
        row.addWidget(self.save_button)
        self.delete_button = Button(self, "Delete", self.delete)
        self.delete_button.setToolTip("Delete the saved custom controller mapping.")
        row.addWidget(self.delete_button)
        self.reset_button = Button(self, "Reset", self._parent.reload)
        self.reset_button.setToolTip("Discard unsaved mapping changes.")
        row.addWidget(self.reset_button)
        page_layout.addLayout(row)

    def update_icon(self, input_index: int) -> None:
        icon = self.icons.get(input_index)
        if icon is None:
            return
        name = input_name_at(self.controller, input_index)
        if not name:
            name = default_name_for_input(self.controller, input_index)
        icon._pixmap = get_button_icon(self.controller, name)
        icon.resizeEvent(None)

    def fill_grid(self, layout: QGridLayout) -> None:
        for input_index, card in list(self.cards.items()):
            card.setParent(None)
            card.deleteLater()
        self.cards.clear()
        self.icons.clear()
        self.combos.clear()

        generic_choices = ["Not Assigned", *MAPPING_SLOTS]
        dpad_choices = ["Not Assigned", "D-Pad Up", "D-Pad Down", "D-Pad Left", "D-Pad Right"]
        parent_controller = self.controller.parent
        known_button_names = ["Not Assigned", *sorted(set(parent_controller.buttons.values()))]
        known_axis_names = ["Not Assigned", *sorted(set(parent_controller.axis_buttons.values()))]
        if not known_axis_names[1:]:
            known_axis_names = ["Not Assigned", *sorted(set(parent_controller.axes.values()))]

        inputs: list[tuple[int, str, list[str]]] = []
        for idx in range(self.num_buttons):
            if self.is_generic:
                choices = list(generic_choices)
            else:
                choices = list(known_button_names)
            inputs.append((idx, f"B{idx}", choices))
        if self.is_generic:
            for axis in range(self.num_axes):
                for sign_key in (0, 1):
                    key = axis * 2 + sign_key
                    label = f"A{axis}{'-' if sign_key == 0 else '+'}"
                    inputs.append((100 + key, label, list(dpad_choices)))
        else:
            for key in sorted(self.controller.axis_buttons):
                axis = key // 2
                label = "A%d%s" % (axis, "-" if key % 2 == 0 else "+")
                inputs.append((100 + key, label, list(known_axis_names)))

        row = col = 0
        for input_index, input_id, choices in inputs:
            name = input_name_at(self.controller, input_index)
            display = name or "Not Assigned"
            if display not in choices:
                choices.append(display)
            card = ClickableFrame(
                layout.parentWidget(),
                lambda idx=input_index: self.select_input(idx),
            )
            card.setObjectName("controllerCard")
            card.setStyleSheet(_card_style())
            card.setToolTip(
                "Click this card (or press the physical input) and then click a "
                "button on the gamepad drawing to bind this input there."
            )
            card_layout = QHBoxLayout(card)
            card_layout.setContentsMargins(8, 6, 8, 6)
            card_layout.setSpacing(10)
            icon = ButtonIcon(card, name or default_name_for_input(self.controller, input_index), self.controller)
            icon.setFixedSize(48, 48)
            icon.resizeEvent(None)
            icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            text_layout = QVBoxLayout()
            text_layout.setSpacing(3)
            title = QLabel(f"{input_id} — physical input {input_index if input_index < 100 else 'axis ' + str((input_index - 100) // 2)}", card)
            title.setStyleSheet("font-weight: 600;")
            title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            combo = QComboBox(card)
            combo.addItems(choices)
            combo.setCurrentText(display)
            combo.setMaximumWidth(280)
            combo.setToolTip(
                "Choose the semantic name for this physical input. "
                "For generic controllers, A/B/X/Y and D-pad slots are used by the "
                "graphical gamepad and default focus workflow."
            )
            qconnect(
                combo.currentTextChanged,
                partial(self.on_combo_changed, input_index),
            )
            text_layout.addWidget(title)
            text_layout.addWidget(combo)
            card_layout.addWidget(icon)
            card_layout.addLayout(text_layout, 1)
            layout.addWidget(card, row, col)
            self.cards[input_index] = card
            self.icons[input_index] = icon
            self.combos[input_index] = combo
            col += 1
            if col == self.GRID_WIDTH:
                col = 0
                row += 1
        bottom = _muted_label(self.info, layout.parentWidget())
        layout.addWidget(bottom, row + 1, 0, 1, self.GRID_WIDTH)

    def _diagram_info(self) -> dict[str, dict]:
        info: dict[str, dict] = {}
        selected_slot = None
        if self.selected_input is not None:
            selected_name = input_name_at(self.controller, self.selected_input)
            selected_slot = canonical_slot(selected_name) if selected_name else None
        for slot in SLOTS:
            source = find_input_for_slot(self.controller, slot.id)
            if source is not None:
                name = input_name_at(self.controller, source)
                if slot.id == self.learning_slot:
                    state = "learning"
                elif slot.id == selected_slot or slot.id == self._pressed_slot:
                    state = "selected"
                else:
                    state = "mapped"
                info[slot.id] = {
                    "title": slot.short,
                    "subtitle": input_label(source),
                    "state": state,
                    "tooltip": f"{slot.id}: {name}\nPhysical input: {input_label(source)}",
                }
            else:
                state = "learning" if slot.id == self.learning_slot else "empty"
                if slot.id == selected_slot:
                    state = "selected"
                info[slot.id] = {
                    "title": slot.short,
                    "subtitle": "",
                    "state": state,
                    "tooltip": f"{slot.id}: not mapped. Click then press a controller input.",
                }
        return info

    def refresh_diagram(self) -> None:
        self.diagram.set_slot_info(self._diagram_info(), self.learning_slot)

    def _selected_slot(self) -> str | None:
        if self.selected_input is None:
            return None
        name = input_name_at(self.controller, self.selected_input)
        return canonical_slot(name) if name else None

    def update_hint(self) -> None:
        if self.is_generic:
            if self.learning_slot:
                self.hint.setText(
                    f"Selected slot: {self.learning_slot}. Choose its physical input in "
                    "the picker below, or press that button/axis on your controller. "
                    "Click the slot again to cancel."
                )
            elif self.selected_input is not None:
                name = input_name_at(self.controller, self.selected_input) or default_name_for_input(
                    self.controller, self.selected_input
                )
                self.hint.setText(
                    f"Detected input {input_label(self.selected_input)} ({name}) is selected. "
                    "Click the matching button on the gamepad drawing to bind this input "
                    "there, or press another input. Click the same card to cancel."
                )
            else:
                self.hint.setText(
                    "Click a button on the drawing, then choose its physical input from "
                    "the picker below or press that physical button on your controller. "
                    "You can also click an input card below and then click its place on "
                    "the drawing. Axis inputs can be mapped to D-pad directions."
                )
        else:
            self.hint.setText(
                "This drawing shows which physical input is mapped to each standard "
                "button. Click a slot to jump to its mapping below."
            )
        self.clear_button.setVisible(self.is_generic)
        clear_slot = self.learning_slot or self._selected_slot()
        self.clear_button.setEnabled(
            bool(clear_slot)
            and find_input_for_slot(self.controller, clear_slot or "") is not None
        )
        self._update_picker()

    def refresh_inputs(self) -> None:
        for input_index, combo in self.combos.items():
            name = input_name_at(self.controller, input_index)
            display = name or "Not Assigned"
            combo.blockSignals(True)
            if combo.findText(display) < 0:
                combo.addItem(display)
            combo.setCurrentText(display)
            combo.blockSignals(False)
            self.update_icon(input_index)

    def refresh_all(self) -> None:
        self.refresh_inputs()
        self.refresh_diagram()
        self.update_hint()

    def _style_card(self, input_index: int) -> None:
        card = self.cards.get(input_index)
        if card is not None:
            try:
                card.setStyleSheet(
                    _card_style(highlight=input_index == self.selected_input)
                )
            except RuntimeError:
                pass

    def _apply_card_styles(self) -> None:
        for input_index in self.cards:
            self._style_card(input_index)

    def _flash_card(self, input_index: int) -> None:
        card = self.cards.get(input_index)
        if card is None:
            return
        self.scroll.ensureWidgetVisible(card)
        card.setStyleSheet(_card_style(highlight=True))
        QTimer.singleShot(700, lambda idx=input_index: self._style_card(idx))

    def _refresh_dpad_flags(self) -> None:
        self.controller.dpad_buttons = self.controller.get_dpad_buttons()
        names = set(self.controller.buttons.values())
        self.controller.has_dpad = self.controller.dpad_buttons is not None or bool(
            names & {"D-Pad Up", "D-Pad Down", "D-Pad Left", "D-Pad Right"}
        )

    def _update_axis_name(self, axis: int) -> None:
        neg = self.controller.axis_buttons.get(axis * 2, "")
        pos = self.controller.axis_buttons.get(axis * 2 + 1, "")
        names = {neg, pos}
        if names & {"D-Pad Left", "D-Pad Right"}:
            self.controller.axes[axis] = "D-Pad Horizontal"
        elif names & {"D-Pad Up", "D-Pad Down"}:
            self.controller.axes[axis] = "D-Pad Vertical"

    def _clear_input(self, input_index: int) -> None:
        old_name = input_name_at(self.controller, input_index)
        if self.selected_input == input_index:
            self.selected_input = None
        set_input_name(
            self.controller,
            input_index,
            default_name_for_input(self.controller, input_index),
        )
        profile = self._parent.get_profile()
        if profile is not None:
            for key in list(profile.bindings):
                if key[1] == input_index:
                    del profile.bindings[key]
            if input_index >= 100:
                self._update_axis_name((input_index - 100) // 2)
        self._refresh_dpad_flags()
        self._dirty = True
        self.refresh_all()
        self._apply_card_styles()
        self._sync_other_pages()

    def _sync_other_pages(self) -> None:
        try:
            self._parent.options_page.axis_roles.setup()
            self._parent.options_page.quick_select.setup()
            self._parent.controls_page.update_tabs()
        except Exception:
            pass

    def assign_slot(self, slot_id: str, input_index: int, selected: bool = False) -> None:
        """Assign a physical input (button or axis direction) to a graph slot."""
        if slot_id not in MAPPING_SLOTS or input_index < 0:
            return
        if input_index >= 100 and slot_id not in (
            "D-Pad Up",
            "D-Pad Down",
            "D-Pad Left",
            "D-Pad Right",
        ):
            self.hint.setText(
                "Axis inputs can only be mapped to D-pad slots. Choose a button for "
                f"{slot_id}, or select D-pad Up/Down/Left/Right."
            )
            return
        old_name = input_name_at(self.controller, input_index)
        existing = find_input_for_slot(self.controller, slot_id)
        if existing == input_index:
            self.learning_slot = None
            self.selected_input = None
            self.refresh_all()
            return
        set_input_name(self.controller, input_index, slot_id)
        if existing is not None:
            old_slot = canonical_slot(old_name) if old_name else None
            if (
                old_slot
                and old_name
                and not old_name.startswith(("Button ", "Axis "))
            ):
                set_input_name(self.controller, existing, old_name)
            else:
                set_input_name(
                    self.controller,
                    existing,
                    default_name_for_input(self.controller, existing),
                )
            if existing >= 100:
                self._update_axis_name((existing - 100) // 2)
        profile = self._parent.get_profile()
        if profile is not None:
            for key in list(profile.bindings):
                if key[1] == input_index:
                    del profile.bindings[key]
            if input_index < 100:
                action = SLOT_DEFAULT_ACTION.get(slot_id, "")
                if action:
                    profile.update_binding("all", input_index, action)
            else:
                axis = (input_index - 100) // 2
                profile.axes_bindings[axis] = "Focus"
                self._update_axis_name(axis)
            if existing is not None:
                existing_name = input_name_at(self.controller, existing)
                existing_slot = canonical_slot(existing_name) if existing_name else None
                for key in list(profile.bindings):
                    if key[1] == existing:
                        del profile.bindings[key]
                if existing_slot and existing < 100:
                    action = SLOT_DEFAULT_ACTION.get(existing_slot, "")
                    if action:
                        profile.update_binding("all", existing, action)
        self._refresh_dpad_flags()
        self.learning_slot = None
        self.selected_input = None
        self._pressed_slot = None
        self._dirty = True
        self.refresh_all()
        self._apply_card_styles()
        self._sync_other_pages()

    def _slot_candidates(self, slot_id: str) -> list[int]:
        inputs = list(range(self.num_buttons))
        if slot_id in ("D-Pad Up", "D-Pad Down", "D-Pad Left", "D-Pad Right"):
            for axis in range(self.num_axes):
                inputs.extend((100 + axis * 2, 100 + axis * 2 + 1))
        return inputs

    def _update_picker(self) -> None:
        slot_id = self.learning_slot if self.is_generic else None
        if not slot_id:
            self.picker_row.setVisible(False)
            self._picker_slot = None
            return
        self._picker_slot = slot_id
        self.picker_row.setVisible(True)
        self.picker_label.setText(f"Physical input for {slot_id}:")
        current = find_input_for_slot(self.controller, slot_id)
        self.picker_combo.blockSignals(True)
        self.picker_combo.clear()
        self.picker_combo.addItem("Choose physical input…", -1)
        selected_index = 0
        for input_index in self._slot_candidates(slot_id):
            name = input_name_at(self.controller, input_index) or default_name_for_input(
                self.controller, input_index
            )
            marker = "✓ " if input_index == current else ""
            self.picker_combo.addItem(
                f"{marker}{input_label(input_index)} — {name}", input_index
            )
            if input_index == current:
                selected_index = self.picker_combo.count() - 1
        self.picker_combo.setCurrentIndex(selected_index)
        self.picker_combo.blockSignals(False)

    def _on_picker_activated(self, index: int) -> None:
        slot_id = self.learning_slot
        input_index = self.picker_combo.itemData(index)
        if not slot_id or input_index is None or int(input_index) < 0:
            return
        QTimer.singleShot(
            0, lambda slot=slot_id, idx=int(input_index): self.assign_slot(slot, idx)
        )

    def _cancel_slot(self) -> None:
        self.learning_slot = None
        self.refresh_diagram()
        self.update_hint()

    def select_input(self, input_index: int) -> None:
        """Select a detected physical input for input-first graphical rebinding."""
        if not self.is_generic or input_index not in self.cards:
            return
        self.learning_slot = None
        self._pressed_slot = None
        self.selected_input = (
            None if self.selected_input == input_index else input_index
        )
        self._apply_card_styles()
        self.refresh_diagram()
        self.update_hint()

    def on_combo_changed(self, input_index: int, text: str) -> None:
        name = "" if text in ("", "Not Assigned") else text
        if self.is_generic:
            if not name:
                self._clear_input(input_index)
                return
            slot = canonical_slot(name)
            if slot is None or slot not in MAPPING_SLOTS:
                self.refresh_inputs()
                return
            self.assign_slot(slot, input_index)
            return
        set_input_name(self.controller, input_index, name)
        self._dirty = True
        self.update_icon(input_index)
        self.refresh_diagram()

    def on_slot_clicked(self, slot_id: str) -> None:
        if not self.is_generic:
            source = find_input_for_slot(self.controller, slot_id)
            if source is not None:
                self._flash_card(source)
            return
        if slot_id not in MAPPING_SLOTS:
            return
        if self.selected_input is not None:
            self.assign_slot(slot_id, self.selected_input)
            return
        if self.learning_slot == slot_id:
            self.learning_slot = None
            self.refresh_diagram()
            self.update_hint()
            return
        self.learning_slot = slot_id
        self.refresh_diagram()
        self.update_hint()
        try:
            self.picker_combo.setFocus(Qt.FocusReason.OtherFocusReason)
        except RuntimeError:
            pass

    def clear_selected_slot(self) -> None:
        slot_id = self.learning_slot or self._selected_slot()
        if not slot_id:
            return
        source = find_input_for_slot(self.controller, slot_id)
        if source is not None:
            self._clear_input(source)
        self.learning_slot = None
        self.selected_input = None
        self.refresh_all()
        self._apply_card_styles()

    def on_controller_input(self, input_index: int, pressed: bool) -> bool:
        """Highlight a pressed input and optionally select it for rebinding.

        Returns True when the physical button press was consumed by the mapping
        page so Contanki does not also run its normal action in the dialog.
        """
        if not pressed:
            if self._pressed_slot is not None:
                self._pressed_slot = None
                self.refresh_diagram()
            return False
        if self.learning_slot is not None:
            self._flash_card(input_index)
            self.assign_slot(self.learning_slot, input_index)
            return True
        if input_index >= 100:
            # Axis movement is also pointer movement; do not treat a moving
            # stick as a rebinding selection unless a slot is learning.
            return False
        self._flash_card(input_index)
        name = input_name_at(self.controller, input_index)
        profile = self._parent.get_profile()
        action = (
            profile.get("config", input_index) if profile is not None else ""
        )
        if action == "Click":
            self.refresh_diagram()
            return False
        self._pressed_slot = canonical_slot(name) if name else None
        if self.is_generic:
            self.selected_input = input_index
            self._pressed_slot = None
            self._apply_card_styles()
            self.update_hint()
        self.refresh_diagram()
        return True

    def _prepare_controller_for_save(self) -> None:
        name = self.controller_name.toPlainText().strip() or self.controller.name
        if name == self.controller.parent.name or name in DEFAULT_CONTROLLERS:
            if not name.endswith(" (Custom)"):
                name += " (Custom)"
        self.controller.name = name
        self.controller.is_custom = True

    def _write_controller(self) -> None:
        self._prepare_controller_for_save()
        with open(dbg(self.path), "w", encoding="utf8") as file:
            file.write(self.controller.to_json())
        profile = self._parent.get_profile()
        if profile is not None:
            profile.controller = self.controller
        self._dirty = False

    def apply_changes(self) -> None:
        if self._dirty:
            self._write_controller()

    def save(self) -> None:
        """Save changes to a custom controller file and reload the page."""
        self._write_controller()
        self._parent.reload()

    def delete(self) -> None:
        """Delete the current controller."""
        if os.path.exists(self.path):
            os.remove(self.path)
        self._parent.reload()

    @property
    def path(self) -> str:
        """Return the path to the current controller."""
        return os.path.join(
            user_files_path,
            "custom_controllers",
            slugify(self.controller.name) + ".json",
        )
