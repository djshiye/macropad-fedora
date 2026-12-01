#!/usr/bin/python3
"""Assemble the signed, version-independent DNF repository served by GitHub Pages.

    dnf-repo.py --app macropad --url https://djshiye.github.io/macropad-fedora \
                --title Macropad --new new-rpms/ --site site/ [--prev dir/ | --fetch]

Runs in a Fedora container after the new packages were signed, with the signing key in
gpg's keyring (repomd.xml is signed with it) and createrepo_c + python3-rpm installed.

Layout of the site:
    rpm/                   every package (newest --keep builds of each name.arch) + repodata/
    fedora-44/ .. -50/     legacy repodata only, for the old ".../fedora-$releasever/" .repo
                           files; its package locations point into rpm/ (xml:base), so
                           nothing is stored twice
    RPM-GPG-KEY-djshiye    the public signing key
    <app>.repo             the repository definition (the RPM also ships it)
    index.html             a small landing page
"""
import argparse
import gzip
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

import rpm

NS = {"repo": "http://linux.duke.edu/metadata/repo", "common": "http://linux.duke.edu/metadata/common"}
KEY_NAME = "RPM-GPG-KEY-djshiye"


def log(msg):
    print(f"==> {msg}", flush=True)


def run(*cmd, **kw):
    return subprocess.run(cmd, check=True, text=True, **kw)


def header(path, rpmdb=None):
    db_args = ["--dbpath", rpmdb] if rpmdb else []
    out = run("rpm", *db_args, "-qp", "--nosignature", "--qf",
              "%{NAME}\t%{ARCH}\t%{EPOCHNUM}\t%{VERSION}\t%{RELEASE}\t%{SOURCERPM}", path,
              capture_output=True).stdout
    name, arch, epoch, version, release, sourcerpm = out.split("\t")
    if sourcerpm == "(none)":
        arch = "src"
    return name, arch, (epoch, version, release)


def signed_ok(path, rpmdb=None):
    """True when the package's digests and signature verify against the imported key."""
    cmd = ["rpm"] + (["--dbpath", rpmdb] if rpmdb else []) + ["-K", path]
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode == 0 and "signatures OK" in res.stdout


