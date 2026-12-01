"""The settings app's pure logic (macropad.gui.model): no Qt needed."""
import unittest

from macropad import config as C
from macropad.gui import model


def cfg():
    return C.default_config()


class SummaryTests(unittest.TestCase):
    def test_every_type_has_a_short_summary(self):
        c = cfg()
        cases = [
            ({"type": "shortcut", "value": "ctrl+shift+t"}, "Ctrl+Shift+T"),
            ({"type": "text", "value": "hello there, this is long"}, "“hello there, this ”"),
            ({"type": "command", "value": "playerctl next"}, "playerctl next"),
            ({"type": "app", "value": "org.gnome.Ptyxis"}, "Terminal app"),
            ({"type": "open", "value": "~/Documents/notes.md"}, "notes.md"),
            ({"type": "terminal", "dir": "~/Coding/macropad", "command": "claude"}, "claude in macropad"),
            ({"type": "terminal", "dir": "~/Coding", "command": ""}, "Terminal in ~/Coding"),
            ({"type": "wait", "value": 800}, "Wait 800 ms"),
            ({"type": "sequence", "steps": [{}, {}]}, "2 steps"),
            ({"type": "sequence", "steps": [{}]}, "1 step"),
            ({"type": "layer", "value": "next"}, "Next layer"),
            ({"type": "layer", "value": "prev"}, "Previous layer"),
            ({"type": "layer", "value": "1"}, "→ Windows"),
            ({"type": "layer", "value": "9"}, "Layer ?"),
            ({"type": "passthrough"}, "Original"),
            ({"type": "none"}, "—"),
        ]
        for action, want in cases:
            with self.subTest(action=action):
                self.assertEqual(model.summarize(c, action, lambda i: "Terminal app"), want)

    def test_a_name_wins(self):
        self.assertEqual(model.summarize(cfg(), {"type": "shortcut", "value": "ctrl+c", "name": "Copy"}), "Copy")

    def test_icons_cover_every_type(self):
        for t in C.ACTION_TYPES:
            self.assertIn(t, model.TYPE_ICONS)
        self.assertEqual(model.icon_for("unknown"), "keyboard")

    def test_summarize_edge_cases(self):
        c = cfg()
        self.assertEqual(model.summarize(c, {"type": "unknown"}), "—")
        self.assertEqual(model.summarize(c, {"type": "terminal", "dir": None, "command": None}), "Terminal in ~")
        self.assertEqual(model.summarize(c, {"type": "open", "value": "/"}), "/")
        self.assertEqual(model.summarize(c, {"type": "layer", "value": 1}), "→ Windows")


class PadTests(unittest.TestCase):
    def test_nine_controls_in_pad_order(self):
        items = model.pad_items(cfg(), 0)
        self.assertEqual([i["id"] for i in items],
                         ["k1", "k2", "k3", "k4", "k5", "k6", "wheel_left", "wheel_press", "wheel_right"])
        self.assertEqual(items[0]["summary"], "Copy")
        self.assertFalse(items[0]["inherited"])

    def test_wheel_default_has_no_caption_but_a_tooltip(self):
        wl = model.pad_items(cfg(), 0)[6]
        self.assertTrue(wl["wheel"])
        self.assertEqual(wl["summary"], "")
        self.assertIn("Original", wl["tooltip"])

    def test_inherited_keys_say_so(self):
        c = cfg()
        k6 = next(i for i in model.pad_items(c, 1) if i["id"] == "k6")   # Windows layer leaves k6 alone
        self.assertTrue(k6["inherited"])
        self.assertEqual(k6["fromLabel"], "from Base")
        self.assertIn("from the base layer", k6["tooltip"])
        self.assertEqual(k6["summary"], "Next layer")

    def test_inherit_type_is_only_offered_off_the_base_layer(self):
        self.assertNotIn("inherit", model.action_types(0))
        self.assertIn("inherit", model.action_types(1))

    def test_pad_items_calls_summarize_once_per_control(self):
        c = cfg()
        c["layers"][0]["bindings"]["k4"] = {"type": "app", "value": "org.gnome.Ptyxis"}
        seen = []
        model.pad_items(c, 0, lambda app_id: (seen.append(app_id), "Ptyxis")[1])
        self.assertEqual(seen, ["org.gnome.Ptyxis"])


