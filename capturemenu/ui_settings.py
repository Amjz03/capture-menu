"""Settings page and its update/install UI state."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt
from pathlib import Path
import shutil
import tempfile
import threading

from . import (
    capture_controller,
    input_devices,
    language,
    obs_client,
    preferences,
    runtime,
    ui_theme,
    ui_widgets,
    updates,
    version,
    windows,
)


class Settings(QtWidgets.QWidget):
    """Everything in config.json that a player would want to change, on one page.
    Nothing is written until Save; then the app restarts itself (and OBS if recording changed)."""

    encoder_ready = QtCore.Signal(str)
    mics_ready = QtCore.Signal(object)       # Obs.mic_devices(), or None
    gpu_ready = QtCore.Signal(str)           # the graphics card's name, for the panel
    update_event = QtCore.Signal(dict)       # what the update check / download is doing
    update_found = QtCore.Signal(dict)       # the background check saw a newer release
    applied = QtCore.Signal(dict)            # settings saved that need no restart: main() applies them

    # read every time they're used, so saving them needs no restart
    LIVE = {"sounds", "rumble", "storage_warn_gb", "low_space_gb", "record_indicator", "mic_on", "start_with_windows"}

    def __init__(self, ctl: capture_controller.Controller):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setProperty("captureMenuPage", "settings")
        self.ctl = ctl
        self.restart = windows.restart_app          # tests swap this out
        self.encoder: str | None = None
        self.screen_px = (2560, 1440)
        self.setObjectName("viewer")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(ui_theme.GALLERY_STYLE + "QScrollArea, #rows { background: transparent; border: none; }")
        self.setFont(ui_theme.font(13))
        ui_theme.dress(self)

        # Settings fills the screen in three columns: the sections, their settings, and what they add up
        # to. The first-start page (no tabs) is the middle column alone, along the side of the screen.
        outer = QtWidgets.QHBoxLayout(self)
        outer.setContentsMargins(40, 40, 40, 40) if self.TABS else outer.setContentsMargins(48, 36, 48, 28)
        outer.setSpacing(40)
        self.side = QtWidgets.QFrame(objectName="sidePanel")
        self.side.setFixedWidth(320)
        sl = QtWidgets.QVBoxLayout(self.side)
        sl.setContentsMargins(20, 28, 20, 22)
        sl.setSpacing(6)
        self.page_title = QtWidgets.QLabel(language.tr("Settings"), objectName="vTitle")
        self.page_title.setContentsMargins(8, 0, 0, 18)
        sl.addWidget(self.page_title)
        self.tabs_row = QtWidgets.QVBoxLayout()
        self.tabs_row.setSpacing(6)
        sl.addLayout(self.tabs_row)
        sl.addStretch()
        outer.addWidget(self.side)
        middle = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(middle)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)
        outer.addWidget(middle, 1)
        self.panel = QtWidgets.QFrame(objectName="sidePanel")
        self.panel.setFixedWidth(620)
        outer.addWidget(self.panel)
        head = QtWidgets.QHBoxLayout()
        head.setSpacing(6)
        self.back_btn = ui_widgets.back_button(self.go_back)
        head.addWidget(self.back_btn, 0, Qt.AlignTop)
        head.addSpacing(18)
        titles = QtWidgets.QVBoxLayout()
        titles.setSpacing(2)
        self.title = QtWidgets.QLabel(language.tr("Settings"), objectName="vTitle")
        titles.addWidget(self.title)
        self.info = QtWidgets.QLabel(objectName="vSub")
        titles.addWidget(self.info)
        head.addLayout(titles)
        head.addStretch()
        self.defaults_btn = QtWidgets.QPushButton(language.tr("Restore defaults"))
        self.cancel_btn = QtWidgets.QPushButton(language.tr("Cancel"))
        self.save_btn = QtWidgets.QPushButton(language.tr("Save"), objectName="primary")
        for b, fn in ((self.defaults_btn, self.restore_defaults), (self.cancel_btn, self.close_settings),
                      (self.save_btn, self.save)):
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(fn)
            if b is not self.defaults_btn:
                head.addWidget(b, 0, Qt.AlignTop)
        # Restore defaults: at the foot of the sections, far from Save
        self.defaults_btn.setIcon(ui_theme.qicon("back5"))
        self.defaults_btn.setIconSize(QtCore.QSize(18, 18))
        self.save_btn.setIcon(ui_theme.qicon("check", ui_theme.DARK))
        self.save_btn.setIconSize(QtCore.QSize(18, 18))
        sl.addWidget(self.defaults_btn, 0, Qt.AlignLeft)
        lay.addLayout(head)
        # the sections, down the left: a press shows that one
        self.tabs: list[tuple[QtWidgets.QPushButton, QtWidgets.QWidget, ui_widgets.SettingsCard]] = []
        for b in self._head():
            b.installEventFilter(self)          # the D-pad reaches them from the first row

        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        holder = QtWidgets.QWidget(objectName="rows")
        outer = QtWidgets.QHBoxLayout(holder)
        outer.setContentsMargins(0, 0, 0, 0)
        column = QtWidgets.QWidget(objectName="rows")
        column.setMaximumWidth(830 if self.TABS else 920)    # spec: 820 wide cards (+ room for the focus ring)
        self.rows_layout = QtWidgets.QVBoxLayout(column)
        self.rows_layout.setContentsMargins(0, 0, 12, 0)
        self.rows_layout.setSpacing(0)
        column.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        outer.addWidget(column, 1)
        outer.addStretch(0)
        self.scroll.setWidget(holder)
        lay.addWidget(self.scroll, 1)

        # the highlighted setting, explained in full, and what the recording settings add up to
        self.details = QtWidgets.QFrame(objectName="details")
        dl = QtWidgets.QVBoxLayout(self.details)
        dl.setContentsMargins(22, 16, 22, 16)
        dl.setSpacing(4)
        self.detail_title = QtWidgets.QLabel(objectName="detailTitle")
        self.detail_text = QtWidgets.QLabel(objectName="vSub", wordWrap=True)
        self.memory = QtWidgets.QLabel(objectName="summary", wordWrap=True)
        for w in (self.detail_title, self.detail_text, self.memory):
            dl.addWidget(w)
        lay.addWidget(self.details)
        foot = QtWidgets.QHBoxLayout()
        self.hints = ui_widgets.HintBar()
        foot.addWidget(self.hints)
        foot.addStretch()
        lay.addLayout(foot)

        if self.TABS:
            self._build_panel()
            self.details.hide()         # each row explains itself; the panel adds them up
        else:
            self.side.hide()
            self.panel.hide()

        self.rows: list[ui_widgets.SettingRow] = []
        self.update: dict = {"state": "idle"}
        self.mics: tuple | None | str = "checking"   # Obs.mic_devices() once OBS has answered
        self.install = updates.run_update_installer     # tests swap this out
        self._build_rows()
        self._build_tabs()
        QtWidgets.QApplication.instance().focusChanged.connect(self._on_focus_changed)
        self.update_event.connect(self._on_update_event)
        self.update_found.connect(self._on_update_found)
        self.encoder_ready.connect(self._on_encoder)
        self.mics_ready.connect(self._on_mics)
        self.gpu_ready.connect(self._on_gpu)
        input_devices.input_mode().changed.connect(lambda _: self.update_hints())
        self.update_hints()

    # ---- what the recording settings add up to, beside the list
    def _build_panel(self):
        pl = QtWidgets.QVBoxLayout(self.panel)
        pl.setContentsMargins(28, 28, 28, 28)
        pl.setSpacing(20)
        pl.addWidget(QtWidgets.QLabel(language.tr("What you'll get"), objectName="panelTitle"))
        self.preview = ui_widgets.ClipPreview()
        self.preview.RADIUS = 18
        self.preview.setFixedHeight(300)
        pl.addWidget(self.preview)
        stats = QtWidgets.QFrame(objectName="details")
        grid = QtWidgets.QGridLayout(stats)
        grid.setContentsMargins(20, 0, 20, 0)
        grid.setVerticalSpacing(0)
        self.stat_labels: list[tuple[QtWidgets.QLabel, QtWidgets.QLabel]] = []
        for i in range(3):
            name, value = QtWidgets.QLabel(objectName="statName"), QtWidgets.QLabel(objectName="statValue")
            value.setTextFormat(Qt.RichText)
            grid.addWidget(name, i, 0)
            grid.addWidget(value, i, 1, Qt.AlignRight if not language.is_rtl() else Qt.AlignLeft)
            self.stat_labels.append((name, value))
        pl.addWidget(stats)
        pl.addWidget(self.memory)       # the same, said in one line
        self.memory.hide()
        pl.addWidget(QtWidgets.QLabel(language.tr("THIS PC"), objectName="capsTitle"))
        self.pc_rows = QtWidgets.QVBoxLayout()
        self.pc_rows.setSpacing(10)
        pl.addLayout(self.pc_rows)
        pl.addStretch()
        self._pc_shown = None

    def _fill_panel(self, cfg: dict, enc: str):
        saved = dict(self.ctl.cfg)
        saved_enc = obs_client.choose_encoder(self.encoder or "nvenc_av1", saved.get("video_codec", "auto"))
        w, h = obs_client.output_size(*self.screen_px, cfg["resolution"])
        codec = obs_client.codec_of(enc).upper().replace("H264", "H.264")
        quality = dict(next(r.choices for r in self.rows if r.key == "quality")).get(cfg["quality"], "")
        self.preview.tag = f"{h}p  ·  {cfg['fps']} FPS  ·  {quality}  ·  {codec}"
        self.preview.update()

        def mb(c, e):
            return obs_client.buffer_memory_mb(c, *self.screen_px, e)

        def badge(new, old):
            pct = round((new / old - 1) * 100) if old else 0
            if not pct:
                return ""
            return (f'&nbsp;&nbsp;<span style="background:{ui_theme.AMBER}; color:{ui_theme.DARK}; '
                    f'font-size:13px">&nbsp;{pct:+d}%&nbsp;</span>')
        now, before = mb(cfg, enc), mb(saved, saved_enc)
        minute = now / max(1, int(cfg["buffer_minutes"]))
        minute_before = before / max(1, int(saved["buffer_minutes"]))
        rows = [(language.tr("Last {n} min, on your drive (not RAM)", n=cfg["buffer_minutes"]),
                 language.tr("up to {gb} GB", gb=f"{now / 1024:.1f}") + badge(now, before)),
                (language.tr("A 1 min clip"), language.tr("about {mb} MB", mb=f"{minute:.0f}") + badge(minute, minute_before)),
                (language.tr("Discord copy"), language.tr("under 10 MB, 1080p"))]
        for (name, value), (n, v) in zip(self.stat_labels, rows):
            name.setText(n)
            value.setText(v)
        shown = (self.encoder, self._gpu)
        if shown != self._pc_shown:          # what this PC can do: the graphics card, the formats, HDR
            self._pc_shown = shown
            while self.pc_rows.count():
                item = self.pc_rows.takeAt(0)
                lay = item.layout()
                while lay is not None and lay.count():
                    w = lay.takeAt(0).widget()        # (the stretch at a line's end has no widget)
                    if w is not None:
                        w.deleteLater()
            best = obs_client.codec_of(self.encoder or "x264")
            codecs = {"av1": ["AV1", "HEVC", "H.264"], "hevc": ["HEVC", "H.264"]}.get(best, ["H.264"])
            extra = ["HDR"] if runtime.IS_WINDOWS and windows.windows_hdr() else []
            for chips in ([("monitor", self._gpu)] if self._gpu else [], [("check", c) for c in codecs + extra]):
                if not chips:
                    continue
                line = QtWidgets.QHBoxLayout()
                line.setSpacing(8)
                for icon, text in chips:
                    chip = QtWidgets.QPushButton(" " + text, objectName="pcChip")
                    chip.setIcon(ui_theme.qicon(icon, ui_theme.GREEN if icon == "check" else ui_theme.INK))
                    chip.setIconSize(QtCore.QSize(16, 16))
                    chip.setFocusPolicy(Qt.NoFocus)
                    line.addWidget(chip)
                line.addStretch()
                self.pc_rows.addLayout(line)

    def _pick_picture(self, screen: QtGui.QScreen):
        """The panel's picture: what's on the screen right now, the game or the desktop, taken each time
        the page opens, before it covers the screen (the app's own windows, the menu, left out)."""
        if not self.TABS:
            return
        ui_theme.out_of_capture(True)
        self.preview.pixmap = screen.grabWindow(0)
        ui_theme.out_of_capture(False)

    _gpu = ""

    def _on_gpu(self, name: str):
        self._gpu = name
        self._refresh()

    # ---- the rows
    def _row(self, *args, **kw) -> ui_widgets.SettingRow:
        row = ui_widgets.SettingRow(*args, **kw)
        row.stacked = self.TABS
        if self.TABS:
            row.before_focus = lambda r: self._show_section(r.parent()) if self.tabs and r.parent().isHidden() else None
        row.changed.connect(self._refresh)
        self.card.rows.addWidget(row)
        self.rows.append(row)
        return row

    TABS = True            # the sections down the side, one shown at a time (the first-start page lists them all)
    TAB_NAMES = {"RECORDING": "Recording", "DEVICES": "Screen & microphone", "CONTROLS": "Controls & shortcuts",
                 "LIBRARY": "Saving & storage", "GENERAL": "General"}
    TAB_ICONS = {"RECORDING": "video", "DEVICES": "monitor", "CONTROLS": "gamepad", "LIBRARY": "drive",
                 "GENERAL": "settings"}

    def _section(self, title: str):
        """A title, then a card that the next rows go into."""
        heading = ui_widgets.SectionTitle(title)
        self.card = ui_widgets.SettingsCard(plain=self.TABS)
        if not self.TABS:       # with tabs, the section's name is the page's title
            self.rows_layout.addWidget(heading)
        self.rows_layout.addWidget(self.card)
        self._sections = getattr(self, "_sections", []) + [(title, heading, self.card)]

    def _build_tabs(self):
        if not self.TABS:
            return
        for title, heading, card in getattr(self, "_sections", []):
            name = language.tr(self.TAB_NAMES.get(title, title))
            b = QtWidgets.QPushButton("  " + name.replace("&", "&&"), objectName="sideTab")
            b.setProperty("name", name)
            b.setIcon(ui_theme.qicon(self.TAB_ICONS.get(title, "settings")))
            b.setIconSize(QtCore.QSize(20, 20))
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, h=heading, c=card: self.jump_to(h, c))
            self.tabs_row.addWidget(b)
            self.tabs.append((b, heading, card))
        self._show_section(self.tabs[0][2])

    def _show_section(self, card: ui_widgets.SettingsCard):
        """With tabs: only that section's settings, its name as the title."""
        for b, heading, c in self.tabs:
            c.setVisible(c is card)
            b.setProperty("on", c is card)
            b.style().unpolish(b)
            b.style().polish(b)
            if c is card:
                self.title.setText(b.property("name"))
        self.scroll.verticalScrollBar().setValue(0)

    def jump_to(self, heading: QtWidgets.QWidget, card: ui_widgets.SettingsCard):
        """A tab: that section, and the highlight on its first row."""
        self._show_section(card)
        first = next((r for r in self.rows if r.parent() is card), None)
        if first is not None:
            first.setFocus(Qt.MouseFocusReason)
            self._on_focus_changed(None, first)     # the box follows at once

    def _on_focus_changed(self, _old, new):
        if not isinstance(new, ui_widgets.SettingRow) or new.window() is not self:
            return
        self._explain(new)

    def _explain(self, row: ui_widgets.SettingRow | None):
        """The box under the list: the highlighted setting's name and its whole explanation."""
        if row is None:
            return
        self.detail_title.setText(row.label)
        try:
            text = row.describe(row.value)
        except (TypeError, ValueError, KeyError):
            text = ""
        self.detail_text.setText(text)
        self.detail_text.setVisible(bool(text))

    def _build_rows(self):
        self._section("RECORDING")
        self.res_row = self._row("resolution", "Resolution", "choice", [("native", "Native")],
                                 lambda v: "Lower uses less space; Native looks sharpest")
        self._row("fps", "Frame rate", "choice", [(30, "30 FPS"), (60, "60 FPS"), (120, "120 FPS")],
                  lambda v: "60 is smooth for every game; 120 for fast shooters on a high-refresh screen",
                  custom=lambda v: language.tr("{n} FPS", n=v))
        self._row("quality", "Quality", "choice",
                  [("light", "Light"), ("balanced", "Balanced"), ("high", "High"), ("max", "Max")],
                  self._quality_text)
        self.codec_row = self._row("video_codec", "Video format", "choice",
                                   [("auto", "Auto"), ("av1", "AV1"), ("hevc", "HEVC"), ("h264", "H.264")],
                                   self._codec_text)
        self._row("buffer_minutes", "Replay buffer", "choice",
                  [(m, language.tr("{n} min", n=m)) for m in (5, 10, 15, 30, 60)], self._buffer_text,
                  custom=lambda v: language.tr("{n} min", n=v)).foot = self._lengths_foot
        self._row("voice_track", "Voice on its own track", "bool",
                  describe=lambda v: "So you can share a clip with or without your voice")
        self._row("hdr", "HDR", "choice", [("auto", "Auto"), ("off", "Off")],
                  lambda v: "HDR clips while Windows HDR is on. Shared copies get normal colours"
                  if v == "auto" else "Always normal colours (SDR)")
        self._row("colours", "Colours", "choice",
                  [("natural", "Natural"), ("soft", "Soft"), ("vivid", "Vivid"), ("max", "Max")],
                  lambda v: "Colours exactly as Windows shows them" if v == "natural"
                  else "More colour and contrast when an HDR screen is recorded in normal colours")
        self._row("record_indicator", "Recording indicator", "choice",
                  [("top-left", "Top left"), ("top-right", "Top right"), ("off", "Off")],
                  lambda v: "A small REC timer while you record by hand"
                  if v != "off" else "Nothing on screen while recording")
        self._section("DEVICES")
        # the screens and microphones are filled in by open(): they change while the app runs
        self.screen_row = self._row("capture_screen", "Recording screen", "choice",
                                    [("follow", "Follow the game")], self._screen_text)
        self.mic_row = self._row("mic_device", "Microphone", "choice",
                                 [("default", "Default")], self._mic_text)
        self._row("mic_on", "Record your microphone", "bool",
                  describe=lambda v: "Your voice goes into your clips. The menu's Mic button turns it off for now"
                  if v else "Clips have the game's sound only")
        self._section("CONTROLS")
        hk = self._row("hotkey", "Keyboard shortcut", "action",
                       describe=lambda v: "Opens the menu. Press Enter, then the new keys")
        hk.on_activate = self._listen_hotkey
        shot = self._row("hotkey_screenshot", "Screenshot shortcut", "action",
                         describe=lambda v: "Takes a screenshot without opening the menu. Enter, then the keys; "
                                            "Backspace turns it off")
        shot.on_activate = self._listen_hotkey
        rec = self._row("hotkey_record", "Record shortcut", "action",
                        describe=lambda v: "Starts or stops a recording without opening the menu. Enter, then "
                                           "the keys; Backspace turns it off")
        rec.on_activate = self._listen_hotkey
        self._row("controller_button", "Controller button", "choice",
                  [("create", "Create / View"), ("ps", "PS / Xbox button"), ("touchpad", "Touchpad"),
                   ("mute", "Mute / Share")],
                  lambda v: "The button that opens the menu, like Create on the PS5")
        self._row("controller_hold_ms", "Open the menu with", "choice", [(0, "A press"), (400, "A hold")],
                  lambda v: "Hold keeps a quick tap for the game, if it uses the same button",
                  custom=lambda v: language.tr("A hold ({n} ms)", n=v))
        self._row("double_press_seconds", "Double-press to save", "choice",
                  [(0, "Off"), (15, "15 sec"), (30, "30 sec"), (60, "1 min"), (120, "2 min")],
                  lambda v: "Press twice quickly to save without opening the menu" if v else
                  "Double-pressing does nothing extra", custom=lambda v: language.tr("{n} sec", n=v))
        self._row("rumble", "Rumble", "bool", describe=lambda v: "A short buzz on the controller when something is saved")
        self._row("sounds", "Sounds", "bool", describe=lambda v: "A short sound when something is saved")
        self._section("LIBRARY")
        # a folder Windows refused shows where captures really go (the setting itself is kept)
        in_use = lambda v: str(self.ctl.clips_dir) if self.ctl.blocked and v == str(self.ctl.blocked) else v
        folder = self._row("clips_dir", "Clips folder", "action",
                           describe=lambda v: "Windows Security protects the folder you picked, so captures "
                                              "are saved here"
                           if in_use(v) != v else "New clips go here, a folder per game. The ones in the folder "
                                                  "you used before stay there and stay in the gallery",
                           display=in_use)
        folder.on_activate = self._pick_folder
        shots = self._row("screenshots_dir", "Screenshots folder", "action",
                          describe=lambda v: "A folder per game here too",
                          display=lambda v: v or language.tr("Same as the clips folder"))
        shots.on_activate = self._pick_folder
        self._row("storage_warn_gb", "Warn me when captures pass", "choice",
                  [(0, "Never"), (50, "50 GB"), (100, "100 GB"), (200, "200 GB"), (500, "500 GB"),
                   (1000, "1 TB")], lambda v: "Only a notice. Nothing is ever deleted for you",
                  custom=lambda v: language.tr("{n} GB", n=v))
        self._row("low_space_gb", "Warn me when the drive has less than", "choice",
                  [(0, "Never"), (5, "5 GB"), (10, "10 GB"), (20, "20 GB"), (50, "50 GB")],
                  lambda v: "A notice once a day while the clips drive is this low" if v else
                  "No notice when the clips drive runs low", custom=lambda v: language.tr("{n} GB", n=v))
        self._section("GENERAL")
        self._row("start_with_windows", "Start with Windows", "bool",
                  describe=lambda v: "Capture Menu starts when you sign in" if self.ctl.engine else
                  "Capture Menu and OBS start when you sign in")
        self._row("language", "Language", "choice",
                  [("auto", "Default"), *language.LANGUAGES.items()],
                  lambda v: "Capture Menu restarts in the new language when you save")
        # not a setting: "_" keeps it out of config.json
        self.update_row = self._row("_update", "Updates", "action", describe=lambda v: self._update_describe(),
                                    display=lambda v: self._update_value())
        self.update_row.on_activate = lambda row: self.check_or_install()
        # the website, to send to anyone, and every setting back to how it came: at the end, away from Save
        share = self._row("_share", "Share Capture Menu", "action",
                          describe=lambda v: "Opens the website, to send its link to anyone",
                          display=lambda v: language.tr("Open the website"))
        share.on_activate = lambda row: QtGui.QDesktopServices.openUrl(QtCore.QUrl(version.SITE))
        defaults = self._row("_defaults", "Restore defaults", "action",
                             describe=lambda v: "Every setting back to how it came. Nothing changes until you save",
                             display=lambda v: language.tr("Restore"))
        defaults.on_activate = lambda row: self.restore_defaults()
        self.rows_layout.addStretch()

    def _plan_cfg(self) -> dict:
        return dict(self.ctl.cfg, **self.values())

    def _quality_text(self, v) -> str:
        cfg = self._plan_cfg()
        w, h = obs_client.output_size(*self.screen_px, cfg["resolution"])
        enc = obs_client.choose_encoder(self.encoder or "nvenc_av1", cfg["video_codec"])
        kbps = obs_client.pick_bitrate(enc, w, h, int(cfg["fps"]), v or "balanced")
        return language.tr("About {kbps} Kbps. Higher is sharper in fast motion and makes bigger files", kbps=f"{kbps:,}")

    def _codec_text(self, v) -> str:
        if self.encoder is None:
            return "Checking your graphics card…"
        best = obs_client.codec_of(self.encoder).upper().replace("H264", "H.264")
        used = obs_client.codec_of(obs_client.choose_encoder(self.encoder, v)).upper().replace("H264", "H.264")
        if v == "auto":
            return language.tr("{codec}, the best your graphics card can record. Shared copies are always H.264", codec=best)
        if used != (v or "").upper().replace("H264", "H.264"):
            return language.tr("Your graphics card can't record this, so {codec} is used", codec=used)
        return "H.264 plays everywhere; AV1 and HEVC make smaller files" if v == "h264" else \
            "Smaller files than H.264 at the same quality. Shared copies are always H.264"

    def _screen_text(self, v) -> str:
        if v == "follow":
            return "Records the monitor or TV the game is on"
        if windows.chosen_screen(v) is None:
            return "Not connected now, so the game's screen is recorded"
        return "Always records this screen, wherever the game is"

    def _mic_text(self, v) -> str:
        engine = self.ctl.engine
        if self.mics == "checking":
            return "Looking for microphones…" if engine else "Asking OBS which microphones it can use…"
        if self.mics == "offline":
            return ("Recording isn't running, so microphones can't be listed" if engine else
                    "OBS isn't running, so its microphones can't be listed")
        if self.mics is None:
            return ("No microphone to record · plug one in" if engine else
                    "OBS has no microphone yet · add one in OBS under Settings → Audio")
        if v == "default":
            return "The microphone Windows uses. Your voice goes on its own track"
        if v not in dict(self.mics[1]):
            return "Not connected now"
        return "Your voice is recorded from this microphone"

    def _fill_screens(self, current: str):
        """Follow the game, then every screen connected now (and the saved one, if it isn't)."""
        choices = [("follow", language.tr("Follow the game"))]
        choices += [(windows.screen_id(s), windows.screen_label(s)) for s in QtGui.QGuiApplication.screens()]
        if current not in dict(choices):
            choices.append((current, language.tr("A screen that isn't connected")))
        self.screen_row.choices = choices

    def _fill_mics(self, current: str):
        choices = [("default", language.tr("Default"))]
        if isinstance(self.mics, tuple):
            choices += list(self.mics[1])
        if current not in dict(choices):
            choices.append((current, language.tr("Checking…") if self.mics == "checking" else
                            language.tr("Picked before") if self.mics == "offline" else
                            language.tr("A microphone that isn't connected")))
        self.mic_row.choices = choices

    def _on_mics(self, found):
        dirty = "mic_device" in self.changes()
        self.mics = found
        value = self.mic_row.value if dirty else self._saved()["mic_device"]
        self._fill_mics(value)
        self.mic_row.set_value(value)
        self._refresh()

    def _saved(self) -> dict:
        """The settings as they are now, in the rows' terms."""
        cfg = dict(self.ctl.cfg)
        if runtime.IS_WINDOWS:
            cfg["start_with_windows"] = windows.starts_with_windows()
        if cfg.get("capture_screen") == "main":
            cfg["capture_screen"] = windows.screen_id(QtGui.QGuiApplication.primaryScreen())
        if isinstance(self.mics, tuple) and not preferences.load_state().get("mic_picked"):
            cfg["mic_device"] = self.mics[0]    # never picked here: show the one OBS records now
        return cfg

    def _buffer_text(self, v) -> str:
        mb = obs_client.buffer_memory_mb(dict(self._plan_cfg(), buffer_minutes=v or 30), *self.screen_px,
                              obs_client.choose_encoder(self.encoder or "nvenc_av1", self._plan_cfg()["video_codec"]))
        return language.tr("The longest clip you can save. Takes up to {gb} GB on the drive, not RAM", gb=f"{mb / 1024:.1f}")

    def _lengths_foot(self, v) -> tuple[str, str, str]:
        """Under the buffer's choices: every length Save recent offers that fits in it."""
        secs = [s for s in sorted(self.ctl.cfg["durations_seconds"]) if s <= int(v or 30) * 60]
        return (language.tr("Save the last"), " · ".join(language.duration_label(s, short=True) for s in secs),
                language.tr("Any of them, any time, all from the same recording."))

    def values(self) -> dict:
        return {r.key: r.value for r in self.rows if not r.key.startswith("_")}

    # ---- updates: looked for at start and every hour, installed only when the player says so
    def check_quietly(self):
        """The background look for a new version: it only says so, never installs."""
        def run():
            try:
                rel = updates.latest_release()
            except Exception:
                runtime.log.info("background update check failed (offline?)")
                return
            if updates.version_tuple(rel["version"]) > updates.version_tuple(version.APP_VERSION):
                runtime.safe_emit(self.update_found, rel)
        threading.Thread(target=run, daemon=True).start()

    def _on_update_found(self, rel: dict):
        newer = (self.update["state"] == "available"            # a newer one came out since: that one
                 and updates.version_tuple(rel["version"]) > updates.version_tuple(self.update["version"]))
        if self.update["state"] in ("idle", "latest", "error") or newer:   # Settings shows it too, ready for Enter
            self.update = dict(rel, state="available")
            if self.isVisible():       # the rows have no values before Settings is first opened
                self._refresh()

    def show_update(self):
        """Opened from the update notice: Settings on the Updates line, Enter installs."""
        self.open(self.ctl.screen_px, fresh=True)
        self.update_row.setFocus()

    def _update_value(self) -> str:
        u, state = self.update, self.update["state"]
        if state == "checking":
            return language.tr("Checking…")
        if state == "available":
            return language.tr("Version {version} is available", version=u["version"])
        if state in ("downloading", "ready"):
            return language.tr("Downloading… {pct}%", pct=u.get("pct", 99))
        if state == "latest":
            return language.tr("Up to date")
        return language.tr("Version {version}", version=version.APP_VERSION)

    def _update_describe(self) -> str:
        state = self.update["state"]
        if state == "available":
            return (language.tr("Press Enter to download and install it. Your settings and captures stay") if runtime.FROZEN
                    else language.tr("Press Enter to open the download page"))
        if state == "latest":
            return language.tr("You have the newest version, {version}", version=version.APP_VERSION)
        if state == "error":
            return language.tr("Update failed · nothing was installed. Press Enter to try again")
        if state in ("downloading", "ready"):
            return language.tr("When the download finishes, Capture Menu closes, installs it in the background and opens again")
        if state == "checking":
            return ""
        return language.tr("Press Enter to look for a new version. Nothing is installed unless you say so")

    def check_or_install(self):
        state = self.update["state"]
        if state in ("checking", "downloading", "ready"):
            return
        if state == "available":
            self._install_update()
            return
        self.update = {"state": "checking"}
        self._refresh()

        def run():
            try:
                rel = updates.latest_release()
                newer = updates.version_tuple(rel["version"]) > updates.version_tuple(version.APP_VERSION)
                runtime.safe_emit(self.update_event, dict(rel, state="available" if newer else "latest"))
            except Exception:
                runtime.log.exception("update check failed")
                runtime.safe_emit(self.update_event, {"state": "error"})
        threading.Thread(target=run, daemon=True).start()

    def _install_update(self):
        rel = dict(self.update)
        if not runtime.FROZEN or not rel.get("url"):   # the Python version updates from the zip on GitHub
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(rel.get("page") or f"https://github.com/{version.REPO}/releases/latest"))
            return
        self.update = dict(rel, state="downloading", pct=0)
        self._refresh()
        def run():
            update_dir = None
            try:
                updates.update_sha256(rel["size"], rel.get("digest"))
                update_dir = Path(tempfile.mkdtemp(prefix="CaptureMenu-update-"))
                out = update_dir / "CaptureMenu-Setup.exe"
                updates.download_update(rel["url"], rel["size"], out,
                                lambda pct: runtime.safe_emit(self.update_event, dict(rel, state="downloading", pct=pct)),
                                digest=rel["digest"])
                runtime.safe_emit(self.update_event, dict(rel, state="ready", file=str(out)))
            except Exception:
                runtime.log.exception("update download failed")
                if update_dir is not None:
                    shutil.rmtree(update_dir, ignore_errors=True)
                runtime.safe_emit(self.update_event, {"state": "error"})
        threading.Thread(target=run, daemon=True).start()

    def _on_update_event(self, info: dict):
        self.update = info
        self._refresh()
        if info["state"] == "ready":
            runtime.log.info("installing version %s from %s", info.get("version"), info["file"])
            try:
                self.install(Path(info["file"]), size=info["size"], digest=info["digest"])
            except Exception:
                runtime.log.exception("update verification or installer launch failed")
                failed = Path(info["file"])
                try:
                    failed.unlink(missing_ok=True)
                    failed.parent.rmdir()
                except OSError:
                    runtime.log.exception("could not remove failed update")
                self.update = {"state": "error"}
                self._refresh()

    def _refresh(self):
        for r in self.rows:
            r.fit()            # an explanation that changed with another row's value may need a second line
            r.update()
        cfg = self._plan_cfg()
        enc = obs_client.choose_encoder(self.encoder or "nvenc_av1", cfg["video_codec"])
        w, h = obs_client.output_size(*self.screen_px, cfg["resolution"])
        mb = obs_client.buffer_memory_mb(cfg, *self.screen_px, enc)
        self.memory.setText(language.tr("Recording {w}×{h} at {fps} FPS  ·  the last {minutes} min take up to {gb} GB on the drive",
                               w=w, h=h, fps=cfg["fps"], minutes=cfg["buffer_minutes"], gb=f"{mb / 1024:.1f}"))
        if self.TABS:
            self._fill_panel(cfg, enc)
        focused = self.focusWidget()
        self._explain(focused if isinstance(focused, ui_widgets.SettingRow) else None)
        dirty = self.changes()
        self._leave_armed = False
        self.info.setStyleSheet(f"color: {ui_theme.AMBER};" if dirty and self.TABS else "")
        self.info.setText((language.tr("1 unsaved change") if len(dirty) == 1 else
                           language.tr("{n} unsaved changes", n=len(dirty))) if dirty else language.tr("Changes apply when you save"))

    def changes(self) -> dict:
        current = self._saved()
        return {k: v for k, v in self.values().items() if current.get(k) != v}

    # ---- open / close
    def open(self, screen_px: tuple[int, int] | None = None, back_to=None, fresh: bool = False):
        """fresh: opened from outside (the tray), not from another page."""
        self.back_to = back_to      # what Back returns to (None: just close)
        if screen_px:
            self.screen_px = screen_px
        w, h = self.screen_px
        self.res_row.choices = [("native", language.tr("Native  {w}×{h}", w=w, h=h))] + [
            (k, k) for k, v in obs_client.RESOLUTIONS.items() if v < h]
        cfg = self._saved()
        self._fill_screens(cfg["capture_screen"])
        self.mics = "checking"
        self._fill_mics(cfg["mic_device"])
        for r in self.rows:
            r.set_value(cfg.get(r.key, preferences.DEFAULTS.get(r.key)))

        def ask_obs():
            try:
                found = self.ctl.obs.mic_devices()
            except Exception:
                found = "offline"
            runtime.safe_emit(self.mics_ready, found)
        threading.Thread(target=ask_obs, daemon=True).start()
        self._ask_gpu()
        if self.encoder is None:
            self.encoder = getattr(self.ctl, "best_encoder", None)
        if self.encoder is None:
            threading.Thread(target=lambda: runtime.safe_emit(self.encoder_ready, obs_client.pick_encoder(obs_client.gpu_names(), preferences.load_state().get("failed_encoders", []))),
                             daemon=True).start()
        screen = windows.ui_screen(fresh)
        self._pick_picture(screen)
        self._refresh()
        ui_theme.dress(self)
        self.place(screen)
        self.show()
        ui_theme.bring_to_front(self)
        self.rows[0].setFocus()

    def _ask_gpu(self):
        """The graphics card's name for the panel, found once in the background."""
        if not self.TABS or self._gpu or getattr(self, "_gpu_asked", False):
            return
        self._gpu_asked = True

        def ask_gpu():
            names = obs_client.gpu_names()
            found = next((n for n in names if any(k in n.lower() for k in ("nvidia", "geforce", "radeon", "arc"))),
                         names[0] if names else "")
            runtime.safe_emit(self.gpu_ready, found)
        threading.Thread(target=ask_gpu, daemon=True).start()

    PANEL_W = 1000

    def place(self, screen: QtGui.QScreen):
        """A panel along the side of the screen (the right; the left in Arabic), above the taskbar: the
        rest of the screen stays visible and usable, the game or desktop keeps running beside it."""
        g = screen.availableGeometry()
        if self.TABS:        # Settings: the whole screen, in three columns
            self.setGeometry(g)
            return
        w = min(self.PANEL_W, g.width())
        self.setGeometry(g.left() if language.is_rtl() else g.right() - w + 1, g.top(), w, g.height())

    def _on_encoder(self, enc: str):
        self.encoder = enc
        self._refresh()

    def go_back(self):
        """Leaves without saving, back to wherever Settings was opened from. With unsaved changes the
        first press only says so; the second one leaves."""
        if not self._may_leave():
            return
        back, self.back_to = getattr(self, "back_to", None), None
        self.close_settings()
        if back:
            back()

    def dismiss(self):
        """The shortcut or Create pressed while Settings is open: closes it, asking the same way."""
        if self._may_leave():
            self.close_settings()

    def _may_leave(self) -> bool:
        if not self.isVisible() or getattr(self, "_leave_armed", False) or not self.changes():
            self._leave_armed = False
            return True
        self._leave_armed = True          # any change, or a few seconds, and it's asked again
        self.info.setText(language.tr("Press again to leave without saving your changes"))
        QtCore.QTimer.singleShot(4000, lambda: self._refresh() if self._leave_armed and self.isVisible() else None)
        return False

    def close_settings(self):
        self._leave_armed = False
        self.hide()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), ui_theme.sheet_color(self))
        p.setPen(QtGui.QColor(255, 255, 255, 26))      # the panel's edge toward the rest of the screen
        x = self.width() - 1 if language.is_rtl() else 0
        p.drawLine(x, 0, x, self.height())

    # ---- actions
    def restore_defaults(self):
        for r in self.rows:
            if r.key in preferences.DEFAULTS:
                r.set_value(preferences.DEFAULTS[r.key])
        self._refresh()

    def save(self):
        changes = self.changes()
        if not changes:
            self.close_settings()
            return
        if "clips_dir" in changes:
            changes = dict(changes, library_dirs=self._keep_library(Path(changes["clips_dir"])))
        preferences.save_config(changes)
        if "start_with_windows" in changes:
            windows.set_start_with_windows(bool(changes["start_with_windows"]))
        if "mic_device" in changes:      # from now on the microphone is picked here (see apply_mic)
            preferences.update_state(lambda s: s.update(mic_picked=True))
        self.ctl.cfg.update(changes)
        runtime.log.info("settings saved: %s", ", ".join(changes))
        self.hide()
        if set(changes) <= self.LIVE:      # sounds, rumble, warnings…: used from now on, nothing restarts
            self.applied.emit(changes)
            self.ctl.toast.emit(language.tr("Settings saved"), "ok")
            return
        # a clip being saved, trimmed or made ready to share is finished first: restarting now would lose it
        self.ctl.when_idle(self._restart, language.tr("Settings saved · Capture Menu restarts once the clip is saved"))

    def _keep_library(self, new: Path) -> list[str]:
        """The clips folder changes to `new`: nothing is moved. The folder used until now is noted (the
        returned library_dirs), so its captures stay in the gallery, with their favorites and titles."""
        old = self.ctl.clips_dir
        preferences.rekey_library(old, new)
        kept = [d for d in [*(self.ctl.cfg.get("library_dirs") or []), str(old)] if Path(d) != new]
        return list(dict.fromkeys(kept))

    def _restart(self):
        if self.restart() is False:        # the new copy didn't start: this one goes on, saved settings and all
            self.ctl.toast.emit(language.tr("Settings saved · restart Capture Menu to use them"), "error")

    def _listen_hotkey(self, row: ui_widgets.SettingRow):
        row.listening = True
        row.update()

    def _pick_folder(self, row: ui_widgets.SettingRow):
        clips = self.values().get("clips_dir")
        path = QtWidgets.QFileDialog.getExistingDirectory(self, row.label, str(row.value or clips or ""))
        if path:
            path = str(Path(path))
            # screenshots in the clips folder are the default, stored as "not set"
            row.set_value("" if row.key == "screenshots_dir" and path == clips else path, emit=True)
        ui_theme.bring_to_front(self)
        row.setFocus()

    def update_hints(self):
        pad = input_devices.input_mode().mode != "keyboard"
        self.hints.set_items(
            [("DPAD_UD", "Move"), ("DPAD_LR", "Change"), ("A", "Select"), ("Y", "Save"),
             ("X", "Defaults"), ("B", "Back")] if pad
            else [("k:↑ ↓", "Move"), ("k:← →", "Change"), ("k:Enter", "Select"), ("k:S", "Save"),
                  ("k:Esc", "Back")], input_devices.input_mode().mode)

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.KeyPress and obj in self._head():
            self.keyPressEvent(event)        # a focused button would eat the arrows itself
            return True
        return super().eventFilter(obj, event)

    def _head(self) -> list[QtWidgets.QWidget]:
        return [self.back_btn, self.cancel_btn, self.save_btn]

    def keyPressEvent(self, e):
        row = self.focusWidget() if isinstance(self.focusWidget(), ui_widgets.SettingRow) else None
        k = input_devices.latin_key(e)
        if self.focusWidget() in self._head():   # the highlight is on the buttons along the top
            button = self.focusWidget()
            if k in (Qt.Key_Left, Qt.Key_Right):
                nxt = ui_theme.toward(button, [b for b in self._head() if b.isVisible()], k)
                if nxt is not None:
                    nxt.setFocus()
            elif k == Qt.Key_Down:
                back = getattr(self, "_row_before_head", None)
                (back if back in self.rows else self.rows[0]).setFocus()
            elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                button.click()
            elif k == Qt.Key_S:
                self.save()
            elif k == Qt.Key_R:
                self.restore_defaults()
            elif k == Qt.Key_Escape:
                self.go_back()
            return
        if k == Qt.Key_Up and row is not None and self.rows and row is self.rows[0]:   # up to the buttons
            self._row_before_head = row
            self.scroll.ensureWidgetVisible(row, 0, 40)   # so the buttons are above it on screen
            # Back first, as it always was; the narrow panel would otherwise land on the nearest button
            nxt = next((b for b in (self.back_btn, self.cancel_btn, self.save_btn) if b.isVisible()), None)
            if nxt is not None:
                nxt.setFocus()
            return
        if row is not None and row.listening:
            if k == Qt.Key_Escape:
                row.listening = False
                row.update()
                return
            if k in (Qt.Key_Backspace, Qt.Key_Delete) and row.key != "hotkey":   # the extra shortcuts can be off
                row.listening = False
                row.set_value("", emit=True)
                return
            spec = input_devices.hotkey_from_event(e)
            taken = {r.value for r in self.rows if r.key.startswith("hotkey") and r is not row}
            if spec and spec not in taken:       # keys another of our shortcuts has: keep waiting
                row.listening = False
                row.set_value(spec, emit=True)
            return
        if k in (Qt.Key_Up, Qt.Key_Down):
            i = self.rows.index(row) if row in self.rows else -1
            j = max(0, min(len(self.rows) - 1, i + (1 if k == Qt.Key_Down else -1)))
            self.rows[j].setFocus()
        elif k in (Qt.Key_Left, Qt.Key_Right) and row is not None:
            row.step(1 if k == Qt.Key_Right else -1)
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and row is not None:
            row.activate()
        elif k == Qt.Key_S:
            self.save()
        elif k == Qt.Key_R:
            self.restore_defaults()
        elif k == Qt.Key_Escape:
            self.go_back()
        else:
            super().keyPressEvent(e)