def fetch(url, dest):
    with urllib.request.urlopen(url, timeout=60) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def fetch_previous(url, dest, skip_names=(), keep=None):
    """Download kept packages of the live rpm/ repository (if there is one)."""
    base = f"{url}/rpm/"
    try:
        with urllib.request.urlopen(base + "repodata/repomd.xml", timeout=60) as r:
            repomd = ET.fromstring(r.read())
    except urllib.error.HTTPError as e:
        log(f"no live repository at {base} yet (HTTP {e.code}); starting fresh")
        return
    loc_el = repomd.find("repo:data[@type='primary']/repo:location", NS)
    if loc_el is None or not loc_el.get("href"):
        return
    primary = loc_el.get("href")
    with urllib.request.urlopen(base + primary, timeout=60) as r:
        data = r.read()
    root = ET.fromstring(gzip.decompress(data) if primary.endswith(".gz") else data)

    by_group = {}
    fallback = []
    for pkg in root.iterfind("common:package", NS):
        loc = pkg.find("common:location", NS)
        if loc is None:
            continue
        href = loc.get("href") or ""
        fname = os.path.basename(href)
        if "/" in href.strip("/") or not fname.endswith(".rpm") or fname in skip_names:
            continue  # only plain files in rpm/ itself, not already rebuilt in --new
        name_el = pkg.find("common:name", NS)
        arch_el = pkg.find("common:arch", NS)
        ver_el = pkg.find("common:version", NS)
        if name_el is not None and arch_el is not None and ver_el is not None:
            evr = (ver_el.get("epoch") or "0", ver_el.get("ver") or "0", ver_el.get("rel") or "0")
            by_group.setdefault((name_el.text, arch_el.text), []).append((evr, fname, href))
        else:
            fallback.append((fname, href))

    selected = []
    for entries in by_group.values():
        entries.sort(key=lambda item: _Cmp(item[0]), reverse=True)
        for _, fname, href in (entries[:keep] if keep is not None else entries):
            selected.append((fname, href))
    selected.extend(fallback)

    for fname, href in selected:
        log(f"keeping candidate {fname}")
        fetch(base + href, os.path.join(dest, fname))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--app", required=True, help="package and .repo file name")
    p.add_argument("--url", required=True, help="site URL, no trailing slash")
    p.add_argument("--title", required=True)
    p.add_argument("--summary", default="")
    p.add_argument("--new", required=True, help="directory with the new, signed packages")
    p.add_argument("--site", required=True, help="output directory (created)")
    p.add_argument("--repo-file", required=True)
    p.add_argument("--key", required=True, help="armored public key")
    p.add_argument("--icon", help="SVG icon for the landing page")
    p.add_argument("--prev", help="directory with the previously published packages")
    p.add_argument("--fetch", action="store_true", help="download previous packages from --url")
    p.add_argument("--keep", type=int, default=3)
    p.add_argument("--legacy", default="fedora-{N}",
                   help="legacy path template, {N} is the Fedora release")
    p.add_argument("--legacy-releases", default="44-50", help='"44-50", or "none"')
    a = p.parse_args()

    site_abs = os.path.abspath(a.site)
    parent = os.path.dirname(site_abs)
    os.makedirs(parent, exist_ok=True)
    fpr = fingerprint(a.key)

    rpmdb = tempfile.mkdtemp(prefix=".dnf-repo-rpmdb-")
    stage = tempfile.mkdtemp(prefix=".dnf-repo-stage-", dir=parent)
    os.chmod(stage, 0o755)
    tmp_prev = None
    try:
        pool = os.path.join(stage, "rpm")
        os.makedirs(pool, exist_ok=True)

        # Verify signatures against an isolated rpmdb so host /var/lib/rpm is untouched.
        run("rpm", "--dbpath", rpmdb, "--import", a.key)

        new_files = [f for f in sorted(os.listdir(a.new)) if f.endswith(".rpm")]
        if not new_files:
            sys.exit("no new packages")

        candidates = []  # (path, is_new); prev first so new always wins on duplicate filenames
        prev = a.prev
        if a.fetch and not prev:
            tmp_prev = prev = tempfile.mkdtemp(prefix=".dnf-repo-prev-")
            fetch_previous(a.url, prev, skip_names=set(new_files), keep=a.keep)
        if prev and os.path.isdir(prev):
            for f in sorted(os.listdir(prev)):
                if f.endswith(".rpm"):
                    candidates.append((os.path.join(prev, f), False))
        for f in new_files:
            candidates.append((os.path.join(a.new, f), True))

        groups = {}
        for path, new in candidates:
            name, arch, evr = header(path, rpmdb)
            if name.endswith(("-debuginfo", "-debugsource")):
                continue
            if not signed_ok(path, rpmdb):
                if new:
                    sys.exit(f"{os.path.basename(path)} is not signed with the repository key")
                log(f"dropping {os.path.basename(path)}: not signed with the repository key")
                continue
            groups.setdefault((name, arch), {})[os.path.basename(path)] = (evr, path)

        published_non_src = []
        for (name, arch), files in sorted(groups.items()):
            order = sorted(files.items(), key=lambda kv: _Cmp(kv[1][0]), reverse=True)
            for fname, (evr, path) in order[: a.keep]:
                log(f"publish {fname}")
                shutil.copy2(path, os.path.join(pool, fname))
                if arch != "src":
                    published_non_src.append((evr, fname))
            for fname, _ in order[a.keep:]:
                log(f"prune   {fname}")

        def sign_repomd(repodata):
            repomd = os.path.join(repodata, "repomd.xml")
            run("gpg", "--batch", "--yes", "--detach-sign", "--armor",
                "-u", fpr, "-o", repomd + ".asc", repomd)

        log("createrepo_c rpm/")
        run("createrepo_c", "--general-compress-type", "gz", pool)
        sign_repomd(os.path.join(pool, "repodata"))

        legacy = [] if a.legacy_releases == "none" else range(
            int(a.legacy_releases.split("-")[0]), int(a.legacy_releases.split("-")[-1]) + 1)
        for n in legacy:
            out = os.path.join(stage, a.legacy.format(N=n))
            os.makedirs(out, exist_ok=True)
            log(f"legacy metadata {a.legacy.format(N=n)}/ -> rpm/")
            run("createrepo_c", "--general-compress-type", "gz", "--baseurl", f"{a.url}/rpm/",
                "--outputdir", out, pool, stdout=subprocess.DEVNULL)
            sign_repomd(os.path.join(out, "repodata"))

        shutil.copy2(a.key, os.path.join(stage, KEY_NAME))
        shutil.copy2(a.repo_file, os.path.join(stage, f"{a.app}.repo"))
        if a.icon:
            shutil.copy2(a.icon, os.path.join(stage, "icon.svg"))
        open(os.path.join(stage, ".nojekyll"), "w").close()
        published_non_src.sort(key=lambda item: _Cmp(item[0]))
        ordered_pkgs = [fname for _, fname in published_non_src]
        with open(os.path.join(stage, "index.html"), "w") as f:
            f.write(landing_page(a, fpr, ordered_pkgs))

        backup = None
        if os.path.lexists(site_abs):
            backup = tempfile.mkdtemp(prefix=".dnf-repo-old-", dir=parent)
            os.rmdir(backup)
            os.replace(site_abs, backup)
        os.replace(stage, site_abs)
        if backup:
            shutil.rmtree(backup, ignore_errors=True)
        log(f"site ready in {a.site} (key {fpr})")
    finally:
        shutil.rmtree(rpmdb, ignore_errors=True)
        if tmp_prev:
            shutil.rmtree(tmp_prev, ignore_errors=True)
        if os.path.exists(stage):
            shutil.rmtree(stage, ignore_errors=True)


