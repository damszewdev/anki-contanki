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


def _card_style() -> str:
    bg = "#2a2c2f" if theme_manager.night_mode else "#f7f8fa"
    border = "#4a4f57" if theme_manager.night_mode else "#d6dae0"
    return (
        f"QFrame#bindingCard, QFrame#controllerCard {{ background: {bg};"
        f" border: 1px solid {border}; border-radius: 6px; }}"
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

    def save(self) -> None:
        """Save changes, and load them. Used on close."""
        for profile in self.to_delete:
            delete_profile(profile)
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

    class ControlsTab(QWidget):
        """Shows control binding cards for a single state."""

        def __init__(self, parent: ControlsPage, state: State) -> None:
            super().__init__()
            self.state = state
            self.combos: dict[int, QComboBox] = dict()
            profile = parent.get_profile()
            controller = profile.controller
            axes_bindings = profile.axes_bindings

            outer = QVBoxLayout(self)
            outer.setContentsMargins(6, 6, 6, 6)
            outer.setSpacing(6)
            header = _muted_label(STATE_HELP.get(state, ""), self)
            outer.addWidget(header)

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
                    partial(parent.update_binding, state, index),
                )
                qconnect(
                    combo.currentTextChanged,
                    lambda text, combo=combo: combo.setToolTip(ACTION_HELP.get(text, "")),
                )
                text_layout.addWidget(name_label)
                text_layout.addWidget(combo)
                card_layout.addWidget(icon)
                card_layout.addLayout(text_layout, 1)
                grid.addWidget(card, row, col)
                self.combos[index] = combo
                col += 1
                if col == 2:
                    col = 0
                    row += 1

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
    """A widget allowing the user to modify the bindings."""

    info = (
        "Use this page if the buttons on your controller are not working as expected. "
        "Press each button on your controller, and select the correct button from the "
        "dropdown that flashes."
    )
    GRID_WIDTH = 6

    def __init__(self, parent: ContankiConfig, controller: Controller) -> None:
        super().__init__(parent)
        self._parent = parent
        self.get_profile = parent.get_profile
        self.setObjectName("controller_page")
        self.controller = controller.copy()
        layout = QGridLayout(self)
        self.init_top_bar(layout)
        self.fill_grid(layout)

    def init_top_bar(self, page_layout: QGridLayout):
        layout = QHBoxLayout()
        controller_name = self.controller.name
        if controller_name in DEFAULT_CONTROLLERS:
            controller_name += " (Custom)"
        self.controller_name = QTextEdit(controller_name, self)
        self.controller_name.setFixedHeight(32)
        self.controller_name.setToolTip(
            "Name saved for this custom controller layout. Change it to create your own copy."
        )
        contanki = getattr(self._parent, "contanki", None)
        summary = (
            f"Detected: {getattr(contanki, 'len_buttons', '?')} buttons, "
            f"{getattr(contanki, 'len_axes', '?')} axes.\n"
            "If a physical button behaves like a different symbol, pick the correct "
            "name from its dropdown (the icon flashes when you press the button)."
        )
        name_box = QVBoxLayout()
        name_box.setSpacing(3)
        name_box.addWidget(self.controller_name)
        name_box.addWidget(_muted_label(summary, self))
        name_widget = QWidget()
        name_widget.setLayout(name_box)
        page_layout.addWidget(name_widget, 0, 0, 1, self.GRID_WIDTH - 3)
        self.save_button = Button(self, "Save", self.save)
        self.save_button.setToolTip("Save this controller layout as a custom controller.")
        layout.addWidget(self.save_button)
        self.delete_button = Button(self, "Delete", self.delete)
        self.delete_button.setToolTip("Delete the saved custom controller layout.")
        layout.addWidget(self.delete_button)
        self.reset_button = Button(self, "Reset", self._parent.reload)
        self.reset_button.setToolTip("Discard unsaved mapping changes.")
        layout.addWidget(self.reset_button)
        widget = QWidget()
        widget.setLayout(layout)
        page_layout.addWidget(widget, 0, self.GRID_WIDTH - 3, 1, 3)

    def get_icon(self, index) -> ButtonIcon:
        icon = ButtonIcon(
            self,
            self.controller.buttons[index],
            self.controller,
            index,
        )
        icon.setMaximumHeight(self.icon_size)
        return icon

    def fill_grid(self, layout: QGridLayout):
        contanki = self._parent.contanki
        row = 1
        col = 0
        self.icon_size = 60 if contanki.len_buttons + contanki.len_axes < 22 else 40
        for button in range(contanki.len_buttons):
            if col == self.GRID_WIDTH:
                col = 0
                row += 1
            icon = self.get_icon(button)
            layout.addWidget(icon, row, col)
            col += 1
            layout.addWidget(self.ButtonControl(self, icon, button=button), row, col)
            col += 1
        for axis in range(contanki.len_axes):
            if col == self.GRID_WIDTH:
                col = 0
                row += 1
            icon = self.get_icon(axis + 200)
            layout.addWidget(icon, row, col)
            col += 1
            layout.addWidget(self.ButtonControl(self, icon, axis=axis), row, col)
            col += 1
        row += 1
        bottom_label = QLabel(self.info, self)
        bottom_label.setWordWrap(True)
        layout.addWidget(bottom_label, row, 0, 1, self.GRID_WIDTH)

    def save(self):
        """Save changes, and load them."""
        self.controller.is_custom = True
        self.controller.name = self.controller_name.toPlainText()
        if self.controller.name in DEFAULT_CONTROLLERS:
            self.controller.name += " (Custom)"
        with open(dbg(self.path), "w", encoding="utf8") as file:
            file.write(self.controller.to_json())
        self._parent._profile.controller = self.controller
        self._parent.reload()

    def delete(self):
        """Delete the current controller."""
        if os.path.exists(self.path):
            os.remove(self.path)
        self._parent.reload()

    @property
    def path(self):
        """Return the path to the current controller."""
        return os.path.join(
            user_files_path,
            "custom_controllers",
            slugify(self.controller.name) + ".json",
        )

    class ButtonControl(QComboBox):
        """Shows control binding options for a single button index."""

        def __init__(
            self,
            parent: ControllerPage,
            icon: ButtonIcon,
            button: int | None = None,
            axis: int | None = None,
        ) -> None:
            super().__init__(parent)
            self._parent = parent
            self.is_button = button is not None
            self.icon = icon
            self.setFixedHeight(30)
            if button is not None:
                self.index = button
            elif axis is not None:
                self.index = axis
            else:
                raise ValueError("Must provide either button or axis")
            self.addItem("Not Assigned")
            items_to_add = (
                self._parent.controller.parent.buttons
                if self.is_button
                else self._parent.controller.parent.axes
            )
            items_to_assign = (
                self._parent.controller.buttons
                if self.is_button
                else self._parent.controller.axes
            )
            self.addItems(items_to_add.values())
            if self.index in items_to_assign:
                self.setCurrentText(items_to_assign[self.index])
            else:
                self.setCurrentText("Not Assigned")
            for i in range(self.count() - 1):
                i += 1
                self.setItemIcon(
                    i,
                    QIcon(get_button_icon(self._parent.controller, self.itemText(i))),
                )
            self.setToolTip(
                "Assign the name of this physical button/axis. The flashing icon shows "
                "the input currently pressed on your controller."
            )
            self.currentIndexChanged.connect(self.update_control)
            self.update_control()

        def update_control(self):
            """Update the button icon and dropdown."""
            layout = self._parent.layout()
            if layout is None:
                return
            assignment = self.currentText()
            if assignment == "Not Assigned":
                assignment = ""
            if assignment and self.is_button:
                self._parent.controller.buttons[self.index] = assignment
            elif assignment:
                self._parent.controller.axes[self.index] = assignment
            elif self.is_button and self.index in self._parent.controller.buttons:
                del self._parent.controller.buttons[self.index]
            elif self.index in self._parent.controller.axes:
                del self._parent.controller.axes[self.index]
            new_icon = self._parent.get_icon(
                self.index if self.is_button else self.index + 200
            )
            layout.replaceWidget(self.icon, new_icon)
            self.icon.deleteLater()
            self.icon = new_icon
