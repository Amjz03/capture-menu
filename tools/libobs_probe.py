"""Experiment: record a replay with libobs inside this process, with no OBS window and no WebSocket.

Capture Menu today starts its own copy of OBS Studio and drives it over obs-websocket. This script checks
whether the same engine (libobs, the core of OBS) can run inside Capture Menu instead: it starts libobs,
captures the screen and the sound, keeps a replay buffer for a few seconds and saves it as an MP4.

It touches nothing of Capture Menu: it only reads the portable OBS that Setup already unpacked
(%LOCALAPPDATA%\\CaptureMenu\\OBS) and writes its clip and log to a folder of its own.

    py -3 tools\\libobs_probe.py                 record 15 s with your Settings, save the last 10 s
    py -3 tools\\libobs_probe.py --resolution 1080p --fps 120 --quality max --codec av1
    py -3 tools\\libobs_probe.py --seconds 30 --keep 20 --encoder obs_x264

Every choice in Settings is here: resolution (native, 1440p, 1080p, 720p), frame rate (30, 60, 120),
quality (light, balanced, high, max), codec (auto, av1, hevc, h264) and the voice on its own track. By default
each one is read from your Capture Menu settings, and the size, bitrate and encoder are worked out by the
same code the app uses today (obs_client), so the clip can be compared with one the app saves.
    py -3 tools\\libobs_probe.py --obs "C:\\Program Files\\obs-studio"

One OBS helper, obs-ffmpeg-mux.exe, writes the MP4 files, and libobs only looks for it beside the program
that runs (here: python.exe; in the built app: CaptureMenu.exe). If it is not there, the script says so;
--put-mux copies it there (the only file it writes outside its own folder).

Windows 10/11, 64-bit Python. Layouts follow libobs 32 (libobs/obs.h, callback/calldata.h).
"""

from __future__ import annotations

import argparse
import ctypes as C
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------------------------- libobs types

c_char_p, c_void_p, c_bool, c_int, c_uint32, c_size_t = C.c_char_p, C.c_void_p, C.c_bool, C.c_int, C.c_uint32, C.c_size_t


class VideoInfo(C.Structure):  # struct obs_video_info
    _fields_ = [("graphics_module", c_char_p),
                ("fps_num", c_uint32), ("fps_den", c_uint32),
                ("base_width", c_uint32), ("base_height", c_uint32),
                ("output_width", c_uint32), ("output_height", c_uint32),
                ("output_format", c_int), ("adapter", c_uint32), ("gpu_conversion", c_bool),
                ("colorspace", c_int), ("range", c_int), ("scale_type", c_int)]


class AudioInfo(C.Structure):  # struct obs_audio_info
    _fields_ = [("samples_per_sec", c_uint32), ("speakers", c_int)]


class CallData(C.Structure):  # struct calldata
    _fields_ = [("stack", c_void_p), ("size", c_size_t), ("capacity", c_size_t), ("fixed", c_bool)]


VIDEO_FORMAT_NV12, VIDEO_CS_709, VIDEO_RANGE_PARTIAL = 2, 2, 1
SCALE_BICUBIC, SCALE_AREA = 2, 5
SPEAKERS_STEREO = 2
MODULE_SUCCESS, VIDEO_SUCCESS = 0, 0
LOG_NAMES = {100: "error", 200: "warning", 300: "info", 400: "debug"}

LOG_HANDLER = C.CFUNCTYPE(None, c_int, c_char_p, c_void_p, c_void_p)  # (level, format, va_list, param)
TASK = C.CFUNCTYPE(None, c_void_p)                                      # obs_task_t
TASK_HANDLER = C.CFUNCTYPE(None, c_void_p, c_void_p, c_bool)           # obs_task_handler_t

