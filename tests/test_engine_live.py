"""The controller on OBS's engine inside the app, for real: the last minutes, saves of every length, the double
press, a recording, a screenshot, the screen followed, an encoder that won't start. Everything goes to a
temporary folder (clips, Buffer, state), so a Capture Menu that's running is left alone.

    <python with OBS's helpers beside it> tests/test_engine_live.py <repo> [seconds to record first]

OBS's helpers (obs-nvenc-test.exe...) must sit beside python.exe: tools/libobs_probe.py --put-mux makes a
private copy of Python with them (Videos\\libobs-probe\\python) when Python's own folder is read-only.
"""
import ctypes, json, os, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from PySide6 import QtWidgets
from capturemenu import capture_controller, engine, media, obs_client, preferences, windows

LEAD = int(sys.argv[2]) if len(sys.argv) > 2 else 130
app = QtWidgets.QApplication([])
tmp = Path(tempfile.mkdtemp(prefix="engine-live-"))
preferences.STATE_PATH = tmp / "state.json"
obs_client.BUFFER_DIR = tmp / "Buffer"
cfg = dict(preferences.load_config(), clips_dir=str(tmp / "Clips"), screenshots_dir="", engine="libobs")
ctl = capture_controller.Controller(cfg)
assert ctl.engine and isinstance(ctl.obs, engine.Engine), "the engine isn't available"
msgs = []
ctl.toast.connect(lambda t, k: msgs.append(t))


class Mem(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [(n, ctypes.c_size_t) for n in (
        "peak_ws", "ws", "qpp", "qp", "qnpp", "qnp", "pagefile", "peak_pagefile")]


def memory_mb() -> float:
    m = Mem(cb=ctypes.sizeof(Mem))
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Mem), ctypes.c_ulong]
    k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(m), m.cb)
    return m.ws / 2**20, m.pagefile / 2**20      # working set, private


def mem_text():
    ws, private = memory_mb()
    return f"working set {ws:.0f} MB · private {private:.0f} MB"


def streams(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,"
                        "avg_frame_rate:format=duration", "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(r.stdout)


def check(name, ok, detail=""):
    print(f"{name} {'PASS' if ok else 'FAIL'} {detail}", flush=True)
    assert ok, (name, detail, msgs[-3:])


t0 = time.perf_counter()
w, h = engine._screen_px()
assert ctl.obs.start()
ctl.auto_setup(w, h)
check("engine up and recording", ctl.obs.buffer_active(),
      f"{time.perf_counter() - t0:.1f} s · {ctl.obs.profile.get('RecEncoder')} · {ctl.obs.plan['summary']}")
plan = ctl.obs.plan

# CPU and memory while it records: this process is the whole engine now
c0, m0, t1 = sum(os.times()[:2]), mem_text(), time.perf_counter()
time.sleep(LEAD)
cpu = (sum(os.times()[:2]) - c0) / (time.perf_counter() - t1) / os.cpu_count() * 100
print(f"usage while recording: {cpu:.1f}% of the CPU · {mem_text()} (at start {m0})")
segs = ctl._segments()
check("the last minutes split into files", len(segs) >= 2, [f"{s[0].name} {s[2] - s[1]:.0f}s" for s in segs])


def saved(kind="Clip"):
    return max((ctl.clips_dir / windows.DESKTOP).glob(f"{kind}_*"), key=lambda p: p.stat().st_mtime)


v = plan["video"]
for seconds in (15, 30, 60):        # 30: what the double press saves
    ctl._save_clip(seconds, windows.DESKTOP)
    clip = saved()
    info = streams(clip)
    vid = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = sum(s["codec_type"] == "audio" for s in info["streams"])
    length = float(info["format"]["duration"])
    check(f"save {seconds} s", abs(length - seconds) <= 1.5 and (vid["width"], vid["height"]) == (v["outputWidth"], v["outputHeight"])
          and audio == (3 if plan["voice_track"] else 1),
          f"{length:.1f} s · {vid['codec_name']} {vid['width']}x{vid['height']} {vid['avg_frame_rate']} · {audio} audio")

ctl._save_clip(1800, windows.DESKTOP)             # 30 min asked, less recorded: everything there is
everything = media.media_duration(saved())
check("save 30 min (everything so far)", everything >= LEAD - 5, f"{everything:.1f} s of {LEAD + 3 * 2} s recorded")

ctl._toggle_record(windows.DESKTOP)
time.sleep(20)
ctl._toggle_record(windows.DESKTOP)
rec = media.media_duration(saved("Recording"))
check("recording 20 s", abs(rec - 20) <= 1.5, f"{rec:.1f} s")

ctl._screenshot(windows.DESKTOP)
shot = saved("Screenshot")
check("screenshot", shot.stat().st_size > 10_000, f"{shot.name} {shot.stat().st_size // 1024} KB")

items = ctl.obs._monitors()
rect = (0, 0, w, h)
check("follow the screen", ctl.obs.capture_monitor(rect) is None and ctl.obs.capture_monitor(rect, True) is None,
      f"{len(items)} screen(s): {[i['itemName'] for i in items]}")
if len(items) > 1:                  # a game on another screen: the capture moves there, fitted, and back
    import re
    x, y, ow, oh = (lambda m: (int(m[3]), int(m[4]), int(m[1]), int(m[2])))(
        re.search(r"(\d+)x(\d+) @ (-?\d+),(-?\d+)", items[1]["itemName"]))
    moved = ctl.obs.capture_monitor((x, y, x + ow, y + oh))
    time.sleep(2)
    ctl._screenshot(windows.DESKTOP)
    other = saved("Screenshot")
    back = ctl.obs.capture_monitor(rect)
    check("follow a game to another screen", moved and back, f"{moved} → {other.name} → {back}")

muted = ctl.obs.mic_muted()
ctl.obs.set_mic_muted(not muted)
check("microphone on and off", ctl.obs.mic_muted() == (not muted))
ctl.obs.set_mic_muted(muted)

# an encoder this PC can't run: heal_buffer steps down without restarting anything
ctl.obs.stop_buffer()
ctl.obs.set_profile([("SimpleOutput", "RecEncoder", "amd_av1")])
t2 = time.perf_counter()
check("an encoder that won't start falls back", ctl.heal_buffer() and ctl.obs.buffer_active(),
      f"{ctl.obs.profile.get('RecEncoder')} in {time.perf_counter() - t2:.1f} s · failed: {preferences.load_state().get('failed_encoders')}")

ctl.obs.shutdown()
print("notices:", *dict.fromkeys(msgs), sep="\n  ")
print("files in", tmp)
print("PASS")
