"""Desktop look the window follows: GNOME dark/light, accent colour, animations, title-bar button
layout, and the optional Liquid Glass theme tokens. Talks to the `gsettings` CLI (no GLib)."""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
from typing import Optional

from PySide6.QtCore import Property, QFileSystemWatcher, QObject, QProcess, QTimer, Signal, Slot

INTERFACE = "org.gnome.desktop.interface"
WM = "org.gnome.desktop.wm.preferences"

# libadwaita's accent colours (org.gnome.desktop.interface accent-color).
ACCENTS = {
    "blue": "#3584e4", "teal": "#2190a4", "green": "#3a944a", "yellow": "#c88800", "orange": "#ed5b00",
    "red": "#e62d42", "pink": "#d56199", "purple": "#9141ac", "slate": "#6f8396",
}
DEFAULT_ACCENT = ACCENTS["blue"]
DEFAULT_LAYOUT = "appmenu:close"
_HEX_RE = re.compile(r"#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?")


def unquote(value: str) -> str:
    v = value.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return v[1:-1]
    return v


def gsettings_get(schema: str, key: str, bin_path: Optional[str] = None) -> Optional[str]:
    exe = bin_path or shutil.which("gsettings")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "get", schema, key], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    return unquote(r.stdout) if r.returncode == 0 else None


