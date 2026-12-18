"""
Maps states to available actions and actions to functions.
"""

from __future__ import annotations
from functools import partial
from typing import Any, Callable

from aqt import mw, Qt
from aqt.utils import tooltip

try:
    from anki.utils import is_mac
except ImportError:
    is_mac = False

from .funcs import (
    focus_main_window,
    focus_move,
    undo,
    redo,
    back,
    forward,
    on_enter,
    toggle_fullscreen,
    change_volume,
    key_press,
    click_release,
    previous_card_info,
    card_info,
    build_cycle_flag,
    collapse_deck,
    choose_deck,
    scroll_build,
    hide_cursor,
    select,
    click,
    on_options,
    _pass,
    Ctrl,
    Shift,
    RightButton,
    toggle_image_occlusion_masks,
    zoom_in,
    zoom_out,
    reset_zoom,
)

assert mw is not None


def _smooth_scroll(direction: bool, scroll: bool) -> None:
    mw.contanki.smooth_scroll(direction, scroll)  # type: ignore[attr-defined]


def check_filter(func: Callable) -> Callable:
    """Wrapper/decorator to check that the current deck is filtered."""

    def wrapper(*args, **kwargs):
        assert mw is not None and mw.col is not None
        if mw.col.decks.is_filtered(mw.col.decks.get_current_id()):
            func(*args, **kwargs)
        else:
            tooltip("This action can only be done on filtered decks")

    return wrapper


