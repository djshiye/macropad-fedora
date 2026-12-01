#!/usr/bin/env python3
"""A stand-in for the macropad daemon's socket, for developing and screenshotting the settings app
without the pad: answers status, subscribe, reload, learn, cancel_learn, run and set_layer.

    XDG_RUNTIME_DIR=/tmp/mp python3 tools/mock_daemon.py [--no-pad] [--press k3 --every 1.5]
"""
import argparse
import asyncio
import contextlib
import json
import os
import signal
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
from macropad import config as C  # noqa: E402


class Mock:
    def __init__(self, pad=True):
        self.pad = pad
        self.layer = 0
        self.subs = set()
        self.learners = []

    def _load_cfg(self):
        try:
            return C.load()
        except (OSError, ValueError):
            return C.default_config()

    def status(self):
        cfg = self._load_cfg()
        self.layer = max(0, min(self.layer, len(cfg["layers"]) - 1))
        return {"event": "status", "connected": self.pad, "layer": self.layer,
                "layer_name": cfg["layers"][self.layer]["name"]}

    def switch_layer(self, v):
        cfg = self._load_cfg()
        n = len(cfg["layers"])
        if v == "next":
            self.layer = (self.layer + 1) % n
        elif v == "prev":
            self.layer = (self.layer - 1) % n
        elif isinstance(v, bool) or v is None:
            raise ValueError(f"unknown layer '{v}'")
        else:
            idx = C.find_layer_index(cfg, v)
            if idx is None:
                raise ValueError(f"unknown layer '{v}'")
            self.layer = idx

    def signature_for(self, control_id):
        cfg = self._load_cfg()
        ctl = next((c for c in cfg["controls"] if c["id"] == control_id), None)
        return ctl["signature"] if ctl else "KP1"

    def emit_press(self, control_id):
        sig = self.signature_for(control_id)
        if self.learners:
            for fut in self.learners:
                if not fut.done():
                    fut.set_result(sig)
            self.learners = []
            return
        self.broadcast({"event": "press", "control": control_id, "signature": sig, "layer": self.layer})

    def broadcast(self, msg):
        data = (json.dumps(msg) + "\n").encode()
        for w in list(self.subs):
            if w.is_closing():
                self.subs.discard(w)
                continue
            try:
                w.write(data)
            except Exception:
                self.subs.discard(w)

    async def client(self, reader, writer):
        def send(m):
            writer.write((json.dumps(m) + "\n").encode())
        try:
            while line := await reader.readline():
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
                if cmd in ("status", "subscribe"):
                    if cmd == "subscribe":
                        self.subs.add(writer)
                    send(self.status())
                elif cmd == "reload":
                    send({"ok": True})
                    self.broadcast(self.status())
                elif cmd == "learn":
                    raw_timeout = req.get("timeout", 15)
                    if isinstance(raw_timeout, bool) or not isinstance(raw_timeout, (int, float)) or raw_timeout <= 0:
                        send({"error": "invalid timeout"})
                        await writer.drain()
                        continue
                    fut = asyncio.get_running_loop().create_future()
                    self.learners.append(fut)
                    eof = asyncio.ensure_future(reader.read(1))
                    try:
                        await asyncio.wait({fut, eof}, timeout=raw_timeout,
                                           return_when=asyncio.FIRST_COMPLETED)
                        hung_up = eof.done()
                        eof.cancel()
                        with contextlib.suppress(asyncio.CancelledError, ConnectionError):
                            await eof
                        if fut.done() and not fut.cancelled():
                            send({"signature": fut.result()})
                        else:
                            send({"error": "cancelled" if hung_up or fut.cancelled() else "timeout"})
                            fut.cancel()
                    finally:
                        if fut in self.learners:
                            self.learners.remove(fut)
                    await writer.drain()
                    break
                elif cmd == "cancel_learn":
                    for f in self.learners:
                        f.cancel()
                    self.learners = []
                    send({"ok": True})
                elif cmd == "run":
                    cfg = self._load_cfg()
                    cid = req.get("control")
                    found = any(c["id"] == cid for c in cfg["controls"])
                    send({"ok": found})
                elif cmd == "set_layer":
                    if "layer" not in req:
                        send({"error": "missing layer"})
                    else:
                        try:
                            self.switch_layer(req["layer"])
                            st = self.status()
                            send(st)
                            self.broadcast(st)
                        except ValueError as ex:
                            send({"error": str(ex)})
                else:
                    send({"error": f"unknown cmd {cmd}"})
                await writer.drain()
        except (ConnectionError, asyncio.CancelledError, asyncio.LimitOverrunError):
            pass
        finally:
            self.subs.discard(writer)
            with contextlib.suppress(Exception):
                writer.close()
                await writer.wait_closed()


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-pad", action="store_true")
    ap.add_argument("--press", help="control id to report as pressed periodically")
    ap.add_argument("--every", type=float, default=1.5)
    a = ap.parse_args()
    m = Mock(pad=not a.no_pad)
    path = str(C.SOCKET_PATH)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.unlink(path)
    server = await asyncio.start_unix_server(m.client, path=path)
    os.chmod(path, 0o600)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop.set)
    print(f"mock daemon on {path}", flush=True)
    try:
        async with server:
            while not stop.is_set():
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=a.every)
                    break
                if a.press:
                    m.emit_press(a.press)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)


if __name__ == "__main__":
    asyncio.run(main())
