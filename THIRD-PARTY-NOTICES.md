# Third-party notices

Capture Menu is free software: you can redistribute it and/or modify it under the terms of the GNU General
Public License as published by the Free Software Foundation, either version 2 of the License, or (at your
option) any later version. The full text is in [LICENSE](LICENSE).

`CaptureMenu.exe` and `CaptureMenu-Setup.exe` also carry the programs and libraries below, each under its
own license. OBS Studio's FFmpeg is built with `--enable-gpl --enable-version3`, and obsws-python is
GPL-3.0-only, so the release files as a whole are distributed under the **GNU GPL version 3 or later**.
Capture Menu's own source stays GPL-2.0-or-later. Setup puts this file beside `CaptureMenu.exe`, with the
GPL version 2 (`LICENSE.txt`) and version 3 (`licenses\GPL-3.0.txt`).

## OBS Studio's engine (libobs)

Capture Menu records with OBS Studio's engine. The files are taken unchanged, signed by OBS Project, from
the official `OBS-Studio-32.2.2-Windows-x64.zip`
(SHA-256 `4d6e40e3ab155f56b30de517380566a206d74b63cdf5ad49aa596924768f97e1`) by
[installer/stage_engine.ps1](installer/stage_engine.ps1), and sit in the `obs` folder and beside
`CaptureMenu.exe`.

| Component | Version | License | Source |
|---|---|---|---|
| OBS Studio: libobs (`obs.dll`), `libobs-d3d11`, `libobs-winrt`, `w32-pthreads`, the plugins `win-capture`, `win-wasapi`, `obs-outputs`, `obs-filters`, `obs-nvenc`, `obs-ffmpeg`, `obs-qsv11`, `obs-x264`, and `obs-ffmpeg-mux`, `obs-nvenc-test`, `obs-amf-test`, `obs-qsv-test` | 32.2.2 | GPL-2.0-or-later | https://github.com/obsproject/obs-studio/tree/32.2.2 |
| FFmpeg: `avcodec-62`, `avdevice-62`, `avfilter-11`, `avformat-62`, `avutil-60`, `swresample-6`, `swscale-9` | n8.1.2 | GPL-3.0-or-later (as built by OBS Project) | https://ffmpeg.org/releases/ffmpeg-8.1.2.tar.xz |
| x264 (`libx264-164`) | 0.164.3106 eaa68fa | GPL-2.0-or-later | https://code.videolan.org/videolan/x264 |
| libcurl | 8.12.1 | curl license (MIT-style) | https://curl.se/download.html |
| zlib | 1.3.1 | zlib License | https://zlib.net |
| librist | 0.2.7 | BSD-2-Clause | https://code.videolan.org/rist/librist |
| SRT | 1.5.2 | MPL-2.0 | https://github.com/Haivision/srt |

OBS Project builds FFmpeg and these libraries with [obs-deps](https://github.com/obsproject/obs-deps). Its
FFmpeg also contains, built in: libaom (BSD-2-Clause), SVT-AV1 (BSD-3-Clause-Clear), libvpx, libopus,
libvorbis and libtheora (BSD-3-Clause), and LAME (LGPL-2.0-or-later).

## Python and its libraries (inside CaptureMenu.exe)

| Component | License | Source |
|---|---|---|
| Python | PSF License 2.0 | https://www.python.org/downloads/source/ |
| PySide6, Shiboken6 and Qt 6 | LGPL-3.0-only | https://code.qt.io/cgit/pyside/pyside-setup.git |
| obsws-python | GPL-3.0-only | https://github.com/aatikturk/obsws-python |
| websocket-client | Apache-2.0 | https://github.com/websocket-client/websocket-client |
| PySDL2 | Public Domain / zlib | https://github.com/py-sdl/py-sdl2 |
| SDL2 (pysdl2-dll) | zlib License (the package: MPL-2.0) | https://github.com/libsdl-org/SDL |
| segno | BSD-3-Clause | https://github.com/heuer/segno |
| PyInstaller bootloader | GPL-2.0-or-later with the bootloader exception | https://github.com/pyinstaller/pyinstaller |

## Fonts and icons

- Button prompts: [PromptFont](https://shinmera.com/promptfont) by Shinmera (Yukari Hafner), SIL Open Font
  License 1.1 (`assets/PROMPTFONT-LICENSE.txt`).
- Interface icons: [Lucide](https://lucide.dev), ISC License (`assets/LUCIDE-LICENSE.txt`).

## Source code

Capture Menu's own source is at https://github.com/Amjz03/capture-menu; each release is tagged there. The
source of everything above is at the links given. For three years after a release, the complete
corresponding source of the third-party parts it carries is also available on request: open an issue at
https://github.com/Amjz03/capture-menu/issues.
