"""The pixel probe and the window presets, as the window offers them (D4,
SRS-077).

Each slot's image panel reads the pixel under the pointer and keeps its own
preset; this mixin puts the reading in the status bar, offers the presets as
the tool rail's window/level menu, View › Window Preset and the keys 1 to 9
and 0, and keeps the user's presets in the settings.
"""

from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QDialog, QLabel, QLineEdit, QMenu,
    QPlainTextEdit, QTextEdit,
)

from dicomviewer.app import settings_store as ss
from dicomviewer.core.window_presets import (
    ALL_MODALITIES, LUT, USER, WindowPreset, user_presets_from_json,
    user_presets_to_json, with_preset,
)
from dicomviewer.diagnostics import get_logger
from dicomviewer.platform import monospace_font
from dicomviewer.ui.window_presets_dialog import SavePresetDialog, WindowPresetsDialog

log = get_logger(__name__)

#: The keys that apply a preset to the active slot: 1 to 9, and 0 for the
#: full pixel range.
PRESET_KEYS = tuple("1234567890")
#: How long a note on the status bar stays.
NOTE_MS = 10_000
#: What the probe's width is first set from, so it does not jump as the
#: pointer moves; it widens for a longer reading and then keeps that.
PROBE_TEMPLATE = "A  x 0000  y 0000  Stored -0000  HU -0000  Shown 000"
#: Widgets whose typing the preset keys leave alone.
_TEXT_FIELDS = (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)


def _blend(fg: str, bg: str, amount: float) -> str:
    """*fg* moved *amount* of the way towards *bg*, as #rrggbb."""
    a, b = QColor(fg), QColor(bg)
    mix = [round(x + (y - x) * amount) for x, y in
           ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))]
    return QColor(*mix).name()


class ProbeLabel(QLabel):
    """The status bar's probe. It asks for the width of the widest reading
    so far, so that it keeps its place as the pointer moves and when it is
    blank, but never makes the window wider: short of room, it is cut."""

    def __init__(self):
        super().__init__()
        self.kept_width = 0

    def keep_width_of(self, text: str):
        wanted = self.fontMetrics().horizontalAdvance(text) + 12
        if wanted > self.kept_width:
            self.kept_width = wanted
            self.updateGeometry()

    def sizeHint(self) -> QSize:
        return QSize(self.kept_width, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())


