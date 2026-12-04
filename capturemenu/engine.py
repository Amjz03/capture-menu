"""OBS's engine (libobs) inside Capture Menu: no OBS window, no OBS process, no WebSocket.

Engine has the methods the controller uses on obs_client.Obs, so either can record. As with OBS, the last
minutes go to disk: one recording split into a new file every obs_client.SPLIT_SECONDS in
obs_client.BUFFER_DIR, which the controller joins and prunes as it always has. The plan the controller
makes (obs_client.obs_plan) is read the same way: video size and FPS, encoder, bitrate, tracks, HDR.

The engine's files come with the app (an obs folder beside CaptureMenu.exe, OBS's own layout); while
developing, the portable OBS Setup unpacks (obs_client.OBS_DIR) is used. A few OBS helpers (the MP4
writer and the encoder tests) are only looked for beside the running program, CaptureMenu.exe.
"""
from __future__ import annotations

from pathlib import Path
import ctypes as C
import os
import subprocess
import sys
import threading
import time

from . import media, obs_client, preferences, runtime, windows

c_char_p, c_void_p, c_bool, c_int, c_uint32, c_size_t = C.c_char_p, C.c_void_p, C.c_bool, C.c_int, C.c_uint32, C.c_size_t


class VideoInfo(C.Structure):          # struct obs_video_info (libobs 32)
    _fields_ = [("graphics_module", c_char_p), ("fps_num", c_uint32), ("fps_den", c_uint32),
                ("base_width", c_uint32), ("base_height", c_uint32),
                ("output_width", c_uint32), ("output_height", c_uint32),
                ("output_format", c_int), ("adapter", c_uint32), ("gpu_conversion", c_bool),
                ("colorspace", c_int), ("range", c_int), ("scale_type", c_int)]


class AudioInfo(C.Structure):          # struct obs_audio_info
    _fields_ = [("samples_per_sec", c_uint32), ("speakers", c_int)]


class CallData(C.Structure):           # struct calldata
    _fields_ = [("stack", c_void_p), ("size", c_size_t), ("capacity", c_size_t), ("fixed", c_bool)]


class Vec2(C.Structure):
    _fields_ = [("x", C.c_float), ("y", C.c_float)]


class ScaleInfo(C.Structure):          # struct video_scale_info
    _fields_ = [("format", c_int), ("width", c_uint32), ("height", c_uint32), ("range", c_int), ("colorspace", c_int)]


class VideoData(C.Structure):          # struct video_data
    _fields_ = [("data", c_void_p * 8), ("linesize", c_uint32 * 8), ("timestamp", C.c_uint64)]


NV12, RGBA, P010 = 2, 6, 18                      # enum video_format
CS_709, CS_2100_PQ = 2, 4                        # enum video_colorspace
RANGE_PARTIAL, RANGE_FULL = 1, 2
SCALE_BICUBIC, SCALE_AREA = 2, 5
SPEAKERS_STEREO = 2
BOUNDS_SCALE_INNER, ALIGN_TOP_LEFT = 2, 5
LOG_LEVELS = {100: 40, 200: 30, 300: 20, 400: 10}  # libobs -> logging
GPU_LOST = ("0x887A0005", "0x887A0006", "0x887A0007")
# win-capture looks for game capture's hook and helpers at load; Capture Menu records the screen and ships none
GAME_CAPTURE_NOISE = ("graphics-hook", "graphics-offsets", "CreateProcessW failed: 87")

LOG_HANDLER = C.CFUNCTYPE(None, c_int, c_char_p, c_void_p, c_void_p)
TASK = C.CFUNCTYPE(None, c_void_p)
TASK_HANDLER = C.CFUNCTYPE(None, c_void_p, c_void_p, c_bool)
RAW_VIDEO = C.CFUNCTYPE(None, c_void_p, C.POINTER(VideoData))

MODULES = ["win-capture", "win-wasapi", "obs-outputs", "obs-filters",
           "obs-nvenc", "obs-ffmpeg", "obs-qsv11", "obs-x264"]
