"""Unit tests for keys, board encoding/IO, config migration/persistence, and daemon logic."""
import asyncio
import importlib.util
import json
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from evdev import ecodes as e

from macropad import board, config, daemon, keys

_DUMP_PATH = Path(__file__).resolve().parent.parent / "audit" / "board_dump.py"
_DUMP_SPEC = importlib.util.spec_from_file_location("macropad_audit_board_dump", _DUMP_PATH)
board_dump = importlib.util.module_from_spec(_DUMP_SPEC)
_DUMP_SPEC.loader.exec_module(board_dump)


class TestKeys(unittest.TestCase):
    def test_aliases_and_codes(self):
        self.assertEqual(keys.code_of("ctrl"), e.KEY_LEFTCTRL)
        self.assertEqual(keys.code_of("super"), e.KEY_LEFTMETA)
        self.assertEqual(keys.code_of("print"), e.KEY_SYSRQ)
        self.assertEqual(keys.code_of("playpause"), e.KEY_PLAYPAUSE)
        self.assertEqual(keys.code_of("esc"), e.KEY_ESC)
        with self.assertRaises(ValueError):
            keys.code_of("not_a_real_key")
        for pseudo in ("reserved", "max", "cnt"):
            with self.assertRaises(ValueError):
                keys.code_of(pseudo)

    def test_is_valid_code(self):
        self.assertTrue(keys.is_valid_code(e.KEY_A))
        self.assertTrue(keys.is_valid_code(e.KEY_ESC))
        self.assertFalse(keys.is_valid_code(99999))
        self.assertFalse(keys.is_valid_code(0))
        self.assertFalse(keys.is_valid_code(e.KEY_MAX))
        self.assertFalse(keys.is_valid_code(e.KEY_CNT))

    def test_parse_sequence_and_validate(self):
        seq = keys.parse_sequence("ctrl+a ctrl+c sleep:150 alt+tab ctrl+v")
        self.assertEqual(seq[0], ("combo", [e.KEY_LEFTCTRL, e.KEY_A]))
        self.assertEqual(seq[2], ("sleep", 150))
        self.assertEqual(seq[3], ("combo", [e.KEY_LEFTALT, e.KEY_TAB]))

        preview, err = keys.validate_sequence("ctrl+shift+t sleep:100")
        self.assertIsNone(err)
        self.assertIn("Ctrl+Shift+T", preview)
        self.assertIn("100ms", preview)

        preview, err = keys.validate_sequence("crtl+c")
        self.assertIsNone(preview)
        self.assertIn("unknown key", err)

        preview, err = keys.validate_sequence("sleep:-50")
        self.assertIsNone(preview)
        self.assertIn("negative delay", err)


class TestBoardEncoding(unittest.TestCase):
    def test_keyboard_and_consumer_roundtrip(self):
        entry = board.encode("ctrl+shift+t")
        combo, sig = board.decode(entry)
        self.assertEqual(combo, "ctrl+shift+t")
        self.assertEqual(sig, "LEFTCTRL+LEFTSHIFT+T")

        entry = board.encode("playpause")
        self.assertEqual(entry[0], board.TYPE_CONSUMER)
        self.assertEqual(board.decode(entry), ("playpause", "PLAYPAUSE"))

    def test_duplicate_and_modifier_only_combos(self):
        self.assertEqual(board.encode("ctrl+ctrl+a"), board.encode("ctrl+a"))
        self.assertEqual(board.encode("ctrl+ctrl"), board.encode("ctrl"))
        multi = board.encode("ctrl+shift")
        self.assertEqual(multi, bytes([board.TYPE_KEYBOARD, 0x03, 0, 0]))
        self.assertEqual(board.decode(multi), ("ctrl+shift", None))
        self.assertEqual(board.decode(bytes([board.TYPE_KEYBOARD, 0x01, 0, 0])), ("ctrl", "LEFTCTRL"))
        self.assertEqual(board.decode(bytes([board.TYPE_KEYBOARD, 0x01, 0xE0, 0])), ("leftctrl", "LEFTCTRL"))

    def test_rejects_sequences(self):
        with self.assertRaises(board.BoardError):
            board.encode("ctrl+a ctrl+c")


