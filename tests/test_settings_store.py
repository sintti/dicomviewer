"""SRS-072 — the typed settings store (Unit / Integration).

TC-SET-01 .. TC-SET-09. Each case has its own INI file, the backend that
gives every value back as a string, so the typing is exercised at its
hardest; the window cases use ``iso_settings``.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QByteArray, QSettings

from dicomviewer.app import settings_store as ss
from dicomviewer.app.window import DicomViewerApp

pytestmark = pytest.mark.usefixtures("qapp")


def _ini(tmp_path, name="settings.ini") -> QSettings:
    return QSettings(str(tmp_path / name), QSettings.Format.IniFormat)


def _reopened(settings: QSettings) -> QSettings:
    """The same file read afresh, as the next session reads it."""
    settings.sync()
    return QSettings(settings.fileName(), QSettings.Format.IniFormat)


# ── TC-SET-01 ────────────────────────────────────────────────────────────────

def test_TC_SET_01_the_catalogue():
    """AC-072-1: one entry per key, each default one its setting takes, and
    the keys the application has always used."""
    keys = [s.key for s in ss.CATALOGUE]
    assert len(keys) == len(set(keys))
    for setting in ss.CATALOGUE:
        assert setting.label
        if setting.choices is not None and setting.default is not None:
            assert setting.default in setting.choices, setting.key
    assert {"editing_enabled", "theme", "geometry", "slot_layout", "tools_side",
            "tools_shown", "explorer_root", "explorer_shown", "layout_presets",
            "splitter_state_tags_right", "tags_panel_state", "tags_panel_shown",
            "tags_panel_width", "recent_files", "pacs/session_minutes",
            "pacs_servers", "pacs_current", "diagnostics/token_key"} <= set(keys)
    assert not any(k.startswith(ss.UPDATE_PREFIX) for k in keys)


# ── TC-SET-02 ────────────────────────────────────────────────────────────────

def test_TC_SET_02_values_come_back_in_their_type(tmp_path):
    """AC-072-2: through a backend that stores text, each value reads back
    as its setting's type."""
    store = ss.SettingsStore(_ini(tmp_path))
    store.set(ss.EDITING, True)
    store.set(ss.TOOLS_SHOWN, False)
    store.set(ss.LAYOUT, 4)
    store.set(ss.RECENT_FILES, ["/one.dcm"])
    store.set(ss.THEME, "light")
    again = ss.SettingsStore(_reopened(store.qsettings))
    assert again.get(ss.EDITING) is True
    assert again.get(ss.TOOLS_SHOWN) is False
    assert again.get(ss.LAYOUT) == 4
    assert again.get(ss.RECENT_FILES) == ["/one.dcm"]      # not "/one.dcm"
    assert again.get(ss.THEME) == "light"
    assert again.get(ss.EXPLORER_SHOWN) is False           # absent: the default


# ── TC-SET-03 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("setting, raw, expected", [
    (ss.EDITING, "maybe", None),
    (ss.LAYOUT, "lots", None),
    (ss.LAYOUT, "5", None),                       # not a layout
    (ss.TOOLS_SIDE, "middle", None),
    (ss.THEME, "sepia", None),
    (ss.TAGS_STATE.for_slot("A"), "floating", None),
    (ss.PACS_SESSION_MINUTES, "9999", ss.PACS_SESSION_MINUTES.maximum),   # clamped
    (ss.PACS_SESSION_MINUTES, "0", ss.PACS_SESSION_MINUTES.minimum),
    (ss.TAGS_WIDTH.for_slot("B"), "-40", 0),
    (ss.EDITING, "1", True),
    (ss.EDITING, "off", False),
])
def test_TC_SET_03_a_value_it_does_not_take_reads_as_unset(tmp_path, setting, raw, expected):
    """AC-072-3: stored rubbish reads as absent, so the default; a number out
    of its range is brought into it."""
    settings = _ini(tmp_path)
    settings.setValue(setting.key, raw)
    store = ss.SettingsStore(_reopened(settings))
    assert store.stored(setting) == expected
    if expected is None:
        assert store.get(setting) == setting.default


# ── TC-SET-04 ────────────────────────────────────────────────────────────────

def test_TC_SET_04_absent_is_not_the_default(tmp_path):
    """AC-072-3: stored() tells a choice never made from one made: the
    editing gate (SRS-043) says where the mode came from."""
    store = ss.SettingsStore(_ini(tmp_path))
    assert store.stored(ss.EDITING) is None
    assert store.get(ss.EDITING) is False
    store.set(ss.EDITING, False)
    assert store.stored(ss.EDITING) is False


# ── TC-SET-05 ────────────────────────────────────────────────────────────────