HELPERS = ["obs-ffmpeg-mux.exe", "obs-nvenc-test.exe", "obs-amf-test.exe", "obs-qsv-test.exe"]
# Capture Menu's encoder names (OBS Simple mode's) -> libobs encoder ids, newest first where OBS renamed them
ENCODER_IDS = {
    "nvenc": ["obs_nvenc_h264_tex", "jim_nvenc"], "nvenc_hevc": ["obs_nvenc_hevc_tex", "jim_hevc_nvenc"],
    "nvenc_av1": ["obs_nvenc_av1_tex", "jim_av1_nvenc"],
    "amd": ["h264_texture_amf"], "amd_hevc": ["h265_texture_amf"], "amd_av1": ["av1_texture_amf"],
    "qsv": ["obs_qsv11_v2", "obs_qsv11"], "qsv_hevc": ["obs_qsv11_hevc"], "qsv_av1": ["obs_qsv11_av1"],
    "x264": ["obs_x264"],
}
SCREEN, DESKTOP, MIC = "Display Capture", "Desktop Audio", "Mic/Aux"
KEYFRAME_SECONDS = 1      # a save starts at a keyframe: every second, so a clip is as long as asked


def app_dir() -> Path:
    return Path(sys.executable).parent


def engine_root() -> Path | None:
    """The folder with OBS's layout (bin/64bit/obs.dll, data, obs-plugins): beside the app, else Setup's OBS."""
    for root in (app_dir() / "obs", obs_client.OBS_DIR):
        if (root / "bin" / "64bit" / "obs.dll").exists():
            return root
    return None


def available() -> bool:
    """The engine's files are here and its helpers beside the program (installer\\stage_engine.ps1 puts both
    beside CaptureMenu.exe). Without the helpers no GPU encoder would pass its test, so Capture Menu run
    from source records with OBS Studio instead."""
    return (runtime.IS_WINDOWS and C.sizeof(c_void_p) == 8 and engine_root() is not None
            and all((app_dir() / h).exists() for h in HELPERS))


SIGNATURES = {
    "obs_startup": (c_bool, [c_char_p, c_char_p, c_void_p]),
    "obs_shutdown": (None, []),
    "obs_get_version_string": (c_char_p, []),
    "obs_add_data_path": (None, [c_char_p]),
    "obs_set_ui_task_handler": (None, [TASK_HANDLER]),
    "base_set_log_handler": (None, [LOG_HANDLER, c_void_p]),
    "obs_reset_audio": (c_bool, [C.POINTER(AudioInfo)]),
    "obs_reset_video": (c_int, [C.POINTER(VideoInfo)]),
    "obs_set_video_levels": (None, [C.c_float, C.c_float]),
    "obs_open_module": (c_int, [C.POINTER(c_void_p), c_char_p, c_char_p]),
    "obs_init_module": (c_bool, [c_void_p]),
    "obs_post_load_modules": (None, []),
    "obs_enum_encoder_types": (c_bool, [c_size_t, C.POINTER(c_char_p)]),
    "obs_data_create": (c_void_p, []),
    "obs_data_release": (None, [c_void_p]),
    "obs_data_set_string": (None, [c_void_p, c_char_p, c_char_p]),
    "obs_data_set_int": (None, [c_void_p, c_char_p, C.c_longlong]),
    "obs_data_set_double": (None, [c_void_p, c_char_p, C.c_double]),
    "obs_data_set_bool": (None, [c_void_p, c_char_p, c_bool]),
    "obs_get_source_properties": (c_void_p, [c_char_p]),
    "obs_properties_get": (c_void_p, [c_void_p, c_char_p]),
    "obs_properties_destroy": (None, [c_void_p]),
    "obs_property_list_item_count": (c_size_t, [c_void_p]),
    "obs_property_list_item_string": (c_char_p, [c_void_p, c_size_t]),
    "obs_property_list_item_name": (c_char_p, [c_void_p, c_size_t]),
    "obs_source_create": (c_void_p, [c_char_p, c_char_p, c_void_p, c_void_p]),
    "obs_source_create_private": (c_void_p, [c_char_p, c_char_p, c_void_p]),
    "obs_source_update": (None, [c_void_p, c_void_p]),
    "obs_source_release": (None, [c_void_p]),
    "obs_source_set_audio_mixers": (None, [c_void_p, c_uint32]),
    "obs_source_set_muted": (None, [c_void_p, c_bool]),
    "obs_source_muted": (c_bool, [c_void_p]),
    "obs_source_filter_add": (None, [c_void_p, c_void_p]),
    "obs_source_filter_remove": (None, [c_void_p, c_void_p]),
    "obs_scene_create": (c_void_p, [c_char_p]),
    "obs_scene_release": (None, [c_void_p]),
    "obs_scene_get_source": (c_void_p, [c_void_p]),
    "obs_scene_add": (c_void_p, [c_void_p, c_void_p]),
    "obs_sceneitem_set_pos": (None, [c_void_p, C.POINTER(Vec2)]),
    "obs_sceneitem_set_alignment": (None, [c_void_p, c_uint32]),
    "obs_sceneitem_set_bounds_type": (None, [c_void_p, c_int]),
    "obs_sceneitem_set_bounds_alignment": (None, [c_void_p, c_uint32]),
    "obs_sceneitem_set_bounds": (None, [c_void_p, C.POINTER(Vec2)]),
    "obs_set_output_source": (None, [c_uint32, c_void_p]),
    "obs_get_video": (c_void_p, []),
    "obs_get_audio": (c_void_p, []),
    "obs_add_raw_video_callback": (None, [C.POINTER(ScaleInfo), RAW_VIDEO, c_void_p]),
    "obs_remove_raw_video_callback": (None, [RAW_VIDEO, c_void_p]),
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
    "obs_output_force_stop": (None, [c_void_p]),
    "obs_output_active": (c_bool, [c_void_p]),
    "obs_output_get_last_error": (c_char_p, [c_void_p]),
    "obs_output_get_proc_handler": (c_void_p, [c_void_p]),
    "obs_output_get_total_bytes": (C.c_uint64, [c_void_p]),
    "obs_output_release": (None, [c_void_p]),
    "proc_handler_call": (c_bool, [c_void_p, c_char_p, C.POINTER(CallData)]),
    "bfree": (None, [c_void_p]),
}


