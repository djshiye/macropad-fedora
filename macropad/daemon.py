"""Macropad daemon: grabs the pad exclusively and turns its keys into actions."""
import asyncio
import ctypes
import glob
import json
import logging
import os
import signal
import struct
import subprocess
import time

import evdev
from evdev import UInput, ecodes as e

from . import config as C
from . import keys

log = logging.getLogger("macropad")

_IN_ATTRIB = 0x00000004
_IN_CLOSE_WRITE = 0x00000008
_IN_MOVED_FROM = 0x00000040
_IN_MOVED_TO = 0x00000080
_IN_CREATE = 0x00000100
_IN_DELETE = 0x00000200
_IN_DELETE_SELF = 0x00000400
_IN_MOVE_SELF = 0x00000800
_IN_WATCH_MASK = (
    _IN_ATTRIB | _IN_CLOSE_WRITE | _IN_MOVED_FROM | _IN_MOVED_TO
    | _IN_CREATE | _IN_DELETE | _IN_DELETE_SELF | _IN_MOVE_SELF
)
_IN_EVENT_HDR = struct.Struct("iIII")
_MAX_SUBSCRIBER_BUFFER = 1_048_576


class _Inotify:
    """Minimal Linux inotify wrapper over libc for event-driven hotplug and config reload."""

    def __init__(self):
        libc = self._load_libc()
        self._add = libc.inotify_add_watch
        self._add.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        self._add.restype = ctypes.c_int
        self._rm = libc.inotify_rm_watch
        self._rm.argtypes = [ctypes.c_int, ctypes.c_int]
        self._rm.restype = ctypes.c_int
        init1 = libc.inotify_init1
        init1.argtypes = [ctypes.c_int]
        init1.restype = ctypes.c_int
        fd = init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if fd < 0:
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err))
        self.fd = fd
        self.watches = {}  # path -> wd

    @staticmethod
    def _load_libc():
        for name in (None, "libc.so.6"):
            try:
                lib = ctypes.CDLL(name, use_errno=True)
                if hasattr(lib, "inotify_init1"):
                    return lib
            except OSError:
                continue
        raise OSError("inotify_init1 unavailable")

    def sync_watches(self, paths):
        desired = {p for p in paths if p and os.path.isdir(p)}
        for path in list(self.watches):
            if path not in desired:
                wd = self.watches.pop(path)
                self._rm(self.fd, wd)
        for path in sorted(desired):
            if path not in self.watches:
                wd = self._add(self.fd, os.fsencode(path), _IN_WATCH_MASK)
                if wd >= 0:
                    self.watches[path] = wd

    def drain(self):
        while True:
            try:
                data = os.read(self.fd, 4096)
            except BlockingIOError:
                return
            if not data:
                return
            # Drop deleted self-watches so sync_watches can re-add if recreated.
            off = 0
            while off + _IN_EVENT_HDR.size <= len(data):
                wd, mask, _cookie, name_len = _IN_EVENT_HDR.unpack_from(data, off)
                off += _IN_EVENT_HDR.size + name_len
                if mask & (_IN_DELETE_SELF | _IN_MOVE_SELF):
                    for path, cur_wd in list(self.watches.items()):
                        if cur_wd == wd:
                            del self.watches[path]

    def close(self):
        if self.fd >= 0:
            fd, self.fd = self.fd, -1
            os.close(fd)


def _existing_watch_dirs(path):
    """Return path (if existing dir) plus its nearest existing ancestor for missing subdirs."""
    cur = path
    while cur and any(ch in cur for ch in "*?["):
        cur = os.path.dirname(cur)
    out = []
    probe = cur
    while probe:
        if os.path.isdir(probe):
            out.append(probe)
            break
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    return out


