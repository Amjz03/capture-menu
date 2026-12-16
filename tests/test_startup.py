import sys, threading, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import logging
from clipxp import diagnostics, obs_client, runtime
runtime.configure_logging()
log_file = runtime.APP_DIR / "clipxp.log"
before = log_file.read_text() if log_file.exists() else ""
diagnostics.install_crash_log()
threading.Thread(target=lambda: 1 / 0).start(); time.sleep(0.3)
for h in logging.getLogger().handlers: h.flush()
after = log_file.read_text()[len(before):]
assert "unhandled error" in after and "ZeroDivisionError" in after, after
if not runtime.IS_WINDOWS:   # on Windows this would start the real OBS
    assert obs_client.find_obs_exe() is None and obs_client.start_obs() is False
print("boot PASS")

# the tray icon is shown next to the clock once per program name: 0.0.51 saved True for CaptureMenu.exe
from unittest.mock import patch, MagicMock
from clipxp import preferences, windows
if runtime.IS_WINDOWS:
    import importlib, winreg
    promote = importlib.reload(windows).promote_tray_icon   # the real one: the release runner stubs it out
    state = {"tray_promoted": True}
    root = MagicMock(); root.__enter__.return_value = root
    entry = MagicMock(); entry.__enter__.return_value = entry
    exe = Path(sys.executable).name
    with patch.object(preferences, "load_state", lambda: state), \
            patch.object(preferences, "update_state", lambda f: f(state)), \
            patch.object(winreg, "OpenKey", side_effect=[root, entry, root, entry]), \
            patch.object(winreg, "QueryInfoKey", return_value=(1,)), patch.object(winreg, "EnumKey", return_value="k"), \
            patch.object(winreg, "QueryValueEx", return_value=(rf"C:\x\{exe}", 1)), \
            patch.object(winreg, "SetValueEx") as promoted:
        promote()
        assert promoted.call_count == 1 and state["tray_promoted"] == exe.lower(), state
        promote()                      # done for this name: the player's later choice stays
        assert promoted.call_count == 1
    print("tray icon per program name PASS")