def _run_ui_task(task, param, _wait):
    TASK(task)(param)        # no OBS UI thread here: its UI tasks run where they are asked for


_UI_TASKS = TASK_HANDLER(_run_ui_task)


class Engine:
    """libobs, typed, with the methods the controller uses on obs_client.Obs. Every call holds one lock."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self._lock = threading.RLock()
        self.lib = None
        self.root: Path | None = None
        self.version = "0"
        self.plan: dict | None = None
        self.profile: dict[str, str] = {}      # the plan's Simple-mode keys, as obs_client.Obs reads them
        self.video: VideoInfo | None = None
        self.scene = self.screen = self.item = self.colour = None
        self.audio: dict[str, int] = {}
        self.monitor_id = ""
        self.mic_device = "default"
        self.output = None
        self.encoders: list[int] = []
        self.last_error = ""
        self.gpu_lost = False
        self.unfitted: set = set()
        self._log_cb = LOG_HANDLER(self._from_libobs)
        self._vsnprintf = C.cdll.msvcrt._vsnprintf if runtime.IS_WINDOWS else None
        if self._vsnprintf:
            self._vsnprintf.argtypes = [c_char_p, c_size_t, c_char_p, c_void_p]

    # ---- start and stop
    def _from_libobs(self, level, fmt, args, _param):
        buf = C.create_string_buffer(4096)
        self._vsnprintf(buf, len(buf) - 1, fmt, args)
        text = buf.value.decode("utf-8", "replace")
        if any(code in text for code in GPU_LOST):
            self.gpu_lost = True
        if any(s in text for s in GAME_CAPTURE_NOISE):
            level = 400      # game capture's own files don't ship (stage_engine.ps1): not an error worth reading
        if level <= 300:     # debug lines stay out of the app's log
            runtime.log.log(LOG_LEVELS.get(level, 20), "libobs: %s", text)

    def started(self) -> bool:
        return self.lib is not None

    def start(self) -> bool:
        """Loads libobs, its plugins, the screen and the sound. True once it runs (at once if it did)."""
        with self._lock:
            if self.lib is not None:
                return True
            root = engine_root()
            if root is None:
                runtime.log.warning("no OBS engine found beside %s or in %s", app_dir(), obs_client.OBS_DIR)
                return False
            missing = [h for h in HELPERS if not (app_dir() / h).exists()]
            if missing:      # recording works without them, but the GPU encoders can't be tested and MP4 muxing may fail
                runtime.log.warning("OBS helpers not beside %s: %s", app_dir(), ", ".join(missing))
            bin_dir = root / "bin" / "64bit"
            os.add_dll_directory(str(bin_dir))
            lib = C.CDLL(str(bin_dir / "obs.dll"))
            for name, (res, args) in SIGNATURES.items():
                f = getattr(lib, name)
                f.restype, f.argtypes = res, args
            lib.base_set_log_handler(self._log_cb, None)
            lib.obs_add_data_path((str(root / "data" / "libobs") + "/").encode())
            config = obs_client.BUFFER_DIR.parent / "Engine"
            config.mkdir(parents=True, exist_ok=True)
            if not lib.obs_startup(b"en-US", (str(config) + os.sep).encode(), None):
                runtime.log.error("libobs did not start")
                return False
            self.lib, self.root = lib, root
            lib.obs_set_ui_task_handler(_UI_TASKS)
            self.version = lib.obs_get_version_string().decode()
            if not lib.obs_reset_audio(C.byref(AudioInfo(48000, SPEAKERS_STEREO))):
                runtime.log.error("libobs: no sound")
            self.plan = self.plan or self._default_plan()
            if not self._reset_video():
                self.shutdown()
                return False
            for name in MODULES:
                dll = root / "obs-plugins" / "64bit" / f"{name}.dll"
                module = c_void_p()
                if not dll.exists() or lib.obs_open_module(C.byref(module), str(dll).encode(),
                                                           (str(root / "data" / "obs-plugins" / name) + "/").encode()) != 0 \
                        or not lib.obs_init_module(module):
                    runtime.log.warning("libobs: plugin %s did not load", name)
            lib.obs_post_load_modules()
            self._make_sources()
            runtime.log.info("libobs %s started from %s", self.version, root)
            return True

    def shutdown(self):
        with self._lock:
            if self.lib is None:
                return
            self.stop_buffer()
            lib = self.lib
            for ch in range(6):
                lib.obs_set_output_source(ch, None)
            if self.colour:
                lib.obs_source_filter_remove(self.screen, self.colour)
                lib.obs_source_release(self.colour)
            for src in [self.screen, *self.audio.values()]:
                if src:
                    lib.obs_source_release(src)
            if self.scene:
                lib.obs_scene_release(self.scene)
            self.scene = self.screen = self.item = self.colour = None
            self.audio = {}
            lib.obs_shutdown()
            self.lib = None
            runtime.log.info("libobs shut down")

    def restart(self) -> bool:
        """The buffer stopped and started again with the plan as it is now (a new encoder, a reset GPU)."""
        with self._lock:
            self.gpu_lost = False
            self.stop_buffer()
            return self.start() and self.start_buffer()

    # ---- the plan (obs_client.obs_plan)
    def _default_plan(self) -> dict:
        w, h = _screen_px()
        enc = obs_client.pick_encoder(obs_client.gpu_names(), preferences.load_state().get("failed_encoders", []))
        return obs_client.obs_plan(self.cfg, w, h, enc, self.version)

    def apply_plan(self, plan: dict) -> bool:
        """Takes the plan; True if anything changed. Size, FPS and colours change at once (the buffer stops for
        a moment); the encoder, bitrate and tracks with the next start_buffer."""
        with self._lock:
            old = (self.plan or {}).get("video"), dict(self.profile)
            self.plan = plan
            self.profile = {name: value for _, name, value in plan["profile"]}
            changed = old != (plan["video"], self.profile)
            if self.lib is None and not self.start():
                return changed
            if self._video_info() != self._video_tuple():
                self.stop_buffer()
                self._reset_video()
                self.fit_to_canvas(SCREEN)
            self._set_mixers()
            self.set_colours(plan.get("force_sdr", False), plan.get("vivid"))
            return changed

    def _video_info(self) -> tuple:
        v = self.plan["video"]
        hdr = self.profile.get("ColorFormat") == "P010"
        return (v["baseWidth"], v["baseHeight"], v["outputWidth"], v["outputHeight"], v["fpsNumerator"], hdr)

    def _video_tuple(self) -> tuple | None:
        v = self.video
        return v and (v.base_width, v.base_height, v.output_width, v.output_height, v.fps_num, v.output_format == P010)

    def _reset_video(self) -> bool:
        bw, bh, ow, oh, fps, hdr = self._video_info()
        vi = VideoInfo(b"libobs-d3d11", fps, 1, bw, bh, ow, oh, P010 if hdr else NV12, 0, True,
                       CS_2100_PQ if hdr else CS_709, RANGE_PARTIAL, SCALE_AREA if oh < bh else SCALE_BICUBIC)
        rc = self.lib.obs_reset_video(C.byref(vi))
        if rc != 0:
            runtime.log.error("libobs: video %sx%s -> %sx%s at %s fps did not start (%s)", bw, bh, ow, oh, fps, rc)
            return False
        self.video = vi
        white = int(self.profile.get("SdrWhiteLevel") or 300)
        self.lib.obs_set_video_levels(float(white), 1000.0)
        runtime.log.info("libobs video %sx%s -> %sx%s at %s fps%s", bw, bh, ow, oh, fps, " HDR" if hdr else "")
        return True

    # ---- obs_client.Obs's requests the controller makes
    def raw(self, request: str, data: dict | None = None) -> dict:
        if request == "GetVideoSettings":
            return dict(self.plan["video"]) if self.plan else {}
        if request == "GetVersion":
            return {"obsVersion": self.version}
        raise NotImplementedError(request)

    def call(self, name: str, *args):
        if name == "get_version":
            if not self.start():
                raise obs_client.ObsOffline("the OBS engine did not start")
            return self.version
        raise NotImplementedError(name)

    def profile_value(self, category: str, name: str) -> str | None:
        return "Simple" if (category, name) == ("Output", "Mode") else self.profile.get(name)

    def set_profile(self, params: list[tuple[str, str, str]]) -> bool:
        changed = any(self.profile.get(n) != v for _, n, v in params)
        self.profile.update({n: v for _, n, v in params})
        return changed

    @staticmethod
    def streaming() -> bool:
        return False

    def stop_ram_buffer(self):
        pass

    # ---- the last minutes on disk
    def buffer_active(self) -> bool:
        with self._lock:
            return bool(self.output) and self.lib.obs_output_active(self.output)

    def record_status(self) -> tuple[bool, int]:
        return self.buffer_active(), 0

    def recorded_bytes(self) -> int | None:
        with self._lock:
            return int(self.lib.obs_output_get_total_bytes(self.output)) if self.buffer_active() else None

    def start_buffer(self, wait: float = 8.0) -> bool:
        """Records the last minutes into BUFFER_DIR with the plan's encoder. False when it won't start (most
        often an encoder this PC can't run: last_error says why)."""
        with self._lock:
            if self.buffer_active():
                return True
            if not self.start():
                return False
            self.stop_buffer()
            lib = self.lib
            encoder = self.profile.get("RecEncoder") or "x264"
            ids = [e for e in ENCODER_IDS.get(encoder, []) if e in self._encoder_types()]
            if not ids:
                self.last_error = f"no {encoder} encoder in this OBS"
                runtime.log.warning("libobs: %s", self.last_error)
                return False
            hdr = self.profile.get("ColorFormat") == "P010"
            if hdr and obs_client.codec_of(encoder) == "h264":
                # H.264 has no 10-bit HDR (a fallback from HEVC / AV1): normal colours, as obs_plan does for it
                runtime.log.info("libobs: %s can't record HDR; recording in normal colours", encoder)
                self.profile.update(ColorFormat="NV12", ColorSpace="709")
                self.plan = dict(self.plan, hdr=False, force_sdr=True, vivid=obs_client.COLOUR_BOOST.get(
                    self.cfg.get("colours", "vivid")) if self.profile.get("SdrWhiteLevel") else None)
                self._reset_video()
                self.fit_to_canvas(SCREEN)
                self.set_colours(True, self.plan["vivid"])
                hdr = False
            settings = dict(rate_control="CBR", bitrate=int(self.profile.get("VBitrate") or 8000),
                            keyint_sec=KEYFRAME_SECONDS)
            if encoder == "x264":
                settings["preset"] = "veryfast"
            if hdr and obs_client.codec_of(encoder) == "hevc":
                settings["profile"] = "main10"
            video = self._new(lib.obs_video_encoder_create, ids[0].encode(), b"Capture Menu video", settings, None)
            if not video:
                self.last_error = f"{ids[0]} could not be created"
                return False
            self.encoders.append(video)
            lib.obs_encoder_set_video(video, lib.obs_get_video())
            tracks = 3 if self.profile.get("RecTracks") == "7" else 1
            kbps = 192 if self.profile.get("RecQuality") == "HQ" else 160
            audios = []
            for track in range(tracks):
                audio = self._new(lib.obs_audio_encoder_create, b"ffmpeg_aac", f"Capture Menu audio {track + 1}".encode(),
                                  {"bitrate": kbps}, track, None)
                if not audio:
                    self.last_error = "the AAC encoder could not be created"
                    self.stop_buffer()
                    return False
                self.encoders.append(audio)
                audios.append(audio)
                lib.obs_encoder_set_audio(audio, lib.obs_get_audio())
            obs_client.BUFFER_DIR.mkdir(parents=True, exist_ok=True)
            first = obs_client.BUFFER_DIR / (time.strftime("%Y-%m-%d %H-%M-%S") + ".mp4")
            self.output = self._new(lib.obs_output_create, b"mp4_output", b"Capture Menu buffer", {
                "path": str(first), "directory": str(obs_client.BUFFER_DIR), "format": "%CCYY-%MM-%DD %hh-%mm-%ss",
                "extension": "mp4", "allow_spaces": True, "split_file": True,
                "max_time_sec": obs_client.SPLIT_SECONDS, "max_size_mb": 0}, None)
            if not self.output:
                self.last_error = "the MP4 output could not be created"
                self.stop_buffer()
                return False
            lib.obs_output_set_video_encoder(self.output, video)
            for track, audio in enumerate(audios):
                lib.obs_output_set_audio_encoder(self.output, audio, track)
            if not lib.obs_output_start(self.output):
                err = lib.obs_output_get_last_error(self.output)
                self.last_error = err.decode("utf-8", "replace") if err else "the recording did not start"
                runtime.log.warning("libobs: %s did not start: %s", ids[0], self.last_error)
                self.stop_buffer()
                return False
            end = time.monotonic() + wait
            while not lib.obs_output_active(self.output) and time.monotonic() < end:
                time.sleep(0.1)
            runtime.log.info("libobs records the last minutes: %s, %s kbps, %s track(s)", ids[0], settings["bitrate"], tracks)
            return self.buffer_active()

    def stop_buffer(self, wait: float = 10.0) -> bool:
        with self._lock:
            lib = self.lib
            if self.output:
                lib.obs_output_stop(self.output)
                end = time.monotonic() + wait
                while lib.obs_output_active(self.output) and time.monotonic() < end:
                    time.sleep(0.1)
                if lib.obs_output_active(self.output):
                    lib.obs_output_force_stop(self.output)
                lib.obs_output_release(self.output)
                self.output = None
            for e in self.encoders:
                lib.obs_encoder_release(e)
            self.encoders = []
            return True

    def split(self):
        """Closes the file being written and goes on in a new one (at the next keyframe)."""
        with self._lock:
            if not self.buffer_active():
                raise obs_client.ObsOffline("the last minutes aren't recording")
            cd = CallData()
            self.lib.proc_handler_call(self.lib.obs_output_get_proc_handler(self.output), b"split_file", C.byref(cd))
            if cd.stack and not cd.fixed:
                self.lib.bfree(cd.stack)

    # ---- screen
    def _make_sources(self):
        lib = self.lib
        self.scene = lib.obs_scene_create(b"Capture Menu")
        monitors = self._monitors()
        self.monitor_id = monitors[0]["itemValue"] if monitors else ""
        self.screen = self._new(lib.obs_source_create, b"monitor_capture", SCREEN.encode(),
                                {"monitor_id": self.monitor_id, "capture_cursor": True}, None)
        self.item = lib.obs_scene_add(self.scene, self.screen)
        self.fit_to_canvas(SCREEN)
        lib.obs_set_output_source(0, lib.obs_scene_get_source(self.scene))
        state = preferences.peek_state()
        self.mic_device = state.get("mic_device", "default") if state.get("mic_picked") else "default"
        for channel, kind, name, device in [(1, "wasapi_output_capture", DESKTOP, "default"),
                                            (3, "wasapi_input_capture", MIC, self.mic_device)]:
            src = self._new(lib.obs_source_create, kind.encode(), name.encode(), {"device_id": device}, None)
            if src:
                self.audio[name] = src
                lib.obs_set_output_source(channel, src)
        self._set_mixers()

    def _set_mixers(self):
        """Voice on its own track: 1 everything, 2 the game, 3 the microphone; else everything on track 1."""
        voice = bool((self.plan or {}).get("voice_track"))
        for name, mixers in ((DESKTOP, 0b011), (MIC, 0b101)):
            if name in self.audio:
                self.lib.obs_source_set_audio_mixers(self.audio[name], mixers if voice else 0b001)

    def display_source(self) -> str | None:
        return SCREEN if self.screen else None

    def _monitors(self) -> list[dict]:
        return [{"itemName": n, "itemValue": v} for n, v in self._list_items("monitor_capture", "monitor_id")
                if v and v != "DUMMY"]

    def capture_monitor(self, rect: tuple[int, int, int, int], only_if_missing: bool = False) -> str | None:
        """Points the screen capture at the monitor at rect. The monitor's name when it switched, else None."""
        with self._lock:
            if not self.screen:
                return None
            items = self._monitors()
            if only_if_missing and self.monitor_id in [i["itemValue"] for i in items]:
                return None
            target = windows.pick_monitor_item(items, rect)
            if target is None or target["itemValue"] == self.monitor_id:
                return None
            self.monitor_id = target["itemValue"]
            self._update(self.screen, {"monitor_id": self.monitor_id})
            self.fit_to_canvas(SCREEN)
            return target["itemName"].split(":")[0].strip()

    def fit_to_canvas(self, source: str = SCREEN) -> bool:
        """The capture fills the canvas (a 4K TV into a 1440p recording)."""
        if not self.item or not self.video:
            return False
        lib = self.lib
        lib.obs_sceneitem_set_alignment(self.item, ALIGN_TOP_LEFT)
        lib.obs_sceneitem_set_pos(self.item, C.byref(Vec2(0, 0)))
        lib.obs_sceneitem_set_bounds_type(self.item, BOUNDS_SCALE_INNER)
        lib.obs_sceneitem_set_bounds_alignment(self.item, 0)
        lib.obs_sceneitem_set_bounds(self.item, C.byref(Vec2(self.video.base_width, self.video.base_height)))
        return True

    def set_colours(self, force_sdr: bool, boost: dict | None):
        """force_sdr: Windows turns an HDR screen into normal colours. boost: obs_client.COLOUR_BOOST's
        colour correction, None removes it."""
        with self._lock:
            if not self.screen:
                return
            self._update(self.screen, {"force_sdr": bool(force_sdr)})
            if boost and self.colour:
                self._update(self.colour, boost)
            elif boost:
                self.colour = self._new(self.lib.obs_source_create_private, b"color_filter_v2",
                                        obs_client.Obs.VIVID.encode(), boost)
                if self.colour:
                    self.lib.obs_source_filter_add(self.screen, self.colour)
            elif self.colour:
                self.lib.obs_source_filter_remove(self.screen, self.colour)
                self.lib.obs_source_release(self.colour)
                self.colour = None

    def screenshot(self, path: Path, timeout: float = 3.0):
        """The next frame of the recording, as a PNG. An HDR frame gets the same tone mapping as HDR
        thumbnails (media.TO_SDR): turned straight into RGB it would be grey and washed out."""
        from PySide6 import QtGui
        with self._lock:
            v = self.video
            hdr = v.output_format == P010
            info = ScaleInfo(P010 if hdr else RGBA, v.output_width, v.output_height,
                             RANGE_PARTIAL if hdr else RANGE_FULL, CS_2100_PQ if hdr else CS_709)
        w, h = info.width, info.height
        got, done = {}, threading.Event()

        def plane(d, i, row_bytes, rows):
            stride = d.linesize[i]
            raw = C.string_at(d.data[i], stride * rows)
            return raw if stride == row_bytes else b"".join(raw[r * stride:r * stride + row_bytes] for r in range(rows))

        def frame(_param, data):
            if done.is_set():
                return
            d = data.contents
            got["bytes"] = plane(d, 0, w * 2, h) + plane(d, 1, w * 2, h // 2) if hdr else plane(d, 0, w * 4, h)
            done.set()
        cb = RAW_VIDEO(frame)
        self.lib.obs_add_raw_video_callback(C.byref(info), cb, None)
        try:
            ok = done.wait(timeout)
        finally:
            self.lib.obs_remove_raw_video_callback(cb, None)   # never from the callback: it holds the lock this takes
        if not ok:
            raise TimeoutError("no frame from the OBS engine")
        if hdr:
            r = subprocess.run([media.find_tool("ffmpeg") or "ffmpeg", "-v", "error", "-y", "-f", "rawvideo",
                                "-pix_fmt", "p010le", "-s", f"{w}x{h}", "-color_trc", "smpte2084",
                                "-color_primaries", "bt2020", "-colorspace", "bt2020nc", "-i", "-",
                                "-vf", media.TO_SDR, "-frames:v", "1", str(path)],
                               input=got["bytes"], capture_output=True, creationflags=0x08000000)
            if r.returncode:
                raise RuntimeError(r.stderr.decode("utf-8", "replace")[-300:])
            return
        img = QtGui.QImage(got["bytes"], w, h, w * 4, QtGui.QImage.Format.Format_RGBA8888)
        img.convertToFormat(QtGui.QImage.Format.Format_RGB888).save(str(path), "PNG")
    # ---- microphone
    def audio_inputs(self) -> tuple[list[str], list[str]]:
        return [n for n in self.audio if n == DESKTOP], [n for n in self.audio if n == MIC]

    def mic_muted(self) -> bool | None:
        with self._lock:
            return self.lib.obs_source_muted(self.audio[MIC]) if MIC in self.audio else None

    def set_mic_muted(self, muted: bool) -> bool:
        with self._lock:
            if MIC not in self.audio:
                return False
            self.lib.obs_source_set_muted(self.audio[MIC], muted)
            return True

    def mic_devices(self) -> tuple[str, list[tuple[str, str]]] | None:
        with self._lock:
            if MIC not in self.audio:
                return None
            return self.mic_device, [(v, obs_client.mic_name(n)) for n, v in
                                     self._list_items("wasapi_input_capture", "device_id") if v not in ("", "default")]

    def set_mic_device(self, device: str) -> bool:
        with self._lock:
            if MIC not in self.audio or device == self.mic_device:
                return False
            self.mic_device = device
            self._update(self.audio[MIC], {"device_id": device})
            return True

    # ---- helpers
    def _data(self, values: dict) -> int:
        lib, d = self.lib, self.lib.obs_data_create()
        for k, v in values.items():
            key = k.encode()
            if isinstance(v, bool):
                lib.obs_data_set_bool(d, key, v)
            elif isinstance(v, int):
                lib.obs_data_set_int(d, key, v)
            elif isinstance(v, float):
                lib.obs_data_set_double(d, key, v)
            else:
                lib.obs_data_set_string(d, key, str(v).encode())
        return d

    def _new(self, create, *args):
        """create(..., settings, ...) with the one dict among args turned into obs_data."""
        d = next(a for a in args if isinstance(a, dict))
        data = self._data(d)
        try:
            return create(*[data if a is d else a for a in args])
        finally:
            self.lib.obs_data_release(data)

    def _update(self, source, values: dict):
        data = self._data(values)
        self.lib.obs_source_update(source, data)
        self.lib.obs_data_release(data)

    def _list_items(self, source_id: str, prop: str) -> list[tuple[str, str]]:
        lib = self.lib
        props = lib.obs_get_source_properties(source_id.encode())
        if not props:
            return []
        try:
            p = lib.obs_properties_get(props, prop.encode())
            return [((lib.obs_property_list_item_name(p, i) or b"").decode("utf-8", "replace"),
                     (lib.obs_property_list_item_string(p, i) or b"").decode("utf-8", "replace"))
                    for i in range(lib.obs_property_list_item_count(p))] if p else []
        finally:
            lib.obs_properties_destroy(props)

    def _encoder_types(self) -> list[str]:
        out, i, name = [], 0, c_char_p()
        while self.lib.obs_enum_encoder_types(i, C.byref(name)):
            out.append(name.value.decode())
            i += 1
        return out


def _screen_px() -> tuple[int, int]:
    """The main screen in real pixels (the controller passes it in the plan; this is for a start before that)."""
    if not runtime.IS_WINDOWS:
        return 1920, 1080
    try:
        C.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    return C.windll.user32.GetSystemMetrics(0), C.windll.user32.GetSystemMetrics(1)