class Welcome(Settings):
    """The first start: the choices worth making before anything is recorded, laid out like Settings
    (the steps down the side, their questions, what they add up to) in four short steps. The language
    comes first, so the rest are read in it. Next goes on; Start, on the last step, saves them and setup
    goes on, OBS set up with them. Choices the app only reads as it starts (keys, controller button,
    double press, folder) restart it once on Start. Which screen and HDR are only asked when there's
    a choice (two screens, Windows HDR on)."""

    READ_AT_START = ("hotkey", "controller_button", "controller_hold_ms", "double_press_seconds", "clips_dir")
    TAB_NAMES = {"BASICS": "Basics", "RECORDING": "Recording", "CONTROLS": "Controls", "LIBRARY": "Library"}
    TAB_ICONS = {"BASICS": "settings", "RECORDING": "video", "CONTROLS": "gamepad", "LIBRARY": "drive"}
    step = 0

    def __init__(self, ctl: capture_controller.Controller, done):
        self.done = done
        super().__init__(ctl)
        self.setProperty("captureMenuPage", "welcome")
        self.page_title.setText(language.tr("Welcome"))
        for b in (self.defaults_btn, self.cancel_btn):
            b.hide()

    def _build_rows(self):
        self._section("BASICS")
        lang = self._row("language", "Which language?", "choice",
                         [("auto", "Default"), *language.LANGUAGES.items()],
                         lambda v: "The page switches to it right away.")
        lang.changed.connect(self._switch_language)
        self._row("start_with_windows", "Start with Windows?", "bool",
                  describe=lambda v: ("Capture Menu starts when you sign in" if self.ctl.engine else
                                      "Capture Menu and OBS start when you sign in") if v else
                  "Start it yourself from the Start menu")
        self._row("mic_on", "Record your microphone?", "bool",
                  describe=lambda v: "Your voice goes into your clips." if v else "Clips have the game's sound only.")

        self._section("RECORDING")
        self._row("buffer_minutes", "How much should it keep?", "choice",
                  [(m, language.tr("{n} min", n=m)) for m in (5, 10, 15, 30, 60)],
                  lambda v: language.tr("Takes up to {gb} GB on the drive, not RAM.", gb=f"{self._buffer_gb(v):.1f}"),
                  custom=lambda v: language.tr("{n} min", n=v)).foot = self._lengths_foot
        self._row("quality", "What quality?", "choice",
                  [("light", "Light"), ("balanced", "Balanced"), ("high", "High"), ("max", "Max")],
                  lambda v: "Higher is sharper and makes bigger files.")
        self.res_row = self._row("resolution", "What resolution should it record?", "choice", [("native", "Native")],
                                 lambda v: "Lower uses less space.")
        self._row("fps", "How many frames per second?", "choice", [(30, "30 FPS"), (60, "60 FPS"), (120, "120 FPS")],
                  lambda v: "60 suits every game; 120 is for fast shooters.")
        if windows.windows_hdr():
            self._row("hdr", "Record in HDR?", "choice", [("auto", "Auto"), ("off", "Off")],
                      lambda v: "HDR clips while Windows HDR is on." if v == "auto" else "Always normal colours (SDR)")
        if len(QtGui.QGuiApplication.screens()) > 1:
            self.screen_row = self._row("capture_screen", "Which screen should it record?", "choice",
                                        [("follow", "Follow the game")], self._screen_text)

        self._section("CONTROLS")
        hk = self._row("hotkey", "Which keys open the menu?", "action",
                       describe=lambda v: "Press Enter, then the new keys.")
        hk.on_activate = self._listen_hotkey
        self._row("controller_button", "Which controller button opens it?", "choice",
                  [("create", "Create / View"), ("ps", "PS / Xbox button"), ("touchpad", "Touchpad"),
                   ("mute", "Mute / Share")],
                  lambda v: "Like Create on the PS5.")
        # a game that uses the same button (View opens the map in many games on an Xbox pad) keeps its tap
        self._row("controller_hold_ms", "Open it with a press or a hold?", "choice", [(0, "A press"), (400, "A hold")],
                  lambda v: "Hold keeps a quick tap for the game, if it uses the same button",
                  custom=lambda v: language.tr("A hold ({n} ms)", n=v))
        self._row("double_press_seconds", "What should a double press save?", "choice",
                  [(0, "Off"), (15, "15 sec"), (30, "30 sec"), (60, "1 min"), (120, "2 min")],
                  lambda v: "Press twice quickly to save without opening the menu" if v else
                  "Double-pressing does nothing extra",
                  custom=lambda v: language.tr("{n} sec", n=v))

        self._section("LIBRARY")
        folder = self._row("clips_dir", "Where should your clips go?", "action",
                           describe=lambda v: "A folder per game. 30 minutes can take a few GB.")
        folder.on_activate = self._pick_folder
        self.rows_layout.addStretch()

    # ---- the steps: Next and Back move between them, the side shows where you are
    def _show_section(self, card: ui_widgets.SettingsCard):
        super()._show_section(card)
        self.step = next(i for i, t in enumerate(self.tabs) if t[2] is card)
        for i, ((b, _, _), (key, _, _)) in enumerate(zip(self.tabs, self._sections)):
            b.setIcon(ui_theme.qicon("check" if i < self.step else self.TAB_ICONS[key]))   # done: a tick
        last = self.step == len(self.tabs) - 1
        self.back_btn.setVisible(self.step > 0)
        self.save_btn.setText(language.tr("Start") if last else language.tr("Next"))
        self.save_btn.setIcon(ui_theme.qicon("check", ui_theme.DARK) if last else QtGui.QIcon())
        self._say_step()
        self.update_hints()

    def _say_step(self):
        self.info.setStyleSheet("")
        self.info.setText(language.tr("Step {n} of {total} · You can change any of it later in Settings",
                                      n=self.step + 1, total=max(1, len(self.tabs))))

    def _go(self, i: int):
        card = self.tabs[i][2]
        self._show_section(card)
        first = next((r for r in self.rows if r.parent() is card), None)
        if first is not None:
            first.setFocus()

    def save(self):
        """Next (Y / S): the next step; on the last one, Start."""
        if self.step < len(self.tabs) - 1:
            self._go(self.step + 1)
        else:
            self._start()

    def go_back(self):
        """Back (◯ / B / Esc): the step before; on the first one, start with what's picked."""
        if self.step > 0:
            self._go(self.step - 1)
        else:
            self._start()

    def _keep(self) -> tuple[dict, dict]:
        """Every choice on the page into config.json (Start with Windows is Windows' own entry)."""
        chosen = self.values()
        before = self._saved()
        preferences.save_config({k: v for k, v in chosen.items() if k != "start_with_windows"})
        if runtime.IS_WINDOWS and chosen.get("start_with_windows") != before.get("start_with_windows"):
            windows.set_start_with_windows(bool(chosen["start_with_windows"]))
        self.ctl.cfg.update(chosen)
        return chosen, before

    def _start(self):
        chosen, before = self._keep()
        preferences.update_state(lambda s: s.update(welcomed=True))
        runtime.log.info("first start: %s", ", ".join(f"{k}={v}" for k, v in chosen.items()))
        self.hide()
        if any(chosen.get(k) != before.get(k) for k in self.READ_AT_START):
            self._restart()     # comes back already welcomed, with the new keys, button and folder
        else:
            self.done()

    def _switch_language(self, *_):
        """The language is the first question, so the rest are read in it: a different language
        restarts the app straight back here, with what's picked so far (these questions are only
        done once Start is pressed)."""
        choice = next(r.value for r in self.rows if r.key == "language")
        wanted = language.system_language() if choice not in language.LANGUAGES else choice
        if wanted == language.LANG:
            return
        self._keep()
        runtime.log.info("first start: language %s", choice)
        self.hide()
        self._restart()

    def _buffer_gb(self, minutes) -> float:
        return obs_client.buffer_memory_mb(dict(self._plan_cfg(), buffer_minutes=minutes or 30), *self.screen_px,
                                           obs_client.choose_encoder(self.encoder or "nvenc_av1", "auto")) / 1024

    def _refresh(self):
        super()._refresh()
        self._say_step()

    def open(self, screen_px: tuple[int, int] | None = None):
        if screen_px:
            self.screen_px = screen_px
        w, h = self.screen_px
        self.res_row.choices = [("native", language.tr("Native  {w}×{h}", w=w, h=h))] + [
            (k, k) for k, v in obs_client.RESOLUTIONS.items() if v < h]
        cfg = self._saved()
        if hasattr(self, "screen_row"):
            self._fill_screens(cfg["capture_screen"])
        for r in self.rows:
            r.set_value(cfg.get(r.key, preferences.DEFAULTS.get(r.key)))
        if self.encoder is None:     # the quality line's bitrate follows the graphics card, found in the background
            threading.Thread(target=lambda: runtime.safe_emit(self.encoder_ready, obs_client.pick_encoder(
                obs_client.gpu_names(), preferences.load_state().get("failed_encoders", []))), daemon=True).start()
        self._ask_gpu()
        screen = windows.ui_screen(True)
        self._pick_picture(screen)
        self._show_section(self.tabs[0][2])
        self._refresh()
        ui_theme.dress(self)
        self.place(screen)
        self.show()
        ui_theme.bring_to_front(self)
        self.rows[0].setFocus()

    def update_hints(self):
        pad = input_devices.input_mode().mode != "keyboard"
        go = "Start" if self.step == len(getattr(self, "tabs", [])) - 1 else "Next"
        back = self.step > 0
        self.hints.set_items(
            [("DPAD_UD", "Move"), ("DPAD_LR", "Change"), ("A", "Select"), ("Y", go)] + ([("B", "Back")] if back else [])
            if pad else
            [("k:↑ ↓", "Move"), ("k:← →", "Change"), ("k:Enter", "Select"), ("k:S", go)] + ([("k:Esc", "Back")] if back else []),
            input_devices.input_mode().mode)
