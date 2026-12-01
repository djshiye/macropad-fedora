"""The settings app's Qt backend: Controller editing rules, the daemon link over a real Unix socket,
and the appearance helpers. Skipped when PySide6 is not installed."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from macropad import board
from macropad import config as C

try:
    from PySide6.QtCore import QCoreApplication, QObject, QUrl, Signal
    from macropad.gui import app as gui_app, appearance, backend, ipc
    HAVE_QT = True
except ImportError:      # system python without PySide6
    HAVE_QT = False


def spin(until=lambda: False, ms=2000):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end and not until():
        QCoreApplication.processEvents()
        time.sleep(0.005)
    return until()


if HAVE_QT:
    class FakeLink(QObject):
        """Stands in for DaemonLink: records requests and answers them from `replies`."""
        event = Signal(dict)

        def __init__(self):
            super().__init__()
            self.sent = []
            self.replies = {}
            self.pending = []          # (msg, callback) for commands without a canned reply

        def start(self):
            pass

        def reconnect_now(self):
            pass

        def request(self, msg, callback=lambda r: None, timeout_ms=3000):
            self.sent.append(msg)
            if msg["cmd"] in self.replies:
                callback(self.replies[msg["cmd"]])
            else:
                self.pending.append((msg, callback))

        def answer(self, cmd, reply):
            for i, (msg, cb) in enumerate(self.pending):
                if msg["cmd"] == cmd:
                    del self.pending[i]
                    cb(reply)
                    return
            raise AssertionError(f"no pending {cmd}")

    class FakeBoard:
        """board.Board stand-in with a keymap in memory."""
        keymap_data = None
        factory_data = None
        fail = None

        def __enter__(self):
            if FakeBoard.fail:
                raise board.BoardError(FakeBoard.fail)
            return self

        def __exit__(self, *a):
            pass

        def keymap(self):
            return dict(FakeBoard.keymap_data)

        def factory(self):
            return dict(FakeBoard.factory_data)

        def write_key(self, idx, entry):
            FakeBoard.keymap_data[idx] = bytes(entry)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.saved = []
        self.link = FakeLink()
        self.link.replies = {"reload": {"ok": True}, "run": {"ok": True}, "cancel_learn": {"ok": True}}
        km = {i: bytes([0x30, 0xE2, 0, 0]) for i in board.BOARD_INDICES}
        for n, i in enumerate(board.BOARD_INDICES[:6]):
            km[i] = board.encode(f"kp{n + 1}")
        FakeBoard.keymap_data, FakeBoard.factory_data, FakeBoard.fail = dict(km), dict(km), None
        self.c = backend.Controller(self.link, load=C.default_config, save=lambda cfg: self.saved.append(json.dumps(cfg)),
                                    app_dirs=[], board_factory=FakeBoard)
        self.toasts = []
        self.c.toast.connect(self.toasts.append)

    def tearDown(self):
        self.c.deleteLater()
        spin(ms=10)

    def test_initial_editor(self):
        e = self.c.editor
        self.assertEqual(e["id"], "k1")
        self.assertEqual(e["type"], "shortcut")
        self.assertEqual(e["action"]["value"], "ctrl+c")
        self.assertTrue(e["canChain"])
        self.assertNotIn("inherit", [t["id"] for t in e["types"]])
        self.assertEqual(len(self.c.pad), 9)

    def test_typing_bumps_revision_without_rebuilding_the_editor(self):
        rebuilt = []
        self.c.editorChanged.connect(lambda: rebuilt.append(1))
        rev = self.c.revision
        self.c.setField("value", "ctrl+shift+c")
        self.assertEqual(rebuilt, [])
        self.assertGreater(self.c.revision, rev)
        self.assertEqual(self.c.cfg["layers"][0]["bindings"]["k1"]["value"], "ctrl+shift+c")
        self.assertEqual(self.c.pad[0]["summary"], "Copy")   # named
        self.c.setField("name", "")
        self.assertNotIn("name", self.c.cfg["layers"][0]["bindings"]["k1"])
        self.assertEqual(self.c.pad[0]["summary"], "Ctrl+Shift+C")

    def test_saves_are_debounced_and_followed_by_a_reload(self):
        for v in ("a", "ab", "abc"):
            self.c.setField("value", v)
        self.assertEqual(self.saved, [])
        self.assertTrue(spin(lambda: self.saved, 2000))
        spin(ms=450)
        self.assertEqual(len(self.saved), 1)
        self.assertEqual(json.loads(self.saved[0])["layers"][0]["bindings"]["k1"]["value"], "abc")
        self.assertIn({"cmd": "reload"}, self.link.sent)

    def test_flush_saves_now(self):
        self.c.setLabel("Copy key")
        self.c.flush()
        self.assertEqual(json.loads(self.saved[-1])["controls"][0]["label"], "Copy key")

    def test_type_changes(self):
        self.c.setType("command")
        self.assertEqual(self.c.editor["type"], "command")
        self.assertEqual(self.c.cfg["layers"][0]["bindings"]["k1"], {"type": "command", "value": "", "name": "Copy"})
        self.c.setType("inherit")          # not offered on the base layer
        self.assertEqual(self.c.editor["type"], "command")
        self.c.selectLayer(1)
        self.c.setType("inherit")
        self.assertNotIn("k1", self.c.cfg["layers"][1]["bindings"])
        self.assertTrue(self.c.editor["inherit"]["show"])
        self.assertIn("Base", self.c.editor["inherit"]["title"])

    def test_chain_editing(self):
        self.c.addStep("wait")             # turns the shortcut into a chain, keeping it as step 1
        b = self.c.cfg["layers"][0]["bindings"]["k1"]
        self.assertEqual(b["type"], "sequence")
        self.assertEqual([s["type"] for s in b["steps"]], ["shortcut", "wait"])
        self.assertEqual(self.c.editor["openStep"], 1)
        self.c.addStep("text")
        self.c.setStepField(2, "value", "hi")
        self.assertEqual(self.c.stepSummary(2), "“hi”")
        self.c.moveStep(2, -1)
        self.assertEqual([s["type"] for s in b["steps"]], ["shortcut", "text", "wait"])
        self.c.moveStep(0, -1)             # out of range: ignored
        self.c.removeStep(0)
        self.assertEqual([s["type"] for s in b["steps"]], ["text", "wait"])
        self.assertEqual(self.c.pad[0]["summary"], "Copy")
        self.c.addStep("bogus")
        self.assertEqual(len(b["steps"]), 2)

    def test_layers(self):
        self.c.addLayer("  Media ")
        self.assertEqual(self.c.layers[-1]["name"], "Media")
        self.assertEqual(self.c.layerIndex, 2)
        self.c.renameLayer("Music")
        self.assertEqual(self.c.cfg["layers"][2]["name"], "Music")
        self.c.selectLayer(0)
        self.c.deleteLayer()
        self.assertEqual(self.toasts, ["The base layer can't be deleted"])
        self.c.selectLayer(2)
        self.c.deleteLayer()
        self.assertEqual(len(self.c.cfg["layers"]), 2)
        self.assertEqual(self.c.layerIndex, 1)
        self.assertEqual(self.c.suggestLayerName(), "Layer 3")

    def test_a_layer_target_that_was_deleted_falls_back_to_next(self):
        self.c.addLayer("Extra")
        extra_id = self.c.cfg["layers"][2]["id"]
        self.c.selectLayer(0)
        self.c.setType("layer")
        self.c.setField("value", extra_id)
        self.c.selectLayer(2)
        self.c.deleteLayer()
        self.c.selectLayer(0)
        self.assertEqual(self.c.cfg["layers"][0]["bindings"]["k1"]["value"], "next")

    def test_daemon_status_and_presses(self):
        self.assertEqual(self.c.statusText, "Connecting…")
        self.assertTrue(self.c.daemonRunning)          # no banner before the first answer
        self.link.event.emit({"event": "status", "daemon": True, "connected": True, "layer": 1})
        self.assertEqual(self.c.statusText, "Pad connected · Windows")
        self.assertEqual(self.c.layerIndex, 1)         # the editor follows the active layer
        self.assertTrue(self.c.layers[1]["active"])
        flashes = []
        self.c.flash.connect(flashes.append)
        self.link.event.emit({"event": "press", "control": "k3"})
        self.assertEqual(flashes, ["k3"])
        self.link.event.emit({"event": "status", "daemon": False})
        self.assertFalse(self.c.daemonRunning)
        self.assertEqual(self.c.statusText, "Service not running")
        self.assertFalse(self.c.layers[1]["active"])

    def test_make_active_and_test(self):
        self.c.selectLayer(1)
        self.c.makeActive()
        self.assertEqual(self.link.pending[-1][0], {"cmd": "set_layer", "layer": 1})
        self.c.selectControl("k4")
        self.c.selectLayer(0)
        self.c.test()                       # an app launch runs right away
        self.assertEqual(self.link.sent[-1]["cmd"], "run")
        self.assertEqual(self.link.sent[-1]["control"], "k4")
        self.c.selectControl("k1")
        self.c.test()                       # a shortcut waits 2 s for you to focus the target
        self.assertIn("Running in 2 seconds — focus the target window", self.toasts)

    def test_relearn_swaps_a_clash(self):
        self.c.selectControl("k2")
        self.c.relearn()
        self.link.answer("learn", {"signature": "KP1"})
        sig = {x["id"]: x["signature"] for x in self.c.cfg["controls"]}
        self.assertEqual((sig["k1"], sig["k2"]), ("KP2", "KP1"))
        self.assertIn("Swapped signals with Key 1", self.toasts)
        self.c.relearn()
        self.link.answer("learn", None)
        self.assertIn("Service not running", self.toasts)

    def test_identify_wizard(self):
        self.c.startIdentify()
        self.assertTrue(self.c.identify["active"])
        self.link.answer("learn", {"error": "timeout"})      # keeps listening
        self.link.answer("learn", {"signature": "KP9"})
        self.assertEqual(self.c.identify["step"], 1)
        self.link.answer("learn", {"signature": "KP9"})      # duplicate
        self.assertIn("already used", self.c.identify["note"])
        self.c.skipIdentify()                                # cancel_learn answered at once, then advance
        self.assertEqual(self.c.identify["step"], 2)
        self.link.answer("learn", {"error": "cancelled"})    # the cancelled listen ends; ignored
        self.assertEqual(self.c.identify["step"], 2)
        for s in ["KP3", "KP4", "KP5", "KP6", "VOLUMEDOWN", "VOLUMEUP"]:
            self.link.answer("learn", {"signature": s})
        self.assertEqual(self.c.identify["step"], 8)
        self.link.answer("learn", {"signature": "MUTE"})
        self.assertFalse(self.c.identify["active"])
        self.assertEqual(self.c.cfg["controls"][0]["signature"], "KP9")
        self.assertIn("Keys identified. The on-screen keys now match the pad", self.toasts)

    def test_identify_cancel_stops_learning(self):
        self.c.startIdentify()
        self.c.cancelIdentify()
        self.assertFalse(self.c.identify["active"])
        self.assertEqual(self.link.sent[-1], {"cmd": "cancel_learn"})
        self.link.answer("learn", {"signature": "KP1"})      # a late answer changes nothing
        self.assertEqual(self.c.cfg["controls"][0]["signature"], "KP1")

    def test_pad_hardware_probe_and_store(self):
        self.c.hardwareOpen = True
        self.assertTrue(spin(lambda: self.c.hardware.get("state") == "ok"))
        self.assertEqual(self.c.hardware["stored"], "Num 1")
        self.assertTrue(self.c.storeState()["ok"])
        self.c.setField("value", "ctrl+shift+t")
        self.c.boardWrite(False)
        self.assertTrue(spin(lambda: any("Stored on the pad" in t for t in self.toasts)))
        self.assertEqual(FakeBoard.keymap_data[0], board.encode("ctrl+shift+t"))
        k1 = self.c.cfg["controls"][0]
        self.assertEqual(k1["signature"], "LEFTCTRL+LEFTSHIFT+T")
        self.assertEqual(self.c.cfg["layers"][0]["bindings"]["k1"]["type"], "passthrough")
        self.assertTrue(spin(lambda: "changed; factory default is Num 1" in self.c.hardware.get("stored", "")))
        self.c.boardWrite(True)             # back to the factory default
        self.assertTrue(spin(lambda: FakeBoard.keymap_data[0] == board.encode("kp1")))

    def test_store_refuses_a_clash(self):
        self.c.hardwareOpen = True
        self.assertTrue(spin(lambda: self.c.hardware.get("state") == "ok"))
        self.c.setField("value", "kp2")
        self.c.boardWrite(False)
        self.assertTrue(spin(lambda: any(t.startswith("Not written: Key 2 already sends") for t in self.toasts)))
        self.assertEqual(FakeBoard.keymap_data[0], board.encode("kp1"))

    def test_unreachable_pad(self):
        FakeBoard.fail = "pad not found"
        self.c.hardwareOpen = True
        self.assertTrue(spin(lambda: self.c.hardware.get("state") == "unreachable"))
        self.assertEqual(self.c.hardware["message"], "Pad not found")

    def test_live_editor_current_and_step_action(self):
        rebuilt = []
        self.c.editorChanged.connect(lambda: rebuilt.append(1))
        self.c.selectControl("k4")
        rebuilt.clear()
        self.c.setField("value", "org.mozilla.firefox")
        self.assertEqual(rebuilt, [])
        self.assertEqual(self.c.editor["action"]["value"], "org.mozilla.firefox")
        self.assertEqual(self.c.currentAction(self.c.revision)["value"], "org.mozilla.firefox")
        self.assertTrue(self.c.validateShortcut("ctrl+c")["ok"])
        self.assertTrue(self.c.validateShortcut("ctrl+c", self.c.revision)["ok"])

        self.c.addStep("wait")
        rebuilt.clear()
        self.c.setStepField(1, "value", 1200)
        self.assertEqual(rebuilt, [])
        self.assertEqual(self.c.editor["steps"][1]["action"]["value"], 1200)
        self.assertEqual(self.c.stepAction(1, self.c.revision)["value"], 1200)
        self.assertEqual(self.c.stepAction(99, self.c.revision), {})

    def test_delete_layer_cleans_all_bindings_and_steps(self):
        self.c.addLayer("Extra")
        extra_id = self.c.cfg["layers"][2]["id"]
        self.c.selectLayer(0)
        self.c.selectControl("k2")
        self.c.setType("layer")
        self.c.setField("value", extra_id)
        self.c.selectControl("k3")
        self.c.addStep("layer")
        self.c.setStepField(1, "value", extra_id)
        self.c.selectControl("k1")
        self.c.selectLayer(2)
        self.c.deleteLayer()
        self.assertEqual(self.c.cfg["layers"][0]["bindings"]["k2"]["value"], "next")
        self.assertEqual(self.c.cfg["layers"][0]["bindings"]["k3"]["steps"][1]["value"], "next")

    def test_make_active_flushes_pending_save(self):
        self.c.addLayer("Temp")
        self.c.makeActive()
        self.assertEqual(len(self.saved), 1)
        cmds = [m["cmd"] for m in self.link.sent]
        self.assertEqual(cmds[-2:], ["reload", "set_layer"])

    def test_layer_pinned_before_initial_status_and_invalid_layer_ignored(self):
        self.c.selectLayer(1)
        self.link.event.emit({"event": "status", "daemon": True, "connected": True, "layer": 0})
        self.assertEqual(self.c.layerIndex, 1)
        self.assertEqual(self.c.activeLayer, 0)
        # Out-of-range, negative, and boolean layers must not crash or corrupt state.
        self.link.event.emit({"event": "status", "daemon": True, "connected": True, "layer": 99})
        self.link.event.emit({"event": "status", "daemon": True, "connected": True, "layer": -1})
        self.link.event.emit({"event": "status", "daemon": True, "connected": True, "layer": True})
        self.assertEqual(self.c.activeLayer, 0)

        layer_sigs, status_sigs = [], []
        self.c.layersChanged.connect(lambda: layer_sigs.append(1))
        self.c.statusChanged.connect(lambda: status_sigs.append(1))
        self.link.event.emit({"event": "status", "daemon": False})
        self.assertEqual((len(layer_sigs), len(status_sigs)), (1, 1))
        # Repeated offline events do not re-emit when nothing changed.
        self.link.event.emit({"event": "status", "daemon": False})
        self.assertEqual((len(layer_sigs), len(status_sigs)), (1, 1))

    def test_unknown_inherited_action_type_does_not_crash_rebuild(self):
        self.c.cfg["layers"][0]["bindings"]["k6"] = {"type": "future_type", "value": "x"}
        self.c.selectLayer(1)
        self.c.selectControl("k6")
        self.assertTrue(self.c.editor["inherit"]["show"])
        self.assertIn("future_type", self.c.editor["inherit"]["subtitle"])

    def test_relearn_and_identify_mutual_exclusion_and_skip_error(self):
        self.c.relearn()
        self.c.startIdentify()
        self.assertIn({"cmd": "cancel_learn"}, self.link.sent)
        self.link.answer("learn", {"error": "cancelled"})  # relearn's cancelled reply ignored cleanly
        self.assertNotIn("No key detected", self.toasts)
        # relearn cannot start while wizard is active
        pending_before = len(self.link.pending)
        self.c.relearn()
        self.assertEqual(len(self.link.pending), pending_before)

        # skipIdentify handles cancel_learn failure (r is None) without advancing
        self.link.replies.pop("cancel_learn", None)
        self.c.skipIdentify()
        self.link.answer("cancel_learn", None)
        self.assertEqual(self.c.identify["step"], 0)
        self.assertIn("isn't responding", self.c.identify["note"])

    def test_board_concurrency_serialized_and_load_error_not_overwritten(self):
        active_now = [0]
        max_active = [0]

        class SlowBoard(FakeBoard):
            def __enter__(self):
                active_now[0] += 1
                max_active[0] = max(max_active[0], active_now[0])
                time.sleep(0.03)
                return self

            def __exit__(self, *a):
                active_now[0] -= 1

        saved_err = []
        c = backend.Controller(
            self.link,
            load=lambda: (_ for _ in ()).throw(ValueError("bad json")),
            save=lambda cfg: saved_err.append(cfg),
            app_dirs=[],
            board_factory=SlowBoard,
        )
        try:
            c.cfg["controls"][0]["signature"] = "KP1"
            c.hardwareOpen = True
            self.assertTrue(spin(lambda: c.hardware.get("state") == "ok"))
            # Should NOT schedule save for board_index when _load_error was set.
            spin(ms=450)
            self.assertEqual(saved_err, [])
            # Concurrent write + probe must serialize (never overlap in SlowBoard).
            c.setField("value", "ctrl+shift+y")
            c.boardWrite(False)
            c.selectControl("k2")
            self.assertTrue(spin(lambda: not c._writing and c.hardware.get("state") == "ok"))
            self.assertEqual(max_active[0], 1)
        finally:
            c.deleteLater()
            spin(ms=10)

    def test_local_path_and_save_error_and_apps_cache(self):
        self.assertEqual(self.c.localPath(QUrl("")), "")
        self.assertEqual(self.c.localPath(QUrl("https://example.com")), "https://example.com")
        self.assertEqual(self.c.localPath(QUrl.fromLocalFile("/tmp/a b")), "/tmp/a b")
        self.assertEqual(self.c.localPath("/tmp/plain"), "/tmp/plain")

        def fail_save(_cfg):
            raise OSError(13, "Permission denied")

        self.c._save_fn = fail_save
        sent_before = len(self.link.sent)
        self.c.save_now()
        self.assertTrue(any("Couldn’t save" in t for t in self.toasts))
        self.assertEqual(len(self.link.sent), sent_before)

        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "demo.desktop"), "w") as f:
                f.write("[Desktop Entry]\nType=Application\nName=DemoApp\nIcon=/nonexistent/icon.png\n")
            c = backend.Controller(self.link, load=C.default_config, save=lambda _c: None,
                                   app_dirs=[d], board_factory=FakeBoard)
            try:
                res = c.searchApps("demo")
                self.assertEqual(res, [{"id": "demo", "name": "DemoApp", "icon": ""}])
                self.assertEqual(c.appName("demo"), "DemoApp")
                self.assertEqual(c.appIcon("demo"), "")
                self.assertFalse(c.hasIcon("/nonexistent/icon.png"))
                self.assertIn("/nonexistent/icon.png", c._icon_cache)
            finally:
                c.deleteLater()
                spin(ms=10)

    def test_start_service_error_cleans_up_qprocess(self):
        with mock.patch.object(backend, "QProcess") as MockProc:
            proc = mock.MagicMock()
            MockProc.return_value = proc
            self.c.startService()
            self.c.startService()  # second click ignored while active
            MockProc.assert_called_once()
            err_cb = proc.errorOccurred.connect.call_args[0][0]
            err_cb(0)
            proc.deleteLater.assert_called_once()
            self.assertIsNone(self.c._service_proc)
            self.assertTrue(any("systemctl is missing" in t for t in self.toasts))


class FakeDaemon:
    """A minimal daemon socket: status/subscribe answer a status line, learn never answers."""

    def __init__(self, path):
        self.path = path
        self.srv = socket.socket(socket.AF_UNIX)
        self.srv.bind(path)
        self.srv.listen()
        self.conns = []
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            self.conns.append(c)
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c):
        try:
            for line in c.makefile():
                cmd = json.loads(line)["cmd"]
                if cmd in ("status", "subscribe"):
                    c.sendall(b'{"event": "status", "connected": true, "layer": 0}\n')
                elif cmd == "reload":
                    c.sendall(b'{"ok": true}\n')
        except (OSError, ValueError):
            pass

    def close(self):
        self.srv.close()
        for c in self.conns:
            try:
                c.shutdown(socket.SHUT_RDWR)
                c.close()
            except OSError:
                pass
        os.unlink(self.path)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class DaemonLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "macropad.sock")

    def tearDown(self):
        self.dir.cleanup()

    def test_line_buffer(self):
        lb = ipc.LineBuffer()
        self.assertEqual(lb.feed(b'{"a": 1}\n{"b"'), [{"a": 1}])
        self.assertEqual(lb.feed(b': 2}\nnot json\n[1]\n\xff\xfe\n'), [{"b": 2}])

    def test_lost_dedup_and_offline_suppression(self):
        events = []
        link = ipc.DaemonLink(self.path)
        link._retry.setInterval(40)
        link.event.connect(events.append)
        link.start()
        spin(ms=150)
        # Only one initial offline event, not repeated on every retry tick.
        self.assertEqual(events, [{"event": "status", "daemon": False}])
        d = FakeDaemon(self.path)
        try:
            link.reconnect_now()
            self.assertTrue(spin(lambda: events[-1].get("daemon") is True))
        finally:
            d.close()
        self.assertTrue(spin(lambda: events[-1].get("daemon") is False))
        count_at_drop = len(events)
        spin(ms=120)
        self.assertEqual(len(events), count_at_drop)

    def test_subscribe_reconnect_and_requests(self):
        events = []
        link = ipc.DaemonLink(self.path)
        link.event.connect(events.append)
        link.start()
        self.assertTrue(spin(lambda: events and events[-1].get("daemon") is False))      # nobody there yet

        d = FakeDaemon(self.path)
        try:
            link.reconnect_now()
            self.assertTrue(spin(lambda: events[-1].get("daemon") is True))
            self.assertEqual(events[-1]["layer"], 0)
            replies = []
            link.request({"cmd": "reload"}, replies.append)
            self.assertTrue(spin(lambda: replies == [{"ok": True}]))
            link.request({"cmd": "learn"}, replies.append, timeout_ms=150)        # never answered
            self.assertTrue(spin(lambda: len(replies) == 2))
            self.assertIsNone(replies[1])
        finally:
            d.close()
        self.assertTrue(spin(lambda: events[-1].get("daemon") is False))
        replies = []
        link.request({"cmd": "status"}, replies.append)
        self.assertTrue(spin(lambda: replies == [None]))

    def test_a_cancelled_request_never_calls_back(self):
        d = FakeDaemon(self.path)
        try:
            replies = []
            r = ipc.DaemonLink(self.path).request({"cmd": "learn"}, replies.append, timeout_ms=100)
            r.cancel()
            spin(ms=300)
            self.assertEqual(replies, [])
        finally:
            d.close()


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class AppearanceTests(unittest.TestCase):
    def test_button_layout(self):
        self.assertEqual(appearance.parse_layout("appmenu:close"), ([], ["close"]))
        self.assertEqual(appearance.parse_layout("close,minimize:appmenu"), (["close", "minimize"], []))
        self.assertEqual(appearance.parse_layout("icon:minimize,spacer,maximize,close"),
                         ([], ["minimize", "maximize", "close"]))
        self.assertEqual(appearance.parse_layout(None), ([], ["close"]))

    def test_accent_and_scheme(self):
        self.assertEqual(appearance.accent_hex("purple"), "#9141ac")
        self.assertEqual(appearance.accent_hex("nonsense"), "#3584e4")
        self.assertEqual(appearance.accent_hex(None), "#3584e4")
        self.assertTrue(appearance.is_dark("prefer-dark"))
        self.assertFalse(appearance.is_dark("default"))
        self.assertIsNone(appearance.is_dark(None))
        self.assertEqual(appearance.unquote("'prefer-dark'\n"), "prefer-dark")

    def test_liquid_glass_tokens_and_revision_and_watch(self):
        app = QCoreApplication.instance() or QCoreApplication([])
        with tempfile.TemporaryDirectory() as base:
            d = os.path.join(base, "liquid-glass")
            lg = appearance.LiquidGlass(d)
            self.assertFalse(lg.active)
            self.assertEqual(lg.revision, 0)
            self.assertEqual(lg.color(True, "surface", "#123456"), "#123456")
            lg.watch()
            self.assertIn(base, lg._watcher.directories())
            os.makedirs(d)
            with open(os.path.join(d, "tokens-dark.json"), "w") as f:
                json.dump({"version": 1, "card": "#11223380", "fg": "#eeeeee", "radius": 18, "accent": "bad"}, f)
            lg.reload()
            self.assertTrue(lg.active)
            self.assertEqual(lg.revision, 1)
            self.assertNotIn(base, lg._watcher.directories())
            self.assertIn(d, lg._watcher.directories())
            self.assertEqual(lg.color(True, "surface", "#000000"), "#80112233")     # #RRGGBBAA -> #AARRGGBB
            self.assertEqual(lg.color(True, "text", "#000000"), "#eeeeee")
            self.assertEqual(lg.color(True, "accent", "#3584e4"), "#3584e4")        # malformed token ignored
            self.assertEqual(lg.color(False, "surface", "#ffffff"), "#ffffff")      # no light tokens
            self.assertEqual(lg.number(True, "radius", 20), 18)
            # Updating tokens while already active increments revision.
            with open(os.path.join(d, "tokens-dark.json"), "w") as f:
                json.dump({"version": 1, "card": "#223344", "radius": True}, f)
            lg.reload()
            self.assertEqual(lg.revision, 2)
            self.assertEqual(lg.number(True, "radius", 20), 20)                     # bool rejected
            with open(os.path.join(d, "tokens-light.json"), "w") as f:
                json.dump({"version": 2, "card": "#ffffff"}, f)                     # unknown version
            lg.reload()
            self.assertEqual(lg.revision, 2)
            self.assertEqual(lg.color(False, "surface", "#fafafa"), "#fafafa")
        del app

    def test_appearance_override_and_monitor_diff(self):
        app = QCoreApplication.instance() or QCoreApplication([])
        with mock.patch.object(appearance, "gsettings_list", return_value={
            "color-scheme": "prefer-dark", "accent-color": "teal", "enable-animations": "true",
            "icon-theme": "Adwaita",
        }), mock.patch.object(appearance, "gsettings_get", return_value="close,minimize:"):
            ap = appearance.Appearance(theme_override="light")
            self.assertFalse(ap.dark)
            self.assertEqual(ap.accent, "#2190a4")
            self.assertEqual(ap.buttonsLeft, ["close", "minimize"])
            changes = []
            ap.changed.connect(lambda: changes.append(1))
            # Unrelated key or overridden color-scheme does not emit changed.
            ap._handle_monitor_lines(appearance.INTERFACE, ["clock-show-seconds: true", "color-scheme: 'prefer-dark'"])
            self.assertEqual(changes, [])
            self.assertFalse(ap.dark)
            # Relevant key emits once and updates property.
            ap._handle_monitor_lines(appearance.INTERFACE, ["accent-color: 'purple'"])
            self.assertEqual(changes, [1])
            self.assertEqual(ap.accent, "#9141ac")
            # Same value again does not emit.
            ap._handle_monitor_lines(appearance.INTERFACE, ["accent-color: 'purple'"])
            self.assertEqual(changes, [1])
        del app


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class AppTests(unittest.TestCase):
    def test_parse_args_and_digest(self):
        a = gui_app.parse_args(["--layer", "1", "--select", "k3", "--selftest"])
        self.assertEqual(a.layer, 1)
        self.assertEqual(a.select, "k3")
        self.assertTrue(a.selftest)
        self.assertEqual(len(gui_app.qml_digest()), 12)

    def test_missing_icon_fallback_is_transparent(self):
        code = (
            "from PySide6.QtCore import QSize\n"
            "from PySide6.QtGui import QGuiApplication\n"
            "from macropad.gui.app import make_icon_provider\n"
            "app = QGuiApplication([])\n"
            "p = make_icon_provider()\n"
            "sz = QSize()\n"
            "pm = p.requestPixmap('/nonexistent/missing-icon.png', sz, QSize(16, 16))\n"
            "assert pm.toImage().pixelColor(0, 0).alpha() == 0\n"
        )
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
        r = subprocess.run([sys.executable, "-B", "-c", code], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
