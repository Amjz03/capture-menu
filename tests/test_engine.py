"""OBS's engine inside the app (capturemenu/engine.py) on a stand-in libobs: what it asks libobs for, how it
reads the plan, and how the controller uses it. tests/test_engine_live.py records for real."""
import ctypes, re, sys, tempfile
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from PySide6 import QtWidgets
from capturemenu import capture_controller, engine, obs_client, preferences, windows

app = QtWidgets.QApplication([])
tmp = Path(tempfile.mkdtemp())
preferences.STATE_PATH = tmp / "state.json"
obs_client.BUFFER_DIR = tmp / "Buffer"
obs_client.gpu_names = lambda: ["NVIDIA GeForce RTX 4070 Ti SUPER"]
windows.windows_hdr = lambda *a: False
available = getattr(engine, "real_available", engine.available)

# ---- used only with its files and its helpers beside the program
real_app_dir, real_obs_dir = engine.app_dir, obs_client.OBS_DIR
here, obs = tmp / "app", tmp / "OBS"
(obs / "bin" / "64bit").mkdir(parents=True)
here.mkdir()
engine.app_dir, obs_client.OBS_DIR = (lambda: here), obs
assert not available(), "no obs.dll"
(obs / "bin" / "64bit" / "obs.dll").write_bytes(b"")
if engine.runtime.IS_WINDOWS:
    assert not available(), "no helpers beside the program: their GPU encoders would never pass their test"
    for h in engine.HELPERS:
        (here / h).write_bytes(b"")
    assert available() and engine.engine_root() == obs
    (here / "obs" / "bin" / "64bit").mkdir(parents=True)
    (here / "obs" / "bin" / "64bit" / "obs.dll").write_bytes(b"")
    assert engine.engine_root() == here / "obs", "the engine that comes with the app comes first"
engine.app_dir, obs_client.OBS_DIR = real_app_dir, real_obs_dir
assert preferences.DEFAULTS["engine"] == "libobs"
print("available PASS")

# ---- the files Setup ships are the ones the engine loads
stage = (Path(__file__).resolve().parents[1] / "installer" / "stage_engine.ps1").read_text(encoding="utf-8")
listed = lambda name: re.findall(r'"([^"]+)"', re.search(rf"\${name} = (.+?)\n(?!\s+\")", stage, re.S).group(1))
assert listed("Plugins") == engine.MODULES, listed("Plugins")
assert listed("Helpers") == engine.HELPERS, listed("Helpers")
assert 'Subject -notmatch \'CN="?OBS Project\'' in stage and "Get-FileHash" in stage
print("staged files PASS")


# ---- a stand-in libobs: records each call, answers what the engine needs
class Lib:
    def __init__(self):
        self.calls, self.answers, self.n = [], {}, 100

    def __getattr__(self, name):
        def call(*args):
            self.calls.append((name, args))
            if name in self.answers:
                a = self.answers[name]
                return a(*args) if callable(a) else a
            if name.endswith(("_create", "_create_private")) or name == "obs_output_get_proc_handler":
                self.n += 1
                return self.n
            return 0 if name == "obs_reset_video" else None
        return call

    def named(self, name):
        return [a for n, a in self.calls if n == name]

    def data(self, handle):
        """The settings put in one obs_data, as {key: value}."""
        return {a[1].decode(): a[2] for n, a in self.calls if n.startswith("obs_data_set_") and a[0] == handle}


def new_engine(cfg=None, voice=True, hdr=False, encoder="nvenc_av1"):
    e = engine.Engine(dict(preferences.DEFAULTS, voice_track=voice, **(cfg or {})))
    e.lib = lib = Lib()
    e._encoder_types = lambda: ["obs_nvenc_av1_tex", "obs_nvenc_h264_tex", "obs_x264", "ffmpeg_aac"]
    active = {"on": False}
    lib.answers.update(obs_output_start=lambda o: active.update(on=True) or True,
                       obs_output_active=lambda o: active["on"], obs_output_stop=lambda o: active.update(on=False))
    e.apply_plan(obs_client.obs_plan(e.cfg, 2560, 1440, encoder, "32.2.2", hdr, 240 if hdr else None))
    return e, lib


e, lib = new_engine()
vi = lib.named("obs_reset_video")[-1][0]._obj
assert (vi.base_width, vi.output_width, vi.fps_num, vi.output_format) == (2560, 2560, 60, engine.NV12)
assert e.start_buffer() and e.buffer_active()
video = lib.named("obs_video_encoder_create")[-1]
d = lib.data(video[2])
assert video[0] == b"obs_nvenc_av1_tex" and d["keyint_sec"] == 1 and d["bitrate"] == 8000 and d["rate_control"] == b"CBR", d
assert [a[3] for a in lib.named("obs_audio_encoder_create")] == [0, 1, 2], "voice on its own track: 3 tracks"
output = lib.named("obs_output_create")[-1]
d = lib.data(output[2])
assert output[0] == b"mp4_output", "hybrid MP4: a crash keeps what's written"
assert d["split_file"] is True and d["max_time_sec"] == obs_client.SPLIT_SECONDS and d["directory"] == str(obs_client.BUFFER_DIR).encode()
e.split()
assert lib.named("proc_handler_call")[-1][1] == b"split_file"
assert e.stop_buffer() and not e.buffer_active() and len(lib.named("obs_encoder_release")) == 4
print("the last minutes PASS")