def gsettings_list(schema: str, bin_path: Optional[str] = None) -> dict[str, str]:
    exe = bin_path or shutil.which("gsettings")
    if not exe:
        return {}
    try:
        r = subprocess.run([exe, "list-recursively", schema], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return {}
    if r.returncode != 0:
        return {}
    prefix = schema + " "
    out: dict[str, str] = {}
    for line in r.stdout.splitlines():
        if not line.startswith(prefix):
            continue
        rest = line[len(prefix):]
        key, sep, val = rest.partition(" ")
        if sep:
            out[key] = unquote(val)
    return out


def parse_layout(layout: Optional[str]) -> tuple:
    """GNOME button-layout 'appmenu:minimize,maximize,close' -> (left buttons, right buttons).
    Only window buttons are kept; 'appmenu', 'icon' and 'spacer' are dropped."""
    left, _, right = (layout or DEFAULT_LAYOUT).partition(":")
    keep = ("minimize", "maximize", "close")

    def side(s):
        return [b.strip() for b in s.split(",") if b.strip() in keep]
    return side(left), side(right)


def accent_hex(name: Optional[str]) -> str:
    return ACCENTS.get((name or "").strip(), DEFAULT_ACCENT)


def is_dark(scheme: Optional[str]) -> Optional[bool]:
    """color-scheme -> dark? None when unknown ('default' on GNOME means light)."""
    if scheme is None:
        return None
    return scheme == "prefer-dark"


class Appearance(QObject):
    """dark, accent, reduceMotion, buttonsLeft/buttonsRight; live via `gsettings monitor`."""

    changed = Signal()

    def __init__(self, theme_override: Optional[str] = None, parent=None):
        super().__init__(parent)
        self._override = theme_override          # "dark" | "light" | None
        self._gsettings = shutil.which("gsettings")
        self._dark = True
        self._accent = DEFAULT_ACCENT
        self._reduce = os.environ.get("MACROPAD_REDUCE_MOTION") == "1"
        self._left, self._right = parse_layout(None)
        self._icon_theme: Optional[str] = None
        self._procs: list = []
        self.refresh()

    @property
    def icon_theme(self) -> Optional[str]:
        return self._icon_theme

    def _state(self):
        return (self._dark, self._accent, self._reduce, self._left, self._right)

    @Slot()
    def refresh(self):
        prev = self._state()
        iface = gsettings_list(INTERFACE, self._gsettings) if self._gsettings else {}
        if self._override:
            self._dark = self._override == "dark"
        else:
            scheme = iface.get("color-scheme") if iface else gsettings_get(INTERFACE, "color-scheme", self._gsettings)
            dark = is_dark(scheme)
            self._dark = True if dark is None else dark
        accent_val = iface.get("accent-color") if iface else gsettings_get(INTERFACE, "accent-color", self._gsettings)
        self._accent = accent_hex(accent_val)
        anim = iface.get("enable-animations") if iface else gsettings_get(INTERFACE, "enable-animations", self._gsettings)
        self._reduce = anim == "false" or os.environ.get("MACROPAD_REDUCE_MOTION") == "1"
        self._icon_theme = iface.get("icon-theme") if iface else gsettings_get(INTERFACE, "icon-theme", self._gsettings)
        self._left, self._right = parse_layout(gsettings_get(WM, "button-layout", self._gsettings))
        if self._state() != prev:
            self.changed.emit()

    def _handle_monitor_lines(self, schema: str, lines: list[str]):
        prev = self._state()
        for line in lines:
            key, sep, raw = line.partition(":")
            if not sep:
                continue
            key = key.strip()
            val = unquote(raw)
            if schema == INTERFACE:
                if key == "color-scheme" and not self._override:
                    dark = is_dark(val)
                    self._dark = True if dark is None else dark
                elif key == "accent-color":
                    self._accent = accent_hex(val)
                elif key == "enable-animations":
                    self._reduce = val == "false" or os.environ.get("MACROPAD_REDUCE_MOTION") == "1"
            elif schema == WM and key == "button-layout":
                self._left, self._right = parse_layout(val)
        if self._state() != prev:
            self.changed.emit()

    @Slot()
    def watch(self):
        if self._procs or not self._gsettings:
            return
        for schema in (INTERFACE, WM):
            p = QProcess(self)
            p.readyReadStandardOutput.connect(self._make_reader(p, schema))
            p.start(self._gsettings, ["monitor", schema])
            self._procs.append(p)

    def _make_reader(self, proc: QProcess, schema: str):
        buf = ""

        def on_ready():
            nonlocal buf
            buf += bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace")
            *lines, buf = buf.split("\n")
            if lines:
                self._handle_monitor_lines(schema, lines)
        return on_ready

    def shutdown(self):
        for p in self._procs:
            p.kill()
            p.waitForFinished(500)
        self._procs.clear()

    dark = Property(bool, lambda s: s._dark, notify=changed)
    accent = Property(str, lambda s: s._accent, notify=changed)
    reduceMotion = Property(bool, lambda s: s._reduce, notify=changed)
    buttonsLeft = Property(list, lambda s: s._left, notify=changed)
    buttonsRight = Property(list, lambda s: s._right, notify=changed)


class LiquidGlass(QObject):
    """Colours from the Liquid Glass theme (github.com/djshiye/fedora-liquid-glass) when it is in use.

    Liquid Glass writes ~/.config/liquid-glass/tokens-{dark,light}.json on every apply. While those exist
    the window takes its surfaces, text and accent from them; otherwise it keeps the audius look. The
    folder is watched, so a change in the Liquid Glass app shows up immediately.
    """

    changed = Signal()

    # Theme.qml role -> Liquid Glass token
    ROLES = {
        "bg": "chrome", "surface": "card", "surface2": "active", "surface3": "hover", "sunken": "view",
        "hairline": "edge", "hairlineStrong": "highlight", "text": "fg", "text2": "fg_dim",
        "text3": "fg_faint", "accent": "accent", "accentText": "accent_text", "ok": "success",
        "danger": "destructive", "warning": "warning",
    }

    def __init__(self, directory: Optional[str] = None, parent=None):
        super().__init__(parent)
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        self._dir = directory or os.path.join(base, "liquid-glass")
        self._tokens: dict = {}
        self._revision = 0
        self._watcher = None
        self._debounce = QTimer(self, singleShot=True, interval=150, timeout=self.reload)
        self.reload()

    @Slot()
    def watch(self):
        if self._watcher is None:
            self._watcher = QFileSystemWatcher(self)
            self._watcher.directoryChanged.connect(lambda _p: self._debounce.start())
            self._watcher.fileChanged.connect(lambda _p: self._debounce.start())
        watched = set(self._watcher.directories() + self._watcher.files())
        parent_dir = os.path.dirname(self._dir.rstrip(os.sep))
        if os.path.exists(self._dir):
            if parent_dir and parent_dir in watched:
                self._watcher.removePath(parent_dir)
            targets = (self._dir, *self._files())
        else:
            targets = (parent_dir,) if parent_dir else ()
        for p in targets:
            if os.path.exists(p) and p not in watched:
                self._watcher.addPath(p)

    def _files(self):
        return [os.path.join(self._dir, f"tokens-{s}.json") for s in ("dark", "light")]

    @Slot()
    def reload(self):
        tokens = {}
        for scheme, path in zip(("dark", "light"), self._files()):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("version") == 1:
                tokens[scheme] = data
        if tokens != self._tokens:
            self._tokens = tokens
            self._revision += 1
            self.changed.emit()
        if self._watcher is not None:
            self.watch()            # files that were replaced need re-adding

    @Slot(bool, str, str, result=str)
    def color(self, dark: bool, role: str, fallback: str) -> str:
        """Token colour for a Theme.qml role, or the fallback ("#RRGGBBAA" becomes Qt's "#AARRGGBB")."""
        value = self._tokens.get("dark" if dark else "light", {}).get(self.ROLES.get(role, ""))
        if not (isinstance(value, str) and _HEX_RE.fullmatch(value)):
            return fallback
        return value if len(value) == 7 else "#" + value[7:9] + value[1:7]

    @Slot(bool, str, int, result=int)
    def number(self, dark: bool, name: str, fallback: int) -> int:
        value = self._tokens.get("dark" if dark else "light", {}).get(name)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            return int(value)
        return fallback

    active = Property(bool, lambda s: bool(s._tokens), notify=changed)
    revision = Property(int, lambda s: s._revision, notify=changed)
