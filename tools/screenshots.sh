#!/bin/sh
# Render the settings app offscreen (dark and light) into docs/screenshots/, against the mock daemon
# and a demo config, without touching your own config. Needs PySide6 and the fonts you want to show.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
out=${1:-$here/docs/screenshots}

# Qt's offscreen platform renders in software, which skips blur and shadows. Under Xvfb the window is
# drawn with OpenGL (llvmpipe), like on the desktop, so use that when it is installed.
if [ -z "${MACROPAD_IN_XVFB:-}" ] && command -v xvfb-run >/dev/null; then
    MACROPAD_IN_XVFB=1 exec xvfb-run -a -s "-screen 0 2400x1600x24" "$0" "$@"
fi
if [ -n "${MACROPAD_IN_XVFB:-}" ]; then export QT_QPA_PLATFORM=xcb; else export QT_QPA_PLATFORM=offscreen; fi

mock=""
tmp=$(mktemp -d)
cleanup() {
    [ -n "$mock" ] && kill "$mock" 2>/dev/null || true
    rm -rf "$tmp"
}
trap cleanup EXIT

mkdir -p "$out" "$tmp/run" "$tmp/config/macropad" "$tmp/data/applications"
chmod 700 "$tmp/run"
[ -d /usr/share/icons ] && ln -s /usr/share/icons "$tmp/data/icons"
export XDG_RUNTIME_DIR="$tmp/run" XDG_CONFIG_HOME="$tmp/config" XDG_DATA_HOME="$tmp/data" XDG_DATA_DIRS="$tmp/data"
export MACROPAD_REDUCE_MOTION=1

# A few apps for the app picker.
for app in "org.gnome.Ptyxis:Ptyxis:Terminal" "org.gnome.Nautilus:Files:File manager" \
           "org.mozilla.firefox:Firefox:Web browser" "org.gnome.TextEditor:Text Editor:Text editor" \
           "org.gnome.Settings:Settings:Settings" "org.gnome.Calculator:Calculator:Calculator" \
           "com.spotify.Client:Spotify:Music" "org.gnome.Calendar:Calendar:Calendar"; do
    id=${app%%:*}; rest=${app#*:}; name=${rest%%:*}; generic=${rest#*:}
    printf '[Desktop Entry]\nType=Application\nName=%s\nGenericName=%s\nExec=true\nIcon=%s\n' \
        "$name" "$generic" "$id" > "$tmp/data/applications/$id.desktop"
done

cd "$here"

# The default config, plus a chain of steps on the top-right key.
python3 - "$tmp/config/macropad/config.json" <<'PY'
import json, sys
sys.path.insert(0, ".")
from macropad import config as C
cfg = C.default_config()
cfg["layers"][0]["bindings"]["k3"] = {"type": "sequence", "name": "Open project", "steps": [
    {"type": "terminal", "dir": "~/Coding/macropad", "command": "claude", "keep_open": True},
    {"type": "wait", "value": 800},
    {"type": "text", "value": "Good morning!"}]}
cfg["layers"].append({"id": "media", "name": "Media", "bindings": {
    "k1": {"type": "shortcut", "value": "previoussong", "name": "Previous"},
    "k2": {"type": "shortcut", "value": "playpause", "name": "Play/Pause"},
    "k3": {"type": "shortcut", "value": "nextsong", "name": "Next"}}})
with open(sys.argv[1], "w") as f:
    json.dump(cfg, f, indent=2)
PY

python3 tools/mock_daemon.py >/dev/null 2>&1 &
mock=$!
i=0
while [ ! -S "$XDG_RUNTIME_DIR/macropad.sock" ]; do
    kill -0 "$mock" 2>/dev/null || { echo "mock_daemon.py exited prematurely" >&2; exit 1; }
    i=$((i + 1))
    [ "$i" -lt 100 ] || { echo "timed out waiting for mock daemon socket" >&2; exit 1; }
    sleep 0.05
done

shot() {  # name, extra args...
    name=$1; shift
    for theme in dark light; do
        python3 -m macropad.gui.app --theme "$theme" --screenshot "$out/$name-$theme.png" "$@"
    done
}
shot main --select k1
shot chain --select k3 --open-step 0
shot hardware --select k4 --hardware
shot narrow --select k2 --size 620x900
shot identify --dialog identify
shot apps --select k4 --dialog apps
kill "$mock"
wait "$mock" 2>/dev/null || true
mock=""
shot offline --select k5
