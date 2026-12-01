%global app_id io.github.djshiye.Macropad
# One package for every Fedora: the code lives in %%{_datadir}/%%{name} (not in a
# python3.X site-packages) and runs on the system's /usr/bin/python3, so nothing
# may pin a Python version. Nothing should generate one; this is the safety net.
%global __requires_exclude ^python\\(abi\\)
%global __brp_python_bytecompile %{nil}

Name:           macropad
Version:        1.1.2
# CI appends .<commit count> so every build from main is a newer release.
Release:        1%{?release_suffix}%{?dist}
Summary:        Rebind the keys and wheel of the SDINNOVATION 6-key macro pad

License:        MIT
URL:            https://github.com/djshiye/macropad-fedora
Source0:        %{name}-%{version}.tar.gz
# The public package signing key; CI exports it from the signing secret.
Source1:        RPM-GPG-KEY-djshiye
BuildArch:      noarch

BuildRequires:  python3
# for the import check in %%check
BuildRequires:  python3-evdev
BuildRequires:  desktop-file-utils
BuildRequires:  appstream
BuildRequires:  systemd-rpm-macros

# The settings app: PySide6 with Qt Quick (QtQuick, Controls, Shapes, Effects, Dialogs)
Requires:       python3-pyside6
Requires:       python3-evdev
Requires:       hicolor-icon-theme
# Tools the daemon runs for notifications, apps, files and pasting text
Requires:       /usr/bin/notify-send
Requires:       xdg-utils
Requires:       wl-clipboard
Requires:       /usr/bin/gtk-launch
Recommends:     ptyxis

%description
A small per-user daemon grabs the SDINNOVATION SIDE-KEYBOARD (USB 0816:246f)
and runs the action bound to each key and wheel direction: shortcuts, text,
commands, apps, terminals, layer switches or chains of steps. The Macropad
app (Qt Quick) edits the bindings and can store shortcuts in the pad's own
memory.

%prep
%autosetup -n %{name}-%{version}

%build

%install
# The whole package tree (subpackages and data files included).
install -d %{buildroot}%{_datadir}/%{name}
cp -a macropad %{buildroot}%{_datadir}/%{name}/
find %{buildroot}%{_datadir}/%{name} -name __pycache__ -prune -exec rm -rf {} +
find %{buildroot}%{_datadir}/%{name} -type d -exec chmod 0755 {} +
find %{buildroot}%{_datadir}/%{name} -type f -exec chmod 0644 {} +

install -d %{buildroot}%{_bindir} %{buildroot}%{_libexecdir}
printf '#!/usr/bin/python3 -sP\nimport sys\nsys.path.insert(0, "%{_datadir}/%{name}")\nfrom macropad.gui import main\nmain()\n' > %{buildroot}%{_bindir}/macropad-settings
printf '#!/usr/bin/python3 -sP\nimport sys\nsys.path.insert(0, "%{_datadir}/%{name}")\nfrom macropad.daemon import main\nmain()\n' > %{buildroot}%{_libexecdir}/macropad-daemon
chmod 0755 %{buildroot}%{_bindir}/macropad-settings %{buildroot}%{_libexecdir}/macropad-daemon

install -Dpm 0644 build-aux/macropad.service %{buildroot}%{_userunitdir}/macropad.service
install -Dpm 0644 build-aux/80-macropad.preset %{buildroot}%{_userpresetdir}/80-macropad.preset
install -Dpm 0644 build-aux/70-macropad.rules %{buildroot}%{_udevrulesdir}/70-macropad.rules
install -Dpm 0644 build-aux/%{app_id}.desktop %{buildroot}%{_datadir}/applications/%{app_id}.desktop
install -Dpm 0644 build-aux/%{app_id}.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/%{app_id}.svg
install -Dpm 0644 build-aux/%{app_id}.metainfo.xml %{buildroot}%{_metainfodir}/%{app_id}.metainfo.xml
# The DNF repository definition and its signing key, so the repository keeps itself configured.
install -Dpm 0644 build-aux/%{name}.repo %{buildroot}%{_sysconfdir}/yum.repos.d/%{name}.repo
install -Dpm 0644 %{SOURCE1} %{buildroot}%{_sysconfdir}/pki/rpm-gpg/RPM-GPG-KEY-djshiye-%{name}
sed -i 's|^gpgkey=\(.*\)|gpgkey=file://%{_sysconfdir}/pki/rpm-gpg/RPM-GPG-KEY-djshiye-%{name}\n       \1|' \
    %{buildroot}%{_sysconfdir}/yum.repos.d/%{name}.repo

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/%{app_id}.desktop
appstreamcli validate --no-net --explain %{buildroot}%{_metainfodir}/%{app_id}.metainfo.xml
PYTHONPATH=%{buildroot}%{_datadir}/%{name} /usr/bin/python3 -c "import macropad.config, macropad.keys, macropad.board, macropad.daemon, macropad.gui.model, macropad.gui.desktop_apps"
test -f %{buildroot}%{_datadir}/%{name}/macropad/gui/qml/Main.qml
test -f %{buildroot}%{_datadir}/%{name}/macropad/gui/qml/Macropad/qmldir