class _Cmp:
    def __init__(self, evr):
        self.evr = evr

    def __lt__(self, other):
        return rpm.labelCompare(self.evr, other.evr) < 0


def fingerprint(keyfile):
    out = run("gpg", "--batch", "--with-colons", "--import-options", "show-only", "--import",
              keyfile, capture_output=True).stdout
    return next(l.split(":")[9] for l in out.splitlines() if l.startswith("fpr:"))


def landing_page(a, fpr, files):
    e = html.escape
    repo_url = f"{a.url}/{a.app}.repo"
    pkgs = [f for f in files if f.endswith(".rpm") and not f.endswith(".src.rpm")]
    latest = e(pkgs[-1]) if pkgs else ""
    fpr_spaced = " ".join(fpr[i:i + 4] for i in range(0, len(fpr), 4))
    icon = '<img class="icon" src="icon.svg" alt="">' if a.icon else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(a.title)} for Fedora</title>
{'<link rel="icon" href="icon.svg">' if a.icon else ''}
<style>
  :root {{ color-scheme: light dark; --bg: #f6f7f9; --card: #ffffff; --text: #1c1f24; --dim: #5c6470;
          --line: #e2e5ea; --code: #f0f2f5; --accent: #3584e4; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg: #0d0f12; --card: #16191e; --text: #eceff3; --dim: #9aa3ae; --line: #262b33;
            --code: #1e2228; --accent: #62a0ea; }} }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px 16px;
         background: var(--bg); color: var(--text);
         font: 15px/1.55 "Adwaita Sans", "Inter", system-ui, sans-serif; }}
  main {{ width: min(680px, 100%); background: var(--card); border: 1px solid var(--line);
         border-radius: 20px; padding: 28px 24px;
         box-shadow: 0 1px 2px rgba(0,0,0,.06), 0 12px 32px rgba(0,0,0,.08); }}
  header {{ display: flex; gap: 16px; align-items: center; margin-bottom: 18px; }}
  .icon {{ width: 64px; height: 64px; }}
  h1 {{ margin: 0; font-size: 28px; font-weight: 700; letter-spacing: -.01em; }}
  .sub {{ margin: 2px 0 0; color: var(--dim); }}
  h2 {{ margin: 22px 0 8px; font-size: 13px; font-weight: 600; text-transform: uppercase;
        letter-spacing: .06em; color: var(--dim); }}
  pre {{ margin: 0; padding: 14px 16px; overflow-x: auto; background: var(--code);
        border: 1px solid var(--line); border-radius: 13px; font-size: 13px; }}
  code {{ font-family: "Adwaita Mono", ui-monospace, monospace; }}
  .pill {{ display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px;
          background: color-mix(in srgb, var(--accent) 14%, transparent); color: var(--accent);
          font-size: 12px; font-weight: 600; }}
  p.note {{ color: var(--dim); font-size: 13px; margin: 8px 0 0; }}
  .fpr {{ font-family: "Adwaita Mono", ui-monospace, monospace; font-size: 12px; word-break: break-word; }}
  a {{ color: var(--accent); }}
  footer {{ margin-top: 22px; font-size: 13px; color: var(--dim); }}
</style>
</head>
<body>
<main>
  <header>{icon}<div><h1>{e(a.title)}</h1><p class="sub">{e(a.summary) or "DNF repository for Fedora"}</p></div></header>
  <span class="pill">&#10003; Signed packages &middot; any current Fedora</span>
  <h2>Install</h2>
  <pre><code>sudo dnf config-manager addrepo --from-repofile={e(repo_url)}
sudo dnf install {e(a.app)}</code></pre>
  <p class="note">dnf asks once to trust the signing key below. The package keeps its repository
  file up to date from then on.</p>
  <h2>Signing key</h2>
  <p class="fpr"><a href="{KEY_NAME}">{KEY_NAME}</a><br>{e(fpr_spaced)}</p>
  {f'<h2>Latest build</h2><p class="fpr">{latest}</p>' if latest else ''}
  <footer><a href="https://github.com/djshiye/{e(a.url.rsplit('/', 1)[-1])}">Source on GitHub</a></footer>
</main>
</body>
</html>
"""


if __name__ == "__main__":
    main()