# Plugins the replay needs: screen (win-capture), sound (win-wasapi), encoders and the replay buffer itself.
MODULES = ["win-capture", "win-wasapi", "obs-nvenc", "obs-ffmpeg", "obs-qsv11", "obs-x264"]
# Capture Menu's encoder names (OBS Simple mode's) -> libobs encoder ids, newest first where OBS renamed them.
ENCODER_IDS = {
    "nvenc": ["obs_nvenc_h264_tex", "jim_nvenc"],
    "nvenc_hevc": ["obs_nvenc_hevc_tex", "jim_hevc_nvenc"],
    "nvenc_av1": ["obs_nvenc_av1_tex", "jim_av1_nvenc"],
    "amd": ["h264_texture_amf"],
    "amd_hevc": ["h265_texture_amf"],
    "amd_av1": ["av1_texture_amf"],
    "qsv": ["obs_qsv11_v2", "obs_qsv11"],
    "qsv_hevc": ["obs_qsv11_hevc"],
    "qsv_av1": ["obs_qsv11_av1"],
    "x264": ["obs_x264"],
}
RESOLUTION_CHOICES = ["native", "1440p", "1080p", "720p"]
FPS_CHOICES = [30, 60, 120]
QUALITY_CHOICES = ["light", "balanced", "high", "max"]
CODEC_CHOICES = ["auto", "av1", "hevc", "h264"]
MUX = "obs-ffmpeg-mux.exe"
# libobs looks for these beside the running program: the MP4 writer and the tests that tell it which GPU encoders work.
HELPERS = [MUX, "obs-nvenc-test.exe", "obs-amf-test.exe", "obs-qsv-test.exe"]


def default_obs() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "CaptureMenu" / "OBS"


def running_exe() -> Path:
    """The program this process really is (a venv's python.exe hands over to the base one)."""
    buf = C.create_unicode_buffer(32768)
    C.windll.kernel32.GetModuleFileNameW(None, buf, len(buf))
    return Path(buf.value)


def screen_size() -> tuple[int, int]:
    try:
        C.windll.shcore.SetProcessDpiAwareness(2)  # real pixels, not scaled ones
    except Exception:
        C.windll.user32.SetProcessDPIAware()
    return C.windll.user32.GetSystemMetrics(0), C.windll.user32.GetSystemMetrics(1)


