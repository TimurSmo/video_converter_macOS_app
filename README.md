# Video Converter — macOS Desktop App

A lightweight, fully offline desktop video converter for macOS. Built with Python and Tkinter, powered by ffmpeg under the hood. No subscriptions, no cloud uploads, no Electron bloat — just a clean native window that converts your videos.

---

## What's in the box

| File | Purpose |
|------|---------|
| `video_converter.py` | Full application source (~806 lines) |
| `build.sh` | One-command build script → produces `Video Converter.app` |

That's it. Two files. Run `bash build.sh` once and you get a double-clickable macOS app on your Desktop.

---

## Supported formats

| Format | Video codec | Audio codec | Notes |
|--------|-------------|-------------|-------|
| MP4 | H.264 (libx264) | AAC 192k | `+faststart` for web streaming |
| MOV | H.264 (libx264) | AAC 192k | Apple QuickTime compatible |
| AVI | Xvid (libxvid) | MP3 192k | Legacy format, wide compatibility |
| MKV | H.264 (libx264) | AAC 192k | Matroska container |
| WEBM | VP9 (libvpx-vp9) | Opus | Web-native, open format |
| M4V | H.264 (libx264) | AAC 192k | iTunes/Apple TV compatible |

---

## Requirements

- **macOS** 12+ (tested on macOS 14 Sonoma, Apple Silicon)
- **Python 3.8+** — comes pre-installed on most Macs, or download from [python.org](https://python.org/downloads)
- **ffmpeg** — the app handles this automatically (see below)

No third-party Python packages are required. The app uses only Python's standard library plus `tkinter` (which ships with Python).

---

## Quick start

```bash
# 1. Put both files in the same folder
# 2. Open Terminal, navigate there
cd ~/Downloads/Converter

# 3. Run the build script once
bash build.sh

# 4. Video Converter.app appears on your Desktop — double-click it
```

The build takes about 30–60 seconds. After that, the `.app` is self-contained and works without Terminal.

---

## How ffmpeg is handled

ffmpeg is a dependency but the app manages it transparently so the user never has to touch the terminal for it.

**Priority order when the app starts:**

1. Checks if ffmpeg was bundled inside the `.app` at build time (happens automatically if you have ffmpeg installed via Homebrew when you run `build.sh`)
2. Checks `~/.videoconverter/ffmpeg` — previously auto-downloaded binary
3. Checks standard Homebrew paths: `/opt/homebrew/bin/ffmpeg` (Apple Silicon) and `/usr/local/bin/ffmpeg` (Intel)
4. Checks system `$PATH`

If nothing is found, the app shows a dialog offering to download a static ffmpeg binary (~90 MB) from [evermeet.cx](https://evermeet.cx/ffmpeg/) — a trusted community-maintained source of macOS ffmpeg builds. The download is streamed with live progress in the UI, saved to `~/.videoconverter/ffmpeg`, marked executable, and stripped of the macOS quarantine attribute so Gatekeeper doesn't block it.

SSL certificate verification is intentionally disabled for this download because Python on macOS often ships without properly configured root certificates, which would cause the download to fail with a certificate error on a clean install.

---

## Architecture

### State machine

The app uses four explicit states that gate all user interactions:

```
IDLE → CONVERTING → DONE
                 ↘ FAILED
CONVERTING → IDLE  (on cancel)
```

All editable controls (format selector, quality picker, file browse button, output folder, filename field, batch checkbox) are disabled when the state enters `CONVERTING` and re-enabled when it leaves. This prevents double-conversions and confusing UI interactions mid-job.

### UI components

**`DropZone`** — the file input card. Handles click-to-browse and (optionally) drag-and-drop via `tkinterdnd2` if installed. Shows filename, format badge, and file size on selection.

**`StatusBanner`** — the live feedback area. Contains a `Spinner` (animated braille-dot loader), a labeled progress bar (`ProgressBar`), percentage readout, and a detail line showing elapsed/remaining time. Colors shift based on state: violet during conversion, green on success, red on error.

**`Spinner`** — a `tk.Label` that cycles through ten Unicode braille frames at 80ms intervals using `widget.after()`. Stops and clears itself when conversion ends.

**`ProgressBar`** — a `tk.Canvas`-based bar that redraws on `<Configure>` events so it resizes correctly with the window. Progress is updated from the ffmpeg `pipe:2` output parsed in a background thread and scheduled back onto the main thread with `self.after(0, ...)`.

**`flat_btn`** — a factory function that returns a styled `tk.Label` acting as a button (hover color swap via `<Enter>`/`<Leave>` bindings). Used instead of `tk.Button` or `tk.Canvas` to avoid platform-specific rendering quirks in PyInstaller bundles on macOS.

### ffmpeg progress parsing

ffmpeg is launched with `-progress pipe:2` which makes it emit machine-readable key=value pairs to stderr alongside its normal log output. Two regex functions extract:

- `Duration:` from the initial probe header → total video length in seconds
- `time=` from progress lines → current position in seconds

Percentage is `current / total * 100`, capped at 99% until the process exits cleanly (to avoid showing 100% before the file is finalised).

The subprocess runs in a `daemon=True` background thread. All UI updates from that thread go through `self.after(0, callback, args)` — Tkinter's thread-safe way to schedule work on the main loop.

### Batch conversion

When batch mode is enabled, a listbox appears below the drop zone. The user can queue multiple files. On conversion start, `_build_jobs()` produces a list of `(input_path, output_path)` tuples and `_run_next()` processes them sequentially, updating the status banner with `[1/3]`, `[2/3]`, etc. prefixes.

---

## Build system

`build.sh` uses **PyInstaller** in `--onedir --windowed` mode.

- `--onedir` produces a directory-based `.app` bundle (required on modern macOS — `--onefile` is broken for `.app` bundles in PyInstaller 6+)
- `--windowed` suppresses the terminal window that would otherwise appear on launch
- `--collect-all tkinter` ensures all Tcl/Tk support files are bundled correctly
- If ffmpeg is found on the system at build time, `--add-binary` copies it into the bundle so the app is fully self-contained with no first-launch download needed
- After building, `xattr -rd com.apple.quarantine` is applied to strip the Gatekeeper quarantine flag, which would otherwise show a security warning or block launch on macOS

The output `.app` is copied directly to `~/Desktop`.

---

## Debugging

If the app crashes on launch silently (bounces in Dock and disappears), run the executable directly from Terminal to see the Python traceback:

```bash
~/Desktop/Video\ Converter.app/Contents/MacOS/Video\ Converter
```

---

## Known limitations

- **macOS only.** The build script uses `open` to reveal folders in Finder, and the ffmpeg download is a macOS ARM/Intel binary. Porting to Windows/Linux would require adjusting those two pieces.
- **No hardware acceleration.** All encoding uses software codecs (libx264, libvpx-vp9). Conversion of very large files will be CPU-bound. Adding `-hwaccel videotoolbox` for Apple Silicon is straightforward if needed.
- **Sequential batch processing.** Files in a batch queue are converted one at a time, not in parallel. This is intentional — parallel ffmpeg jobs would saturate the CPU and likely be slower overall.
- **No subtitle or chapter preservation.** Stream copying of subtitles/attachments is not currently implemented. For MKV sources with embedded subtitles, they will be dropped.

---

## Possible improvements

- Hardware-accelerated encoding via VideoToolbox on Apple Silicon (`-c:v h264_videotoolbox`)
- Drag-and-drop via `tkinterdnd2` (install with `pip install tkinterdnd2` and rebuild)
- Video trimming (start/end time inputs passed as `-ss` and `-to` to ffmpeg)
- Resolution/bitrate presets
- Windows and Linux support
- Progress persistence across app restarts via a simple JSON log

---

## License

MIT — do whatever you want with it.