class EditingTests(unittest.TestCase):
    def test_change_type(self):
        old = {"type": "shortcut", "value": "ctrl+c", "name": "Copy"}
        self.assertIsNone(model.change_type(old, "inherit"))
        self.assertIs(model.change_type(old, "shortcut"), old)
        self.assertEqual(model.change_type(old, "command"), {"type": "command", "value": "", "name": "Copy"})
        self.assertEqual(model.change_type(old, "none"), {"type": "none"})
        self.assertEqual(model.change_type(None, "app", "org.gnome.Nautilus"),
                         {"type": "app", "value": "org.gnome.Nautilus"})

    def test_chain_keeps_the_single_action_as_its_first_step(self):
        chain = model.change_type({"type": "command", "value": "ls", "name": "List"}, "sequence")
        self.assertEqual(chain, {"type": "sequence", "name": "List", "steps": [{"type": "command", "value": "ls"}]})
        self.assertEqual(model.as_chain({"type": "passthrough"}), {"type": "sequence", "steps": []})
        seq = {"type": "sequence", "steps": []}
        self.assertIs(model.as_chain(seq), seq)

    def test_store_state(self):
        self.assertFalse(model.store_state(1, "ctrl+c")["ok"])
        self.assertIn("base-layer", model.store_state(1, "ctrl+c")["subtitle"])
        self.assertFalse(model.store_state(0, "")["ok"])
        self.assertFalse(model.store_state(0, 500)["ok"])
        self.assertFalse(model.store_state(0, "ctrl+a+b")["ok"])
        bad = model.store_state(0, "ctrl+a ctrl+c")
        self.assertFalse(bad["ok"])
        self.assertIn("one key combination", bad["subtitle"])
        good = model.store_state(0, "ctrl+shift+t")
        self.assertTrue(good["ok"])
        self.assertEqual(good["title"], "Store “Ctrl+Shift+T” on the pad")

    def test_combo_from_key(self):
        # XKB keycode = evdev + 8: KEY_C is 46, KEY_LEFTCTRL 29, KEY_F5 63.
        self.assertEqual(model.combo_from_key(46 + 8, model.QT_CONTROL), "ctrl+c")
        self.assertEqual(model.combo_from_key(46 + 8, model.QT_CONTROL | model.QT_SHIFT | model.QT_META),
                         "ctrl+shift+super+c")
        self.assertEqual(model.combo_from_key(63 + 8, 0), "f5")
        self.assertEqual(model.combo_from_key(29 + 8, model.QT_CONTROL), "")    # only a modifier so far
        self.assertEqual(model.combo_from_key(0, 0), "")
        self.assertEqual(model.combo_from_key(7, 0), "")

    def test_combo_from_modifier(self):
        # KEY_LEFTCTRL=29, KEY_LEFTSHIFT=42, KEY_LEFTALT=56, KEY_LEFTMETA=125, KEY_RIGHTCTRL=97, KEY_C=46.
        self.assertEqual(model.combo_from_modifier(29 + 8), "ctrl")
        self.assertEqual(model.combo_from_modifier(42 + 8), "shift")
        self.assertEqual(model.combo_from_modifier(56 + 8), "alt")
        self.assertEqual(model.combo_from_modifier(125 + 8), "super")
        self.assertEqual(model.combo_from_modifier(97 + 8), "rightctrl")
        self.assertEqual(model.combo_from_modifier(46 + 8), "")
        self.assertEqual(model.combo_from_modifier(0), "")

    def test_home_relative(self):
        self.assertEqual(model.home_relative("/home/dino/Coding", "/home/dino"), "~/Coding")
        self.assertEqual(model.home_relative("/home/dino", "/home/dino"), "~")
        self.assertEqual(model.home_relative("/home/dinosaur", "/home/dino"), "/home/dinosaur")

    def test_layer_targets(self):
        self.assertEqual(model.layer_targets(cfg()),
                         [("next", "Next layer"), ("prev", "Previous layer"),
                          ("base", "Go to “Base”"), ("windows", "Go to “Windows”")])


class BoardTextTests(unittest.TestCase):
    def test_board_index_and_stored_text(self):
        from macropad import board
        km = {i: board.encode("kp1") if i == 0 else bytes([0x13, 0, 0, 0]) for i in board.BOARD_INDICES}
        fac = dict(km)
        ctl = {"id": "k1", "signature": "KP1"}
        self.assertEqual(model.board_index(ctl, km), 0)
        self.assertEqual(model.describe_stored(km, fac, 0), "Num 1")
        km[0] = board.encode("ctrl+c")
        self.assertIsNone(model.board_index({"id": "k1", "signature": "KP1"}, km))
        self.assertEqual(model.board_index({"id": "k1", "signature": "KP1", "board_index": 3}, km), 3)
        self.assertEqual(model.describe_stored(km, fac, 0), "Ctrl+C  (changed; factory default is Num 1)")


class WizardTests(unittest.TestCase):
    def test_full_run_with_a_duplicate_and_a_skip(self):
        c = cfg()
        w = model.IdentifyWizard(c)
        self.assertEqual(w.prompt, "Press the top-left key")
        self.assertEqual(w.cells()[0], {"id": "k1", "state": "current"})
        self.assertEqual(w.accept("KP7"), "next")
        self.assertEqual(w.accept("KP7"), "dup")
        self.assertIn("already used for Key 1", w.note)
        self.assertEqual(w.step, 1)
        self.assertEqual(w.skip(), "next")                  # k2 keeps KP2
        outcomes = [w.accept(s) for s in ["KP3", "KP4", "KP5", "KP6", "VOLUMEDOWN", "VOLUMEUP", "MUTE"]]
        self.assertEqual(outcomes[-1], "done")
        self.assertTrue(w.done)
        c["controls"][0]["board_index"] = 0
        w.apply()
        sig = {x["id"]: x["signature"] for x in c["controls"]}
        self.assertEqual(sig["k1"], "KP7")
        self.assertEqual(sig["k2"], "KP2")
        self.assertEqual(sig["wheel_press"], "MUTE")
        self.assertNotIn("board_index", c["controls"][0])

    def test_positions_cover_every_control_once(self):
        ids = [c for c, _ in model.POSITIONS]
        self.assertEqual(sorted(ids), sorted(x["id"] for x in cfg()["controls"]))

    def test_skip_returns_dup_when_old_sig_was_claimed(self):
        c = cfg()
        w = model.IdentifyWizard(c)
        self.assertEqual(w.accept("KP2"), "next")   # k1 claims k2's default KP2
        self.assertEqual(w.skip(), "dup")           # k2 cannot skip using KP2
        self.assertIn("Can’t skip", w.note)
        self.assertEqual(w.step, 1)


if __name__ == "__main__":
    unittest.main()