class TestBoardIO(unittest.TestCase):
    def _make_board(self):
        b = object.__new__(board.Board)
        b.fd = 42
        return b

    def test_close_is_idempotent(self):
        b = self._make_board()
        with mock.patch("os.close") as m_close:
            b.close()
            b.close()
        m_close.assert_called_once_with(42)

    def test_send_rejects_disallowed(self):
        b = self._make_board()
        with self.assertRaises(board.BoardError):
            b._send(0x55)
        with self.assertRaises(board.BoardError):
            b._send()

    def test_request_skips_unsolicited_and_mismatched_frames(self):
        b = self._make_board()
        ack = bytes([0xAA, board.CMD_INFO]) + b"\x00" * 62
        lighting = b"\xaa\xfa" + b"\x00" * 62
        wrong_cmd = bytes([0xAA, board.CMD_SET_KEY]) + b"\x00" * 62
        reads = [BlockingIOError(), lighting, wrong_cmd, ack]
        # _drain sees no readable fd, then _request polls readable fd until ack
        with mock.patch("select.select", side_effect=[([], [], []), ([42], [], []), ([42], [], []), ([42], [], []), ([42], [], [])]), \
             mock.patch("os.write"), \
             mock.patch("os.read", side_effect=reads):
            res = b._request(board.CMD_INFO)
        self.assertEqual(res, ack)

    def test_request_raises_on_eof_and_short_packet(self):
        b = self._make_board()
        with mock.patch("select.select", side_effect=[([], [], []), ([42], [], [])]), \
             mock.patch("os.write"), \
             mock.patch("os.read", return_value=b""):
            with self.assertRaises(board.BoardError):
                b._request(board.CMD_INFO)

        b = self._make_board()
        with mock.patch("select.select", side_effect=[([], [], []), ([42], [], [])]), \
             mock.patch("os.write"), \
             mock.patch("os.read", return_value=b"\xaa\x05\x00"):
            with self.assertRaises(board.BoardError):
                b._request(board.CMD_INFO)

    def test_table_aborts_on_truncated_chunk(self):
        b = self._make_board()
        with mock.patch.object(b, "_request", return_value=b"\xaa\x08" + b"\x00" * 6):
            with self.assertRaises(board.BoardError):
                b._table(board.CMD_GET_KEYMAP, 58, 76, 0)

    def test_write_key_reads_ack_before_verify(self):
        b = self._make_board()
        entry = board.encode("ctrl+c")
        km = {i: (entry if i == 0 else bytes([board.TYPE_DISABLED, 0, 0, 0])) for i in board.BOARD_INDICES}
        with mock.patch.object(b, "_request", return_value=b"\xaa\x10" + b"\x00" * 62) as m_req, \
             mock.patch.object(b, "keymap", return_value=km), \
             mock.patch("time.sleep"):
            b.write_key(0, entry, layer=0)
        self.assertEqual(m_req.call_args[0][0], board.CMD_SET_KEY)


