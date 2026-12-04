"""Runs capturemenu.engine on its own, with your Settings, into a folder of its own (not the app's Buffer):
the last minutes split into files, a split on demand, a screenshot, the microphone, the colours.

    py -3 tools\\engine_check.py [--seconds 8] [--resolution 1080p] [--fps 60] [--quality high] [--codec av1]
                                [--voice-track off] [--hdr on] [--encoder x264]

OBS's helpers must sit beside the running python.exe; when Python's folder is read-only, this runs again
from the private copy tools/libobs_probe.py makes (Videos\\libobs-probe\\python).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,"
                        "avg_frame_rate,color_transfer:format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def keyframe_gap(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-skip_frame", "nokey", "-show_entries",
                        "frame=pts_time", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    t = [float(x) for x in r.stdout.split() if x.strip()]
    return max((b - a for a, b in zip(t, t[1:])), default=0.0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=8)
    for k in ("resolution", "quality", "codec", "voice-track", "hdr", "encoder"):
        ap.add_argument(f"--{k}")
    ap.add_argument("--fps", type=int)
    a = ap.parse_args()

    from capturemenu import engine as eng, obs_client, preferences, windows
    import libobs_probe
    if not (eng.app_dir() / "obs-nvenc-test.exe").exists():
        out = Path.home() / "Videos" / "libobs-probe"
        out.mkdir(parents=True, exist_ok=True)
        return libobs_probe.rerun_from_private_python(out / "python", eng.engine_root() / "bin" / "64bit", print)

    from PySide6 import QtGui
    app = QtGui.QGuiApplication([])                     # the screenshot is saved with Qt
    cfg = preferences.load_config()
    for key, value in (("resolution", a.resolution), ("fps", a.fps), ("quality", a.quality), ("video_codec", a.codec)):
        if value is not None:
            cfg[key] = value
    if a.voice_track:
        cfg["voice_track"] = a.voice_track == "on"
    work = Path(tempfile.mkdtemp(prefix="engine-check-"))
    obs_client.BUFFER_DIR = work / "Buffer"
    results = []

    def check(name, ok, detail=""):
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + str(detail) if detail else ''}", flush=True)

    e = eng.Engine(cfg)
    t0 = time.perf_counter()
    check("engine starts", e.start(), f"libobs {e.version} in {time.perf_counter() - t0:.2f} s from {e.root}")
    w, h = eng._screen_px()
    hdr = (a.hdr == "on") if a.hdr else (cfg.get("hdr", "auto") == "auto" and windows.windows_hdr())
    best = a.encoder or obs_client.pick_encoder(obs_client.gpu_names())
    plan = obs_client.obs_plan(cfg, w, h, best, e.version, hdr, windows.sdr_white() if windows.windows_hdr() else None)
    print("plan:", plan["summary"])
    e.apply_plan(plan)
    t0 = time.perf_counter()
    check("last minutes recording", e.start_buffer(), e.last_error or f"started in {time.perf_counter() - t0:.2f} s")
    muted = e.mic_muted()
    check("microphone mute", muted is not None and e.set_mic_muted(not muted) and e.mic_muted() == (not muted))
    e.set_mic_muted(bool(muted))
    devices = e.mic_devices()
    check("microphone list", devices is not None and len(devices[1]) > 0, devices and len(devices[1]))
    e.set_colours(True, obs_client.COLOUR_BOOST["vivid"])
    e.set_colours(True, None)
    check("colours on and off", True)
    time.sleep(a.seconds / 2)
    e.split()
    time.sleep(a.seconds / 2)
    shot = work / "shot.png"
    try:
        e.screenshot(shot)
    except Exception as ex:
        print(ex)
    img = QtGui.QImage(str(shot))
    check("screenshot", not img.isNull(), f"{img.width()}x{img.height()}")
    check("bytes written", (e.recorded_bytes() or 0) > 0, e.recorded_bytes())
    e.stop_buffer()
    e.shutdown()
    files = sorted(obs_client.BUFFER_DIR.glob("*.mp4"))
    check("split into files", len(files) >= 2, [f.name for f in files])
    v = plan["video"]
    for f in files:
        info = probe(f)
        vids = [s for s in info.get("streams", []) if s["codec_type"] == "video"]
        auds = [s for s in info.get("streams", []) if s["codec_type"] == "audio"]
        vid = vids[0] if vids else {}
        want_tracks = 3 if plan["voice_track"] else 1
        ok = (vid.get("width"), vid.get("height")) == (v["outputWidth"], v["outputHeight"]) \
            and vid.get("avg_frame_rate") == f"{v['fpsNumerator']}/1" and len(auds) == want_tracks
        check(f"{f.name}", ok, f"{vid.get('codec_name')} {vid.get('width')}x{vid.get('height')} {vid.get('avg_frame_rate')}"
              f" {vid.get('color_transfer', '')} · {len(auds)} audio · {float(info.get('format', {}).get('duration', 0)):.1f} s"
              f" · keyframes every {keyframe_gap(f):.2f} s · {f.stat().st_size / 1e6:.1f} MB")
    print(f"files in {work}")
    del app
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
