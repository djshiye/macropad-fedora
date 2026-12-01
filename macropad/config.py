"""Shared config + paths for the macropad daemon and GUI."""
import copy
import json
import os
import tempfile
import uuid
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")) / "macropad"
CONFIG_PATH = CONFIG_DIR / "config.json"
SOCKET_PATH = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "macropad.sock"

TERMINALS = [
    ("ptyxis", "Ptyxis (GNOME default)"),
    ("gnome-terminal", "GNOME Terminal"),
    ("kgx", "GNOME Console"),
    ("konsole", "Konsole"),
    ("kitty", "Kitty"),
    ("alacritty", "Alacritty"),
    ("foot", "Foot"),
    ("wezterm", "WezTerm"),
]

# Action types: none, passthrough, inherit, shortcut, text, command, app, open, terminal, layer, sequence
ACTION_TYPES = {
    "none": "Do nothing",
    "passthrough": "Original key",
    "inherit": "Same as base layer",
    "shortcut": "Keyboard shortcut",
    "text": "Type text",
    "command": "Run command",
    "app": "Launch app",
    "open": "Open URL / file",
    "terminal": "Open terminal",
    "layer": "Switch layer",
    "sequence": "Chain of steps",
}

# What a step inside a "sequence" can be.
STEP_TYPES = {
    "terminal": "Open terminal",
    "app": "Launch app",
    "command": "Run command",
    "open": "Open URL / file",
    "wait": "Wait",
    "text": "Type text",
    "shortcut": "Press keys",
    "layer": "Switch layer",
}

DEFAULT_CONFIG = {
    "version": 1,
    "device_glob": "/dev/input/by-id/usb-SDINNOVATION_SIDE-KEYBOARD_*event*",
    "notify_layer_change": True,
    "terminal": "ptyxis",
    "controls": [
        {"id": "k1", "label": "Key 1", "signature": "KP1"},
        {"id": "k2", "label": "Key 2", "signature": "KP2"},
        {"id": "k3", "label": "Key 3", "signature": "KP3"},
        {"id": "k4", "label": "Key 4", "signature": "KP4"},
        {"id": "k5", "label": "Key 5", "signature": "KP5"},
        {"id": "k6", "label": "Key 6", "signature": "KP6"},
        {"id": "wheel_left", "label": "Wheel ⟲", "signature": "VOLUMEDOWN"},
        {"id": "wheel_right", "label": "Wheel ⟳", "signature": "VOLUMEUP"},
        {"id": "wheel_press", "label": "Wheel press", "signature": "MUTE"},
    ],
    "layers": [
        {
            "id": "base",
            "name": "Base",
            "bindings": {
                "k1": {"type": "shortcut", "value": "ctrl+c", "name": "Copy"},
                "k2": {"type": "shortcut", "value": "ctrl+v", "name": "Paste"},
                "k3": {"type": "shortcut", "value": "print", "name": "Screenshot"},
                "k4": {"type": "app", "value": "org.gnome.Ptyxis", "name": "Terminal"},
                "k5": {"type": "shortcut", "value": "playpause", "name": "Play/Pause"},
                "k6": {"type": "layer", "value": "next", "name": "Next layer"},
                "wheel_left": {"type": "passthrough"},
                "wheel_right": {"type": "passthrough"},
                "wheel_press": {"type": "passthrough"},
            },
        },
        {
            "id": "windows",
            "name": "Windows",
            "bindings": {
                "k1": {"type": "shortcut", "value": "super+pageup", "name": "Workspace ↑"},
                "k2": {"type": "shortcut", "value": "super+pagedown", "name": "Workspace ↓"},
                "k3": {"type": "shortcut", "value": "super", "name": "Overview"},
                "k4": {"type": "shortcut", "value": "super+up", "name": "Maximize"},
                "k5": {"type": "shortcut", "value": "alt+f4", "name": "Close window"},
                "wheel_left": {"type": "shortcut", "value": "alt+shift+tab", "name": "Prev window"},
                "wheel_right": {"type": "shortcut", "value": "alt+tab", "name": "Next window"},
            },
        },
    ],
}


def default_config():
    return copy.deepcopy(DEFAULT_CONFIG)


def new_layer_id(existing_ids=()):
    used = set(existing_ids)
    while True:
        candidate = uuid.uuid4().hex[:8]
        if candidate not in used:
            return candidate


def _migrate_layer_ref(action, index_to_id):
    if not isinstance(action, dict):
        return
    if action.get("type") == "layer":
        val = action.get("value")
        if isinstance(val, int) or (isinstance(val, str) and val.isdigit()):
            idx = int(val)
            if idx in index_to_id:
                action["value"] = index_to_id[idx]
    elif action.get("type") == "sequence":
        for step in action.get("steps", []):
            _migrate_layer_ref(step, index_to_id)