def test_TC_SET_05_set_checks_announces_and_reset_forgets(tmp_path):
    """AC-072-4: a value a setting does not take is refused; a change is
    announced once; reset forgets the value and announces the default."""
    store = ss.SettingsStore(_ini(tmp_path))
    seen = []
    store.changed.connect(lambda key, value: seen.append((key, value)))
    with pytest.raises(ValueError):
        store.set(ss.LAYOUT, 5)
    with pytest.raises(ValueError):
        store.set(ss.TOOLS_SIDE, "middle")
    with pytest.raises(ValueError):
        store.set(ss.TAGS_STATE, "open")                  # per slot
    store.set(ss.LAYOUT, 2)
    store.set(ss.LAYOUT, 2)                               # no change, no signal
    assert seen == [("slot_layout", 2)]
    assert not store.is_default(ss.LAYOUT)
    store.reset(ss.LAYOUT)
    assert seen[-1] == ("slot_layout", 1)
    assert not store.qsettings.contains("slot_layout")
    assert store.is_default(ss.LAYOUT)
    store.reset(ss.LAYOUT)                                # nothing to forget
    assert len(seen) == 2


# ── TC-SET-06 ────────────────────────────────────────────────────────────────

def test_TC_SET_06_per_slot_keys():
    """AC-072-5: slot A keeps the plain key, as before there were slots;
    the others add their letter."""
    assert ss.TAGS_STATE.for_slot("A").key == "tags_panel_state"
    assert ss.TAGS_STATE.for_slot("C").key == "tags_panel_state_C"
    assert ss.SPLITTER.for_slot("B").key == "splitter_state_tags_right_B"
    with pytest.raises(ValueError):
        ss.THEME.for_slot("B")


# ── TC-SET-07 ────────────────────────────────────────────────────────────────

def test_TC_SET_07_bytes(tmp_path):
    """AC-072-2: a saved geometry comes back as the bytes it was; an empty
    one reads as none."""
    store = ss.SettingsStore(_ini(tmp_path))
    store.set(ss.GEOMETRY, QByteArray(b"\x01\x02geometry"))
    again = ss.SettingsStore(_reopened(store.qsettings))
    assert bytes(again.get(ss.GEOMETRY)) == b"\x01\x02geometry"
    again.qsettings.setValue(ss.GEOMETRY.key, QByteArray())
    assert again.get(ss.GEOMETRY) is None


# ── TC-SET-08 ────────────────────────────────────────────────────────────────

def test_TC_SET_08_migration(tmp_path, caplog):
    """AC-072-6: settings from before the store keep every value, lose only
    the key nothing reads, and are marked as the current version; a second
    run does nothing; settings from a newer build are left alone."""
    old = _ini(tmp_path)
    old.setValue("theme", "light")
    old.setValue("recent_files", ["/a.dcm", "/b.dcm"])
    old.setValue("slot_layout", 2)
    old.setValue("splitter_state", QByteArray(b"left-hand tags"))
    old.setValue("something/else", "kept")
    settings = _reopened(old)
    with caplog.at_level("INFO"):
        assert ss.migrate(settings) == 0
    assert "migrated from version 0 to 1" in caplog.text
    assert not settings.contains("splitter_state")
    assert int(settings.value("settings/version")) == ss.SCHEMA_VERSION
    store = ss.SettingsStore(settings)
    assert store.get(ss.THEME) == "light"
    assert store.get(ss.RECENT_FILES) == ["/a.dcm", "/b.dcm"]
    assert store.get(ss.LAYOUT) == 2
    assert settings.value("something/else") == "kept"
    assert ss.migrate(settings) == ss.SCHEMA_VERSION         # once only

    newer = _ini(tmp_path, "newer.ini")
    newer.setValue("settings/version", ss.SCHEMA_VERSION + 3)
    newer.setValue("splitter_state", QByteArray(b"whatever it means now"))
    assert ss.migrate(newer) == ss.SCHEMA_VERSION + 3
    assert newer.contains("splitter_state")
    assert int(newer.value("settings/version")) == ss.SCHEMA_VERSION + 3


# ── TC-SET-09 ────────────────────────────────────────────────────────────────

def test_TC_SET_09_a_window_opens_on_settings_from_before(qtbot, iso_settings):
    """AC-072-6, AC-072-7: a window opened on an earlier version's settings
    shows them as they were, and migrates them."""
    from dicomviewer.app import window as appmod
    before = appmod.QSettings()
    before.setValue("theme", "light")
    before.setValue("slot_layout", "2")
    before.setValue("tools_side", "left")
    before.setValue("tools_shown", "false")
    before.setValue("recent_files", "/only/one.dcm")
    before.sync()
    a = DicomViewerApp()
    qtbot.addWidget(a)
    assert a.theme.id == "light"
    assert a.slot_layout == 2
    assert a.tools_side == "left" and not a.tools_shown
    assert a._get_recent() == ["/only/one.dcm"]
    assert int(a.settings.value("settings/version")) == ss.SCHEMA_VERSION
    seen = []
    a.store.changed.connect(lambda key, value: seen.append(key))
    a.set_tools_side("right")
    assert seen == ["tools_side"]
