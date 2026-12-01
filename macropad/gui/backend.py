"""The Controller QObject that QML talks to: config editing, the daemon link, pad hardware and wizards.

Every structural change (other key, other layer, other action type, steps added or removed) rebuilds
`editor`. Typing into a field only bumps `revision`, so text fields keep their cursor while the pad
replica and step summaries follow along. Saves are debounced (350 ms) and followed by an IPC reload.
"""
from __future__ import annotations

import copy
import os
import threading
from typing import Callable, Optional

import shiboken6
from PySide6.QtCore import Property, QObject, QProcess, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QIcon

from .. import board, keys
from .. import config as C
from . import desktop_apps, model
from .ipc import DaemonLink, Request

SAVE_DEBOUNCE_MS = 350
FLASH_MS = 220
TEST_DELAY_MS = 2000


class Controller(QObject):
    layersChanged = Signal()
    statusChanged = Signal()
    padChanged = Signal()
    editorChanged = Signal()
    revisionChanged = Signal()
    hardwareChanged = Signal()
    identifyChanged = Signal()
    appsChanged = Signal()
    toast = Signal(str)
    flash = Signal(str)
    _boardDone = Signal(object)          # worker thread -> main thread

    def __init__(self, link: Optional[DaemonLink] = None, load: Callable[[], dict] = C.load,
                 save: Callable[[dict], None] = C.save, app_dirs=None, board_factory=board.Board,
                 parent=None):
        super().__init__(parent)
        self._save_fn = save
        self._load_error = None
        try:
            self.cfg = load()
        except (OSError, ValueError) as ex:
            self._load_error = str(ex)
            self.cfg = C.default_config()
        self._link = link if link is not None else DaemonLink(parent=self)
        self._link.setParent(self)
        self._link.event.connect(self.on_daemon_event)
        self._board_factory = board_factory
        self._app_dirs = app_dirs
        self._apps: list = []
        self._apps_by_id: dict[str, desktop_apps.DesktopApp] = {}
        self._icon_cache: dict[str, bool] = {}
        self._apps_loaded = False

        self._layer = 0
        self._active = 0
        self._layer_pinned = False
        self._selected = "k1"
        self._open_step = -1
        self._daemon = False
        self._connected = False
        self._seen_status = False
        self._revision = 0
        self._pad: list = []
        self._editor: dict = {}
        self._hw_open = False
        self._hw: dict = {"state": "idle"}
        self._hw_gen = 0
        self._board_lock = threading.Lock()
        self._writing = False
        self._relearn_gen = 0
        self._relearn_active = False
        self._relearn_req: Optional[Request] = None
        self._service_proc: Optional[QProcess] = None
        self._wizard: Optional[model.IdentifyWizard] = None
        self._wizard_gen = 0

        self._save_timer = QTimer(self, singleShot=True, interval=SAVE_DEBOUNCE_MS, timeout=self.save_now)
        self._boardDone.connect(self._on_board_done)
        self._rebuild()

    def start(self):
        self._link.start()
        if self._load_error:
            self.toast.emit(f"Config error ({self._load_error}) — showing defaults")

    # ------------------------------------------------------------------ helpers
    def _ctl(self, cid=None):
        return model.control(self.cfg, cid or self._selected)

    def _binding(self) -> Optional[dict]:
        return model.binding(self.cfg, self._layer, self._selected)

    def _set_binding(self, action: Optional[dict]):
        bindings = self.cfg["layers"][self._layer]["bindings"]
        if action is None:
            bindings.pop(self._selected, None)
        else:
            bindings[self._selected] = action

    def app_name(self, app_id: str) -> str:
        self._ensure_apps()
        app = self._apps_by_id.get(app_id)
        return app.name if app else app_id

    def _ensure_apps(self):
        if not self._apps_loaded:
            self._apps_loaded = True
            self._apps = desktop_apps.list_apps(self._app_dirs)
            self._apps_by_id = desktop_apps.index_by_id(self._apps)
            self._icon_cache.clear()
            self.appsChanged.emit()

    def _bump(self):
        self._revision += 1
        self._pad = model.pad_items(self.cfg, self._layer, self.app_name)
        self.revisionChanged.emit()
        self.padChanged.emit()

    def _edited(self):
        self._bump()
        self.schedule_save()

    def _rebuild(self):
        """Recompute the editor for the selected key on the current layer."""
        self._layer = max(0, min(self._layer, len(self.cfg["layers"]) - 1))
        ctl = self._ctl()
        layer = self.cfg["layers"][self._layer]
        own = self._binding()
        action = own or {"type": "inherit" if self._layer else "none"}
        cur = action.get("type", "none")
        shown = C.resolve(self.cfg, self._selected, self._layer)
        targets = model.layer_targets(self.cfg)
        vals = [v for v, _ in targets]
        fixed = False
        for a in [action] + (action.get("steps", []) if cur == "sequence" else []):
            if a.get("type") == "layer" and str(a.get("value")) not in vals:
                a["value"] = "next"          # e.g. its target layer was deleted
                fixed = True
        if fixed:
            self.schedule_save()
        types = model.action_types(self._layer)
        inherit = {"show": False, "title": "", "subtitle": ""}
        if cur == "inherit":
            base = C.resolve(self.cfg, self._selected, 0)
            base_type = base.get("type", "none")
            base_label = C.ACTION_TYPES.get(base_type, base_type)
            inherit = {"show": True,
                       "title": f"Uses the “{self.cfg['layers'][0]['name']}” layer's action",
                       "subtitle": base_label if base_type in ("none", "passthrough")
                       else f"{base_label}: {model.summarize(self.cfg, base, self.app_name)}"}
        steps = []
        if cur == "sequence":
            for i, st in enumerate(action.setdefault("steps", [])):
                t = st.get("type", "none")
                steps.append({"index": i, "type": t, "title": C.STEP_TYPES.get(t, t),
                              "icon": model.icon_for(t), "action": copy.deepcopy(st)})
        if self._open_step >= len(steps):
            self._open_step = -1
        self._editor = {
            "id": self._selected, "label": ctl["label"], "wheel": self._selected not in model.KEY_IDS,
            "layerName": layer["name"], "type": cur, "typeLabel": C.ACTION_TYPES.get(cur, cur),
            "icon": model.icon_for(shown.get("type", "none")),
            "types": [{"id": t, "label": C.ACTION_TYPES[t], "icon": model.icon_for(t)} for t in types],
            "stepTypes": [{"id": t, "label": l, "icon": model.icon_for(t)} for t, l in C.STEP_TYPES.items()],
            "action": copy.deepcopy(action), "steps": steps, "openStep": self._open_step,
            "canChain": cur in C.STEP_TYPES, "hasName": cur not in ("none", "inherit"),
            "inherit": inherit, "signature": keys.pretty_combo(ctl["signature"]),
            "layerTargets": [{"value": v, "label": l} for v, l in targets],
        }
        self.editorChanged.emit()
        self._bump()
        if self._hw_open:
            self._probe_board()

    # ------------------------------------------------------------------ properties
    def _layers(self):
        return [{"name": l["name"], "active": i == self._active and self._daemon}
                for i, l in enumerate(self.cfg["layers"])]

    def _status_text(self):
        if not self._seen_status:
            return "Connecting…"
        if not self._daemon:
            return "Service not running"
        if not self._connected:
            return "Pad not connected"
        name = self.cfg["layers"][min(self._active, len(self.cfg["layers"]) - 1)]["name"]
        return f"Pad connected · {name}"

    layers = Property(list, _layers, notify=layersChanged)
    layerIndex = Property(int, lambda s: s._layer, notify=layersChanged)
    activeLayer = Property(int, lambda s: s._active, notify=layersChanged)
    daemonRunning = Property(bool, lambda s: s._daemon or not s._seen_status, notify=statusChanged)
    padConnected = Property(bool, lambda s: s._daemon and s._connected, notify=statusChanged)
    statusKnown = Property(bool, lambda s: s._seen_status, notify=statusChanged)
    statusText = Property(str, _status_text, notify=statusChanged)
    pad = Property(list, lambda s: s._pad, notify=padChanged)
    selected = Property(str, lambda s: s._selected, notify=editorChanged)
    editor = Property("QVariantMap", lambda s: s._editor, notify=editorChanged)
    revision = Property(int, lambda s: s._revision, notify=revisionChanged)
    hardware = Property("QVariantMap", lambda s: s._hw, notify=hardwareChanged)

    def _set_hw_open(self, v):
        if bool(v) != self._hw_open:
            self._hw_open = bool(v)
            self.hardwareChanged.emit()
            if v:
                self._probe_board()
    hardwareOpen = Property(bool, lambda s: s._hw_open, _set_hw_open, notify=hardwareChanged)

    # ------------------------------------------------------------------ selection and layers
    @Slot(str)
    def selectControl(self, cid):
        if cid not in [c["id"] for c in self.cfg["controls"]]:
            return
        if cid != self._selected:
            self._cancel_relearn()
        self._selected = cid
        self._open_step = -1
        self._rebuild()

    @Slot(int)
    def selectLayer(self, i):
        if 0 <= i < len(self.cfg["layers"]):
            if not self._seen_status:
                self._layer_pinned = True
            if i != self._layer:
                self._layer = i
                self._open_step = -1
                self.layersChanged.emit()
                self._rebuild()

    @Slot(str)
    def addLayer(self, name):
        name = name.strip()
        if not name:
            return
        lid = C.new_layer_id([l.get("id") for l in self.cfg["layers"]])
        self.cfg["layers"].append({"id": lid, "name": name, "bindings": {}})
        self._layer = len(self.cfg["layers"]) - 1
        self.layersChanged.emit()
        self._rebuild()
        self.schedule_save()

    @Slot(result=str)
    def suggestLayerName(self):
        return f"Layer {len(self.cfg['layers']) + 1}"

    @Slot(str)
    def renameLayer(self, name):
        name = name.strip()
        if not name:
            return
        self.cfg["layers"][self._layer]["name"] = name
        self.layersChanged.emit()
        self.statusChanged.emit()
        self._rebuild()
        self.schedule_save()

    @Slot()
    def deleteLayer(self):
        if self._layer == 0:
            self.toast.emit("The base layer can't be deleted")
            return
        deleted_id = self.cfg["layers"][self._layer].get("id")
        del self.cfg["layers"][self._layer]
        if deleted_id:
            for layer in self.cfg["layers"]:
                for action in layer.get("bindings", {}).values():
                    for a in [action] + (action.get("steps", []) if action.get("type") == "sequence" else []):
                        if a.get("type") == "layer" and str(a.get("value")) == deleted_id:
                            a["value"] = "next"
        self._layer = max(0, self._layer - 1)
        self.layersChanged.emit()
        self._rebuild()
        self.schedule_save()

    @Slot()
    def makeActive(self):
        self.flush()
        self._link.request({"cmd": "set_layer", "layer": self._layer},
                           lambda r: r is None and self.toast.emit("Service not running"))

    # ------------------------------------------------------------------ editing
    @Slot(str)
    def setType(self, t):
        if t not in model.action_types(self._layer):
            return
        old = self._binding()
        if t == (old or {}).get("type") or (t == "inherit" and old is None):
            return
        first = ""
        if t == "app":
            self._ensure_apps()
            first = self._apps[0].id if self._apps else ""
        self._set_binding(model.change_type(old, t, first))
        self._open_step = -1
        self.schedule_save()
        self._rebuild()

    @Slot(str, "QVariant")
    def setField(self, field, value):
        action = dict(self._binding() or {"type": "none"})
        if action.get("type") in (None, "none", "inherit") and field != "name":
            return
        if field == "name" and not value:
            action.pop("name", None)
        else:
            action[field] = value
        self._set_binding(action)
        if self._editor:
            self._editor["action"] = copy.deepcopy(action)
        self._edited()

    @Slot(int, str, "QVariant")
    def setStepField(self, i, field, value):
        action = self._binding() or {}
        steps = action.get("steps", [])
        if action.get("type") != "sequence" or not 0 <= i < len(steps):
            return
        steps[i][field] = value
        ed_steps = self._editor.get("steps", [])
        if 0 <= i < len(ed_steps):
            ed_steps[i]["action"] = copy.deepcopy(steps[i])
        self._edited()

    @Slot(result="QVariantMap")
    @Slot(int, result="QVariantMap")
    def currentAction(self, _rev=0):
        return copy.deepcopy(self._binding() or {"type": "none"})

    @Slot(int, result="QVariantMap")
    @Slot(int, int, result="QVariantMap")
    def stepAction(self, i, _rev=0):
        action = self._binding() or {}
        steps = action.get("steps", [])
        if action.get("type") != "sequence" or not 0 <= i < len(steps):
            return {}
        return copy.deepcopy(steps[i])

    @Slot(str)
    def setLabel(self, text):
        self._ctl()["label"] = text
        self._edited()

    @Slot(int)
    def setOpenStep(self, i):
        self._open_step = i

    @Slot(str)
    def addStep(self, t):
        if t not in C.STEP_TYPES:
            return
        if (self._binding() or {}).get("type") != "sequence":
            self._set_binding(model.as_chain(self._binding()))
        first = ""
        if t == "app":
            self._ensure_apps()
            first = self._apps[0].id if self._apps else ""
        steps = self._binding()["steps"]
        steps.append(model.new_action(t, first))
        self._open_step = len(steps) - 1
        self.schedule_save()
        self._rebuild()

    @Slot(int, int)
    def moveStep(self, i, delta):
        steps = (self._binding() or {}).get("steps", [])
        j = i + delta
        if not (0 <= i < len(steps) and 0 <= j < len(steps)):
            return
        steps[i], steps[j] = steps[j], steps[i]
        self._open_step = j if self._open_step == i else -1
        self.schedule_save()
        self._rebuild()

    @Slot(int)
    def duplicateStep(self, i):
        steps = (self._binding() or {}).get("steps", [])
        if 0 <= i < len(steps):
            steps.insert(i + 1, copy.deepcopy(steps[i]))
            self._open_step = i + 1
            self.schedule_save()
            self._rebuild()

    @Slot(int)
    def testStep(self, i):
        steps = (self._binding() or {}).get("steps", [])
        if 0 <= i < len(steps):
            self._run_test(steps[i])

    @Slot(int)
    def removeStep(self, i):
        steps = (self._binding() or {}).get("steps", [])
        if 0 <= i < len(steps):
            del steps[i]
            self._open_step = -1
            self.schedule_save()
            self._rebuild()

    @Slot(int, int, result=str)
    def stepSummary(self, i, _revision=0):
        steps = (self._binding() or {}).get("steps", [])
        return model.summarize(self.cfg, steps[i], self.app_name) if 0 <= i < len(steps) else ""

    @Slot(int, result="QVariantMap")
    def storeState(self, _revision=0):
        return model.store_state(self._layer, (self._binding() or {}).get("value", ""))

    # ------------------------------------------------------------------ helpers for QML
    @Slot(int, int, result=str)
    def comboFromKey(self, scan, mods):
        return model.combo_from_key(scan, mods)

    @Slot(int, result=str)
    def comboFromModifier(self, scan):
        return model.combo_from_modifier(scan)

    @Slot(str, result="QVariantMap")
    @Slot(str, int, result="QVariantMap")
    def validateShortcut(self, text, _revision=0):
        preview, err = keys.validate_sequence(text)
        return {"ok": err is None, "preview": preview or "", "error": err or ""}

    @Slot(str, result=list)
    def searchApps(self, query):
        self._ensure_apps()
        return [{"id": a.id, "name": a.name, "icon": a.icon if self.hasIcon(a.icon) else ""}
                for a in desktop_apps.search(self._apps, query)]

    @Slot(str, result=str)
    def appName(self, app_id):
        return self.app_name(app_id) if app_id else ""

    @Slot(str, result=str)
    def appIcon(self, app_id):
        self._ensure_apps()
        app = self._apps_by_id.get(app_id)
        return app.icon if (app and self.hasIcon(app.icon)) else ""

    @Slot(str, result=bool)
    def hasIcon(self, name):
        if not name:
            return False
        cached = self._icon_cache.get(name)
        if cached is not None:
            return cached
        ok = os.path.isfile(name) if name.startswith("/") else QIcon.hasThemeIcon(name)
        self._icon_cache[name] = ok
        return ok

    @Slot("QVariant", result=str)
    def localPath(self, url):
        if isinstance(url, QUrl):
            return url.toLocalFile() or url.toString()
        text = str(url or "")
        return QUrl(text).toLocalFile() or text

    @Slot(str, result=QUrl)
    def folderUrl(self, path):
        p = os.path.expanduser(path.strip() or "~")
        return QUrl.fromLocalFile(p if os.path.isdir(p) else os.path.expanduser("~"))

    @Slot(str, result=str)
    def homeRelative(self, path):
        return model.home_relative(path)

    @Slot(str, result=str)
    def prettyCombo(self, text):
        return keys.pretty_combo(text)

    # ------------------------------------------------------------------ daemon actions
    def _run_test(self, action):
        first = next((st for st in action.get("steps", []) if st.get("type") != "wait"), {})
        cid = self._selected

        def run():
            self._link.request({"cmd": "run", "control": cid, "action": action},
                               lambda r: r is None and self.toast.emit("Service not running"))
        # Short delay so shortcut and text actions land in the window you switch to, not here.
        if action.get("type") in ("shortcut", "text", "passthrough") or first.get("type") in ("shortcut", "text"):
            self.toast.emit("Running in 2 seconds — focus the target window")
            QTimer.singleShot(TEST_DELAY_MS, run)
        else:
            run()

    @Slot()
    def test(self):
        self._run_test(C.resolve(self.cfg, self._selected, self._layer))

    def _cancel_relearn(self, send_cancel=True):
        was_active = self._relearn_active
        self._relearn_active = False
        self._relearn_gen += 1
        req, self._relearn_req = self._relearn_req, None
        if req is not None:
            req.cancel()
        elif was_active and send_cancel:
            self._link.request({"cmd": "cancel_learn"})

    @Slot()
    def relearn(self):
        if self._wizard is not None:
            return
        self._cancel_relearn(send_cancel=True)
        self.toast.emit("Press the key on your pad now…")
        cid = self._selected
        self._relearn_gen += 1
        gen = self._relearn_gen
        self._relearn_active = True

        def done(res):
            if gen != self._relearn_gen or self._wizard is not None:
                return
            self._relearn_active = False
            self._relearn_req = None
            if res is None:
                self.toast.emit("Service not running")
                return
            if "signature" not in res:
                if res.get("error") != "cancelled":
                    self.toast.emit("No key detected")
                return
            sig = res["signature"]
            me = self._ctl(cid)
            other = next((c for c in self.cfg["controls"] if c["signature"] == sig and c["id"] != cid), None)
            if other:
                other["signature"] = me["signature"]
                other.pop("board_index", None)
                self.toast.emit(f"Swapped signals with {other['label']}")
            me["signature"] = sig
            me.pop("board_index", None)
            self.schedule_save()
            self._rebuild()

        req = self._link.request({"cmd": "learn", "timeout": 10}, done, timeout_ms=12000)
        if self._relearn_active and gen == self._relearn_gen:
            self._relearn_req = req

    @Slot()
    def startService(self):
        if self._service_proc is not None:
            return
        p = QProcess(self)
        self._service_proc = p

        def cleanup():
            if self._service_proc is p:
                self._service_proc = None
            p.deleteLater()

        def finished(code, status):
            if code or status != QProcess.ExitStatus.NormalExit:
                self.toast.emit("Couldn’t start the service. Is the macropad package installed?")
            else:
                self._link.reconnect_now()
            cleanup()

        def failed(_err):
            self.toast.emit("Couldn’t start the service: systemctl is missing")
            cleanup()

        p.finished.connect(finished)
        p.errorOccurred.connect(failed)
        p.start("systemctl", ["--user", "start", "macropad.service"])

    def on_daemon_event(self, msg: dict):
        if msg.get("event") == "status":
            daemon = bool(msg.get("daemon", True))
            first = not self._seen_status
            prev_active = self._active
            prev_daemon = self._daemon
            prev_connected = self._connected
            prev_layer = self._layer
            self._seen_status = True
            raw_layer = msg.get("layer")
            if daemon and raw_layer is not None and not isinstance(raw_layer, bool):
                try:
                    layer_val = int(raw_layer)
                except (TypeError, ValueError):
                    layer_val = None
                if layer_val is not None and 0 <= layer_val < len(self.cfg["layers"]) and (layer_val != self._active or first):
                    self._active = layer_val
                    # Only auto-follow if initial sync (unpinned) or user was viewing the active layer.
                    if ((first and not self._layer_pinned) or self._layer == prev_active) and self._active != self._layer:
                        self._layer = self._active
                        self._open_step = -1
                        self._rebuild()
            self._daemon = daemon
            self._connected = daemon and bool(msg.get("connected", False))
            if (first or self._active != prev_active or self._daemon != prev_daemon
                    or self._connected != prev_connected or self._layer != prev_layer):
                self.layersChanged.emit()
                self.statusChanged.emit()
        elif msg.get("event") == "press" and msg.get("control"):
            self.flash.emit(msg["control"])

    # ------------------------------------------------------------------ persistence
    def schedule_save(self):
        self._save_timer.start()

    @Slot()
    def save_now(self):
        self._save_timer.stop()
        try:
            self._save_fn(self.cfg)
        except OSError as ex:
            self.toast.emit(f"Couldn’t save: {ex.strerror or ex}")
            return
        self._link.request({"cmd": "reload"})

    @Slot()
    def flush(self):
        if self._save_timer.isActive():
            self.save_now()

    # ------------------------------------------------------------------ pad hardware (board memory)
    def _emit_board_done(self, payload: dict):
        if shiboken6.isValid(self):
            self._boardDone.emit(payload)

    def _probe_board(self):
        """Read the pad's keymap off the main thread; the result lands in `hardware`."""
        self._hw_gen += 1
        gen, ctl = self._hw_gen, dict(self._ctl())
        if self._hw.get("state") in ("idle", None):
            self._hw = {"state": "loading"}
            self.hardwareChanged.emit()

        def work():
            with self._board_lock:
                if gen != self._hw_gen:
                    return
                try:
                    with self._board_factory() as b:
                        keymap, factory = b.keymap(), b.factory()
                except (board.BoardError, OSError) as ex:
                    msg = str(ex)
                    self._emit_board_done({"gen": gen, "kind": "probe", "state": "unreachable",
                                           "message": msg[:1].upper() + msg[1:]})
                    return
            idx = model.board_index(ctl, keymap)
            if idx is None:
                self._emit_board_done({"gen": gen, "kind": "probe", "state": "nomatch"})
                return
            self._emit_board_done({"gen": gen, "kind": "probe", "state": "ok", "index": idx,
                                   "stored": model.describe_stored(keymap, factory, idx)})
        threading.Thread(target=work, daemon=True).start()

    @Slot(object)
    def _on_board_done(self, res: dict):
        if res.get("kind") == "write":
            self._on_write_done(res)
            return
        if res["gen"] != self._hw_gen:
            return
        if res["state"] == "ok":
            ctl = self._ctl()
            if ctl.get("board_index") != res["index"]:
                ctl["board_index"] = res["index"]
                if not self._load_error:
                    self.schedule_save()
        self._hw = {k: v for k, v in res.items() if k not in ("gen", "kind")}
        self.hardwareChanged.emit()

    @Slot(result="QVariantMap")
    def writePreview(self):
        """Words for the confirmation dialog of the pending 'Store on pad'."""
        value = (self._binding() or {}).get("value", "")
        return {"label": self._ctl()["label"], "combo": keys.pretty_combo(str(value or ""))}

    @Slot(bool)
    def boardWrite(self, factory_default):
        """Store the current shortcut (or the factory default) in the pad's memory, verified."""
        if self._hw.get("state") != "ok" or self._writing:
            return
        self._writing = True
        idx = self._hw["index"]
        ctl_id = self._selected
        raw_val = (self._binding() or {}).get("value", "")
        combo = None if factory_default else (raw_val if isinstance(raw_val, str) else "").strip()
        others = [dict(c) for c in self.cfg["controls"] if c["id"] != ctl_id]

        def work():
            with self._board_lock:
                try:
                    with self._board_factory() as b:
                        entry = board.encode(combo) if combo else b.factory()[idx]
                        new_combo, new_sig = board.decode(entry)
                        if not new_sig:
                            raise board.BoardError(f"the app couldn't recognise “{new_combo}” afterwards")
                        clash = next((c for c in others if c["signature"] == new_sig), None)
                        if clash:
                            raise board.BoardError(f"{clash['label']} already sends {keys.pretty_combo(new_sig)}; "
                                                   "the app couldn't tell the two keys apart")
                        b.write_key(idx, entry)
                except (board.BoardError, ValueError, OSError) as ex:
                    self._emit_board_done({"kind": "write", "error": str(ex)})
                    return
                self._emit_board_done({"kind": "write", "ctl": ctl_id, "idx": idx, "combo": combo,
                                       "sig": new_sig, "new_combo": new_combo})
        threading.Thread(target=work, daemon=True).start()

    def _on_write_done(self, res):
        self._writing = False
        if res.get("error"):
            self.toast.emit(f"Not written: {res['error']}")
            return
        ctl = self._ctl(res["ctl"])
        ctl["signature"] = res["sig"]
        ctl["board_index"] = res["idx"]
        if res["combo"]:
            old = self.cfg["layers"][0]["bindings"].get(ctl["id"], {})
            self.cfg["layers"][0]["bindings"][ctl["id"]] = {
                "type": "passthrough", "name": old.get("name") or keys.pretty_combo(res["combo"])}
        self.schedule_save()
        self._rebuild()
        self.toast.emit(f"Stored on the pad and verified: {ctl['label']} → {keys.pretty_combo(res['new_combo'])}")

    # ------------------------------------------------------------------ "Identify keys" wizard
    def _wiz(self):
        w = self._wizard
        if w is None:
            return {"active": False, "prompt": "", "note": "", "cells": [], "step": 0, "total": len(model.POSITIONS)}
        return {"active": True, "prompt": w.prompt, "note": w.note, "cells": w.cells(), "step": w.step,
                "total": len(model.POSITIONS)}
    identify = Property("QVariantMap", _wiz, notify=identifyChanged)

    @Slot()
    def startIdentify(self):
        self._cancel_relearn(send_cancel=True)
        self._wizard = model.IdentifyWizard(self.cfg)
        self.identifyChanged.emit()
        self._listen()

    def _listen(self):
        self._wizard_gen += 1
        gen = self._wizard_gen
        self._link.request({"cmd": "learn", "timeout": 60}, lambda r: self._got(gen, r), timeout_ms=62000)

    def _got(self, gen, res):
        w = self._wizard
        if w is None or gen != self._wizard_gen:
            return
        if not res or "signature" not in res:
            if res is None:
                w.note = "The background service isn't responding"
                self.identifyChanged.emit()
                return
            self._listen()                   # timed out: keep listening
            return
        self._after(w.accept(res["signature"]))

    def _after(self, outcome):
        if outcome == "done":
            self._finish_identify()
            return
        self.identifyChanged.emit()
        self._listen()

    @Slot()
    def skipIdentify(self):
        if self._wizard is None:
            return
        self._wizard_gen += 1
        w = self._wizard

        def after_cancel(r):
            if self._wizard is not w:
                return
            if r is None:
                w.note = "The background service isn't responding"
                self.identifyChanged.emit()
                return
            self._after(w.skip())

        # Cancel first, then advance, so the cancel can't hit the next step's learn.
        self._link.request({"cmd": "cancel_learn"}, after_cancel)

    @Slot()
    def cancelIdentify(self):
        if self._wizard is None:
            return
        self._wizard = None
        self._wizard_gen += 1
        self._link.request({"cmd": "cancel_learn"})
        self.identifyChanged.emit()

    def _finish_identify(self):
        self._wizard.apply()
        self._wizard = None
        self.identifyChanged.emit()
        self.schedule_save()
        self._rebuild()
        self.toast.emit("Keys identified. The on-screen keys now match the pad")
