# Changelog

## 0.0.55 · 2026-12-16

- **ClipXP's icon is next to the clock again after updating from Capture Menu:** Windows treats ClipXP.exe as a new program and hid its icon behind the ^ arrow.

## 0.0.54 · 2026-12-16

- **Nothing of Capture Menu is left after updating:** Setup also clears its temp files and its old tray-icon entries, and its old folder if that couldn't be renamed.

## 0.0.53 · 2026-12-16

- **ClipXP starts even when Windows blocks it from Videos:** with Controlled folder access on, 0.0.52 closed at start while moving Videos\Capture Menu Clips. Now it starts, saves to the fallback folder and says so; the clips move once ClipXP is allowed.

## 0.0.52 · 2026-12-16

- **From 0.0.51, update once by hand:** 0.0.51 shows the update but can't download it itself (it looks for the old file name): Enter opens the release page, where you download ClipXP-Setup.exe and run it. It moves the old install to the new name with everything in it.

- **A new name and icon, ClipXP,** in the app, the tray, Setup and the website. Updating keeps everything: your settings, your clips (moved to Videos\ClipXP Clips on the same drive, nothing copied or overwritten), Start with Windows and the last minutes being kept. Captures in a folder you chose yourself stay where they are.

## 0.0.51 · 2026-12-05

- **Updating with Setup works again when ClipXP was running:** Setup could stop with "DeleteFile failed; code 5. Access is denied", and Try again kept failing, because ClipXP started itself again in the middle of the update. Setup now makes sure it stays closed until the update is done.

## 0.0.50 · 2026-12-04

- **No OBS Studio to install any more:** ClipXP records with a recording engine built into it. Setup has nothing to download but FFmpeg, no second program runs beside it, and it uses about half the CPU it did. The OBS Studio earlier versions downloaded is closed on the first start; if you use OBS yourself, it's never touched.
- **Clips are as long as you ask:** a keyframe every second, so the last 15 sec is 15 seconds, not up to 2 more.
- **HDR keeps recording when your graphics card falls back to H.264:** in normal colours, instead of not recording at all.
- **Warnings say what to do:** no more "open OBS to see why", and a warning's fix button now shows in Arabic too.
- **License: GNU GPL version 2 or later** (it was MIT), as the recording engine and the FFmpeg that come with it are GPL. THIRD-PARTY-NOTICES.md lists every part and where its source is.
## 0.0.49 · 2026-12-01

- **Settings shows what's on your screen right now:** the picture beside the settings is the game or the desktop as it is when Settings opens, taken each time, without ClipXP's own windows in it.
## 0.0.48 · 2026-12-01

- **The first start looks like Settings now,** in four short steps: Basics, Recording, Controls and Library down the side, a tick on each one done, and Next / Back between them. What you'll get sits beside them, with a picture of your screen until something is recorded. "You can change it later in Settings" is said once, under each step's title.
- **How much should it keep? shows what you can save from it:** the last 15 sec, 30 sec, 1 min, 3 min, 5 min, 15 min or 30 min, any of them, any time, all from the same recording. In Settings too.
- **Changing the language on the first start keeps what you picked before it.**
## 0.0.47 · 2026-11-27

- **Settings says plainly where the last minutes are kept:** on your drive, not in RAM ("Last 30 min, on your drive (not RAM)"). In Arabic it says storage and RAM by name.
## 0.0.46 · 2026-11-27

- **Sending to your phone is much quicker.** The QR code shows in about 2 seconds, and the phone downloads the video while it's being made instead of waiting for all of it. A 15-minute 1440p clip reaches the phone in about 3 to 4 minutes (it took about 15).
- **Fewer frames, not less quality:** a clip faster than 30 FPS goes over at 30, in full resolution and the same quality, about a third smaller.
- **HDR clips are made ready on the graphics card,** about 3 times faster, in the same colours as before.
- **Go back to your game.** The link keeps working after you close the code or the viewer, and stops 30 minutes after the phone last used it. A notice says when the QR code is ready and how long it works; click it to show the code again.
## 0.0.45 · 2026-11-27