# fmt: off
button_actions: dict[str, Callable[[], Any]] = {
    # pylint: disable=protected-access
    # pylint: disable=line-too-long
    "": _pass,  # handle unmapped buttons
    "Show Quick Select": _pass,
    "Toggle Quick Select": _pass,

    # Common
    "Sync":                     mw.onSync,
    "Go to Overview":           partial(mw.moveToState, "overview"),
    "Go to Main Screen":        partial(mw.moveToState, "deckBrowser"),
    "Go to Review":             partial(mw.moveToState, "review"),
    "Open Browser":             mw.onBrowse,
    "Open Statistics":          mw.onStats,
    "Undo":                     undo,
    "Redo":                     redo,
    "Back":                     back,
    "Forward":                  forward,
    "Enter":                    on_enter,                               # Mostly Works
    "Fullscreen":               toggle_fullscreen,
    "Volume Up":                partial(change_volume, True),           # Works on Mac
    "Volume Down":              partial(change_volume, False),          # Works on Mac
    "Add Notes":                mw.onAddCard,
    "Preferences":              mw.onPrefs,
    "Quit":                     mw.close,
    "Hide Cursor":              hide_cursor,

    # UI
    # "Menubar":                  mw.menuWidget().setFocus,               # Doesn't Work
    # "Focus Main Window":        mw.window().activateWindow,             # Doesn't Work
    "Click":                    click,                                    # Mostly works
    "Secondary Click":          partial(click, button=RightButton),
    "Select Next":              partial(key_press, Qt.Key.Key_Tab),
    "Select Previous":          partial(key_press, Qt.Key.Key_Tab, Shift),
    "Select":                   select,
    "Switch Window":            mw.focusNextChild,                        # Not Tested
    "Escape":                   partial(key_press, Qt.Key.Key_Escape),
    "Up":                       partial(key_press, Qt.Key.Key_Up),
    "Down":                     partial(key_press, Qt.Key.Key_Down),
    "Up by 10":                 partial(key_press, Qt.Key.Key_Up, Ctrl),
    "Down by 10":               partial(key_press, Qt.Key.Key_Down, Ctrl),
    "Scroll Up":                partial(scroll_build(), 0, -2),
    "Scroll Down":              partial(scroll_build(), 0, 2),
    "Focus Up":                 partial(focus_move, "up"),
    "Focus Down":               partial(focus_move, "down"),
    "Focus Left":               partial(focus_move, "left"),
    "Focus Right":              partial(focus_move, "right"),
    "Focus Next":               partial(focus_move, "next"),
    "Focus Previous":           partial(focus_move, "prev"),
    "Scroll Up Smooth":         partial(_smooth_scroll, True, True),
    "Scroll Down Smooth":       partial(_smooth_scroll, False, True),
    "Options":                  on_options,
    "Zoom In":                  zoom_in,
    "Zoom Out":                 zoom_out,
    "Reset Zoom":               reset_zoom,                            

    # Deck Browser
    "Next Deck":                partial(choose_deck, True),
    "Previous Deck":            partial(choose_deck, False),
    "Next Due Deck":            partial(choose_deck, True, True),
    "Previous Due Deck":        partial(choose_deck, False, True),
    "Expand/Collapse":          collapse_deck,
    "Filter Deck":              mw.onCram,
    "Filter":                   mw.onCram,
    "Statistics":               mw.onStats,
    "Focus Main Window":        focus_main_window,
    "Check Database":           mw.onCheckDB,
    "Check Media":              mw.on_check_media_db,
    "Empty Cards":              mw.onEmptyCards,
    "Manage Note Types":        mw.onNoteTypes,
    "Study Deck":               mw.onStudyDeck,
    # "Export":                   mw.onExport,                              # Not Tested
    # "Import":                   mw.onImport,                              # Not Tested

    # Overview
    "Custom Study":             partial(key_press, Qt.Key.Key_C),
    "Rebuild":                  check_filter(mw.overview.rebuild_current_filtered_deck),
    "Empty":                    check_filter(mw.overview.empty_current_filtered_deck),

    # Reviewer
    "Again":                    partial(mw.reviewer._answerCard, 1),
    "Hard":                     partial(mw.reviewer._answerCard, 2),
    "Good":                     partial(mw.reviewer._answerCard, 3),
    "Easy":                     partial(mw.reviewer._answerCard, 4),
    "Suspend Card":             mw.reviewer.suspend_current_card,
    "Suspend Note":             mw.reviewer.suspend_current_note,
    "Bury Card":                mw.reviewer.bury_current_card,
    "Bury Note":                mw.reviewer.bury_current_note,
    "Flag":                     build_cycle_flag(),
    "Mark Note":                mw.reviewer.toggle_mark_on_current_note,
    "Delete Note":              mw.reviewer.delete_current_note,
    "Record Voice":             mw.reviewer.onRecordVoice,                  # Not Tested
    "Replay Voice":             mw.reviewer.onReplayRecorded,               # Not Tested
    "Card Info":                card_info,
    "Previous Card Info":       previous_card_info,
    "Pause Audio":              mw.reviewer.on_pause_audio,
    "Audio +5s":                mw.reviewer.on_seek_forward,
    "Audio -5s":                mw.reviewer.on_seek_backward,
    "Replay Audio":             mw.reviewer.replayAudio,
    "Edit Note":                mw.onEditCurrent,
    "Flip Card":                mw.reviewer.onEnterKey,
    "Set Due Date":             mw.reviewer.on_set_due,                     # Not Tested
    "Toggle IO Masks":          toggle_image_occlusion_masks,                
}

release_actions: dict[str, Callable[[], Any]] = {
    "": _pass,
    "Click": click_release,
    "Secondary Click": partial(click_release, button=RightButton),
    "Quick Select": _pass,
    "Select Next": _pass,
    "Select Previous": _pass,
    "Up": _pass,
    "Down": _pass,
    "Up by 10": _pass,
    "Down by 10": _pass,
    "Scroll Up": _pass,
    "Scroll Down": _pass,
    "Scroll Up Smooth": partial(_smooth_scroll, True, False),
    "Scroll Down Smooth": partial(_smooth_scroll, False, False),
    "Next Deck": _pass,
    "Previous Deck": _pass,
    "Next Due Deck": _pass,
    "Previous Due Deck": _pass,
}

def update_actions():
    """Update funcs to account for config changes."""
    button_actions["Flag"] = build_cycle_flag()
    button_actions["Scroll Up"] = partial(scroll_build(), 0, -2)
    button_actions["Scroll Down"] = partial(scroll_build(), 0, 2)

COMMON_ACTIONS = [
    "Undo",             "Redo",             "Hide Cursor",      "Sync",
    "Open Browser",     "Add Notes",        "Fullscreen",       "Study Deck",
    "Go to Main Screen","Go to Overview",   "Go to Review",     "Preferences",
    "Open Statistics",  "Options",          "Quit",
]

