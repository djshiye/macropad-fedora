"""Unit tests for keys, board encoding, config migration, and daemon logic."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from evdev import ecodes as e

from macropad import board, config, daemon, keys


class TestKeys(unittest.TestCase):
    def test_aliases_and_codes(self):
        self.assertEqual(keys.code_of("ctrl"), e.KEY_LEFTCTRL)
        self.assertEqual(keys.code_of("super"), e.KEY_LEFTMETA)
        self.assertEqual(keys.code_of("print"), e.KEY_SYSRQ)
        self.assertEqual(keys.code_of("playpause"), e.KEY_PLAYPAUSE)
        self.assertEqual(keys.code_of("esc"), e.KEY_ESC)
        with self.assertRaises(ValueError):
            keys.code_of("not_a_real_key")

    def test_is_valid_code(self):
        self.assertTrue(keys.is_valid_code(e.KEY_A))
        self.assertTrue(keys.is_valid_code(e.KEY_ESC))
        self.assertFalse(keys.is_valid_code(99999))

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

    def test_rejects_sequences(self):
        with self.assertRaises(board.BoardError):
            board.encode("ctrl+a ctrl+c")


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

    def test_switch_layer_by_id_and_cycle(self):
        d = self._make_daemon()
        with mock.patch.object(daemon, "notify"):
            d.switch_layer("next")
            self.assertEqual(d.layer, 1)
            d.switch_layer("base")
            self.assertEqual(d.layer, 0)
            d.switch_layer("windows")
            self.assertEqual(d.layer, 1)
            with self.assertRaises(ValueError):
                d.switch_layer("nonexistent_id")

    def test_reload_updates_mtime_on_error(self):
        d = self._make_daemon()
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "config.json"
            bad.write_text("{broken json")
            with mock.patch.object(config, "CONFIG_PATH", bad), \
                 mock.patch.object(daemon, "notify") as m_notify:
                d.reload()
                self.assertEqual(d.cfg_mtime, bad.stat().st_mtime)
                m_notify.assert_called_once()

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


if __name__ == "__main__":
    unittest.main()
