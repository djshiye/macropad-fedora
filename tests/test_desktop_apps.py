import os
import stat
import tempfile
import unittest
from pathlib import Path

from macropad.gui import desktop_apps as da


def write(base, rel, body, raw=False):
    p = Path(base) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if raw:
        p.write_bytes(body)
    else:
        p.write_text(body, encoding="utf-8")
    return p


def entry(name="App", extra="", typ="Application"):
    return f"[Desktop Entry]\nType={typ}\nName={name}\n{extra}\n"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.user = os.path.join(self.tmp, "user")
        self.sys = os.path.join(self.tmp, "sys")
        self.env = {"PATH": "", "LANG": "C", "XDG_CURRENT_DESKTOP": ""}

    def ids(self, dirs=None, env=None):
        apps = da.list_apps(dirs or [self.user, self.sys], {**self.env, **(env or {})})
        return [a.id for a in apps]


class ListTests(Base):
    def test_id_from_subdir(self):
        write(self.sys, "kde/foo.desktop", entry())
        write(self.sys, "a/b/bar.desktop", entry())
        self.assertEqual(self.ids(), ["a-b-bar", "kde-foo"])

    def test_precedence_user_overrides_system(self):
        write(self.sys, "x.desktop", entry("System"))
        write(self.user, "x.desktop", entry("User"))
        apps = da.list_apps([self.user, self.sys], self.env)
        self.assertEqual([(a.id, a.name) for a in apps], [("x", "User")])

    def test_hidden_in_user_hides_system(self):
        write(self.sys, "x.desktop", entry("System"))
        write(self.user, "x.desktop", entry("User", "Hidden=true"))
        self.assertEqual(self.ids(), [])

    def test_nodisplay_and_link_skipped(self):
        write(self.sys, "a.desktop", entry(extra="NoDisplay=true"))
        write(self.sys, "b.desktop", entry(typ="Link"))
        write(self.sys, "c.desktop", entry())
        self.assertEqual(self.ids(), ["c"])

    def test_only_and_not_show_in(self):
        write(self.sys, "only.desktop", entry(extra="OnlyShowIn=KDE;GNOME;"))
        write(self.sys, "not.desktop", entry(extra="NotShowIn=GNOME;"))
        write(self.sys, "plain.desktop", entry())
        self.assertEqual(self.ids(env={"XDG_CURRENT_DESKTOP": "GNOME"}), ["only", "plain"])
        self.assertEqual(self.ids(env={"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}), ["only", "plain"])
        self.assertEqual(self.ids(env={"XDG_CURRENT_DESKTOP": "XFCE"}), ["not", "plain"])
        self.assertEqual(self.ids(env={"XDG_CURRENT_DESKTOP": "gnome"}), ["not", "plain"])

    def test_tryexec(self):
        bindir = os.path.join(self.tmp, "bin")
        os.makedirs(bindir)
        exe = Path(bindir) / "realtool"
        exe.write_text("#!/bin/sh\n")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        write(self.sys, "missing.desktop", entry(extra="TryExec=nosuchtool"))
        write(self.sys, "present.desktop", entry(extra="TryExec=realtool"))
        write(self.sys, "abs.desktop", entry(extra=f"TryExec={exe}"))
        write(self.sys, "absbad.desktop", entry(extra=f"TryExec={bindir}/nope"))
        self.assertEqual(self.ids(env={"PATH": bindir}), ["abs", "present"])

    def test_localized_name(self):
        write(self.sys, "l.desktop", entry("Files", "Name[de]=Dateien\nName[fr]=Fichiers"))
        apps = da.list_apps([self.sys], {**self.env, "LANG": "de_DE.UTF-8"})
        self.assertEqual(apps[0].name, "Dateien")
        apps = da.list_apps([self.sys], {**self.env, "LANG": "de_DE.UTF-8", "LC_ALL": "es_ES.UTF-8"})
        self.assertEqual(apps[0].name, "Files")

    def test_escapes(self):
        write(self.sys, "e.desktop", entry("A", r"Comment=a\sb\nc\td\\e"))
        self.assertEqual(da.list_apps([self.sys], self.env)[0].comment, "a b\nc\td\\e")

    def test_other_groups_ignored(self):
        body = entry("Real") + "\n# c\n[Desktop Action new]\nName=Other\nTryExec=nope\n"
        write(self.sys, "g.desktop", body)
        self.assertEqual([a.name for a in da.list_apps([self.sys], self.env)], ["Real"])

    def test_bad_utf8(self):
        write(self.sys, "b.desktop", b"[Desktop Entry]\nType=Application\nName=Caf\xe9\n", raw=True)
        apps = da.list_apps([self.sys], self.env)
        self.assertEqual(len(apps), 1)
        self.assertIn("Caf", apps[0].name)

    def test_fields_and_sorting(self):
        write(self.sys, "z.desktop", entry("zed", "Icon=zicon\nGenericName=G\nKeywords=a;b;"))
        write(self.sys, "a.desktop", entry("Alpha"))
        apps = da.list_apps([self.sys], self.env)
        self.assertEqual([a.id for a in apps], ["a", "z"])
        self.assertEqual(apps[1].keywords, ("a", "b"))
        self.assertEqual(apps[1].icon, "zicon")

    def test_data_dirs(self):
        d = da.data_dirs({"XDG_DATA_HOME": "/h", "XDG_DATA_DIRS": "/a:/b"})
        self.assertEqual(d, ["/h/applications", "/a/applications", "/b/applications"])
        self.assertEqual(da.data_dirs({"XDG_DATA_HOME": "/h"})[1:],
                         ["/usr/local/share/applications", "/usr/share/applications"])

    def test_semicolon_and_backslash_escapes_in_lists(self):
        write(
            self.sys,
            "esc.desktop",
            entry("Esc", r"Keywords=a\;b;c\\;d;" + "\n" + r"OnlyShowIn=GNOME\;X;KDE;"),
        )
        apps = da.list_apps([self.sys], {**self.env, "XDG_CURRENT_DESKTOP": "KDE"})
        self.assertEqual(len(apps), 1)
        self.assertEqual(apps[0].keywords, ("a;b", "c\\", "d"))

    def test_broken_symlink_and_non_executable_tryexec(self):
        bindir = os.path.join(self.tmp, "bin")
        os.makedirs(bindir)
        nonexec = Path(bindir) / "notexec"
        nonexec.write_text("#!/bin/sh\n")
        write(self.sys, "broken.desktop", entry("SystemBroken"))
        os.makedirs(self.user, exist_ok=True)
        os.symlink(os.path.join(self.tmp, "missing-target"), os.path.join(self.user, "broken.desktop"))
        write(self.sys, "noexec.desktop", entry("NoExec", "TryExec=notexec"))
        write(self.sys, "only.desktop", entry("Only", "OnlyShowIn=GNOME;"))
        apps = da.list_apps([self.user, self.sys], {**self.env, "PATH": bindir, "XDG_CURRENT_DESKTOP": ""})
        self.assertEqual([a.id for a in apps], ["broken"])

    def test_locale_modifier_and_localized_only_name(self):
        write(self.sys, "loc.desktop", "[Desktop Entry]\nType=Application\nName[sr_RS@latin]=Lat\nName[sr]=Base\n")
        apps = da.list_apps([self.sys], {**self.env, "LC_MESSAGES": "sr_RS.UTF-8@latin"})
        self.assertEqual([a.name for a in apps], ["Lat"])
        self.assertEqual(da.list_apps([self.sys], {**self.env, "LC_ALL": "C"}), [])


def app(id, name, generic="", kw=()):
    return da.DesktopApp(id, name, "", generic, tuple(kw), "")


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.apps = [
            app("org.x.Zed", "Text Fire"),
            app("fire", "Firefox"),
            app("café", "Café Maker"),
            app("ed", "Editor", "Text Editor", ["notes"]),
        ]

    def test_empty_query(self):
        self.assertEqual(da.search(self.apps, "  "), self.apps)

    def test_ranking(self):
        names = [a.name for a in da.search(self.apps, "fire")]
        self.assertEqual(names, ["Firefox", "Text Fire"])

    def test_accent_insensitive(self):
        self.assertEqual([a.name for a in da.search(self.apps, "cafe")], ["Café Maker"])
        self.assertEqual([a.name for a in da.search(self.apps, "CAFÉ")], ["Café Maker"])

    def test_other_fields_and_terms(self):
        self.assertEqual([a.id for a in da.search(self.apps, "notes")], ["ed"])
        self.assertEqual([a.id for a in da.search(self.apps, "text edit")], ["ed"])
        self.assertEqual([a.id for a in da.search(self.apps, "zed")], ["org.x.Zed"])
        self.assertEqual([a.id for a in da.search(self.apps, "fire text")], ["org.x.Zed"])
        self.assertEqual(da.search(self.apps, "nomatch"), [])

    def test_substring_of_name(self):
        self.assertEqual([a.id for a in da.search(self.apps, "refox")], ["fire"])


class DisplayNameTests(unittest.TestCase):
    def test_fallback(self):
        apps = [app("a", "Alpha")]
        self.assertEqual(da.display_name(apps, "a"), "Alpha")
        self.assertEqual(da.display_name(apps, "unknown"), "unknown")
        self.assertEqual(da.index_by_id(apps)["a"].name, "Alpha")


if __name__ == "__main__":
    unittest.main()
