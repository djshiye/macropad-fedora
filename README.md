# Macropad

Rebind the 6 keys + scroll wheel of the SDINNOVATION SIDE-KEYBOARD (USB `0816:246f`) on GNOME/Wayland.

A small daemon grabs the pad exclusively (its original keys no longer reach apps) and runs
the action you assigned instead. The **Macropad** app (in the app grid) edits the bindings.

![Macropad settings, dark](docs/screenshots/main-dark.png)

The app follows GNOME's dark/light style and accent colour (and the Liquid Glass theme's colours
when `~/.config/liquid-glass/tokens-*.json` exist), and turns animations off when GNOME's are off.
More screenshots, in both styles, are in [`docs/screenshots/`](docs/screenshots/).

## Actions
| Type | Value example |
|---|---|
| Keyboard shortcut | `ctrl+shift+t`, `super+e`, `playpause`, `print`; sequences: `ctrl+a ctrl+c sleep:100 ctrl+v` |
| Type text | any text (non-ASCII goes via clipboard + Ctrl+V) |
| Run command | `nautilus ~/Downloads`, `playerctl next` (run with `sh -c`) |
| Launch app | picked from installed apps |
| Open URL / file | `https://…`, `~/Documents/notes.md` |
| Open terminal | new Ptyxis window in a folder, optionally running a command (e.g. `~/Coding/macropad` + `claude`) |
| Chain of steps | several of the above in order, with **Wait** steps in between; any action's **Add another step** turns it into a chain |
| Switch layer | next / previous / a specific layer |
| Original key | send what the pad sends natively (wheel = volume) |

**Layers** give you 6 keys × N pages. Bindings on non-base layers fall back to the base layer
unless overridden ("Same as base layer").

## Identify keys
Header button **Identify keys** walks you through pressing each physical key / wheel direction so the
on-screen layout matches the pad. Each on-screen key keeps its action.

## Storing on the pad itself
For a key whose action is a **keyboard shortcut** (single combo, e.g. `ctrl+shift+t`) or media key, the
editor's “Pad hardware” row can write it into the pad's own memory, so it works on any computer.
Writes go through `macropad/board.py`, which only allows read commands plus the single-key write
(command 16) and verifies every write by reading it back. Firmware-update (0x55/0x5A) and
factory-reset (15/255) commands are refused. “Factory default” restores one key from the pad's own
factory table. Protocol: https://github.com/parsaj-dev/sdcx-keypad (docs/PROTOCOL.md).

## Security
- `audit/board_dump.py` dumps everything the pad stores (read-only); last result in `audit/board_dump.txt`
  (plain keymaps, empty macro area, no URL feature). The firmware itself can't be read over USB.
- The daemon grabs the pad exclusively; input that doesn't match a known key is blocked and raises a
  desktop warning.

## Files
- `~/.config/macropad/config.json` — config (edited by the app; hand edits are picked up within 2 s)
- `macropad/daemon.py` — grabber/remapper, installed as `/usr/libexec/macropad-daemon` and run by the
  per-user service `macropad.service` (`systemctl --user status macropad`, `journalctl --user -u macropad -f`)
- `macropad/gui/` — settings app (`macropad-settings`), PySide6 + Qt Quick: `app.py` starts it, `appearance.py`
  tracks GNOME style/accent/Liquid Glass tokens, `backend.py` is what the QML talks to, `model.py` holds the
  editing rules, `ipc.py` talks to the daemon over `$XDG_RUNTIME_DIR/macropad.sock`, `desktop_apps.py` lists
  installed apps, `qml/` is the interface (`qml/Macropad/Theme.qml` holds the design tokens, shared with the look of audius)
- `build-aux/` — RPM spec, user service, preset (`80-macropad.preset`), udev rule (gives the logged-in user access to
  the pad), desktop file, AppStream metainfo (`io.github.djshiye.Macropad.metainfo.xml`), icon, the `.repo` file, and
  the scripts CI uses to publish (`dnf-repo.py`) and test (`verify-install.sh`) the repository

## Install
Every push to `main` builds one signed RPM in GitHub Actions and publishes it as a signed DNF
repository on GitHub Pages. The same package works on every current Fedora release (it runs on
whatever Python 3 the system has), so there is nothing to pick:

```sh
sudo dnf config-manager addrepo --from-repofile=https://djshiye.github.io/macropad-fedora/macropad.repo
sudo dnf install macropad
```

dnf asks once to trust the signing key (`RPM-GPG-KEY-djshiye`, also at
`https://djshiye.github.io/macropad-fedora/RPM-GPG-KEY-djshiye`). The package installs its own
`/etc/yum.repos.d/macropad.repo` and the key, so the repository stays configured from then on;
if you added the old per-Fedora repository, the next install or upgrade replaces it.

`dnf upgrade` keeps it current, and upgrades restart the running service. The service runs per user (it
needs your session to press keys, open apps and show notifications) and is enabled for every user.

To try changes from a checkout without packaging: `systemctl --user stop macropad`, then run
`./macropad-daemon` and `./macropad-settings` from the repository.

Working on the settings app without the pad:

```sh
python3 -m unittest discover -s tests -t .              # backend and logic tests
QT_QPA_PLATFORM=offscreen ./macropad-settings --selftest # opens every screen headless; fails on any QML warning
systemctl --user stop macropad                           # avoid mock_daemon replacing the live daemon's socket
python3 tools/mock_daemon.py &                           # a stand-in for the daemon's socket (or use XDG_RUNTIME_DIR=/tmp/mp)
tools/screenshots.sh                                     # dark and light screenshots into docs/screenshots/
```

## Notes
- Terminal commands run in an interactive shell (`$SHELL -ic`) so `~/.bashrc` PATH entries apply.
  The terminal binary is the `terminal` key in config.json (default `ptyxis`, which runs `-d DIR -- CMD`,
  or `-d DIR --new-window` with no command; also supports `gnome-terminal`, `kgx`, `konsole`, `kitty`, `alacritty`, `foot`, and `wezterm`).
- In a chain, typing steps go to whatever window has focus; add a Wait after opening a window before typing into it.
- Output is serialized: a long `sleep:` in one sequence delays other keys until it finishes.
