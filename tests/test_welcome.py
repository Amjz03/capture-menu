# The first start asks what's worth choosing before anything is recorded, each saying it can be
# changed later in Settings, the language first; saves it and lets setup go on. Never asked again.
import sys, tempfile, json
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from capturemenu import capture_controller, language, obs_client, preferences, ui_settings, windows
from PySide6 import QtWidgets

app = QtWidgets.QApplication([])
tmp = Path(tempfile.mkdtemp())
preferences.CONFIG_PATH, preferences.STATE_PATH = tmp / "config.json", tmp / "state.json"
obs_client.gpu_names = lambda: ["NVIDIA GeForce RTX 4070"]
windows.windows_hdr = lambda *a: False
windows.starts_with_windows = lambda: True
windows.set_start_with_windows = lambda on: startup_set.append(on)
startup_set = []
language.set_language("en")
ctl = capture_controller.Controller(dict(preferences.DEFAULTS, clips_dir=str(tmp / "Clips")))
started, restarted = [], []


def welcome():
    w = ui_settings.Welcome(ctl, lambda: started.append(dict(ctl.cfg)))
    w.restart = lambda: restarted.append(True)
    w.open((2560, 1440))
    return w


w = welcome()
keys = [r.key for r in w.rows]
steps = [["language", "start_with_windows", "mic_on"], ["buffer_minutes", "quality", "resolution", "fps"],
         ["hotkey", "controller_button", "controller_hold_ms", "double_press_seconds"], ["clips_dir"]]
flat = sum(steps, [])
assert keys in (flat, flat[:7] + ["capture_screen"] + flat[7:]), keys
assert "hdr" not in keys, "HDR is only asked when Windows HDR is on"
# four steps down the side, like Settings; the header says which one and that it can all change later
assert [b.property("name") for b, _, _ in w.tabs] == ["Basics", "Recording", "Controls", "Library"]
assert [[r.key for r in w.rows if r.parent() is c and r.key != "capture_screen"] for _, _, c in w.tabs] == steps
assert w.step == 0 and w.back_btn.isHidden() and w.save_btn.text() == "Next"
assert w.info.text() == "Step 1 of 4 · You can change any of it later in Settings", w.info.text()
w.save()                          # Next
assert w.step == 1 and not w.back_btn.isHidden() and w.title.text() == "Recording"
assert w.focusWidget() is w.rows[3] or not w.isActiveWindow()
# under How much should it keep?: every length Save recent offers that fits, all from the one recording
buf = {r.key: r for r in w.rows}["buffer_minutes"]
assert buf.foot(30)[1] == "15 sec · 30 sec · 1 min · 3 min · 5 min · 15 min · 30 min", buf.foot(30)
assert buf.foot(5)[1] == "15 sec · 30 sec · 1 min · 3 min · 5 min", buf.foot(5)
assert buf._foot_h() > 0, "drawn under the choices"
w.go_back()                       # Back
assert w.step == 0 and w.isVisible()
w._go(3)
assert w.save_btn.text() == "Start" and w.step == 3
w._go(0)
# the recommended choices come picked
v = w.values()
assert (v["language"], v["buffer_minutes"], v["double_press_seconds"], v["quality"], v["resolution"], v["fps"],
        v["mic_on"], v["hotkey"], v["controller_button"], v["start_with_windows"]) == \
    ("auto", 30, 30, "balanced", "native", 60, True, "alt+c", "create", True), v
assert [c for c, _ in w.res_row.choices] == ["native", "1080p", "720p"], w.res_row.choices
print(*(f"{r.label} · {r.describe(r.value)}" for r in w.rows), sep="\n")

# change what's read during setup only: Start goes straight on, no restart
rows = {r.key: r for r in w.rows}
rows["buffer_minutes"].step(-1); rows["quality"].step(1); rows["mic_on"].activate(); rows["fps"].step(1)
rows["resolution"].step(1); rows["start_with_windows"].activate()
w.save(); w.save(); w.save(); assert w.isVisible() and w.step == 3
w.save()                          # Start
assert not w.isVisible() and len(started) == 1 and restarted == []
saved = json.loads(preferences.CONFIG_PATH.read_text())
assert {k: saved[k] for k in ("buffer_minutes", "quality", "mic_on", "fps", "resolution")} == \
    {"buffer_minutes": 15, "quality": "high", "mic_on": False, "fps": 120, "resolution": "1080p"}, saved
assert startup_set == [False] and "start_with_windows" not in saved, "Windows' own startup entry, not config"
assert preferences.load_state().get("welcomed") is True, "never asked again"
print("choices saved PASS")