class TestConfigMigration(unittest.TestCase):
    def test_normalize_assigns_ids_and_migrates_numeric_layer_refs(self):
        raw = {
            "layers": [
                {
                    "name": "Base",
                    "bindings": {
                        "k1": {"type": "layer", "value": "1"},
                        "k2": {"type": "sequence", "steps": [{"type": "layer", "value": "2"}]},
                    },
                },
                {"name": "Work", "bindings": {}},
                {"name": "Media", "bindings": {}},
            ]
        }
        cfg = config.normalize(raw)
        ids = [l["id"] for l in cfg["layers"]]
        self.assertEqual(ids[0], "base")
        self.assertEqual(len(set(ids)), 3)
        self.assertEqual(cfg["layers"][0]["bindings"]["k1"]["value"], ids[1])
        self.assertEqual(cfg["layers"][0]["bindings"]["k2"]["steps"][0]["value"], ids[2])

        # Deleting Work (index 1) must keep k2 pointing to Media (now index 1)
        del cfg["layers"][1]
        self.assertEqual(config.find_layer_index(cfg, cfg["layers"][0]["bindings"]["k2"]["steps"][0]["value"]), 1)

    def test_normalize_rejects_malformed_structures_with_value_error(self):
        bad_configs = [
            {"device_glob": None},
            {"controls": None},
            {"controls": [{}]},
            {"layers": []},
            {"layers": [None]},
            {"layers": [{"name": "Base", "bindings": None}]},
            {"layers": [{"name": "Base", "bindings": {"k1": "bad"}}]},
            {"layers": [{"name": "Base", "bindings": {"k1": {"type": "sequence", "steps": None}}}]},
            {"layers": [{"name": "Base", "bindings": {"k1": {"type": "sequence", "steps": [123]}}}]},
        ]
        for bad in bad_configs:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    config.normalize(bad)

    def test_atomic_save_fsyncs_and_cleans_temp_files(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / "config.json"
            with mock.patch.object(config, "CONFIG_PATH", cfg_path), \
                 mock.patch("os.fsync") as m_fsync:
                config.save(config.default_config())
            m_fsync.assert_called_once()
            self.assertTrue(cfg_path.exists())
            self.assertEqual([p.name for p in Path(td).iterdir()], ["config.json"])

            with mock.patch.object(config, "CONFIG_PATH", cfg_path), \
                 mock.patch("os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    config.save(config.default_config())
            self.assertEqual([p.name for p in Path(td).iterdir()], ["config.json"])

    def test_empty_xdg_env_vars_do_not_produce_relative_paths(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "", "XDG_RUNTIME_DIR": ""}):
            ns = runpy.run_path(config.__file__)
        self.assertTrue(ns["CONFIG_DIR"].is_absolute())
        self.assertTrue(ns["SOCKET_PATH"].is_absolute())


class TestDaemonLogic(unittest.TestCase):
    def _make_daemon(self):
        with mock.patch.object(config, "load", return_value=config.default_config()):
            d = daemon.Daemon(create_uinput=False)
        d._writes = []
        d._write = lambda code, val: d._writes.append((code, val))
        return d

    def test_passthrough_forwards_press_repeat_release(self):
        d = self._make_daemon()
        d.on_key(e.KEY_MUTE, 1)
        d.on_key(e.KEY_MUTE, 2)
        d.on_key(e.KEY_MUTE, 0)
        self.assertEqual(d._writes, [(e.KEY_MUTE, 1), (e.KEY_MUTE, 2), (e.KEY_MUTE, 0)])
        self.assertEqual(d.passthrough_held, {})

    def test_lone_modifier_triggers_on_release(self):
        d = self._make_daemon()
        triggered = []
        d.trigger = lambda sig, phys_code=None: triggered.append(sig)
        d.on_key(e.KEY_LEFTMETA, 1)
        self.assertEqual(triggered, [])
        d.on_key(e.KEY_LEFTMETA, 0)
        self.assertEqual(triggered, ["LEFTMETA"])

    def test_lone_modifier_passthrough_holds_while_pressed(self):
        d = self._make_daemon()
        d.cfg["controls"].append({"id": "modk", "label": "Super", "signature": "LEFTMETA"})
        d.cfg["layers"][0]["bindings"]["modk"] = {"type": "passthrough"}
        d.on_key(e.KEY_LEFTMETA, 1)
        self.assertEqual(d._writes, [(e.KEY_LEFTMETA, 1)])
        d.on_key(e.KEY_LEFTMETA, 2)
        d.on_key(e.KEY_LEFTMETA, 0)
        self.assertEqual(d._writes, [(e.KEY_LEFTMETA, 1), (e.KEY_LEFTMETA, 2), (e.KEY_LEFTMETA, 0)])

    def test_switch_layer_by_id_index_and_cycle(self):
        d = self._make_daemon()
        with mock.patch.object(daemon, "notify"):
            d.switch_layer("next")
            self.assertEqual(d.layer, 1)
            d.switch_layer("base")
            self.assertEqual(d.layer, 0)
            d.switch_layer("windows")
            self.assertEqual(d.layer, 1)
            d.switch_layer(0)
            self.assertEqual(d.layer, 0)
            for bad in ("nonexistent_id", True, -1, 99):
                with self.assertRaises(ValueError):
                    d.switch_layer(bad)

    def test_reload_updates_mtime_on_error_and_preserves_layer_by_id(self):
        d = self._make_daemon()
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "config.json"
            bad.write_text("{broken json")
            with mock.patch.object(config, "CONFIG_PATH", bad), \
                 mock.patch.object(daemon, "notify") as m_notify:
                d.reload()
                self.assertEqual(d.cfg_mtime, bad.stat().st_mtime)
                m_notify.assert_called_once()

        d.layer = 1  # "windows"
        new_cfg = config.default_config()
        new_cfg["layers"].insert(1, {"id": "extra", "name": "Extra", "bindings": {}})
        with mock.patch.object(config, "load", return_value=new_cfg):
            d.reload()
        self.assertEqual(d.layer, 2)  # followed "windows" to index 2

    def test_reload_reconnects_when_device_glob_changes(self):
        d = self._make_daemon()
        new_cfg = config.default_config()
        new_cfg["device_glob"] = "/dev/input/by-id/other-*event*"
        with mock.patch.object(config, "load", return_value=new_cfg), \
             mock.patch.object(d, "disconnect") as m_disc, \
             mock.patch.object(d, "connect") as m_conn:
            d.reload()
        m_disc.assert_called_once()
        m_conn.assert_called_once()

    def test_build_terminal_argv(self):
        self.assertEqual(
            daemon.build_terminal_argv("ptyxis", "/tmp", "", keep_open=True, shell="/bin/bash"),
            ["ptyxis", "-d", "/tmp", "--new-window"],
        )
        argv = daemon.build_terminal_argv("ptyxis", "/tmp", "ls # comment", keep_open=True, shell="/bin/bash")
        self.assertEqual(argv[:4], ["ptyxis", "-d", "/tmp", "--"])
        self.assertIn("\nexec /bin/bash", argv[-1])
        self.assertEqual(
            daemon.build_terminal_argv("kitty", "/tmp", "htop", keep_open=False, shell="/bin/zsh"),
            ["kitty", "--directory", "/tmp", "/bin/zsh", "-ic", "htop"],
        )

    def test_broadcast_skips_when_empty_and_drops_slow_or_closing_writers(self):
        d = self._make_daemon()
        with mock.patch("json.dumps") as m_dumps:
            d.broadcast({"event": "press"})
        m_dumps.assert_not_called()

        closing_w = mock.Mock()
        closing_w.is_closing.return_value = True
        slow_w = mock.Mock()
        slow_w.is_closing.return_value = False
        slow_w.transport.get_write_buffer_size.return_value = daemon._MAX_SUBSCRIBER_BUFFER + 1
        good_w = mock.Mock()
        good_w.is_closing.return_value = False
        good_w.transport.get_write_buffer_size.return_value = 0

        d.subscribers = {closing_w, slow_w, good_w}
        d.broadcast({"event": "status"})
        self.assertEqual(d.subscribers, {good_w})
        slow_w.close.assert_called_once()
        good_w.write.assert_called_once()


class TestDaemonAsync(unittest.IsolatedAsyncioTestCase):
    def _make_daemon(self):
        with mock.patch.object(config, "load", return_value=config.default_config()):
            d = daemon.Daemon(create_uinput=False)
        d._writes = []
        d._write = lambda code, val: d._writes.append((code, val))
        return d

    async def test_connect_closes_fd_on_grab_failure_and_ignores_blocking_io(self):
        d = self._make_daemon()
        dev1 = mock.Mock(path="/dev/input/event1", fd=101)
        dev2 = mock.Mock(path="/dev/input/event2", fd=102)
        dev2.grab.side_effect = OSError("busy")
        loop = asyncio.get_running_loop()
        with mock.patch("glob.glob", return_value=["/dev/input/event1", "/dev/input/event2"]), \
             mock.patch("evdev.InputDevice", side_effect=[dev1, dev2]), \
             mock.patch.object(loop, "add_reader"), \
             mock.patch.object(loop, "remove_reader"):
            ok = d.connect()
        self.assertFalse(ok)
        self.assertEqual(d.devices, [])
        dev1.close.assert_called_once()
        dev2.close.assert_called_once()

        # _on_readable must not disconnect on spurious BlockingIOError
        d.devices = [dev1]
        dev1.read.side_effect = BlockingIOError()
        with mock.patch.object(d, "disconnect") as m_disc:
            d._on_readable(dev1)
        m_disc.assert_not_called()

        dev1.read.side_effect = OSError("gone")
        with mock.patch.object(d, "disconnect") as m_disc:
            d._on_readable(dev1)
        m_disc.assert_called_once()

    async def test_tap_releases_held_keys_when_cancelled(self):
        d = self._make_daemon()
        task = asyncio.create_task(d.tap([e.KEY_LEFTCTRL, e.KEY_C]))
        await asyncio.sleep(0.006)  # mid-tap after KEY_LEFTCTRL (and likely KEY_C) pressed
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        # Every key pressed must have a matching release
        pressed = [c for c, v in d._writes if v == 1]
        released = [c for c, v in d._writes if v == 0]
        self.assertTrue(len(pressed) >= 1)
        self.assertEqual(sorted(pressed), sorted(released))

    async def test_execute_handles_null_fields_and_negative_wait(self):
        d = self._make_daemon()
        ctl = {"id": "k1", "label": "Key 1", "signature": "KP1"}
        with mock.patch.object(daemon, "notify") as m_notify:
            await d.execute({"type": "shortcut", "value": None}, ctl)
            await d.execute({"type": "sequence", "steps": None}, ctl)
            await d.execute({"type": "wait", "value": -100}, ctl)
            await d.execute({"type": "sequence", "steps": ["bad"]}, ctl)
            await d.execute({"type": "shortcut", "value": 123}, ctl)
            await d.execute({"type": "layer", "value": None}, ctl)
        self.assertEqual(m_notify.call_count, 4)

    async def test_type_text_non_ascii_serializes_clipboard_and_times_out(self):
        d = self._make_daemon()
        events = []

        class FakeProc:
            def __init__(self, rc=0, out=b"orig", hang=False):
                self.returncode = rc
                self._out = out
                self._hang = hang
                self.killed = False

            async def communicate(self, inp=None):
                if self._hang:
                    await asyncio.sleep(5)
                events.append(("comm", inp))
                return (self._out, b"")

            def kill(self):
                self.killed = True

            async def wait(self):
                return -9

        async def fake_exec(*args, **kwargs):
            events.append(("exec", args[0]))
            if args[0] == "wl-paste":
                return FakeProc(out=b"orig")
            return FakeProc()

        with mock.patch("asyncio.create_subprocess_exec", side_effect=fake_exec):
            await asyncio.gather(d.type_text("α"), d.type_text("β"))

        copy_inputs = [inp for kind, inp in events if kind == "comm" and inp is not None]
        # Each call completes copy -> restore before next call starts
        self.assertEqual(copy_inputs, [b"\xce\xb1", b"orig", b"\xce\xb2", b"orig"])

        hanging_proc = FakeProc(hang=True)
        real_wait_for = asyncio.wait_for

        async def fast_wait_for(coro, timeout=None):
            return await real_wait_for(coro, timeout=0.02)

        with mock.patch("asyncio.create_subprocess_exec", side_effect=[FakeProc(out=b"orig"), hanging_proc]), \
             mock.patch("asyncio.wait_for", side_effect=fast_wait_for):
            with self.assertRaises(OSError):
                await d.type_text("γ")
        self.assertTrue(hanging_proc.killed)

    async def test_ipc_protocol_validation_learn_and_set_layer(self):
        d = self._make_daemon()
        with tempfile.TemporaryDirectory() as td:
            sock_path = Path(td) / "macropad.sock"
            server = await asyncio.start_unix_server(d.handle_client, path=str(sock_path))
            try:
                async def send_recv(payload_bytes):
                    r, w = await asyncio.open_unix_connection(str(sock_path))
                    try:
                        w.write(payload_bytes)
                        await w.drain()
                        line = await r.readline()
                        return json.loads(line) if line else None
                    finally:
                        w.close()
                        await w.wait_closed()

                self.assertEqual((await send_recv(b"{bad\n"))["error"], "bad json")
                self.assertIn("object", (await send_recv(b"[]\n"))["error"])
                self.assertIn("too large", (await send_recv(b"x" * 70000 + b"\n"))["error"])
                self.assertIn("invalid timeout", (await send_recv(b'{"cmd":"learn","timeout":null}\n'))["error"])
                self.assertIn("missing", (await send_recv(b'{"cmd":"run"}\n'))["error"])
                self.assertIn("unknown layer", (await send_recv(b'{"cmd":"set_layer","layer":true}\n'))["error"])
                self.assertIn("out of range", (await send_recv(b'{"cmd":"set_layer","layer":99}\n'))["error"])

                with mock.patch.object(daemon, "notify"):
                    res = await send_recv(b'{"cmd":"set_layer","layer":"windows"}\n')
                    self.assertEqual(res["layer"], 1)
                    res = await send_recv(b'{"cmd":"set_layer","layer":0}\n')
                    self.assertEqual(res["layer"], 0)

                # learn + cancel_learn cleans up d.learners
                r, w = await asyncio.open_unix_connection(str(sock_path))
                w.write(b'{"cmd":"learn","timeout":5}\n')
                await w.drain()
                await asyncio.sleep(0.02)
                self.assertEqual(len(d.learners), 1)
                cancel_res = await send_recv(b'{"cmd":"cancel_learn"}\n')
                self.assertTrue(cancel_res["ok"])
                learn_res = json.loads(await r.readline())
                self.assertEqual(learn_res["error"], "cancelled")
                self.assertEqual(d.learners, [])
                w.close()
                await w.wait_closed()
            finally:
                server.close()
                await server.wait_closed()

    async def test_watch_loop_inotify_reloads_on_external_config_save(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / "config.json"
            with mock.patch.object(config, "CONFIG_PATH", cfg_path):
                cfg = config.default_config()
                cfg["device_glob"] = str(Path(td) / "no-such-*event*")
                config.save(cfg)
                d = daemon.Daemon(create_uinput=False)
                reloaded = asyncio.Event()
                orig_reload = d.reload

                def spy_reload():
                    orig_reload()
                    reloaded.set()

                d.reload = spy_reload
                watcher = asyncio.create_task(d.watch_loop())
                try:
                    await asyncio.sleep(0.05)
                    cfg2 = config.default_config()
                    cfg2["device_glob"] = str(Path(td) / "no-such-*event*")
                    cfg2["layers"][0]["name"] = "UpdatedBase"
                    config.save(cfg2)
                    await asyncio.wait_for(reloaded.wait(), timeout=1.0)
                    self.assertEqual(d.cfg["layers"][0]["name"], "UpdatedBase")
                finally:
                    watcher.cancel()
                    await asyncio.gather(watcher, return_exceptions=True)


class TestAuditBoardDump(unittest.TestCase):
    def test_req_enforces_read_only_and_guards_eof_and_short(self):
        with self.assertRaises(ValueError):
            board_dump.req(1, 16)  # CMD_SET_KEY must be refused without assert
        with mock.patch("select.select", side_effect=[([], [], []), ([1], [], [])]), \
             mock.patch("os.write"), \
             mock.patch("os.read", return_value=b""):
            with self.assertRaises(EOFError):
                board_dump.req(1, 5)
        with mock.patch.object(board_dump, "req", return_value=b"\xaa\x08" + b"\x00" * 6):
            with self.assertRaises(RuntimeError):
                board_dump.table(1, 8, lambda o: [58, o, 0, 0, 0], 76)


if __name__ == "__main__":
    unittest.main()