- **A new look, page by page.** The bar has a green pill that says the last minutes are being kept, Mic says On or Off, every recent capture has its name and when under it, and thin lines part the groups. Text, tiles and buttons follow one set of sizes everywhere.
- **Save recent shows the last 30 minutes.** A big picture of where the clip starts, a strip of a picture a minute, and how big the clip will be. Move the clip 10 seconds earlier or later with L1 / R1 (or `[` `]`), or click the strip. With the mouse a click on a length picks it and a second click saves; Enter, ✕ and 1–8 still save at once. Lengths read 15 sec … 30 min, then Everything.
- **Share asks less.** Three places: Discord, Your phone (a QR code) and Copy, which sends an H.264 clip as it is and anything else as an MP4 that plays everywhere. Your voice and Discord's size are one line with Change. The button says what it does, and a double click on a place shares at once.
- **The viewer:** its actions are tiles under the picture (Share first, Delete apart), the frame is as wide as the picture, the page takes the capture's colours, and the captures before and after it show small at the bottom. Trim and Audio keep their buttons in their own panel.
- **Gallery:** a side rail with the games and the storage, captures grouped into Today, This week and All earlier captures, Play / Share / Trim under the current capture. It no longer opens with its captures out of place.
- **Settings** fills the screen: sections down the side, every choice shown, and what you'll get (sizes, your graphics card and the formats it records) beside them. A row with too many choices to show (three screens) steps through them with ‹ ›.
- **Notices** have View, Trim and Share; errors have a warning sign and a way out (Start OBS); captures saved close together are counted; the REC timer shows whether your mic is on.
- Arabic: Share's rows, the gallery's buttons and the REC timer read right to left properly.
## 0.0.44 · 2026-11-25

- **Nothing lights up by itself.** When the bar, Settings, the gallery or the viewer opens, or you come back to it, no button is highlighted until you use the keys or the controller. Enter still does what it did. The first arrow only shows where you are (in Settings it no longer changes a value by accident), the next one moves. The mouse lights up only what it's on.
## 0.0.43 · 2026-11-25

- **A recording is just what you recorded.** It starts when you choose Record and ends when you open the bar to stop it (or press the recording shortcut), so nothing from before Start and nothing from the time spent in the bar gets in. A recording already running when you update ends the old way.
- **Updates install in the background.** After the download, ClipXP closes, installs and opens again, without Setup's window. (Updating to this version still shows it one last time.)
- **Sending to the phone is quicker:** a clip recorded at more than 60 FPS is made ready about 40% faster, a minute in about 11 seconds on an RTX 4070 Ti SUPER.
- **Check where a download came from:** every release file has a signed build attestation, `gh attestation verify ClipXP-Setup.exe --repo Amjz03/clipxp`.
- **A save is never turned away by a trim.** A long trim or sound change no longer answers a save pressed in the game with "still saving".
- **A typo in `config.json` no longer stops ClipXP.** The defaults are used, a notice says so, your file is kept as `config.broken.json`, and OBS is still reached. Keys that aren't a shortcut are said instead of crashing.
- **Keys work in any keyboard layout.** S, T, V, [ ] and the others, and picking a shortcut, go by the key itself: an Arabic layout no longer disables them.
- **Settings:** Esc with unsaved changes asks once before leaving; a click on a row's name no longer changes its value; sounds, rumble, the warnings, the REC indicator, *Record your microphone* and *Start with Windows* save without a restart; long explanations take a second line instead of ending in "…". Saving (and Quit) waits for a clip that's being saved, trimmed or made ready to share.
- **New shortcuts:** optional keys that take a screenshot or start / stop a recording without the bar.
- **Trim to the frame without the mouse:** `,` and `.` step one frame, ↑ ↓ one second, Shift + ← → one second. On the controller L1 / R1 step a frame, the D-pad a second, and Options previews.
- **Gallery:** search by title, note, file name or game (`/`); show only clips, screenshots or recordings (`T`); Del deletes the capture the highlight is on; deleting many captures no longer freezes the page; a library of thousands opens and moves faster.
- **A new clips folder keeps your library.** The captures in the old folder stay there and stay in the gallery, favorites and titles with them (`library_dirs`).
- **Errors don't slip by.** An error notice isn't covered by a smaller one, and the bar repeats it the next time it opens.
- **A recording left running** says so every 30 minutes.
- **The low-space warning** is a setting (Library), and comes once a day instead of at every start. Quit's question matches the app, in its language.
- The first-start questions ask whether the controller opens the menu with a press or a hold; `double_press_ms` in `config.json` sets how soon the second press of a double press must come.

