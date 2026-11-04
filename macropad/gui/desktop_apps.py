"""Pure-stdlib XDG desktop-entry scanner (replaces Gio.AppInfo.get_all + should_show)."""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional, Sequence

_ESCAPES = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}


@dataclass(frozen=True)
class DesktopApp:
    id: str
    name: str
    icon: str
    generic_name: str
    keywords: tuple[str, ...]
    comment: str


def data_dirs(env: Optional[Mapping[str, str]] = None) -> list[str]:
    env = os.environ if env is None else env
    home = env.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    system = env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    bases = [home] + [d for d in system.split(":") if d]
    return [os.path.join(b, "applications") for b in bases]


def _unescape(value: str) -> str:
    return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), m.group(0)), value)


def _locale_keys(env: Mapping[str, str]) -> list[str]:
    loc = env.get("LC_ALL") or env.get("LC_MESSAGES") or env.get("LANG") or ""
    loc = loc.split(".")[0] if "@" not in loc else loc.split(".")[0] + "@" + loc.split("@", 1)[1]
    mod = ""
    if "@" in loc:
        loc, mod = loc.split("@", 1)
    lang, _, country = loc.partition("_")
    if not lang or lang in ("C", "POSIX"):
        return []
    keys = []
    if country and mod:
        keys.append(f"{lang}_{country}@{mod}")
    if country:
        keys.append(f"{lang}_{country}")
    if mod:
        keys.append(f"{lang}@{mod}")
    keys.append(lang)
    return keys


def _parse(path: str, locales: list[str]) -> Optional[dict[str, str]]:
    """Return resolved [Desktop Entry] keys (localized ones under their base name)."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    raw: dict[str, str] = {}
    loc: dict[str, dict[str, str]] = {}
    in_entry = False
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            in_entry = line == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        m = re.fullmatch(r"([^\[\]]+)\[([^\]]+)\]", key)
        if m:
            loc.setdefault(m.group(1), {}).setdefault(m.group(2), value)
        else:
            raw.setdefault(key, value)
    out = dict(raw)
    for base, variants in loc.items():
        for lk in locales:
            if lk in variants:
                out[base] = variants[lk]
                break
    return {k: _unescape(v) for k, v in out.items()}


def _which(cmd: str, path: str) -> bool:
    if os.path.isabs(cmd):
        return os.path.isfile(cmd) and os.access(cmd, os.X_OK)
    return any(
        os.path.isfile(p) and os.access(p, os.X_OK)
        for p in (os.path.join(d, cmd) for d in path.split(":") if d)
    )


def _should_show(e: Mapping[str, str], env: Mapping[str, str]) -> bool:
    if e.get("Type") != "Application" or not e.get("Name"):
        return False
    if e.get("NoDisplay", "").lower() == "true" or e.get("Hidden", "").lower() == "true":
        return False
    desktops = [d for d in env.get("XDG_CURRENT_DESKTOP", "").split(":") if d]
    only = [d for d in e.get("OnlyShowIn", "").split(";") if d]
    not_in = [d for d in e.get("NotShowIn", "").split(";") if d]
    if only and not any(d in only for d in desktops):
        return False
    if any(d in not_in for d in desktops):
        return False
    try_exec = e.get("TryExec", "")
    return not (try_exec and not _which(try_exec, env.get("PATH", os.defpath)))


def list_apps(dirs: Optional[Sequence[str]] = None,
              env: Optional[Mapping[str, str]] = None) -> list[DesktopApp]:
    env = os.environ if env is None else env
    locales = _locale_keys(env)
    seen: set[str] = set()
    apps: list[DesktopApp] = []
    for base in dirs if dirs is not None else data_dirs(env):
        for root, subdirs, files in os.walk(base):
            subdirs.sort()
            rel = os.path.relpath(root, base)
            prefix = "" if rel == "." else rel.replace(os.sep, "-") + "-"
            for fn in sorted(files):
                if not fn.endswith(".desktop"):
                    continue
                did = prefix + fn
                if did in seen:
                    continue
                entry = _parse(os.path.join(root, fn), locales)
                if entry is None:
                    continue
                seen.add(did)  # first dir wins, even if hidden / not shown
                if not _should_show(entry, env):
                    continue
                apps.append(DesktopApp(
                    id=did[: -len(".desktop")],
                    name=entry["Name"],
                    icon=entry.get("Icon", ""),
                    generic_name=entry.get("GenericName", ""),
                    keywords=tuple(k for k in entry.get("Keywords", "").split(";") if k),
                    comment=entry.get("Comment", ""),
                ))
    return sorted(apps, key=lambda a: (a.name.casefold(), a.id))


def _fold(s: str) -> str:
    d = unicodedata.normalize("NFKD", s)
    return "".join(c for c in d if not unicodedata.combining(c)).casefold()


def _words(s: str) -> list[str]:
    return [w for w in re.split(r"[\s.\-_]+", _fold(s)) if w]


def search(apps: Sequence[DesktopApp], query: str) -> list[DesktopApp]:
    terms = _fold(query).split()
    if not terms:
        return list(apps)
    ranked: list[tuple[int, int, DesktopApp]] = []
    for idx, a in enumerate(apps):
        name = _fold(a.name)
        name_words = _words(a.name)
        other = _words(a.generic_name) + _words(a.id) + [w for k in a.keywords for w in _words(k)]
        if not all(
            any(w.startswith(t) for w in name_words + other) or t in name for t in terms
        ):
            continue
        q = " ".join(terms)
        if name.startswith(q):
            rank = 0
        elif all(any(w.startswith(t) for w in name_words) for t in terms):
            rank = 1
        else:
            rank = 2
        ranked.append((rank, idx, a))
    ranked.sort(key=lambda r: (r[0], _fold(r[2].name), r[1]))
    return [a for _, _, a in ranked]


def display_name(apps: Sequence[DesktopApp], app_id: str) -> str:
    for a in apps:
        if a.id == app_id:
            return a.name
    return app_id
