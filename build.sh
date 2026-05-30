#!/bin/bash
set -e

echo ""
echo "  ▶  Video Converter — macOS App Builder"
echo "  ────────────────────────────────────────"
echo ""

# ── 1. Python check ──────────────────────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
  echo "  ✗  Python 3 not found. Install from https://python.org/downloads"
  exit 1
fi
echo "  ✓  Python 3: $(python3 --version)"

# ── 2. PyInstaller ────────────────────────────────────────────────────────────
echo "  •  Installing PyInstaller…"
python3 -m pip install --quiet --upgrade pyinstaller

# ── 3. Generate icon ──────────────────────────────────────────────────────────
echo "  •  Generating app icon…"
python3 make_icon.py

ICON_FLAG=""
if command -v iconutil &>/dev/null; then
  iconutil -c icns AppIcon.iconset -o AppIcon.icns 2>/dev/null && \
    ICON_FLAG="--icon=AppIcon.icns" && \
    echo "  ✓  Icon created (AppIcon.icns)"
else
  echo "  ⚠  iconutil not found — skipping icon"
fi

# ── 4. Find ffmpeg ────────────────────────────────────────────────────────────
FFMPEG_PATH=""
for c in "/opt/homebrew/bin/ffmpeg" "/usr/local/bin/ffmpeg" \
         "$(command -v ffmpeg 2>/dev/null || true)"; do
  if [ -x "$c" ]; then FFMPEG_PATH="$c"; break; fi
done

FFMPEG_FLAG=""
if [ -n "$FFMPEG_PATH" ]; then
  echo "  ✓  Bundling ffmpeg: $FFMPEG_PATH"
  FFMPEG_FLAG="--add-binary $FFMPEG_PATH:."
else
  echo "  ⚠  ffmpeg not found — app will auto-download on first launch"
fi

# ── 5. Build ──────────────────────────────────────────────────────────────────
echo ""
echo "  •  Building Video Converter.app…"
echo ""

python3 -m PyInstaller \
  --onedir --windowed \
  --name "Video Converter" \
  $ICON_FLAG \
  $FFMPEG_FLAG \
  --hidden-import tkinter \
  --hidden-import tkinter.filedialog \
  --hidden-import tkinter.messagebox \
  --collect-all tkinter \
  --noconfirm \
  video_converter.py

# ── 6. Install to Desktop ─────────────────────────────────────────────────────
APP_SRC="dist/Video Converter.app"
APP_DST="$HOME/Desktop/Video Converter.app"

if [ -d "$APP_SRC" ]; then
  rm -rf "$APP_DST"
  cp -r "$APP_SRC" "$APP_DST"
  xattr -rd com.apple.quarantine "$APP_DST" 2>/dev/null || true

  echo ""
  echo "  ────────────────────────────────────────"
  echo "  ✅  Done! App saved to your Desktop."
  echo "  Double-click Video Converter.app to open."
  echo ""
  echo "  Debug command (if app won't open):"
  echo "  ~/Desktop/Video\ Converter.app/Contents/MacOS/Video\ Converter"
  echo ""
else
  echo "  ✗  Build failed — check output above."
  exit 1
fi