class Libobs:
    """The handful of libobs calls the experiment makes, typed."""

    def __init__(self, bin_dir: Path):
        os.add_dll_directory(str(bin_dir))
        os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
        self.dll = C.CDLL(str(bin_dir / "obs.dll"))
        sig = {
            "obs_startup": (c_bool, [c_char_p, c_char_p, c_void_p]),
            "obs_shutdown": (None, []),
            "obs_initialized": (c_bool, []),
            "obs_get_version_string": (c_char_p, []),
            "obs_set_ui_task_handler": (None, [TASK_HANDLER]),
            "base_set_log_handler": (None, [LOG_HANDLER, c_void_p]),
            "obs_reset_audio": (c_bool, [C.POINTER(AudioInfo)]),
            "obs_reset_video": (c_int, [C.POINTER(VideoInfo)]),
            "obs_open_module": (c_int, [C.POINTER(c_void_p), c_char_p, c_char_p]),
            "obs_init_module": (c_bool, [c_void_p]),
            "obs_post_load_modules": (None, []),
            "obs_enum_encoder_types": (c_bool, [c_size_t, C.POINTER(c_char_p)]),
            "obs_data_create": (c_void_p, []),
            "obs_data_release": (None, [c_void_p]),
            "obs_data_set_string": (None, [c_void_p, c_char_p, c_char_p]),
            "obs_data_set_int": (None, [c_void_p, c_char_p, C.c_longlong]),
            "obs_data_set_bool": (None, [c_void_p, c_char_p, c_bool]),
            "obs_get_source_properties": (c_void_p, [c_char_p]),
            "obs_properties_get": (c_void_p, [c_void_p, c_char_p]),
            "obs_properties_destroy": (None, [c_void_p]),
            "obs_property_list_item_count": (c_size_t, [c_void_p]),
            "obs_property_list_item_string": (c_char_p, [c_void_p, c_size_t]),
            "obs_property_list_item_name": (c_char_p, [c_void_p, c_size_t]),
            "obs_source_create": (c_void_p, [c_char_p, c_char_p, c_void_p, c_void_p]),
            "obs_source_release": (None, [c_void_p]),
            "obs_source_get_width": (c_uint32, [c_void_p]),
            "obs_source_set_audio_mixers": (None, [c_void_p, c_uint32]),
            "obs_source_get_height": (c_uint32, [c_void_p]),
            "obs_set_output_source": (None, [c_uint32, c_void_p]),
            "obs_get_video": (c_void_p, []),
            "obs_get_audio": (c_void_p, []),
            "obs_video_encoder_create": (c_void_p, [c_char_p, c_char_p, c_void_p, c_void_p]),
            "obs_audio_encoder_create": (c_void_p, [c_char_p, c_char_p, c_void_p, c_size_t, c_void_p]),
            "obs_encoder_set_video": (None, [c_void_p, c_void_p]),
            "obs_encoder_set_audio": (None, [c_void_p, c_void_p]),
            "obs_encoder_release": (None, [c_void_p]),
            "obs_output_create": (c_void_p, [c_char_p, c_char_p, c_void_p, c_void_p]),
            "obs_output_set_video_encoder": (None, [c_void_p, c_void_p]),
            "obs_output_set_audio_encoder": (None, [c_void_p, c_void_p, c_size_t]),
            "obs_output_start": (c_bool, [c_void_p]),
            "obs_output_stop": (None, [c_void_p]),
            "obs_output_active": (c_bool, [c_void_p]),
            "obs_output_get_last_error": (c_char_p, [c_void_p]),
            "obs_output_get_proc_handler": (c_void_p, [c_void_p]),
            "obs_output_release": (None, [c_void_p]),
            "obs_get_total_frames": (c_uint32, []),
            "obs_get_lagged_frames": (c_uint32, []),
            "proc_handler_call": (c_bool, [c_void_p, c_char_p, C.POINTER(CallData)]),
            "bfree": (None, [c_void_p]),
        }
        for name, (res, args) in sig.items():
            f = getattr(self.dll, name)
            f.restype, f.argtypes = res, args

    def __getattr__(self, name):
        return getattr(self.dll, name)

    def data(self, **values) -> int:
        d = self.dll.obs_data_create()
        for k, v in values.items():
            if isinstance(v, bool):
                self.dll.obs_data_set_bool(d, k.encode(), v)
            elif isinstance(v, int):
                self.dll.obs_data_set_int(d, k.encode(), v)
            else:
                self.dll.obs_data_set_string(d, k.encode(), str(v).encode())
        return d

    def list_items(self, source_id: str, prop: str) -> list[tuple[str, str]]:
        props = self.dll.obs_get_source_properties(source_id.encode())
        if not props:
            return []
        try:
            p = self.dll.obs_properties_get(props, prop.encode())
            if not p:
                return []
            return [((self.dll.obs_property_list_item_name(p, i) or b"").decode("utf-8", "replace"),
                     (self.dll.obs_property_list_item_string(p, i) or b"").decode("utf-8", "replace"))
                    for i in range(self.dll.obs_property_list_item_count(p))]
        finally:
            self.dll.obs_properties_destroy(props)

    def encoder_types(self) -> list[str]:
        out, i, name = [], 0, c_char_p()
        while self.dll.obs_enum_encoder_types(i, C.byref(name)):
            out.append(name.value.decode())
            i += 1
        return out

    def call(self, handler: int, proc: str) -> bool:
        cd = CallData()
        ok = self.dll.proc_handler_call(handler, proc.encode(), C.byref(cd))
        if cd.stack and not cd.fixed:
            self.dll.bfree(cd.stack)
        return ok


# --------------------------------------------------------------------------------------------- the experiment

class Log:
    def __init__(self, path: Path):
        self.file = open(path, "w", encoding="utf-8")
        self._vsnprintf = C.cdll.msvcrt._vsnprintf
        self._vsnprintf.argtypes = [C.c_char_p, c_size_t, c_char_p, c_void_p]
        self.handler = LOG_HANDLER(self._from_libobs)  # kept alive for the whole run

    def __call__(self, text: str):
        line = f"{datetime.now():%H:%M:%S.%f}"[:-3] + "  " + text
        print(line, flush=True)
        self.file.write(line + "\n")
        self.file.flush()

    def _from_libobs(self, level, fmt, args, _param):
        buf = C.create_string_buffer(4096)
        self._vsnprintf(buf, len(buf) - 1, fmt, args)
        line = f"[libobs {LOG_NAMES.get(level, level)}] " + buf.value.decode("utf-8", "replace")
        self.file.write(f"{datetime.now():%H:%M:%S.%f}"[:-3] + "  " + line + "\n")
        if level <= 200:
            print(line, flush=True)