def _spawn(argv):
    subprocess.Popen(argv, start_new_session=True, cwd=os.path.expanduser("~"),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def notify(title, body="", icon="input-keyboard"):
    try:
        _spawn(["notify-send", "-a", "Macropad", "-i", icon, "-e", "-t", "1500",
                "-h", "string:x-canonical-private-synchronous:macropad", title, body])
    except OSError:
        pass


def build_terminal_argv(terminal, folder, cmd, keep_open=True, shell=None):
    """Build argv to launch a terminal in folder, optionally running cmd."""
    term = (terminal or "ptyxis").strip() or "ptyxis"
    base = os.path.basename(term)
    cmd = (cmd or "").strip()
    shell = shell or os.environ.get("SHELL") or "/bin/bash"
    # Newline before exec so a trailing "# comment" in cmd cannot swallow it.
    shell_cmd = [shell, "-ic", f"{cmd}\nexec {shell}" if keep_open else cmd]

    if base == "ptyxis":
        # "-- cmd" already opens its own window; adding --new-window opens a second, blank one.
        return [term, "-d", folder, "--", *shell_cmd] if cmd else [term, "-d", folder, "--new-window"]
    if base == "gnome-terminal":
        return [term, f"--working-directory={folder}", "--", *shell_cmd] if cmd else [term, f"--working-directory={folder}"]
    if base == "kgx":
        return [term, f"--working-directory={folder}", "-e", *shell_cmd] if cmd else [term, f"--working-directory={folder}"]
    if base == "konsole":
        return [term, "--workdir", folder, "-e", *shell_cmd] if cmd else [term, "--workdir", folder]
    if base == "kitty":
        return [term, "--directory", folder, *shell_cmd] if cmd else [term, "--directory", folder]
    if base == "alacritty":
        return [term, "--working-directory", folder, "-e", *shell_cmd] if cmd else [term, "--working-directory", folder]
    if base == "foot":
        return [term, "-D", folder, *shell_cmd] if cmd else [term, "-D", folder]
    if base == "wezterm":
        return [term, "start", "--cwd", folder, "--", *shell_cmd] if cmd else [term, "start", "--cwd", folder]
    return [term, "-d", folder, "--", *shell_cmd] if cmd else [term, "-d", folder]


class Daemon:
    def __init__(self, create_uinput=True):
        try:
            self.cfg = C.load()
        except (OSError, ValueError) as ex:
            log.error("initial config load failed (%s); using defaults", ex)
            notify("Macropad config error", f"{ex} — using defaults until fixed", "dialog-error")
            self.cfg = C.default_config()
        self.cfg_mtime = self._mtime()
        self.layer = 0
        self.devices = []
        self.held = set()
        self.passthrough_held = {}  # physical code -> emitted [codes]
        self.mod_pending = None
        self.learners = []
        self.quiet = (None, 0.0)  # (signature, until): swallow repeats right after a learn
        self.last_alert = 0.0
        self.subscribers = set()
        self.client_writers = set()
        self.active_tasks = set()
        self._watch_wake = None
        self.emit_lock = asyncio.Lock()
        self.ui = UInput({e.EV_KEY: keys.EMIT_KEYS}, name="macropad-virtual-keyboard") if create_uinput else None

    # ---------- config ----------
    def _mtime(self):
        try:
            return C.CONFIG_PATH.stat().st_mtime
        except OSError:
            return None

    def reload(self):
        self.cfg_mtime = self._mtime()
        old_glob = self.cfg.get("device_glob")
        active_id = None
        if 0 <= self.layer < len(self.cfg["layers"]):
            active_id = self.cfg["layers"][self.layer].get("id")
        try:
            self.cfg = C.load()
        except (OSError, ValueError) as ex:
            log.error("config reload failed: %s", ex)
            notify("Macropad config error", str(ex), "dialog-error")
            return
        new_idx = C.find_layer_index(self.cfg, active_id) if active_id is not None else None
        if new_idx is not None:
            self.layer = new_idx
        else:
            self.layer = max(0, min(self.layer, len(self.cfg["layers"]) - 1))
        if self.cfg.get("device_glob") != old_glob:
            self.disconnect()
            self.connect()
            if self._watch_wake is not None:
                self._watch_wake.set()
        log.info("config reloaded")
        if self.subscribers:
            self.broadcast(self.status())

    # ---------- device handling ----------
    def connect(self):
        paths = sorted(glob.glob(self.cfg["device_glob"]))
        if not paths:
            return True
        opened = {d.path for d in self.devices}
        new_paths = [p for p in paths if p not in opened]
        if not new_paths:
            return True
        loop = asyncio.get_running_loop()
        added = []
        try:
            for p in new_paths:
                dev = evdev.InputDevice(p)
                added.append(dev)
                dev.grab()
                self.devices.append(dev)
                loop.add_reader(dev.fd, self._on_readable, dev)
        except OSError as ex:
            log.warning("could not open pad (%s), retrying", ex)
            for dev in added:
                try:
                    loop.remove_reader(dev.fd)
                except Exception:
                    pass
                try:
                    dev.close()
                except OSError:
                    pass
                if dev in self.devices:
                    self.devices.remove(dev)
            return False
        log.info("connected: %s", ", ".join(d.path for d in self.devices))
        if self.subscribers:
            self.broadcast(self.status())
        return True

    def disconnect(self):
        loop = None
        if self.devices:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
        for dev in self.devices:
            if loop is not None:
                try:
                    loop.remove_reader(dev.fd)
                except Exception:
                    pass
            try:
                dev.close()
            except OSError:
                pass
        if self.devices:
            log.info("pad disconnected")
        self.devices = []
        self.held.clear()
        self.mod_pending = None
        for codes in list(self.passthrough_held.values()):
            for c in reversed(codes):
                self._write(c, 0)
        self.passthrough_held.clear()
        if self.subscribers:
            self.broadcast(self.status())

    def _on_readable(self, dev):
        try:
            for ev in dev.read():
                if ev.type == e.EV_KEY:
                    self.on_key(ev.code, ev.value)
        except BlockingIOError:
            return
        except OSError:
            self.disconnect()

    def _watch_dirs(self):
        dirs = _existing_watch_dirs(str(C.CONFIG_PATH.parent))
        dirs.extend(_existing_watch_dirs(os.path.dirname(self.cfg["device_glob"])))
        return dirs

    async def watch_loop(self):
        try:
            ino = _Inotify()
        except OSError as ex:
            log.warning("inotify unavailable (%s); falling back to 2s polling", ex)
            while True:
                self.connect()
                if self._mtime() != self.cfg_mtime:
                    self.reload()
                await asyncio.sleep(2)

        loop = asyncio.get_running_loop()
        wake = asyncio.Event()
        self._watch_wake = wake
        loop.add_reader(ino.fd, wake.set)
        try:
            while True:
                ino.drain()
                ino.sync_watches(self._watch_dirs())
                ok = self.connect()
                if self._mtime() != self.cfg_mtime:
                    self.reload()
                    ino.sync_watches(self._watch_dirs())
                wake.clear()
                if ok:
                    await wake.wait()
                else:
                    try:
                        await asyncio.wait_for(wake.wait(), timeout=0.5)
                    except asyncio.TimeoutError:
                        pass
        finally:
            self._watch_wake = None
            try:
                loop.remove_reader(ino.fd)
            except Exception:
                pass
            ino.close()

    # ---------- input -> trigger ----------
    def _is_chord_modifier(self, code):
        mod_name = keys.name_of(code)
        return any(mod_name in c["signature"].split("+")[:-1] for c in self.cfg["controls"])

    def on_key(self, code, value):
        if code in self.passthrough_held:
            codes = self.passthrough_held[code]
            if value == 0:
                del self.passthrough_held[code]
                for c in reversed(codes):
                    self._write(c, 0)
            elif value == 2 and codes:
                self._write(codes[-1], 2)
            return
        if code in keys.MODIFIERS:
            if value == 1:
                if not self.held and not self.learners and not self._is_chord_modifier(code):
                    sig = keys.name_of(code)
                    control = self.control_for(sig)
                    if control and C.resolve(self.cfg, control["id"], self.layer).get("type") == "passthrough":
                        self.trigger(sig, phys_code=code)
                        return
                self.held.add(code)
                self.mod_pending = code
            elif value == 0:
                lone = self.mod_pending == code
                self.held.discard(code)
                if lone:
                    self.mod_pending = None
                    self.trigger(keys.signature(self.held, code))
        elif value == 1:
            self.mod_pending = None
            self.trigger(keys.signature(self.held, code), phys_code=code)

    def control_for(self, sig):
        return next((c for c in self.cfg["controls"] if c["signature"] == sig), None)

    def trigger(self, sig, phys_code=None):
        now = time.monotonic()
        if self.learners:
            for fut in self.learners:
                if not fut.done():
                    fut.set_result(sig)
            self.learners = []
            self.quiet = (sig, now + 0.6)
            return
        if sig == self.quiet[0] and now < self.quiet[1]:
            self.quiet = (sig, now + 0.6)
            return
        control = self.control_for(sig)
        self.broadcast({"event": "press", "signature": sig,
                        "control": control["id"] if control else None, "layer": self.layer})
        if not control:
            # Blocked: the pad sent something none of its keys should send.
            log.warning("blocked unexpected input from pad: %s", sig)
            if now - self.last_alert > 10:
                self.last_alert = now
                notify("Macropad blocked unexpected input", f"The pad sent “{keys.pretty_combo(sig)}”, "
                       "which isn't one of its known keys. It was not passed to your system.",
                       "dialog-warning")
            return
        action = C.resolve(self.cfg, control["id"], self.layer)
        if action.get("type") == "passthrough" and phys_code is not None:
            try:
                codes = [keys.code_of(n) for n in control["signature"].split("+")]
            except ValueError as ex:
                log.error("passthrough %s failed: %s", control["signature"], ex)
                return
            self.passthrough_held[phys_code] = codes
            for c in codes:
                self._write(c, 1)
            return
        self.run(action, control)

    # ---------- actions ----------
    def run(self, action, control):
        task = asyncio.create_task(self.execute(action, control))
        self.active_tasks.add(task)
        task.add_done_callback(self.active_tasks.discard)

    async def execute(self, action, control):
        try:
            if not isinstance(action, dict):
                raise ValueError("action must be an object")
            if action.get("type") == "sequence":
                steps = action.get("steps", [])
                if steps is None:
                    steps = []
                if not isinstance(steps, list):
                    raise ValueError("sequence steps must be a list")
                for step in steps:
                    if not isinstance(step, dict):
                        raise ValueError("sequence step must be an object")
                    if step.get("type") != "sequence":  # no nesting
                        await self.do(step, control)
            else:
                await self.do(action, control)
        except (ValueError, TypeError, OSError) as ex:
            log.error("action %s failed: %s", action, ex)
            label = control.get("label", control.get("id", "Key")) if isinstance(control, dict) else "Key"
            notify("Macropad action failed", f"{label}: {ex}", "dialog-error")

    async def do(self, action, control):
        t = action.get("type", "none")
        raw_v = action.get("value")
        if t == "wait":
            if isinstance(raw_v, bool):
                raise ValueError("invalid wait duration")
            ms = int(0 if raw_v in (None, "") else raw_v)
            if ms < 0:
                raise ValueError(f"negative wait duration: {ms}")
            await asyncio.sleep(ms / 1000)
            return
        v = "" if raw_v is None else raw_v
        if t in ("shortcut", "text", "command", "app", "open") and not isinstance(v, str):
            raise ValueError(f"{t} value must be a string")
        if t == "passthrough":
            codes = [keys.code_of(n) for n in control["signature"].split("+")]
            await self.play([("combo", codes)])
        elif t == "shortcut":
            await self.play(keys.parse_sequence(v))
        elif t == "text":
            await self.type_text(v)
        elif t == "command":
            _spawn(["sh", "-c", v])
        elif t == "app":
            _spawn(["gtk-launch", v])
        elif t == "open":
            _spawn(["xdg-open", os.path.expanduser(v)])
        elif t == "terminal":
            self.open_terminal(action)
        elif t == "layer":
            if raw_v is None or raw_v == "":
                raise ValueError("missing layer target")
            self.switch_layer(v)

    def open_terminal(self, action):
        raw_dir = action.get("dir")
        if raw_dir is not None and not isinstance(raw_dir, str):
            raise ValueError("terminal dir must be a string")
        folder = os.path.expanduser(raw_dir or "~")
        if not os.path.isdir(folder):
            raise ValueError(f"folder not found: {folder}")
        cmd = action.get("command", "")
        if cmd is None:
            cmd = ""
        if not isinstance(cmd, str):
            raise ValueError("terminal command must be a string")
        argv = build_terminal_argv(
            self.cfg.get("terminal"),
            folder,
            cmd,
            keep_open=bool(action.get("keep_open", True)),
        )
        _spawn(argv)

    def switch_layer(self, v):
        n = len(self.cfg["layers"])
        if isinstance(v, bool):
            raise ValueError(f"unknown layer '{v}'")
        if isinstance(v, int):
            if not (0 <= v < n):
                raise ValueError(f"layer index {v} out of range")
            self.layer = v
        elif v == "next":
            self.layer = (self.layer + 1) % n
        elif v == "prev":
            self.layer = (self.layer - 1) % n
        elif isinstance(v, str):
            idx = C.find_layer_index(self.cfg, v)
            if idx is None:
                raise ValueError(f"unknown layer '{v}'")
            self.layer = idx
        else:
            raise ValueError(f"unknown layer '{v}'")
        log.info("layer -> %d", self.layer)
        if self.cfg.get("notify_layer_change", True):
            notify(f"Layer: {self.cfg['layers'][self.layer]['name']}")
        if self.subscribers:
            self.broadcast(self.status())

    def _write(self, code, value):
        if self.ui is None:
            return
        self.ui.write(e.EV_KEY, code, value)
        self.ui.syn()

    async def tap(self, codes):
        pressed = []
        try:
            for c in codes:
                self._write(c, 1)
                pressed.append(c)
                await asyncio.sleep(0.004)
            await asyncio.sleep(0.012)
            while pressed:
                c = pressed.pop()
                self._write(c, 0)
                await asyncio.sleep(0.004)
        finally:
            while pressed:
                c = pressed.pop()
                try:
                    self._write(c, 0)
                except (OSError, ValueError):
                    pass

    async def _play_unlocked(self, steps):
        for kind, arg in steps:
            if kind == "sleep":
                await asyncio.sleep(arg / 1000)
            else:
                await self.tap(arg)

    async def play(self, steps):
        async with self.emit_lock:
            await self._play_unlocked(steps)

    async def type_text(self, text):
        if all(ch in keys.US_CHARS for ch in text):
            steps = []
            for ch in text:
                code, shift = keys.US_CHARS[ch]
                steps.append(("combo", [e.KEY_LEFTSHIFT, code] if shift else [code]))
            await self.play(steps)
        else:
            # Non-ASCII: snapshot clipboard, copy text, paste, then restore previous clipboard.
            async with self.emit_lock:
                prev_clip = None
                try:
                    p_get = await asyncio.create_subprocess_exec(
                        "wl-paste", "--no-newline",
                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    )
                    try:
                        out, _ = await asyncio.wait_for(p_get.communicate(), timeout=1.0)
                        if p_get.returncode == 0:
                            prev_clip = out
                    except asyncio.TimeoutError:
                        p_get.kill()
                        await p_get.wait()
                except OSError:
                    pass

                proc = await asyncio.create_subprocess_exec(
                    "wl-copy", stdin=subprocess.PIPE, stderr=subprocess.PIPE
                )
                try:
                    _, err = await asyncio.wait_for(proc.communicate(text.encode()), timeout=1.0)
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()
                    raise OSError("wl-copy timed out") from None
                if proc.returncode != 0:
                    raise OSError(f"wl-copy failed: {err.decode(errors='replace').strip() or proc.returncode}")
                await asyncio.sleep(0.15)
                await self._play_unlocked([("combo", [e.KEY_LEFTCTRL, e.KEY_V])])
                if prev_clip is not None:
                    await asyncio.sleep(0.2)
                    try:
                        p_set = await asyncio.create_subprocess_exec(
                            "wl-copy", stdin=subprocess.PIPE, stderr=subprocess.DEVNULL
                        )
                        try:
                            await asyncio.wait_for(p_set.communicate(prev_clip), timeout=1.0)
                        except asyncio.TimeoutError:
                            p_set.kill()
                            await p_set.wait()
                    except OSError:
                        pass

    # ---------- IPC ----------
    def status(self):
        return {"event": "status", "connected": bool(self.devices), "layer": self.layer,
                "layer_name": self.cfg["layers"][self.layer]["name"]}

    def broadcast(self, msg):
        if not self.subscribers:
            return
        data = (json.dumps(msg) + "\n").encode()
        for w in list(self.subscribers):
            if w.is_closing():
                self.subscribers.discard(w)
                continue
            transport = getattr(w, "transport", None)
            if transport is not None and transport.get_write_buffer_size() > _MAX_SUBSCRIBER_BUFFER:
                log.warning("dropping slow IPC subscriber")
                self.subscribers.discard(w)
                w.close()
                continue
            try:
                w.write(data)
            except Exception:
                self.subscribers.discard(w)

    async def handle_client(self, reader, writer):
        self.client_writers.add(writer)

        def send(msg):
            writer.write((json.dumps(msg) + "\n").encode())

        try:
            while True:
                try:
                    line = await reader.readline()
                except (asyncio.LimitOverrunError, ValueError):
                    send({"error": "request too large"})
                    await writer.drain()
                    break
                if not line:
                    break
                try:
                    req = json.loads(line)
                except ValueError:
                    send({"error": "bad json"})
                    await writer.drain()
                    continue
                if not isinstance(req, dict):
                    send({"error": "request must be a JSON object"})
                    await writer.drain()
                    continue
                cmd = req.get("cmd")
                if cmd == "status":
                    send(self.status())
                elif cmd == "reload":
                    self.reload()
                    send({"ok": True})
                elif cmd == "subscribe":
                    self.subscribers.add(writer)
                    send(self.status())
                elif cmd == "learn":
                    timeout = req.get("timeout", 15)
                    if timeout is None or isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
                        send({"error": "invalid timeout"})
                        await writer.drain()
                        continue
                    fut = asyncio.get_running_loop().create_future()
                    self.learners.append(fut)
                    eof = asyncio.create_task(reader.read(1))  # client hung up -> stop learning
                    try:
                        await asyncio.wait({fut, eof}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
                        hung_up = eof.done()
                        if not eof.done():
                            eof.cancel()
                        await asyncio.gather(eof, return_exceptions=True)
                        if fut.done() and not fut.cancelled():
                            send({"signature": fut.result()})
                        else:
                            send({"error": "cancelled" if hung_up or fut.cancelled() else "timeout"})
                            if not fut.done():
                                fut.cancel()
                    finally:
                        if fut in self.learners:
                            self.learners.remove(fut)
                    await writer.drain()
                    break  # learn is one-shot: the pending read above owns the stream
                elif cmd == "cancel_learn":
                    for fut in list(self.learners):
                        if not fut.done():
                            fut.cancel()
                    self.learners.clear()
                    send({"ok": True})
                elif cmd == "run":
                    cid = req.get("control")
                    if not isinstance(cid, str):
                        send({"error": "missing or invalid control"})
                    else:
                        control = next((c for c in self.cfg["controls"] if c["id"] == cid), None)
                        if not control:
                            send({"ok": False})
                        else:
                            raw_action = req.get("action")
                            if raw_action is not None and not isinstance(raw_action, dict):
                                send({"error": "invalid action"})
                            else:
                                layer_ref = req.get("layer", self.layer)
                                if layer_ref is None or isinstance(layer_ref, bool):
                                    send({"error": "invalid layer"})
                                else:
                                    if isinstance(layer_ref, int):
                                        layer_idx = layer_ref
                                    elif isinstance(layer_ref, str):
                                        layer_idx = C.find_layer_index(self.cfg, layer_ref)
                                    else:
                                        layer_idx = None
                                    if layer_idx is None:
                                        send({"error": f"unknown layer '{layer_ref}'"})
                                    else:
                                        action = (raw_action if raw_action is not None
                                                  else C.resolve(self.cfg, control["id"], layer_idx))
                                        self.run(action, control)
                                        send({"ok": True})
                elif cmd == "set_layer":
                    if "layer" not in req:
                        send({"error": "missing layer"})
                    else:
                        try:
                            self.switch_layer(req["layer"])
                            send(self.status())
                        except ValueError as ex:
                            send({"error": str(ex)})
                else:
                    send({"error": f"unknown cmd {cmd}"})
                await writer.drain()
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            self.subscribers.discard(writer)
            self.client_writers.discard(writer)
            writer.close()
            try:
                await writer.wait_closed()
            except (OSError, ConnectionError):
                pass

    async def main(self):
        try:
            C.SOCKET_PATH.unlink()
        except FileNotFoundError:
            pass
        C.SOCKET_PATH.parent.mkdir(parents=True, exist_ok=True)
        old_umask = os.umask(0o077)
        try:
            server = await asyncio.start_unix_server(self.handle_client, path=str(C.SOCKET_PATH))
        finally:
            os.umask(old_umask)
        os.chmod(C.SOCKET_PATH, 0o600)
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        loop.add_signal_handler(signal.SIGHUP, self.reload)
        for s in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(s, stop.set)
        await asyncio.sleep(0.5)  # let the compositor pick up the virtual keyboard
        watcher = asyncio.create_task(self.watch_loop())
        log.info("macropad daemon running")
        await stop.wait()
        watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)
        for task in list(self.active_tasks):
            task.cancel()
        if self.active_tasks:
            await asyncio.gather(*list(self.active_tasks), return_exceptions=True)
        for fut in list(self.learners):
            if not fut.done():
                fut.cancel()
        self.learners.clear()
        server.close()
        for w in list(self.client_writers):
            w.close()
        try:
            await asyncio.wait_for(server.wait_closed(), timeout=1.0)
        except asyncio.TimeoutError:
            pass
        self.disconnect()
        if self.ui is not None:
            self.ui.close()
            self.ui = None
        try:
            C.SOCKET_PATH.unlink()
        except FileNotFoundError:
            pass


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(_amain())


async def _amain():
    await Daemon().main()


if __name__ == "__main__":
    main()