# keys, the controller button, the double press or the folder are read as the app starts: one restart
started.clear()
w2 = welcome()
{r.key: r for r in w2.rows}["double_press_seconds"].step(1)
w2._go(3); w2.save()
assert restarted == [True] and started == [] and json.loads(preferences.CONFIG_PATH.read_text())["double_press_seconds"] == 60
print("startup choices restart PASS")

# the language: a different one restarts straight back to these questions, in it
restarted.clear()
w3 = welcome()
w3.rows[0].set_value("en", emit=True)
assert restarted == [] and w3.isVisible(), "the language it's already in: nothing happens"
{r.key: r for r in w3.rows}["mic_on"].activate()        # picked before the language: comes back with it
w3.rows[0].set_value("ar", emit=True)
cfg = json.loads(preferences.CONFIG_PATH.read_text())
assert restarted == [True] and not w3.isVisible() and cfg["language"] == "ar"
assert cfg["mic_on"] is True, cfg
print("language first PASS")

# Esc (◯ / B) starts with what's picked
started.clear(); restarted.clear()
ctl.cfg["language"] = "en"; preferences.save_config({"language": "en"})
w4 = welcome(); w4.go_back()
assert started and not w4.isVisible()
print("Esc starts PASS")

# HDR is asked when Windows HDR is on
windows.windows_hdr = lambda *a: True
assert "hdr" in [r.key for r in welcome().rows]
print("HDR when it applies PASS")

# the same choices live in Settings afterwards
s = ui_settings.Settings(ctl)
assert {"mic_on", "buffer_minutes", "double_press_seconds", "hotkey", "clips_dir"} <= {r.key for r in s.rows}
print("in Settings PASS")

# Settings' picture is picked each time it opens: the newest capture, or the screen when there's none
from PySide6 import QtGui
pics = []
for i, colour in enumerate(("red", "blue")):
    img = QtGui.QImage(64, 36, QtGui.QImage.Format_RGB32); img.fill(QtGui.QColor(colour))
    img.save(str(tmp / f"thumb{i}.png")); pics.append(tmp / f"thumb{i}.png")
items = []
ctl.recent_items = lambda: list(items)
ctl.thumb = lambda p: p
grabbed = []
QtGui.QScreen.grabWindow = lambda self, *a: (grabbed.append(True), QtGui.QPixmap(8, 8))[1]
s.open((2560, 1440)); s.hide()
assert grabbed and s.preview.pixmap.width() == 8, "nothing recorded yet: the screen"
items[:] = [pics[0]]
s.open((2560, 1440)); s.hide()
assert s.preview.pixmap.toImage().pixelColor(1, 1) == QtGui.QColor("red")
items[:] = [pics[1], pics[0]]          # a new capture since: Settings shows it the next time it opens
s.open((2560, 1440)); s.hide()
assert s.preview.pixmap.toImage().pixelColor(1, 1) == QtGui.QColor("blue")
print("picture follows the newest capture PASS")

# a new version found in the background: Settings shows it, the notice opens Settings on it
from capturemenu import ui_notices
s._on_update_found({"version": "9.9.9", "page": "", "url": None, "size": 0, "digest": None})
assert s.update["state"] == "available" and "9.9.9" in s._update_value()
s._on_update_found({"version": "9.9.10", "page": "", "url": None, "size": 0, "digest": None})
assert s.update["version"] == "9.9.10", "a newer one found later is the one Enter installs (QA11-01)"
s._on_update_found({"version": "9.9.9", "page": "", "url": None, "size": 0, "digest": None})
assert s.update["version"] == "9.9.10", "never an older one"
# the restart after Save didn't start a new copy: this one stays, and says so (QA01-002)
said = []
ctl.toast.connect(lambda t, k: said.append(t))
s.restart = lambda: False
s._restart(); app.processEvents()
assert said and "restart Capture Menu" in said[-1], said
toast, clicked = ui_notices.Toast(), []
toast.show_update("9.9.9", lambda: clicked.append(True))
toast.mousePressEvent(None)
assert clicked == [True]
toast.show_message("Saved")
toast.mousePressEvent(None)
assert clicked == [True], "a later notice doesn't keep the update's click"
print("update notice PASS")

# ...and the menu says it where the player looks, until it's installed: a header line and a dot on Settings
from capturemenu import ui_menu
menu = ui_menu.Menu(ctl, None)
menu.settings = s
assert menu.update_btn.isHidden() and not menu.settings_card.badge
menu.set_update("9.9.9")
assert not menu.update_btn.isHidden() and "9.9.9" in menu.update_btn.text() and menu.settings_card.badge
menu.open_settings()
assert s.isVisible() and s.focusWidget() is s.update_row, "Settings opens on the Updates line"
s.hide()
print("update in the menu PASS")