def run_ui_task(task, param, _wait):
    TASK(task)(param)  # no UI thread here: libobs's UI tasks run where they are asked for


UI_TASKS = TASK_HANDLER(run_ui_task)


def rerun_from_private_python(folder: Path, bin_dir: Path, log) -> int:
    """Copy python.exe and its DLLs to `folder`, put the mux helper beside them, and run this script there."""
    import subprocess
    base = Path(sys.base_prefix)
    folder.mkdir(parents=True, exist_ok=True)
    for f in [base / "python.exe", *base.glob("python3*.dll"), *base.glob("vcruntime140*.dll"),
              *(bin_dir / h for h in HELPERS)]:
        if f.exists() and not (folder / f.name).exists():
            shutil.copy2(f, folder / f.name)
    log(f"{running_exe().parent} is not writable; running again from {folder / 'python.exe'}")
    if hasattr(log, "file"):
        log.file.close()
    env = dict(os.environ, PYTHONHOME=str(base))  # the copy still uses the real Python's library and packages
    return subprocess.call([str(folder / "python.exe"), str(Path(sys.argv[0]).resolve()), *sys.argv[1:]], env=env)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--obs", type=Path, default=default_obs(), help="an OBS Studio folder (default: Capture Menu's own)")
    ap.add_argument("--out", type=Path, default=Path.home() / "Videos" / "libobs-probe", help="where the clip and log go")
    ap.add_argument("--seconds", type=int, default=15, help="how long to record before saving")
    ap.add_argument("--keep", type=int, default=10, help="length of the replay buffer, in seconds")
    ap.add_argument("--resolution", choices=RESOLUTION_CHOICES, help="default: your Settings")
    ap.add_argument("--fps", type=int, choices=FPS_CHOICES, help="default: your Settings")
    ap.add_argument("--quality", choices=QUALITY_CHOICES, help="default: your Settings")
    ap.add_argument("--codec", choices=CODEC_CHOICES, help="default: your Settings")
    ap.add_argument("--voice-track", choices=["on", "off"], help="your voice and the game on tracks of their own (default: Settings)")
    ap.add_argument("--bitrate", type=int, default=0, help="video kbps (default: what the app would pick)")
    ap.add_argument("--encoder", default="", help="a libobs encoder id, e.g. obs_x264 (default: what the app would pick)")
    ap.add_argument("--put-mux", action="store_true", help=f"copy {MUX} beside the running python.exe if missing")
    a = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from capturemenu import obs_client, preferences  # the app's own choices, so the clip matches the app's
    cfg = preferences.load_config()
    for key, value in [("resolution", a.resolution), ("fps", a.fps), ("quality", a.quality), ("video_codec", a.codec)]:
        if value is not None:
            cfg[key] = value
    if a.voice_track:
        cfg["voice_track"] = a.voice_track == "on"

    if sys.platform != "win32" or C.sizeof(c_void_p) != 8:
        print("Needs 64-bit Python on Windows.")
        return 2
    obs = a.obs
    bin_dir = obs / "bin" / "64bit"
    if not (bin_dir / "obs.dll").exists():
        print(f"No OBS found at {obs} (obs.dll missing). Run Setup, or pass --obs \"C:\\Program Files\\obs-studio\".")
        return 2

    a.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    log = Log(a.out / f"probe {stamp}.log")
    log(f"OBS folder: {obs}")

    mux_beside = running_exe().parent / MUX
    if not mux_beside.exists():
        if a.put_mux:
            try:
                shutil.copy2(bin_dir / MUX, mux_beside)
                log(f"copied {MUX} to {mux_beside}")
            except PermissionError:
                # Python lives in a folder only an admin may write to (C:\Python314, Program Files): run this
                # script again from a private copy of python.exe in the probe folder, with the helper beside it.
                return rerun_from_private_python(a.out / "python", bin_dir, log)
        else:
            log(f"{MUX} is not beside {running_exe()}: libobs could record but not write the MP4.")
            log("Run again with --put-mux to copy it there (in the built app it simply ships beside CaptureMenu.exe).")
            return 2

    clock = time.perf_counter()
    lib = Libobs(bin_dir)
    lib.base_set_log_handler(log.handler, None)
    # libobs finds its effects (shaders) relative to the working directory.
    os.chdir(obs / "data" / "libobs")
    config = a.out / "plugin_config"
    config.mkdir(exist_ok=True)
    if not lib.obs_startup(b"en-US", (str(config) + os.sep).encode(), None):
        log("FAIL obs_startup")
        return 1
    lib.obs_set_ui_task_handler(UI_TASKS)
    log(f"libobs {lib.obs_get_version_string().decode()} started")

    sources, encoders, outputs = [], [], []
    try:
        if not lib.obs_reset_audio(C.byref(AudioInfo(48000, SPEAKERS_STEREO))):
            log("FAIL obs_reset_audio")
            return 1
        fps = int(cfg["fps"])
        quality = cfg.get("quality", "balanced")
        voice = bool(cfg.get("voice_track", True))
        sw, sh = screen_size()
        ow, oh = obs_client.output_size(sw, sh, cfg.get("resolution", "native"))
        vi = VideoInfo(b"libobs-d3d11", fps, 1, sw, sh, ow, oh, VIDEO_FORMAT_NV12, 0, True,
                       VIDEO_CS_709, VIDEO_RANGE_PARTIAL, SCALE_AREA if oh < sh else SCALE_BICUBIC)
        rc = lib.obs_reset_video(C.byref(vi))
        if rc != VIDEO_SUCCESS:
            log(f"FAIL obs_reset_video returned {rc}")
            return 1
        log(f"settings: {cfg.get('resolution')} · {fps} FPS · {quality} quality · codec {cfg.get('video_codec')}"
            f" · voice track {'on' if voice else 'off'}")
        log(f"video {sw}x{sh} -> {ow}x{oh} at {fps} fps")

        for name in MODULES:
            dll = obs / "obs-plugins" / "64bit" / f"{name}.dll"
            if not dll.exists():
                log(f"  module {name}: not in this OBS")
                continue
            module = c_void_p()
            rc = lib.obs_open_module(C.byref(module), str(dll).encode(),
                                     (str(obs / "data" / "obs-plugins" / name) + os.sep).encode())
            ok = rc == MODULE_SUCCESS and lib.obs_init_module(module)
            log(f"  module {name}: {'ok' if ok else f'failed ({rc})'}")
        lib.obs_post_load_modules()
        log(f"libobs ready in {time.perf_counter() - clock:.2f} s")

        # Screen: the first monitor libobs lists.
        monitors = lib.list_items("monitor_capture", "monitor_id")
        monitors = [m for m in monitors if m[1] and m[1] != "DUMMY"]
        if not monitors:
            log("FAIL no monitor listed by monitor_capture")
            return 1
        log(f"screen: {monitors[0][0]}")
        d = lib.data(monitor_id=monitors[0][1], capture_cursor=True)
        screen = lib.obs_source_create(b"monitor_capture", b"probe screen", d, None)
        lib.obs_data_release(d)
        sources.append(screen)
        lib.obs_set_output_source(0, screen)

        # Sound: what the PC plays, and the default microphone. As in the app, with the voice track on the
        # clip has 3 tracks: 1 everything, 2 the game, 3 the microphone (libobs mixers 0, 1, 2).
        for channel, kind, label, mixers in [(1, "wasapi_output_capture", "desktop sound", 0b011),
                                             (3, "wasapi_input_capture", "microphone", 0b101)]:
            d = lib.data(device_id="default")
            src = lib.obs_source_create(kind.encode(), f"probe {label}".encode(), d, None)
            lib.obs_data_release(d)
            if src:
                sources.append(src)
                lib.obs_source_set_audio_mixers(src, mixers if voice else 0b001)
                lib.obs_set_output_source(channel, src)
                log(f"{label}: default device")

        # Encoders.
        available = lib.encoder_types()
        log("encoders: " + ", ".join(available))
        if a.encoder:
            plan = [(a.encoder, a.encoder)]
        else:
            # The app's pick: the best encoder of the PC's graphics cards, the codec chosen in Settings, then the
            # same maker's H.264, then the processor.
            gpus = obs_client.gpu_names()
            log("graphics: " + ", ".join(gpus))
            best = obs_client.pick_encoder(gpus)
            first = obs_client.choose_encoder(best, cfg.get("video_codec", "auto"))
            names = list(dict.fromkeys([first, *obs_client.fallback_encoders(first)]))
            plan = [(n, eid) for n in names for eid in ENCODER_IDS.get(n, [])]
        video = None
        for name, eid in plan:
            if eid not in available:
                continue
            kbps = a.bitrate or obs_client.pick_bitrate(name, ow, oh, fps, quality)
            settings = dict(rate_control="CBR", bitrate=kbps, keyint_sec=2)
            if eid == "obs_x264":
                settings["preset"] = "veryfast"
            d = lib.data(**settings)
            video = lib.obs_video_encoder_create(eid.encode(), b"probe video", d, None)
            lib.obs_data_release(d)
            if video:
                log(f"video encoder: {eid} ({name}) at {kbps} kbps")
                break
        if not video:
            log(f"FAIL no video encoder of {[e for _, e in plan]} could be created")
            return 1
        encoders.append(video)
        lib.obs_encoder_set_video(video, lib.obs_get_video())
        audios = []
        for track in range(3 if voice else 1):
            d = lib.data(bitrate=192 if quality in ("high", "max") else 160)
            audio = lib.obs_audio_encoder_create(b"ffmpeg_aac", f"probe audio {track + 1}".encode(), d, track, None)
            lib.obs_data_release(d)
            if not audio:
                log("FAIL could not create the AAC encoder")
                return 1
            encoders.append(audio)
            audios.append(audio)
            lib.obs_encoder_set_audio(audio, lib.obs_get_audio())
        log(f"audio: {len(audios)} track(s)")

        # Replay buffer.
        d = lib.data(directory=str(a.out), format="probe %CCYY-%MM-%DD %hh-%mm-%ss", extension="mp4",
                     allow_spaces=True, max_time_sec=a.keep, max_size_mb=4096)
        replay = lib.obs_output_create(b"replay_buffer", b"probe replay", d, None)
        lib.obs_data_release(d)
        if not replay:
            log("FAIL could not create the replay buffer")
            return 1
        outputs.append(replay)
        lib.obs_output_set_video_encoder(replay, video)
        for track, audio in enumerate(audios):
            lib.obs_output_set_audio_encoder(replay, audio, track)
        if not lib.obs_output_start(replay):
            err = lib.obs_output_get_last_error(replay)
            log(f"FAIL replay buffer did not start: {err.decode() if err else 'no reason given'}")
            return 1
        log(f"replay buffer running; recording {a.seconds} s (switch to a game or play a video)")

        time.sleep(1)
        log(f"screen source is {lib.obs_source_get_width(screen)}x{lib.obs_source_get_height(screen)}")
        time.sleep(max(0, a.seconds - 1))

        before = set(a.out.glob("*.mp4"))
        log("saving")
        t0 = time.perf_counter()
        if not lib.call(lib.obs_output_get_proc_handler(replay), "save"):
            log("FAIL the replay buffer refused to save")
            return 1
        clip = None
        while time.perf_counter() - t0 < 30 and clip is None:
            time.sleep(0.25)
            new = set(a.out.glob("*.mp4")) - before
            for f in new:
                size = f.stat().st_size
                time.sleep(0.5)
                if size > 0 and f.stat().st_size == size:
                    clip = f
        total, lagged = lib.obs_get_total_frames(), lib.obs_get_lagged_frames()
        log(f"frames drawn {total}, lagged {lagged}")
        if clip is None:
            log("FAIL no clip appeared within 30 s")
            return 1
        log(f"PASS clip saved in {time.perf_counter() - t0:.2f} s: {clip} ({clip.stat().st_size / 1e6:.1f} MB)")
        return 0
    finally:
        for o in outputs:
            lib.obs_output_stop(o)
            for _ in range(50):
                if not lib.obs_output_active(o):
                    break
                time.sleep(0.1)
        for ch in (0, 1, 3):
            lib.obs_set_output_source(ch, None)
        for o in outputs:
            lib.obs_output_release(o)
        for e in encoders:
            lib.obs_encoder_release(e)
        for s in sources:
            lib.obs_source_release(s)
        lib.obs_shutdown()
        log("libobs shut down")


if __name__ == "__main__":
    sys.exit(main())