if is_mac:
    COMMON_ACTIONS.extend(["Volume Up", "Volume Down"])

UI_ACTIONS = [
    "Enter",            "Select",           "Select Next",      "Select Previous",
    "Focus Up",         "Focus Down",       "Focus Left",       "Focus Right",
    "Focus Next",       "Focus Previous",   "Forward",          "Back",
    "Click",            "Secondary Click",  "Scroll Up",        "Scroll Down",
    "Hide Cursor",      "Show Quick Select",                    "Scroll Up Smooth",
    "Scroll Down Smooth",                   "Toggle Quick Select",
]

REVIEW_ACTIONS = [
    "Again",            "Hard",             "Good",             "Easy",
    "Flip Card",        "Flag",             "Mark Note",        "Delete Note",
    "Bury Card",        "Bury Note",        "Suspend Card",     "Suspend Note",
    "Replay Audio",     "Pause Audio",      "Audio -5s",        "Audio +5s",
    "Record Voice",     "Replay Voice",     "Edit Note",        "Set Due Date",
    "Card Info",        "Previous Card Info",                   "Toggle IO Masks",
]

STATE_ACTIONS = {
    "all": ["", *COMMON_ACTIONS, *UI_ACTIONS],
    "review":   ["", *REVIEW_ACTIONS, *COMMON_ACTIONS, *UI_ACTIONS],
    "question": ["", *REVIEW_ACTIONS, *COMMON_ACTIONS, *UI_ACTIONS],
    "answer":   ["", *REVIEW_ACTIONS, *COMMON_ACTIONS, *UI_ACTIONS],

    "deckBrowser": [
        "",                     "Next Deck",            "Previous Deck",
        "Expand/Collapse",      "Next Due Deck",        "Previous Due Deck",
        *COMMON_ACTIONS,        *UI_ACTIONS,
    ],

    "overview": [
        "",                     "Next Deck",            "Previous Deck",
        "Next Due Deck",        "Previous Due Deck",    "Empty",
        "Rebuild",              "Filter Deck",          *COMMON_ACTIONS,
        *UI_ACTIONS,
    ],

    "dialog": [
        "",                     *UI_ACTIONS,            "Fullscreen",
        "Undo",                 "Redo",                 "Escape",
        "Focus Main Window",    "Switch Window",        "Up",
        "Down",                 "Up by 10",             "Down by 10",
    ],
}