class ViewingMixin:
    """The pixel probe in the status bar, and the window presets."""

    # ── Setup ─────────────────────────────────────────────────────────────────

    def _setup_probe_label(self) -> QLabel:
        """The status bar's probe: mono digits, a width that does not jump."""
        self.probe_label = ProbeLabel()
        self.probe_label.setAccessibleName("Pixel probe")
        self.probe_label.setFont(monospace_font(11))
        self.probe_label.keep_width_of(PROBE_TEMPLATE)
        #: The reading as plain text, which the label shows in two weights.
        self.probe_text = ""
        return self.probe_label

    def _setup_viewing_menu(self, view_menu: QMenu):
        """View › Pixel Probe and View › Window Preset, and the preset keys."""
        self.probe_action = QAction("Pixel &Probe", self)
        self.probe_action.setCheckable(True)
        self.probe_action.setChecked(True)
        self.probe_action.setToolTip("Show the pixel under the pointer in the status bar")
        self.probe_action.triggered.connect(
            lambda on: self.store.set(ss.PIXEL_PROBE, bool(on)))
        view_menu.addAction(self.probe_action)
        self.window_preset_menu = view_menu.addMenu("&Window Preset")
        self.window_preset_menu.aboutToShow.connect(
            lambda: self._fill_window_preset_menu(self.window_preset_menu))
        self.tool_rail.window_menu.aboutToShow.connect(
            lambda: self._fill_window_preset_menu(self.tool_rail.window_menu))
        # The keys are the window's, not the menus': a menu entry only
        # shows its key, so that the two never compete for it.
        self.preset_key_actions = []
        for key in PRESET_KEYS:
            action = QAction(f"Window preset {key}", self)
            action.setShortcut(key)
            action.triggered.connect(lambda _checked=False, key=key: self.apply_preset_key(key))
            self.addAction(action)
            self.preset_key_actions.append(action)

    def _wire_slot_viewing(self, slot):
        def save_in_slot():
            self.activate_slot(slot)
            self.save_window_preset()

        panel = slot.image_panel
        panel.probed.connect(lambda reading: self._show_probe(slot, reading))
        panel.save_preset_requested.connect(save_in_slot)

    # ── The settings ─────────────────────────────────────────────────────────

    @property
    def probe_shown(self) -> bool:
        return self.store.get(ss.PIXEL_PROBE)

    def user_window_presets(self) -> list[WindowPreset]:
        return user_presets_from_json(self.store.get(ss.WINDOW_PRESETS))

    def _apply_probe_setting(self, slots=None):
        on = self.probe_shown
        self.probe_action.setChecked(on)
        self.probe_label.setVisible(on)
        if not on:
            self._set_probe_text("")
        for slot in slots or self.slots:
            slot.image_panel.probe_enabled = on

    def _apply_window_presets(self, slots=None):
        user = self.user_window_presets()
        built_in = self.store.get(ss.BUILT_IN_PRESETS)
        for slot in slots or self.slots:
            slot.image_panel.set_window_presets(user, built_in)

    # ── The probe ────────────────────────────────────────────────────────────

    def _show_probe(self, slot, reading):
        """Say *reading*, of *slot*'s image, in the status bar; blank for None."""
        if not self.probe_shown:
            return
        if reading is None:
            self._set_probe_text("")
            return
        parts = reading.parts()
        if self.slot_layout > 1:
            parts.insert(0, ("", slot.letter))
        self._set_probe_text(parts)

    def _set_probe_text(self, parts):
        if not parts:
            self.probe_text = ""
            self.probe_label.setText("")
            return
        self.probe_text = "  ".join(f"{label} {value}".strip() for label, value in parts)
        # Labels quieter than the values: towards the bar's own background.
        muted = _blend(self._theme["status-fg"], self._theme["status-bg"], 0.2)
        self.probe_label.setText("&nbsp;&nbsp;".join(
            (f"<span style='color:{muted}'>{label}</span>&nbsp;{value}" if label
             else f"<b>{value}</b>") for label, value in parts))
        self.probe_label.keep_width_of(self.probe_text)

    # ── The presets ──────────────────────────────────────────────────────────

    def apply_preset_key(self, key: str) -> bool:
        """Key *key* applies its preset to the active slot; not while typing."""
        if isinstance(QApplication.focusWidget(), _TEXT_FIELDS) or self.pacs_shown:
            return False
        return self.image_panel.apply_preset_key(key)

    def _fill_window_preset_menu(self, menu: QMenu):
        """The active slot's presets, the one in force ticked, each with its
        key; then Save current as preset…."""
        menu.clear()
        panel = self.image_panel
        keyed = panel.preset_keys() if panel.windowable else []
        if not keyed:
            none = menu.addAction("No greyscale image in the active slot")
            none.setEnabled(False)
            return
        group = None
        for key, preset in keyed:
            kind = "file" if preset.source == LUT else preset.source
            if group is not None and kind != group:
                menu.addSeparator()
            group = kind
            text = f"{preset.name}  ·  {preset.values}"
            action = menu.addAction(f"{text}\t{key}" if key else text)
            action.setCheckable(True)
            action.setChecked(preset == panel.preset)
            action.triggered.connect(
                lambda _checked=False, p=preset, panel=panel: panel.apply_preset(p))
        menu.addSeparator()
        save = menu.addAction("Save current as preset…")
        save.setEnabled(panel.can_save_preset)
        save.triggered.connect(lambda: self.save_window_preset())

    def save_window_preset(self, name: str | None = None,
                           this_modality: bool | None = None) -> WindowPreset | None:
        """Keep the active slot's window as a preset of the user's; asked for
        a name, and for this modality or all, when *name* is None. One of the
        same name and modality is replaced. The slot then shows it in force."""
        panel = self.image_panel
        if not panel.can_save_preset:
            self.status_bar.showMessage(
                "Only a window on a greyscale image without a VOI LUT can be "
                "kept as a preset.", NOTE_MS)
            return None
        if name is None:
            answer = self._ask_window_preset(panel)
            if answer is None:
                return None
            name, this_modality = answer
        name = name.strip()
        if not name:
            return None
        wc, ww = panel.window_level()
        modality = panel.modality if this_modality and panel.modality else ALL_MODALITIES
        preset = WindowPreset(name, wc, ww, USER, modality)
        presets, replaced = with_preset(self.user_window_presets(), preset)
        self.store.set(ss.WINDOW_PRESETS, user_presets_to_json(presets))
        panel.apply_preset(preset)
        log.info("Window preset %s", "replaced" if replaced else "saved")
        self.status_bar.showMessage(
            f"{'Replaced' if replaced else 'Saved'} the window preset “{name}”"
            f" for {modality or 'all modalities'}: {preset.values}.", NOTE_MS)
        return preset

    def _ask_window_preset(self, panel) -> tuple[str, bool] | None:
        """Ask for the new preset's name and scope; None if cancelled."""
        dialog = SavePresetDialog(panel.window_readout(), panel.modality, self)
        if not self._run_dialog(dialog):
            return None
        return dialog.answer()

    def manage_window_presets(self):
        """Settings › Viewing › Window presets…: the user's presets as a
        table, and whether the built-in CT group is offered."""
        dialog = WindowPresetsDialog(self.user_window_presets(),
                                     self.store.get(ss.BUILT_IN_PRESETS), self)
        if not self._run_dialog(dialog):
            return False
        self.store.set(ss.WINDOW_PRESETS, user_presets_to_json(dialog.presets()))
        self.store.set(ss.BUILT_IN_PRESETS, dialog.built_in.isChecked())
        return True

    def _run_dialog(self, dialog: QDialog) -> bool:
        """Run *dialog* to its end; whether it was accepted."""
        return dialog.exec() == QDialog.DialogCode.Accepted.value