e, lib = new_engine(voice=False)
assert e.start_buffer() and len(lib.named("obs_audio_encoder_create")) == 1
print("one track PASS")

# ---- HDR, and an H.264 fallback that can't do it
e, lib = new_engine(hdr=True)
vi = lib.named("obs_reset_video")[-1][0]._obj
assert (vi.output_format, vi.colorspace) == (engine.P010, engine.CS_2100_PQ)
assert lib.named("obs_set_video_levels")[-1][0] == 240.0, "Windows' SDR white, so normal colours aren't dim"
e.set_profile([("SimpleOutput", "RecEncoder", "nvenc")])
assert e.start_buffer(), "H.264 has no 10-bit: it records in normal colours instead of not at all"
vi = lib.named("obs_reset_video")[-1][0]._obj
assert vi.output_format == engine.NV12 and e.profile["ColorFormat"] == "NV12" and e.plan["force_sdr"]
print("HDR PASS")

# ---- an encoder that won't start says why, and nothing is left running
e, lib = new_engine(encoder="amd_av1")
assert not e.start_buffer() and "amd_av1" in e.last_error
e, lib = new_engine()
lib.answers.update(obs_output_start=False, obs_output_get_last_error=b"NVENC: out of sessions")
assert not e.start_buffer() and e.last_error == "NVENC: out of sessions" and not e.encoders and not e.output
print("encoder errors PASS")

# ---- what the controller asks for, as obs_client.Obs answers it
assert e.profile_value("Output", "Mode") == "Simple" and e.profile_value("SimpleOutput", "RecEncoder") == "nvenc_av1"
assert e.raw("GetVideoSettings")["outputHeight"] == 1440 and e.raw("GetVersion")["obsVersion"] == e.version
assert not e.streaming() and e.record_status() == (False, 0)
print("Obs's requests PASS")


# ---- the controller on the engine
class FakeEngine(engine.Engine):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.log, self.running, self.refuse = [], False, set()

    def start(self):
        self.log.append("start"); self.lib = object(); return True

    def apply_plan(self, plan):
        self.log.append("plan"); self.plan = plan
        changed = self.profile != {n: v for _, n, v in plan["profile"]}
        self.profile = {n: v for _, n, v in plan["profile"]}
        return changed

    def start_buffer(self, wait=8.0):
        if self.running:
            return True
        self.log.append("buffer " + self.profile.get("RecEncoder", ""))
        self.running = self.profile.get("RecEncoder") not in self.refuse
        return self.running

    def stop_buffer(self, wait=10.0):
        self.running = False; return True

    def buffer_active(self):
        return self.running


engine.available = lambda: True
assert isinstance(capture_controller.Controller(dict(preferences.DEFAULTS, clips_dir=str(tmp / "c0"), engine="obs")).obs,
                  obs_client.Obs), '"engine": "obs" keeps OBS Studio'
real_engine, engine.Engine = engine.Engine, FakeEngine
ctl = capture_controller.Controller(dict(preferences.DEFAULTS, clips_dir=str(tmp / "c1")))
engine.Engine = real_engine
assert ctl.engine and isinstance(ctl.obs, FakeEngine)
toasts = []
ctl.toast.connect(lambda t, k: toasts.append(t))
f = ctl.obs
ctl.auto_setup(2560, 1440)
assert f.log == ["plan", "start", "buffer nvenc_av1"] and f.running, f.log
f.log.clear()
ctl.auto_setup(2560, 1440)
assert f.log == ["plan"], "each start the engine takes the plan again (it keeps nothing), without stopping: %s" % f.log
f.lib = None
assert not ctl.obs_running() and ctl.start_obs() and ctl.obs_running()
f.gpu_lost = True
assert ctl._obs_lost_gpu(), "the engine's own log tells of a graphics driver reset"
print("controller PASS")

# an encoder this PC can't run: the next one down, at once, remembered
f.stop_buffer()
f.refuse = {"nvenc_av1"}
f.log.clear()
assert ctl.heal_buffer() and f.profile["RecEncoder"] == "nvenc" and f.running, f.log
assert preferences.load_state().get("failed_encoders") == ["nvenc_av1"]
assert any("NVENC" in t for t in toasts), toasts
f.stop_buffer()
f.refuse = {"nvenc", "x264"}
f.profile["RecEncoder"] = "nvenc"
ctl._heal_failed_at = -1e9
assert not ctl.heal_buffer()
assert toasts[-1] == ctl._cant_record() and "OBS" not in " ".join(toasts), "no OBS to open: %s" % toasts
print("encoder fallback PASS")

# the OBS Studio Capture Menu used before stops recording and closes, once
closed, stopped, running = [], [], [True]
real = obs_client.obs_running, obs_client.close_obs, obs_client.Obs, capture_controller.time.sleep
obs_client.obs_running = lambda: running[0]
obs_client.close_obs = lambda force=False: closed.append(force) or running.__setitem__(0, False)
obs_client.Obs = type("Old", (), {"__init__": lambda s, c: None, "stop_buffer": lambda s: stopped.append(1)})
capture_controller.time.sleep = lambda s: None
ctl._close_old_obs()
assert stopped and closed == [False], (stopped, closed)
ctl._close_old_obs()
assert closed == [False], "nothing to close the second time"
obs_client.obs_running, obs_client.close_obs, obs_client.Obs, capture_controller.time.sleep = real
print("old OBS closed PASS")