ACTION_HELP: dict[str, str] = {
    "": "No action assigned.",
    "Show Quick Select": "Open the radial Quick Select menu while the button is held.",
    "Toggle Quick Select": "Open or close the radial Quick Select menu.",
    "Sync": "Synchronise the collection with AnkiWeb.",
    "Go to Overview": "Open the overview of the selected deck.",
    "Go to Main Screen": "Return to the deck list (main screen).",
    "Go to Review": "Start reviewing the selected deck.",
    "Open Browser": "Open the card browser.",
    "Open Statistics": "Open deck statistics.",
    "Undo": "Undo the last Anki operation.",
    "Redo": "Redo the last undone operation.",
    "Back": "Go back one screen (review → overview → deck list).",
    "Forward": "Go forward one screen (deck list → overview → review).",
    "Enter": "Activate the focused element; in review flip the card / answer Good.",
    "Fullscreen": "Toggle full-screen mode.",
    "Volume Up": "Increase system volume.",
    "Volume Down": "Decrease system volume.",
    "Add Notes": "Open the Add Note dialog.",
    "Preferences": "Open Anki Preferences.",
    "Quit": "Quit Anki.",
    "Hide Cursor": "Hide the virtual pointer (move it again to show it).",
    "Click": "Click at the pointer position (pointer fallback).",
    "Secondary Click": "Right-click at the pointer position (pointer fallback).",
    "Select Next": "Send Tab (move keyboard focus forward).",
    "Select Previous": "Send Shift+Tab (move keyboard focus backward).",
    "Select": "Activate the focused element or click the active web element.",
    "Switch Window": "Switch to the next Anki window.",
    "Focus Main Window": "Bring the main Anki window to the front and focus it.",
    "Escape": "Send Escape (close/cancel the current dialog or popup).",
    "Up": "Send the Up arrow key.",
    "Down": "Send the Down arrow key.",
    "Up by 10": "Send Ctrl+Up (jump up in lists).",
    "Down by 10": "Send Ctrl+Down (jump down in lists).",
    "Scroll Up": "Scroll the current page up.",
    "Scroll Down": "Scroll the current page down.",
    "Scroll Up Smooth": "Scroll up continuously while the button is held.",
    "Scroll Down Smooth": "Scroll down continuously while the button is held.",
    "Options": "Open deck options or Anki preferences depending on the screen.",
    "Zoom In": "Zoom the main web view in.",
    "Zoom Out": "Zoom the main web view out.",
    "Reset Zoom": "Reset web view zoom to 100%.",
    "Focus Up": "Move the selection to the element above.",
    "Focus Down": "Move the selection to the element below.",
    "Focus Left": "Move the selection to the element on the left.",
    "Focus Right": "Move the selection to the element on the right.",
    "Focus Next": "Move the selection to the next element.",
    "Focus Previous": "Move the selection to the previous element.",
    "Next Deck": "Select the next deck in the deck list.",
    "Previous Deck": "Select the previous deck in the deck list.",
    "Next Due Deck": "Select the next deck that has cards due.",
    "Previous Due Deck": "Select the previous deck that has cards due.",
    "Expand/Collapse": "Expand or collapse the selected deck.",
    "Filter Deck": "Create a filtered (custom study) deck.",
    "Filter": "Alias for Filter Deck (legacy profiles).",
    "Statistics": "Alias for Open Statistics (legacy profiles).",
    "Check Database": "Run Anki's Check Database tool.",
    "Check Media": "Run Anki's Check Media tool.",
    "Empty Cards": "Open the Empty Cards tool.",
    "Manage Note Types": "Open the note type manager.",
    "Study Deck": "Open the Study Deck chooser.",
    "Custom Study": "Open Custom Study for the selected deck.",
    "Rebuild": "Rebuild the current filtered deck.",
    "Empty": "Empty the current filtered deck.",
    "Again": "Answer the card Again.",
    "Hard": "Answer the card Hard.",
    "Good": "Answer the card Good.",
    "Easy": "Answer the card Easy.",
    "Suspend Card": "Suspend the current card.",
    "Suspend Note": "Suspend the current note.",
    "Bury Card": "Bury the current card until tomorrow.",
    "Bury Note": "Bury the current note until tomorrow.",
    "Flag": "Cycle through the configured card flags.",
    "Mark Note": "Toggle the marked tag on the current note.",
    "Delete Note": "Delete the current note.",
    "Record Voice": "Record a voice note.",
    "Replay Voice": "Replay the recorded voice note.",
    "Card Info": "Show information about the current card.",
    "Previous Card Info": "Show information about the previous card.",
    "Pause Audio": "Pause or resume audio playback.",
    "Audio +5s": "Seek audio forward 5 seconds.",
    "Audio -5s": "Seek audio backward 5 seconds.",
    "Replay Audio": "Replay the card audio.",
    "Edit Note": "Edit the current note.",
    "Flip Card": "Flip the card to show the answer.",
    "Set Due Date": "Change the due date of the current card.",
    "Toggle IO Masks": "Toggle Image Occlusion masks on the card.",
}


QUICK_SELECT_ACTIONS: dict[str, list[str]] = {
    "deckBrowser": [
        "Undo",             "Redo",             "Hide Cursor",      "Sync",
        "Fullscreen",       "Quit",
    ],

    "overview": [
        "Undo",             "Redo",             "Hide Cursor",      "Sync",
        "Fullscreen",       "Quit",
    ],

    "review": [
        "Undo",             "Redo",             "Hide Cursor",      "Sync",
        "Fullscreen",       "Quit",             "Card Info",        "Previous Card Info",
        "Mark Note",        "Edit Note",        "Delete Note",      "Set Due Date",
        "Bury Card",        "Bury Note",        "Suspend Card",     "Suspend Note",

    ],
}