def _validate_bindings(bindings, layer_idx):
    if not isinstance(bindings, dict):
        raise ValueError(f"layers[{layer_idx}].bindings must be a JSON object")
    for cid, action in bindings.items():
        if not isinstance(action, dict):
            raise ValueError(f"layers[{layer_idx}].bindings[{cid!r}] must be a JSON object")
        if action.get("type") == "sequence":
            steps = action.get("steps", [])
            if not isinstance(steps, list):
                raise ValueError(f"layers[{layer_idx}].bindings[{cid!r}].steps must be a JSON array")
            for j, step in enumerate(steps):
                if not isinstance(step, dict):
                    raise ValueError(f"layers[{layer_idx}].bindings[{cid!r}].steps[{j}] must be a JSON object")


def normalize(cfg):
    if not isinstance(cfg, dict):
        raise ValueError("config root must be a JSON object")
    base = default_config()
    for k, v in base.items():
        cfg.setdefault(k, v)
    if not isinstance(cfg.get("device_glob"), str) or not cfg["device_glob"].strip():
        raise ValueError("device_glob must be a non-empty string")
    controls = cfg.get("controls")
    if not isinstance(controls, list) or not controls:
        raise ValueError("controls must be a non-empty JSON array")
    for i, ctrl in enumerate(controls):
        if not isinstance(ctrl, dict):
            raise ValueError(f"controls[{i}] must be a JSON object")
        if not isinstance(ctrl.get("id"), str) or not ctrl["id"]:
            raise ValueError(f"controls[{i}].id must be a non-empty string")
        if not isinstance(ctrl.get("signature"), str) or not ctrl["signature"]:
            raise ValueError(f"controls[{i}].signature must be a non-empty string")
        ctrl.setdefault("label", ctrl["id"])
        if not isinstance(ctrl["label"], str):
            raise ValueError(f"controls[{i}].label must be a string")
    if not isinstance(cfg.get("layers"), list) or not cfg["layers"]:
        raise ValueError("layers must be a non-empty JSON array")
    seen_ids = set()
    for i, layer in enumerate(cfg["layers"]):
        if not isinstance(layer, dict):
            raise ValueError(f"layers[{i}] must be a JSON object")
        layer.setdefault("name", "Layer")
        if not isinstance(layer["name"], str):
            raise ValueError(f"layers[{i}].name must be a string")
        layer.setdefault("bindings", {})
        _validate_bindings(layer["bindings"], i)
        lid = layer.get("id")
        if not isinstance(lid, str) or not lid or lid in seen_ids:
            lid = "base" if (i == 0 and "base" not in seen_ids) else new_layer_id(seen_ids)
            layer["id"] = lid
        seen_ids.add(lid)
    # Migrate legacy numeric layer targets ("0", "1", ...) to stable layer IDs.
    index_to_id = {i: layer["id"] for i, layer in enumerate(cfg["layers"])}
    for layer in cfg["layers"]:
        for action in layer["bindings"].values():
            _migrate_layer_ref(action, index_to_id)
    return cfg


def find_layer_index(cfg, ref):
    """Resolve a layer reference (stable ID or legacy numeric index) to an index, or None."""
    layers = cfg["layers"]
    sref = str(ref)
    for i, layer in enumerate(layers):
        if layer.get("id") == sref:
            return i
    if sref.isdigit():
        idx = int(sref)
        if 0 <= idx < len(layers):
            return idx
    return None


def load():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return normalize(json.load(f))
    except FileNotFoundError:
        cfg = default_config()
        save(cfg)
        return cfg


def save(cfg):
    parent = CONFIG_PATH.parent
    parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", prefix=".config.", suffix=".tmp",
            dir=str(parent), delete=False,
        ) as f:
            tmp = Path(f.name)
            json.dump(cfg, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, CONFIG_PATH)
    except BaseException:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass
        raise


def resolve(cfg, control_id, layer_index):
    """Effective action for a control on a layer (non-base layers fall back to base)."""
    layers = cfg["layers"]
    layer_index = max(0, min(layer_index, len(layers) - 1))
    action = layers[layer_index]["bindings"].get(control_id)
    if (not isinstance(action, dict) or action.get("type") == "inherit") and layer_index != 0:
        action = layers[0]["bindings"].get(control_id)
    if not isinstance(action, dict) or action.get("type") == "inherit":
        return {"type": "none"}
    return action


def default_action(t):
    """A fresh action/step of type t with sensible empty fields."""
    if t == "layer":
        return {"type": t, "value": "next"}
    if t == "wait":
        return {"type": t, "value": 500}
    if t == "terminal":
        return {"type": t, "dir": "~", "command": "", "keep_open": True}
    if t == "sequence":
        return {"type": t, "steps": []}
    if t in ("none", "inherit", "passthrough"):
        return {"type": t}
    return {"type": t, "value": ""}