%post
%systemd_user_post macropad.service
# Apply the udev rule now so the pad, uinput and hidraw are usable without a reboot.
udevadm control --reload >/dev/null 2>&1 || :
modprobe -q uinput >/dev/null 2>&1 || :
udevadm trigger --subsystem-match=misc --sysname-match=uinput >/dev/null 2>&1 || :
udevadm trigger --subsystem-match=input --subsystem-match=hidraw \
    --property-match=ID_VENDOR_ID=0816 --property-match=ID_MODEL_ID=246f >/dev/null 2>&1 || :
udevadm settle --timeout=5 >/dev/null 2>&1 || :
# First install: start the service for logged-in graphical users.
# (A personal package: the preset above enables it for future logins.)
if [ $1 -eq 1 ]; then
    for unit in $(systemctl list-units 'user@*.service' --state=running --no-legend --plain 2>/dev/null | cut -d' ' -f1); do
        uid=${unit#user@}; uid=${uid%%.service}
        case "$uid" in ''|*[!0-9]*) continue ;; esac
        [ "$uid" -ge 1000 ] || continue
        systemctl --user -M "$uid@" is-active -q graphical-session.target || continue
        systemctl --user -M "$uid@" daemon-reload >/dev/null 2>&1 || :
        systemctl --user -M "$uid@" start macropad.service >/dev/null 2>&1 || :
    done
fi

%preun
%systemd_user_preun macropad.service

%postun
%systemd_user_postun_with_restart macropad.service

%files
%license LICENSE
%doc README.md
%{_datadir}/%{name}/
%{_bindir}/macropad-settings
%{_libexecdir}/macropad-daemon
%{_userunitdir}/macropad.service
%{_userpresetdir}/80-macropad.preset
%{_udevrulesdir}/70-macropad.rules
%{_datadir}/applications/%{app_id}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{app_id}.svg
%{_metainfodir}/%{app_id}.metainfo.xml
# Plain %%config, not noreplace: an upgrade replaces an older hand-added copy
# (saved as .rpmorig/.rpmsave), which is how users of the old per-Fedora
# repository move to the signed one.
%config %{_sysconfdir}/yum.repos.d/%{name}.repo
%{_sysconfdir}/pki/rpm-gpg/RPM-GPG-KEY-djshiye-%{name}

%changelog
* Tue Dec 01 2026 Dino Klisura <115914552+djshiye@users.noreply.github.com> - 1.1.2-1
- Daemon and hardware reliability: event-driven inotify hotplug/config watching, grab/FD leak fixes, safe task/key-up cleanup on shutdown, serialized non-ASCII clipboard paste, HID read/ACK hardening, atomic config saves, and layer-ID preservation on reload
- Settings app: live app/layer/step state syncing, live Liquid Glass token reloads, serialized board access, keyboard navigation and popover bounds fixes, and QML/appearance rendering optimizations
- Packaging, tooling, and tests: isolated DNF repo assembly and atomic updates, safer graphical-session post-install service startup, systemd ExecReload support, mock daemon protocol alignment, and expanded regression tests (107 passing)

* Mon Nov 30 2026 Dino Klisura <115914552+djshiye@users.noreply.github.com> - 1.1.1-1
- Daemon reliability: stable layer IDs, true press/release passthrough, clipboard restore for non-ASCII text, multi-terminal support, and hotplug/reload fixes
- Settings app: live shortcut validation and preview, lone-modifier recording, per-step Test and Duplicate buttons, safe startup on corrupt config, and non-disruptive layer sync
- Add unit tests for keys, board encoding, config migration, and daemon logic

* Wed Nov 04 2026 Dino Klisura <115914552+djshiye@users.noreply.github.com> - 1.1.0-1
- One package for every Fedora release: installed under /usr/share/macropad, runs on any Python 3
- Signed packages and repository metadata; the package installs its own repository file and key
- New settings app built with Qt Quick (PySide6) in the audius look: follows the GNOME
  dark/light style and accent colour, replaces the GTK 4 / libadwaita app

* Wed Nov 04 2026 Dino Klisura <115914552+djshiye@users.noreply.github.com> - 1.0.1-1
- Build for Fedora 45 (Python 3.15) as well as Fedora 44

* Tue Oct 06 2026 djshiye <dreamfantom16@gmail.com> - 1.0.0-1
- First packaged release: per-user service, udev rule and app installed under /usr
