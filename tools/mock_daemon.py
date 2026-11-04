#!/usr/bin/env python3
"""A stand-in for the macropad daemon's socket, for developing and screenshotting the settings app
without the pad: answers status, subscribe, reload, learn, cancel_learn, run and set_layer.

    XDG_RUNTIME_DIR=/tmp/mp python3 tools/mock_daemon.py [--no-pad] [--press k3 --every 1.5]
"""
import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
from macropad import config as C  # noqa: E402


class Mock:
    def __init__(self, pad=True):
        self.pad = pad
        self.layer = 0
        self.subs = set()
        self.learners = []

    def status(self):
        cfg = C.load()
        self.layer = min(self.layer, len(cfg["layers"]) - 1)
        return {"event": "status", "connected": self.pad, "layer": self.layer,
                "layer_name": cfg["layers"][self.layer]["name"]}

    def broadcast(self, msg):
        for w in list(self.subs):
            try:
                w.write((json.dumps(msg) + "\n").encode())
            except Exception:
                self.subs.discard(w)

    async def client(self, reader, writer):
        def send(m):
            writer.write((json.dumps(m) + "\n").encode())
        try:
            while line := await reader.readline():
                req = json.loads(line)
                cmd = req.get("cmd")
                if cmd in ("status", "subscribe"):
                    if cmd == "subscribe":
                        self.subs.add(writer)
                    send(self.status())
                elif cmd == "reload":
                    send({"ok": True})
                elif cmd == "learn":
                    fut = asyncio.get_running_loop().create_future()
                    self.learners.append(fut)
                    try:
                        sig = await asyncio.wait_for(fut, req.get("timeout", 15))
                        send({"signature": sig})
                    except (asyncio.TimeoutError, asyncio.CancelledError):
                        send({"error": "timeout"})
                    await writer.drain()
                    break
                elif cmd == "cancel_learn":
                    for f in self.learners:
                        f.cancel()
                    self.learners = []
                    send({"ok": True})
                elif cmd == "run":
                    send({"ok": True})
                elif cmd == "set_layer":
                    self.layer = int(req["layer"])
                    send(self.status())
                    self.broadcast(self.status())
                await writer.drain()
        except (ConnectionError, ValueError):
            pass
        finally:
            self.subs.discard(writer)
            writer.close()


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-pad", action="store_true")
    ap.add_argument("--press", help="control id to report as pressed periodically")
    ap.add_argument("--every", type=float, default=1.5)
    a = ap.parse_args()
    m = Mock(pad=not a.no_pad)
    path = str(C.SOCKET_PATH)
    if os.path.exists(path):
        os.unlink(path)
    server = await asyncio.start_unix_server(m.client, path=path)
    print(f"mock daemon on {path}", flush=True)
    async with server:
        while True:
            await asyncio.sleep(a.every)
            if a.press:
                m.broadcast({"event": "press", "control": a.press, "signature": "KP1", "layer": m.layer})


if __name__ == "__main__":
    asyncio.run(main())
