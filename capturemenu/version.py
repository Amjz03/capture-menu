"""Release identity; the workflow stamps APP_VERSION here."""
from __future__ import annotations




# ---------------------------------------------------------------- updates (only when asked)

APP_VERSION = "0.0.51"     # the release workflow stamps this from the version being released


# The name people see. Persistent identifiers (ClipXP.exe, %LOCALAPPDATA%\ClipXP, the Run entry,
# AppId, WinGet ID, the clips folder) keep the old name on purpose, so updates and existing clips still work.
APP_NAME = "ClipXP"


REPO = "Amjz03/capture-menu"
SITE = "https://amjz03.github.io/capture-menu/"   # the website, opened from Settings to share the app
