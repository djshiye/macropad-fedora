"""Pure logic behind the settings app: what each key shows, the editor's rules, key capture and the
"Identify keys" wizard. No Qt here, so all of it is unit-tested without a display."""
from __future__ import annotations

import os
from typing import Callable, Optional

from .. import board, keys
from .. import config as C

KEY_IDS = ["k1", "k2", "k3", "k4", "k5", "k6"]
WHEEL_IDS = [("wheel_left", "⟲"), ("wheel_press", "●"), ("wheel_right", "⟳")]
POSITIONS = [("k1", "the top-left key"), ("k2", "the top-middle key"), ("k3", "the top-right key"),
             ("k4", "the bottom-left key"), ("k5", "the bottom-middle key"), ("k6", "the bottom-right key"),
             ("wheel_left", "the wheel: turn it left one click"),
             ("wheel_right", "the wheel: turn it right one click"),
             ("wheel_press", "the wheel: press it")]

# Action type -> icon name in the app's own vector set (qml/Macropad/Icon.qml).
TYPE_ICONS = {
    "none": "block", "passthrough": "keyboard", "inherit": "inherit", "shortcut": "command",
    "text": "text", "command": "terminal", "app": "apps", "open": "link", "terminal": "terminal",
    "layer": "layers", "sequence": "list", "wait": "clock",
}

# Qt::KeyboardModifier bits (QKeyEvent.modifiers()), so this module needs no Qt import.
QT_SHIFT, QT_CONTROL, QT_ALT, QT_META = 0x02000000, 0x04000000, 0x08000000, 0x10000000
_QT_MODS = [(QT_CONTROL, "ctrl"), (QT_SHIFT, "shift"), (QT_ALT, "alt"), (QT_META, "super")]


def icon_for(t: str) -> str:
    return TYPE_ICONS.get(t, "keyboard")


def control(cfg: dict, cid: str) -> dict:
    return next(c for c in cfg["controls"] if c["id"] == cid)


def summarize(cfg: dict, action: dict, app_name: Callable[[str], str] = lambda i: i) -> str:
    """One short line for an action, as shown on the keycap and in step rows."""
    t, v = action.get("type", "none"), action.get("value", "")
    if action.get("name"):
        return str(action["name"])
    if t == "shortcut":
        return keys.pretty_combo(str(v or "")) or "—"
    if t == "text":
        s = str(v or "")
        return f"“{s[:18]}”" if s else "—"
    if t == "command":
        s = str(v or "")
        return s[:22] or "—"
    if t == "app":
        return (app_name(str(v)) if v else "") or "—"
    if t == "open":
        s = str(v or "")
        return os.path.basename(s.rstrip("/")) or s or "—"
    if t == "terminal":
        cmd = str(action.get("command") or "").strip()
        where = str(action.get("dir") or "~")
        return f"{cmd[:16]} in {os.path.basename(where.rstrip('/')) or where}" if cmd else f"Terminal in {where}"
    if t == "wait":
        return f"Wait {v} ms"
    if t == "sequence":
        n = len(action.get("steps", []))
        return f"{n} step{'s' if n != 1 else ''}"
    if t == "layer":
        if v in ("next", "prev"):
            return f"{'Next' if v == 'next' else 'Previous'} layer"
        idx = C.find_layer_index(cfg, v)
        if idx is not None:
            return f"→ {cfg['layers'][idx]['name']}"
        return "Layer ?"
    if t == "passthrough":
        return "Original"
    return "—"


def binding(cfg: dict, layer: int, cid: str) -> Optional[dict]:
    return cfg["layers"][layer]["bindings"].get(cid)


def is_inherited(cfg: dict, layer: int, cid: str) -> bool:
    own = binding(cfg, layer, cid)
    return layer != 0 and (own is None or own.get("type") == "inherit")


def pad_items(cfg: dict, layer: int, app_name: Callable[[str], str] = lambda i: i) -> list:
    """The nine on-screen controls of the pad replica for one layer."""
    out = []
    base = cfg["layers"][0]["name"]
    for cid in KEY_IDS + [w for w, _ in WHEEL_IDS]:
        ctl = control(cfg, cid)
        action = C.resolve(cfg, cid, layer)
        inherited = is_inherited(cfg, layer, cid)
        wheel = cid not in KEY_IDS
        summary_full = summarize(cfg, action, app_name)
        text = "" if wheel and action.get("type") in ("passthrough", "none") else summary_full
        out.append({
            "id": cid, "label": ctl["label"], "wheel": wheel, "summary": text,
            "icon": icon_for(action.get("type", "none")),
            "glyph": dict(WHEEL_IDS).get(cid, ""),
            "inherited": inherited and action.get("type") != "none" and not wheel,
            "fromLabel": f"from {base}",
            "tooltip": f"{ctl['label']}: {summary_full}"
                       + (" (from the base layer)" if inherited else ""),
        })
    return out


def action_types(layer: int) -> list:
    return [t for t in C.ACTION_TYPES if t != "inherit" or layer != 0]


def layer_targets(cfg: dict) -> list:
    return [("next", "Next layer"), ("prev", "Previous layer")] + \
           [(l.get("id", str(i)), f"Go to “{l['name']}”") for i, l in enumerate(cfg["layers"])]