## 0.0.42 · 2026-11-05

- **ClipXP has its own OBS, and your OBS stays yours.** Setup downloads the official OBS Studio 32.2.2 (checked before it's used) into `%LOCALAPPDATA%\ClipXP\OBS`, with its own settings, scenes and WebSocket port (4456). If you use OBS yourself, to stream or record, it's never changed, closed or restarted, and both run side by side, even both recording during a game.
- **Updating from 0.0.41:** the first start stops only the last-minutes recording ClipXP left running in your OBS, and sets its own OBS up for your PC once. Nothing else in your OBS changes.
- **No OBS setup wizard** on a new install, and game sound and the microphone are recorded from the first start.
- **Changing the resolution or FPS** in Settings, or a new screen, sets OBS up again reliably (OBS refused while it recorded).
- **Uninstall** stops and removes only ClipXP's OBS. Your own OBS, your captures and FFmpeg stay.
- The first time ClipXP's OBS starts, Windows may ask about the firewall: either answer is fine.

## 0.0.41 · 2026-10-27

- **Your captures have their own folder: `Videos\ClipXP Clips`.** What was in `Videos\Clips` moves there by itself the first time ClipXP starts (favorites, titles and notes come along). A folder you picked yourself in Settings stays as it is.
- **Saving is safer.** Pressing Stop twice no longer risks the recording just saved; the minute cleanup never removes a file a save is using; two captures in the same second never share a name; a save that fails removes only its own file. Settings and favorites are written in one step, so a crash or a full drive can't leave them half-written, and two changes at once both stay.
- **To your phone:** a blurred code with the percentage while the video is made ready, then the QR code (with no address under it). It works on PCs without an NVIDIA card (the processor makes the 60 FPS copy), Arabic file names download, and *Leave out* your voice applies to the phone too.
- **The viewer:** click anywhere on the time bar to jump there; T, V and E work from "only the video"; a trim or sound change that can't start brings the clip back; a late result never moves you to another clip; a damaged picture says so.
- **Export:** a copy still over the size limit says so instead of "ready"; two clips with the same title get their own copies; *Original file* for an HDR clip says it goes in normal colours.
- **Quit** asks first when OBS keeps recording; a restart that fails keeps ClipXP open; ClipXP never restarts OBS while you stream, even when OBS can't say.
- **Controller:** double press works with *A hold*; L3 + R3 is no longer a choice (games use those buttons).
- **Settings:** *Default* instead of *Same as Windows* for the microphone and language. Arabic uses هاتف for phone, and sizes and the trim range read left to right.
- The gallery opens faster with many captures, a Recent card opens the capture it shows, and the menu shows no old values while OBS isn't running.

## 0.0.40 · 2026-10-27

- **Send a video to your phone.** In the viewer, Share / Export → **To your phone** shows a QR code. Scan it on a phone on the same Wi-Fi: a page plays the video, with a clear **Download the video** button. Full resolution, straight from your PC (nothing goes through the internet). Clips faster than 60 FPS go at 60 and HDR clips in normal colours, so they play and look right in the iPhone's Photos app; the panel shows the percentage while it gets that copy ready.
- **The viewer:** buttons for 5 seconds back and forward beside Play, and clicking the video pauses or plays it. The title is now the file's name, as in the folder, with the game's name under it.
- **Share ClipXP** is the first line in Settings: it opens the website, to send its link to anyone.
- ClipXP looks for updates every hour (it was twice a day), and checking by hand also shows *Update available* in the menu.

## 0.0.39 · 2026-10-27

- **The mouse and the highlight agree.** Clicking Save recent opens the lengths under a mouse that hasn't moved, and Windows says nothing until it does, so the highlight stayed on the last length you picked while the pointer sat on another. Now the length under the pointer lights up at once. Keyboard and controller work as before.

## 0.0.38 · 2026-10-26

- **You'll know when there's an update.** ClipXP looks for a new version a minute after it starts and twice a day. When there is one, a notice says so, the menu shows *Update available* beside the game's name, and Settings gets a blue dot. Clicking any of them opens Settings on the Updates line; nothing is installed until you press Enter there. Only the latest version number is asked from GitHub.
- **Settings and the first-start questions open on the side** (the right; the left in Arabic) instead of covering the whole screen, so the game or the desktop stays visible and usable next to them.

## 0.0.37 · 2026-10-26

- **ClipXP shows when you share your screen.** The menu, notices and viewer now show in Discord and other screen shares, so you can show someone how it works, and they show in your clips and recordings too. Screenshots still leave ClipXP out.

## 0.0.36 · 2026-10-25

- The first button in the menu is now called **حفظ آخر لقطة** in Arabic.

## 0.0.35 · 2026-10-25

- **Simpler Arabic.** Messages in the app use everyday words (بدون، عندك، حوالي، لا يمكن) and say what ClipXP does ("نسجّل صوتك") instead of long passive forms, still in clear Arabic everyone reads.

## 0.0.34 · 2026-10-25

- **Your PC feels lighter: the last minutes are on the drive, not in RAM.** Until now OBS kept the last 30 minutes in memory, several GB while you play. Now OBS records into a hidden folder (`%LOCALAPPDATA%\ClipXP\Buffer`), a new file every minute, and ClipXP deletes what's older than you keep, so it never grows past that. Saving joins the files it needs without re-encoding: the same quality, saved in about a second. A manual recording is the same files from Start to Stop. Settings shows the drive space it takes. Nothing to do: OBS is set up again once when you update.
- **OBS records the whole time ClipXP runs.** Every minute ClipXP checks that OBS is really recording, and fixes it if not: OBS closed or crashed is started again; a graphics driver update or reset that left OBS recording nothing restarts it (keeping your encoder, since it was the driver, not the card); a recording that stopped growing restarts it. It never restarts OBS while you stream, and says a problem once instead of every try. It also warns when the drive with the last minutes runs low on space.
- **Back by itself after a crash.** If ClipXP closes without Quit, Windows starts it again within 3 minutes and the old minutes are cleaned up. Quit stops OBS's recording and keeps it closed.
- Uninstalling also removes the hidden folder and stops OBS's recording.

## 0.0.33 · 2026-10-25

- **A first-start setup.** The first time ClipXP starts, it asks what's worth choosing before anything is recorded: the language (first, so the rest are read in it), start with Windows, how much to keep, what a double press saves, quality, resolution, frame rate, the microphone, the keys and controller button that open the menu, and where clips go. Which screen and HDR are only asked when there's a choice. Each question says it can be changed later in Settings, the recommended choices come picked, and OBS is set up with what you chose. It's never asked again, and nothing changes for people who already use ClipXP.
- **Recording works on any PC, with nothing to do by hand.** If OBS's replay buffer won't start, ClipXP now repairs it itself: it switches the buffer on in OBS's settings and restarts OBS, and if the graphics card can't record (a laptop's GeForce MX, Intel graphics without Quick Sync), it steps down to the card's H.264 and then to the CPU, and remembers it. It checks every minute that the buffer is still running, never restarts OBS during a recording, and says plainly when nothing worked instead of "OBS isn't running".
- **Record your microphone** is now a switch in Settings, applied every time OBS starts (the menu's Mic button still turns it off for now).
- **Arabic in clear Modern Standard Arabic.** Every Arabic text in the app was rewritten: short and direct, with the words players use (كمبيوتر، فريم، الكيبورد، الكنترولر، المايك) and one word for each thing across the app.

## 0.0.32 · 2026-10-24

- **Recordings are saved whole.** Stopping a recording could move it while OBS was still finishing the file, so the clip in your library came out a few seconds short (or broken) and the full one stayed behind in OBS's folder with an error. ClipXP now waits until OBS has completely let go of the file before moving it, for recordings, saved clips and screenshots. If OBS takes unusually long, the recording stays safely where OBS wrote it and a notice says where.

## 0.0.31 · 2026-10-24

- **Deleting never loses a capture by accident.** If Windows can't move a capture to the Recycle Bin, it stays where it is, with its favorite, title and note, instead of being deleted for good. A capture that's locked for a moment (antivirus checking a new file) is simply tried again. The gallery says exactly how many moved, and which ones didn't.
- **Trimming keeps the original safe.** The original only goes to the Recycle Bin once the trimmed clip is saved; if it can't, a notice says so and nothing is lost.
- **Safer updates.** An update is only installed after its file matches the SHA-256 that GitHub lists for it, checked once after downloading and again right before it runs. A failed or damaged download installs nothing and can be tried again.
- **Start with Windows stays on the installed app.** Running another copy of ClipXP.exe (from Downloads, a zip or a test build) no longer points Windows' sign-in start at that copy.
- Fixed: closing the gallery while thumbnails were still being made could log an error.
- Under the hood: the app is split into modules, and every release now waits for an isolated set of tests to pass first.

## 0.0.30 · 2026-10-24

- **Show in folder opens File Explorer on top, and ClipXP stays.** The viewer (and the gallery behind it) no longer close: the video pauses, Explorer opens over them with the capture selected, and they're back on top as soon as you use them again. The gallery's folder button works the same way. Open in your video player still steps aside, so the player isn't covered.

## 0.0.29 · 2026-10-24

- **Rename right in the title, no window.** Rename turns the viewer's title into the text field where it is, with the note under it. Enter saves, Esc or ◯ cancels. If Windows keeps the keyboard on another window (it can, after a controller press), the line under the field says to click the name first; a click always brings the typing here.

## 0.0.28 · 2026-10-24

- **Show in folder opens the right folder.** For games with spaces in their name (Red Dead Redemption 2, Call of Duty), File Explorer opened Documents instead of the capture's folder. It now opens the game's folder with the capture selected.
- **Rename says what to do.** The box now reads "Type a new name, then press Enter", the name field has a pencil in it, and the current name is selected in blue so it's clear typing replaces it. With a controller, the hints show ⏎ Save too.

## 0.0.27 · 2026-10-24

- **Rename takes your typing after a controller press.** Pressing Rename with ✕ opened the box, but Windows kept the keyboard on the game, so nothing you typed showed up. The viewer now takes the keyboard when the box opens.
- **Show in folder and Open in your video player get ClipXP out of the way.** The viewer (and the gallery behind it) closes first, so the folder or the player isn't covered. The gallery's own folder button does the same.

## 0.0.26 · 2026-10-23

- **The D-pad reaches the buttons along the top of the gallery and Settings too.** In the gallery, ↑ from the top row of captures goes to Back, Sort, Select, the folder and Close, and ← → walk them; the side of the grid leads to the games list, and ↓ comes back down. In Settings, ↑ from the first setting goes to Back, Restore defaults, Cancel and Save, and ↓ goes back to the setting you came from. ✕ presses what's highlighted.
- **A clearer highlight on white buttons.** Save, Export & copy and the other main buttons get a ring when highlighted instead of looking slightly smaller.

## 0.0.25 · 2026-10-23

- **Move around the viewer with the controller, like a mouse.** The D-pad moves a highlight over everything on screen (Back, Rename, newer / older, Close, Play, the seek bar, sound, full screen and every action button), and ✕ presses what's highlighted. On the seek bar, ← → move through the video. A clip starts on Play and a screenshot on Share. L1 / R1, □, △, Options, L3 and ◯ still work as shortcuts, and the keyboard keeps its own keys.
- ↑ and ↓ no longer stand for Favorite and Share in the viewer: they move the highlight. Favorite is the star button, or F on the keyboard.

## 0.0.24 · 2026-10-23

- **No More button in the viewer.** Favorite, Show in folder, Open in your video player and Delete are small icon buttons at the end of the main row, so they're one click away (their names show when you point at them). With a controller, △ moves the highlight onto them; on the keyboard, M. Delete still needs a second press, and Rename stays next to the title.

## 0.0.23 · 2026-10-23

- **Back in the viewer goes back.** A capture opened by clicking its notice (or the notice's Trim button) had nowhere to go back to, so Back closed everything and dropped you into the game. Back now goes to the Create bar, the same as opening it with Create then △.

## 0.0.22 · 2026-10-23

- **The Create bar and the gallery look like 0.0.20 again**, with these refinements:
- **Clearer text.** Grey text is brighter and the small text is a size larger: button names and hints in the bar, capture titles and details in the gallery, notices, the viewer and Settings descriptions. Easier to read from the couch.
- **A tidier gallery.** Same games list on the side, but the captures now share the width evenly in larger tiles (4 across on a 1080p screen), with bigger titles under them.
- **Smoother motion.** Notices fade in as they slide in, and fade out instead of vanishing. In the gallery, the tile you leave shrinks back smoothly while the new one grows.

## 0.0.21 · 2026-10-23

- **The Create bar is laid out like the PS5's.** A solid night-blue band along the bottom: your latest captures at the start, Save recent, Screenshot and Record as round buttons in the middle of the screen, and Mic, All captures and Settings as smaller round buttons at the end. The focused button grows into a white circle and only it shows its name, like on the PS5. Keys, controller and mouse work as before.
- **The gallery is laid out like the PS5's Media Gallery.** All, Favorites and each game are tabs across the top (still switched with L1 / R1 or [ ]), with Sort and Select beside them. Captures fill the width in a tight grid of larger tiles, each with its title and details written on the picture, the length at the top left and the favourite star at the top right. The current tile grows on top of its neighbours.

## 0.0.20 · 2026-10-23

- **Looks and feels more like the PS5.** The whole interface moves to the PS5's night blue: the glass behind pages, the Create bar, notices and Settings cards. The focused tile now grows into place with a white ring and a soft glow, smoothly, and settles back when you move on, in the Create bar, the Save recent row and the gallery. Tiles, cards and buttons are larger and rounder, titles are bigger, and switches that are on turn PlayStation blue.
- **Smooth motion.** The Create bar slides up when it opens and notices slide in from the edge of the screen, like the PS5's.
- **A clearer REC indicator.** The recording timer is a little larger, with a soft red glow on the dot.

## 0.0.19 · 2026-10-23

- **Clips and screenshots look like Windows' own screenshots.** With Windows HDR on, OBS turned the HDR screen into normal colours itself, which lifted the blacks (black came out dark grey) and dimmed the whites (white came out at 81 %): everything looked grey and flat. ClipXP now has Windows do that conversion (OBS's Display Capture → Force SDR), the same one the Snipping Tool uses, so blacks are black and whites are white. Colours → Natural now matches Windows exactly; Soft, Vivid and Max add colour on top. HDR clips (HDR → Auto) are unchanged.

## 0.0.18 · 2026-10-23

- **Pick how colourful.** Settings → Recording → Colours now has four levels for an HDR screen recorded in normal colours: **Natural** (as OBS records it), **Soft** (×1.3 colour), **Vivid** (×1.6, the default) and **Max** (×2). The change shows up in OBS as soon as you save.

## 0.0.17 · 2026-10-23

- **More colourful Vivid.** Colours → Vivid now boosts colour and contrast more (saturation ×1.6, contrast ×1.1, up from ×1.3 and ×1.06) when an HDR screen is recorded in normal colours. It's applied to OBS at every start, so the new look shows up right after updating.

## 0.0.16 · 2026-10-23

- **HDR clips look right in your library.** HDR clips recorded by OBS weren't recognised as HDR, so their thumbnails, previews, shared copies and copies came out grey and washed out. They're recognised now, and the first start after updating remakes the thumbnails of the HDR clips you already have, in normal colours.

## 0.0.15 · 2026-10-23

- **Copied HDR clips keep their colours.** Discord, WhatsApp and most video players show HDR clips grey and washed out. Copy now puts a normal-colour copy of an HDR clip on the clipboard (made like Share → Phone & WhatsApp, full quality, saved in the game's Shared folder), so it looks right wherever you paste it. Normal clips are copied as they are.

## 0.0.14 · 2026-10-23

- **Pick the colours.** Settings → Recording → Colours: **Vivid** (the default) adds a little colour and contrast when an HDR screen is recorded in normal colours; **Natural** keeps the colours exactly as OBS records them. HDR clips (HDR → Auto) are never changed.

## 0.0.13 · 2026-10-23

- **Richer colours with Windows HDR on.** Recording an HDR screen in normal colours left the game looking flat next to what you see while playing. ClipXP now adds a light colour correction (a bit more colour and contrast) to OBS's display capture in that case, so clips and screenshots look closer to the game. It's removed again when HDR clips are on or Windows HDR is off.

## 0.0.12 · 2026-10-23

- **No more washed-out captures with Windows HDR on.** With HDR set to Off (or H.264), OBS turns an HDR screen into normal colours assuming 300-nit white, but Windows usually shows normal content dimmer, so clips and screenshots came out grey and dull. ClipXP now gives OBS the same white level as Windows' "SDR content brightness" slider, so captures look like your screen. Changing the slider sets OBS up again on the next start.

## 0.0.11 · 2026-10-17

- **Pick the recording screen.** Settings → Devices → Recording screen: **Follow the game** (the default, as before) or any of your screens by name, like `LG TV · 3840×2160`. A picked screen is always recorded, wherever the game is; while it isn't connected, the game's screen is. If you had turned off "Follow the game's screen", it becomes your main screen.
- **Pick the microphone.** Settings → Devices → Microphone: **Same as Windows** (the default) or any microphone OBS can record, shown by its device name. A microphone you chose in OBS itself is kept until you pick one here.
- **Hover only lends the highlight.** Moving the mouse over Settings, the bar or the Save recent row lights up what's under it only while it's there; when the mouse leaves, the highlight goes back. A click or a key keeps it. Hovering in Settings no longer scrolls the page.

## 0.0.10 · 2026-10-17

- **Starts the moment you sign in.** ClipXP now starts from a Task Scheduler task that runs right at sign-in, instead of Windows' startup list, which waits half a minute or more and sometimes skipped it. Updating sets it up on its own; Settings → Start with Windows turns it on and off.
- **No more "Run in Safe Mode?" from OBS after a restart.** When Windows restarted while OBS was still closing, OBS asked about Safe Mode the next time and recorded nothing until you answered. ClipXP now clears what OBS left behind before starting it.

## 0.0.9 · 2026-10-17

- **Starts with Windows every time.** ClipXP now starts from Windows' startup list in the registry instead of the Startup folder, which Windows sometimes skips at sign-in, so it didn't come back after a restart. Updating moves it over on its own; Settings → Start with Windows works as before.
- **Clearer Settings.** Each section sits on its own card, every value lines up in one column, choices show ‹ › on every row so it's clear they can change, and folders, the shortcut and updates end with › like a button.
- Fixed: in Arabic, Settings' names and descriptions started in the middle of the row instead of on the right, and so did captions in the gallery.

## 0.0.8 · 2026-10-17

- **Less RAM while you play.** Once everything has been closed for a minute or two, the bar, the viewer, the gallery and Settings let go of their screen-sized windows (about 15 MB each at 1440p, 33 MB at 4K) and Qt's cache of drawn pictures, and the viewer drops the last screenshot it showed. After a session of browsing, ClipXP goes back to about 70 MB instead of 120 MB. Pages still open instantly. The gallery keeps two screens of tiles instead of 160 tiles.

## 0.0.7 · 2026-10-17

- **HDR.** Settings → HDR: **Auto** records in HDR (10-bit, Rec.2100 PQ, AV1 or HEVC) while Windows HDR is on for your main screen. Trims stay HDR; shared copies, thumbnails and previews are turned into normal colours, tuned to look like the built-in player, so they don't come out grey on phones or Discord. **Off** always records normal colours.
- **Glass.** The viewer, the gallery and Settings sit on frosted glass: the game shows through behind them, blurred and dimmed, like the PS5. It's Windows' own acrylic blur, so it costs the game nothing; where Windows can't do it the pages stay solid as before.
- **A calmer viewer.** The video sits in its own card with play, the timeline, sound on / off and "only the video" built in. Under it, four big buttons show the controller button that does each one: ▢ Trim, L3 Adjust audio, Options Share / Export, △ More. Favorite, Show in folder, Open in your video player and Delete moved into **More** (△ / M); △ no longer deletes, and Delete still needs a second press.
- **Adjust audio** shows your voice and the game as two cards, each with a volume bar and a **Mute** switch (M / △).
- **Share / Export** is three cards (Format, Your voice, Size limit) and one Export & copy button, instead of a row of presets.
- **Rename** opens a small dialog over the video, with the note tucked away until you add one.
- Fixed: on a 1920×1080 screen some viewer buttons lost the end of their names.
- **More** in the viewer is a titled panel with the same big icon buttons; the star turns yellow once favorited.
- **Select in the gallery.** A Select button at the top: then a click picks captures instead of opening them, every tile shows a circle that fills in, and the top bar becomes Select all · Delete · Cancel. ▢ / Space and Ctrl+click still pick right away.

## 0.0.6 · 2026-10-17

- When Windows Security protects the Videos folder, nothing needs changing: ClipXP says once, calmly, where your captures are saved instead (`C:\Users\<you>\ClipXP`), without asking you to change Windows' settings. Settings → Clips folder shows the folder actually in use.

## 0.0.5 · 2026-10-17

- Fixed: ClipXP crashed on start ("The system cannot find the file specified: …\Videos\Clips") on PCs where Windows Security's Controlled folder access (ransomware protection) blocks unknown apps from Videos. It now starts anyway, saves captures in `C:\Users\<you>\ClipXP` for the time being, points OBS there too, and says how to allow ClipXP.exe and obs64.exe so Videos can be used. Your chosen folder is kept and used again as soon as it's allowed.
- Fixed: with two screens, Settings, the gallery or the viewer could open on the other screen, and Back could jump again. The app now stays on the screen the bar opened on until you close it; opening it again (Create, the hotkey, the tray) picks the game's screen again. Notices shown while a page is open appear on that page's screen.

## 0.0.4 · 2026-10-16

- Fixed: installing an update could stop with "DeleteFile failed; Access is denied" on VCRUNTIME140.dll. OBS, started by ClipXP, had picked up ClipXP's own copy of that file and kept it open. Programs ClipXP starts now get Windows' normal libraries, and Setup closes OBS (like clicking ✕) and waits for it before replacing files; ClipXP starts it again afterwards.

## 0.0.3 · 2026-10-16

- **Volume bars.** The Sound panel in the viewer has two simple bars, Your voice and Game, in % (100% = as recorded, 0% = muted, your voice up to 400%). Drag them or use the arrows.
- **Updates from inside the app.** Settings → General → Updates (or the tray icon) checks GitHub for a new version and installs it when you press again. Nothing updates by itself.
- **Arabic that reads naturally.** Every text rewritten in everyday wording, with consistent names: مقطع، لقطة شاشة، تسجيل، معرض الوسائط; sizes in ميجا / جيجا.
- **Freezes leave a trace.** If the interface stops responding for 6 seconds, where it was stuck goes into crash.log, so a freeze that can't be reproduced can still be fixed. The viewer logs each clip it opens.
- Fixed: the viewer could freeze when you closed a video (Windows: "not responding"). The controller reader turned on Windows controller interfaces that the video player then waited on forever. PlayStation and Xbox controllers still work.
- **Controller notices.** A short notice when a controller connects or disconnects.
- Fixed: a startup error when OBS wasn't ready yet to report its screens.
- **Back, everywhere.** The viewer, the gallery, Settings and the Save recent row have a Back button. It goes one step back: an open panel first, then to where you came from (the bar or the gallery). Esc and ◯ / B do the same, and the hints say Back.

## 0.0.2 · 2026-10-16

- **Arabic.** The whole interface is translated and mirrored right to left. Settings → General → Language: same as Windows, English or العربية. Translations live in `assets/lang/`, so adding a language is one JSON file.
- **Your voice louder or quieter, per clip.** In the viewer press V (L3) for Sound: change how loud your voice and the game are in that clip, listen to 12 seconds first, then save. The separate voice and game tracks are kept, so it can always be changed back.
- **Screenshots folder.** Settings → Library now has a clips folder and a screenshots folder; screenshots stay with the clips unless you pick another one. The gallery shows both.

## 0.0.1 · 2026-10-16

First public build.

- **Capture bar** on Alt + C or the controller's Create button: save recent gameplay (15 s to 30 min), screenshot, record, mic on/off.
- **Per-game folders**, a viewer with frame-exact trim, titles and notes, favorites, and a gallery with sizes, sorting and multi-delete.
- **Share copies** for phones and Discord (10 / 50 / 500 MB), with or without your voice.
- **Follows the game's screen** across monitors and TVs, a REC timer, double-press to save, sounds and controller rumble.
- **Settings page** for recording quality, buffer length, shortcuts and controls.
- **One-click install:** `ClipXP-Setup.exe` installs the app with its icon, plus OBS Studio and FFmpeg, connects OBS and sets it up for the PC. Uninstall from Windows Settings → Apps.
- Fixed: OBS auto-setup no longer fails on a fresh OBS where the replay buffer is off.
- Fixed: clips save right after install, even before FFmpeg is on the PATH.
