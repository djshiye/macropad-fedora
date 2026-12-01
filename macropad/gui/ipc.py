"""Non-blocking client for the daemon's newline-JSON Unix socket ($XDG_RUNTIME_DIR/macropad.sock)."""
from __future__ import annotations

import json

import shiboken6
from typing import Callable, Optional

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalSocket

from .. import config as C

RETRY_MS = 2000


def encode(msg: dict) -> bytes:
    return (json.dumps(msg) + "\n").encode()


class LineBuffer:
    """Splits a byte stream into decoded JSON objects; bad lines are dropped."""

    def __init__(self):
        self._buf = b""

    def feed(self, data: bytes) -> list:
        self._buf += data
        *lines, self._buf = self._buf.split(b"\n")
        out = []
        for line in lines:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if isinstance(msg, dict):
                out.append(msg)
        return out


class Request(QObject):
    """One command on its own connection: callback(reply) once, with None when the daemon is unreachable,
    doesn't answer within the timeout, or the request is cancelled."""

    def __init__(self, path: str, msg: dict, callback: Callable[[Optional[dict]], None], timeout_ms: int,
                 parent=None):
        super().__init__(parent)
        self._cb: Optional[Callable] = callback
        self._done = False
        self._lines = LineBuffer()
        self._msg = msg
        self._sock = QLocalSocket(self)
        self._sock.connected.connect(lambda: self._sock.write(encode(self._msg)))
        self._sock.readyRead.connect(self._on_ready)
        self._sock.errorOccurred.connect(lambda _e: self._finish(None))
        self._sock.disconnected.connect(self._on_disconnected)
        self._timer = QTimer(self, singleShot=True, interval=timeout_ms, timeout=lambda: self._finish(None))
        self._timer.start()
        self._sock.connectToServer(path)

    def _on_ready(self):
        msgs = self._lines.feed(bytes(self._sock.readAll()))
        if msgs:
            self._finish(msgs[0])

    def _on_disconnected(self):
        if shiboken6.isValid(self._sock) and self._sock.bytesAvailable() > 0:
            self._on_ready()
        self._finish(None)

    def cancel(self):
        self._cb = None
        self._finish(None)

    def _finish(self, reply):
        if self._done:
            return
        self._done = True
        cb, self._cb = self._cb, None
        if not shiboken6.isValid(self):
            return
        try:
            self._timer.stop()
            if self._sock.state() != QLocalSocket.LocalSocketState.UnconnectedState:
                self._sock.abort()
            self.deleteLater()
        except RuntimeError:        # already torn down (the app is quitting)
            return
        if cb is not None:
            cb(reply)


class DaemonLink(QObject):
    """The app's view of the daemon: a subscription that reconnects by itself, plus one-shot requests.

    `event` carries every pushed message (status, press). When the connection is lost it carries a
    synthetic {"event": "status", "daemon": False}; a live status always has "daemon": True.
    """

    event = Signal(dict)

    def __init__(self, path: Optional[str] = None, parent=None):
        super().__init__(parent)
        self.path = path or str(C.SOCKET_PATH)
        self._lines = LineBuffer()
        self._up: Optional[bool] = None
        self._losing = False
        self._sock = QLocalSocket(self)
        self._sock.connected.connect(self._on_connected)
        self._sock.readyRead.connect(self._on_ready)
        self._sock.errorOccurred.connect(lambda _e: self._lost())
        self._sock.disconnected.connect(self._lost)
        self._retry = QTimer(self, singleShot=True, interval=RETRY_MS, timeout=self.start)

    def start(self):
        if self._sock.state() == QLocalSocket.LocalSocketState.UnconnectedState:
            self._sock.connectToServer(self.path)

    def reconnect_now(self):
        self._retry.stop()
        self.start()

    def _on_connected(self):
        self._lines = LineBuffer()
        self._sock.write(encode({"cmd": "subscribe"}))

    def _on_ready(self):
        for msg in self._lines.feed(bytes(self._sock.readAll())):
            if msg.get("event") == "status":
                self._up = True
                msg = dict(msg, daemon=True)
            self.event.emit(msg)

    def _lost(self):
        if self._losing or not shiboken6.isValid(self) or not shiboken6.isValid(self._sock):
            return
        self._losing = True
        try:
            if self._sock.state() != QLocalSocket.LocalSocketState.UnconnectedState:
                self._sock.abort()
            was_up = self._up
            self._up = False
            if was_up is not False:
                self.event.emit({"event": "status", "daemon": False})
            if not self._retry.isActive():
                self._retry.start()
        finally:
            self._losing = False

    def request(self, msg: dict, callback: Callable[[Optional[dict]], None] = lambda r: None,
                timeout_ms: int = 3000) -> Request:
        return Request(self.path, msg, callback, timeout_ms, self)