def as_chain(action: Optional[dict]) -> dict:
    """The action as a chain of steps; a single action becomes its first step (keeping its setup)."""
    action = action or {}
    if action.get("type") == "sequence":
        return action
    chain = C.default_action("sequence")
    if action.get("name"):
        chain["name"] = action["name"]
    if action.get("type") in C.STEP_TYPES:
        chain["steps"].append({k: v for k, v in action.items() if k != "name"})
    return chain


def new_action(t: str, first_app: str = "") -> dict:
    new = C.default_action(t)
    if t == "app" and first_app:
        new["value"] = first_app
    return new


def change_type(old: Optional[dict], t: str, first_app: str = "") -> Optional[dict]:
    """The binding after the user picks type t (None means: remove the binding, i.e. inherit)."""
    old = old or {}
    if t == "inherit":
        return None
    if t == old.get("type"):
        return old
    new = as_chain(old) if t == "sequence" else new_action(t, first_app)
    if old.get("name") and t != "none":
        new["name"] = old["name"]
    return new


def store_state(layer: int, value: object) -> dict:
    """Whether the current shortcut can be written to the pad's memory, and the words for that row."""
    text = (value if isinstance(value, str) else "").strip()
    why = None
    if layer != 0:
        why = "Only base-layer shortcuts can be stored on the pad"
    elif not text:
        why = "Enter a shortcut above first"
    else:
        try:
            board.encode(text)
        except (board.BoardError, ValueError) as ex:
            why = str(ex)
    return {
        "title": f"Store “{keys.pretty_combo(text)}” on the pad" if text else "Store this shortcut on the pad",
        "subtitle": why or "The key will send this by itself",
        "ok": why is None,
    }


def board_index(ctl: dict, keymap: dict) -> Optional[int]:
    for idx, entry in keymap.items():
        if board.decode(entry)[1] == ctl["signature"]:
            return idx
    return ctl.get("board_index")


def describe_stored(keymap: dict, factory: dict, idx: int) -> str:
    combo, sig = board.decode(keymap[idx])
    shown = keys.pretty_combo(combo) if sig else combo
    if keymap[idx] != factory[idx]:
        fcombo, fsig = board.decode(factory[idx])
        shown += f"  (changed; factory default is {keys.pretty_combo(fcombo) if fsig else fcombo})"
    return shown


def combo_from_key(native_scan_code: int, modifiers: int) -> str:
    """A captured key press as a config combo ('ctrl+shift+t'); '' while only modifiers are held.
    Qt's native scan code is the XKB keycode on Wayland and X11, which is the evdev code + 8."""
    code = native_scan_code - 8
    if code <= 0 or code in keys.MODIFIERS or not keys.is_valid_code(code):
        return ""
    mods = [name for bit, name in _QT_MODS if modifiers & bit]
    return "+".join(mods + [keys.name_of(code).lower()])


def combo_from_modifier(native_scan_code: int) -> str:
    """A lone modifier key release (e.g. Super) as a config combo ('super', 'ctrl', ...)."""
    code = native_scan_code - 8
    if code not in keys.MODIFIERS:
        return ""
    short = {
        keys.e.KEY_LEFTCTRL: "ctrl", keys.e.KEY_LEFTSHIFT: "shift",
        keys.e.KEY_LEFTALT: "alt", keys.e.KEY_LEFTMETA: "super",
    }
    return short.get(code, keys.name_of(code).lower())


def home_relative(path: str, home: Optional[str] = None) -> str:
    home = home or os.path.expanduser("~")
    if path == home or path.startswith(home + "/"):
        return "~" + path[len(home):]
    return path


class IdentifyWizard:
    """The nine-step "Identify keys" flow: press each physical control in turn."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.step = 0
        self.sigs: dict = {}
        self.note = "Each key keeps the action shown at its position on screen."

    @property
    def done(self) -> bool:
        return self.step >= len(POSITIONS)

    @property
    def current(self) -> str:
        return POSITIONS[min(self.step, len(POSITIONS) - 1)][0]

    @property
    def prompt(self) -> str:
        return f"Press {POSITIONS[min(self.step, len(POSITIONS) - 1)][1]}"

    def cells(self) -> list:
        order = [c for c, _ in POSITIONS]
        return [{"id": c, "state": "done" if order.index(c) < self.step else
                 ("current" if order.index(c) == self.step else "todo")} for c in order]

    def accept(self, sig: str) -> str:
        """A key was pressed: 'dup' (already used, try again), 'next' or 'done'."""
        dup = next((c for c, s in self.sigs.items() if s == sig), None)
        if dup:
            self.note = f"That one was already used for {control(self.cfg, dup)['label']}. Try again."
            return "dup"
        return self._advance(sig)

    def skip(self) -> str:
        sig = control(self.cfg, self.current)["signature"]
        dup = next((c for c, s in self.sigs.items() if s == sig), None)
        if dup:
            self.note = (
                f"Can’t skip: this key’s old signal was already claimed by {control(self.cfg, dup)['label']}. "
                "Please press the physical key."
            )
            return "dup"
        return self._advance(sig)

    def _advance(self, sig: str) -> str:
        self.sigs[self.current] = sig
        self.note = ""
        self.step += 1
        return "done" if self.done else "next"

    def apply(self) -> None:
        for c in self.cfg["controls"]:
            if c["id"] in self.sigs:
                c["signature"] = self.sigs[c["id"]]
                c.pop("board_index", None)
