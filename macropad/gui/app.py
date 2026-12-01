"""Macropad settings app: a Qt Quick window over the Controller backend, plus a screenshot harness and
a headless self-test (`--selftest`) that fails on any QML warning."""
from __future__ import annotations

import argparse
import os
import signal
import socket
import sys
import threading
from pathlib import Path

APP_ID = "io.github.djshiye.Macropad"
HERE = Path(__file__).resolve().parent
QML_DIR = HERE / "qml"
DIALOGS = ("identify", "record", "apps", "store", "rename", "delete")


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="macropad-settings", description="Macropad settings")
    ap.add_argument("--socket", help="daemon socket (default $XDG_RUNTIME_DIR/macropad.sock)")
    ap.add_argument("--theme", choices=("dark", "light"), help="force a theme instead of following GNOME")
    ap.add_argument("--selftest", action="store_true",
                    help="load the window offscreen, exercise it briefly and exit non-zero on any QML warning")
    dev = ap.add_argument_group("screenshots (development)")
    dev.add_argument("--screenshot", metavar="PNG", help="render the window to PNG after a delay, then quit")
    dev.add_argument("--size", default="1180x800", help="window size WxH")
    dev.add_argument("--select", default="k1", help="key to select (k1..k6, wheel_left, wheel_press, wheel_right)")
    dev.add_argument("--layer", type=int, default=None, help="layer to show")
    dev.add_argument("--hardware", action="store_true", help="open the Pad hardware section")
    dev.add_argument("--open-step", type=int, default=-1, help="expand this chain step")
    dev.add_argument("--dialog", choices=DIALOGS, help="open a dialog for the screenshot")
    dev.add_argument("--delay-ms", type=int, default=1500)
    return ap.parse_args(argv)


def find_icon() -> Path:
    for base in (HERE.parent.parent / "build-aux", Path("/usr/share/icons/hicolor/scalable/apps")):
        p = base / f"{APP_ID}.svg"
        if p.is_file():
            return p
    return HERE.parent.parent / "build-aux" / f"{APP_ID}.svg"


def make_icon_provider():
    """image://appicon/<Icon= value>: an app's icon from the icon theme or an absolute path."""
    from PySide6.QtCore import QSize, Qt
    from PySide6.QtGui import QIcon, QPixmap
    from PySide6.QtQuick import QQuickImageProvider

    class AppIcons(QQuickImageProvider):
        def __init__(self):
            super().__init__(QQuickImageProvider.ImageType.Pixmap)

        def requestPixmap(self, name, size, requested):
            want = (requested if requested.isValid() and requested.width() > 0 and requested.height() > 0
                    else QSize(64, 64))
            icon = QIcon(name) if name.startswith("/") else QIcon.fromTheme(name)
            pm = icon.pixmap(want) if not icon.isNull() else QPixmap()
            if pm.isNull():
                pm = QPixmap(want)
                pm.fill(Qt.GlobalColor.transparent)
            if size is not None:
                size.setWidth(pm.width())
                size.setHeight(pm.height())
            return pm
    return AppIcons()


def qml_digest() -> str:
    import hashlib
    h = hashlib.sha256()
    for p in sorted(QML_DIR.rglob("*")):
        if p.is_file():
            h.update(p.name.encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:12]


def setup_fonts(app):
    from PySide6.QtGui import QFont, QFontDatabase
    families = set(QFontDatabase.families())
    for name in ("Adwaita Sans", "Inter", "Cantarell"):
        if name in families:
            f = QFont(name)
            f.setPixelSize(13)
            app.setFont(f)
            return name
    return app.font().family()


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.selftest:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    cache_root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    # Qt's QML disk cache trusts source mtimes, but RPM clamps them to the build day, so two releases
    # built the same day would share stale bytecode. Key the cache by the QML sources' content.
    os.environ.setdefault("QML_DISK_CACHE_PATH", str(cache_root / "macropad" / f"qmlcache-{qml_digest()}"))

    try:
        from PySide6.QtCore import QSocketNotifier, QTimer, QUrl, QtMsgType, qInstallMessageHandler
        from PySide6.QtGui import QGuiApplication, QIcon
        from PySide6.QtQml import QQmlApplicationEngine
        from PySide6.QtQuickControls2 import QQuickStyle
    except ImportError:
        print("macropad-settings needs PySide6: sudo dnf install python3-pyside6", file=sys.stderr)
        return 1

    collect_warnings = args.selftest or bool(args.screenshot)
    warnings = []

    def on_message(mode, ctx, msg):
        if collect_warnings and mode in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
            qml = (ctx.file or "").endswith(".qml") or msg.startswith("qml:") or ".qml:" in msg
            if qml:
                warnings.append(msg)
        if mode != QtMsgType.QtDebugMsg or os.environ.get("MACROPAD_DEBUG"):
            loc = f"{ctx.file}:{ctx.line}: " if ctx.file else ""
            print(f"{loc}{msg}", file=sys.stderr, flush=True)
    qInstallMessageHandler(on_message)

    errors = []
    default_hook = sys.excepthook

    def on_exception(*exc):
        errors.append(exc)          # an exception in a slot or callback fails --selftest and --screenshot
        default_hook(*exc)
    sys.excepthook = on_exception

    QGuiApplication.setApplicationName("Macropad")
    QGuiApplication.setApplicationDisplayName("Macropad")
    QGuiApplication.setDesktopFileName(APP_ID)
    app = QGuiApplication(sys.argv[:1])
    QQuickStyle.setStyle("Basic")
    setup_fonts(app)

    from .appearance import Appearance, LiquidGlass
    from .backend import Controller
    from .ipc import DaemonLink

    appearance = Appearance(args.theme)
    QIcon.setThemeName(appearance.icon_theme or "Adwaita")
    QIcon.setFallbackThemeName("hicolor")
    icon_path = find_icon()
    app.setWindowIcon(QIcon(str(icon_path)))

    engine = QQmlApplicationEngine()
    engine.addImageProvider("appicon", make_icon_provider())
    appearance.setParent(engine)
    glass = LiquidGlass(parent=engine)
    link = DaemonLink(args.socket)
    backend = Controller(link, parent=engine)
    if args.selftest:
        backend._save_fn = lambda cfg: None
    if args.layer is not None:
        backend.selectLayer(args.layer)
    if args.select != "k1":
        backend.selectControl(args.select)
    if args.open_step >= 0:
        backend.setOpenStep(args.open_step)
        backend._rebuild()

    engine.addImportPath(str(QML_DIR))
    ctx = engine.rootContext()
    ctx.setContextProperty("backend", backend)
    ctx.setContextProperty("appearance", appearance)
    ctx.setContextProperty("liquidGlass", glass)
    ctx.setContextProperty("iconUrl", QUrl.fromLocalFile(str(icon_path)))
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    if not engine.rootObjects():
        return 1
    win = engine.rootObjects()[0]
    if args.screenshot or args.selftest or args.size != parse_args([]).size:
        w, h = (int(v) for v in args.size.lower().split("x"))
        win.setWidth(w)
        win.setHeight(h)
    if args.hardware:
        backend.hardwareOpen = True
    if args.dialog:
        QTimer.singleShot(300, lambda: win.openDialog(args.dialog))

    appearance.watch()
    glass.watch()
    backend.start()
    win.show()

    app.aboutToQuit.connect(backend.flush)
    app.aboutToQuit.connect(appearance.shutdown)

    sig_r = sig_w = None
    old_wakeup = -1
    old_sigint = None
    if threading.current_thread() is threading.main_thread():
        sig_r, sig_w = socket.socketpair()
        sig_r.setblocking(False)
        sig_w.setblocking(False)
        old_wakeup = signal.set_wakeup_fd(sig_w.fileno(), warn_on_full_buffer=False)
        notifier = QSocketNotifier(sig_r.fileno(), QSocketNotifier.Type.Read, app)

        def on_signal():
            try:
                sig_r.recv(64)
            except OSError:
                pass
            app.quit()

        notifier.activated.connect(on_signal)
        old_sigint = signal.signal(signal.SIGINT, lambda *_: None)

    if args.selftest:
        def exercise():
            # Walk through every key, every action type and the dialogs, so lazily created QML is loaded too.
            backend._save_fn = lambda cfg: None
            for cid in [c["id"] for c in backend.cfg["controls"]]:
                backend.selectControl(cid)
            backend.selectControl("k1")
            for t in [t["id"] for t in backend.editor["types"]]:
                backend.setType(t)
                app.processEvents()
            backend.setType("sequence")
            for t in [t["id"] for t in backend.editor["stepTypes"]]:
                backend.addStep(t)
                app.processEvents()
            backend.setOpenStep(0)
            backend._rebuild()
            backend.hardwareOpen = True
            for d in DIALOGS:
                win.openDialog(d)
                app.processEvents()
                win.closeDialogs()
            for w in (1180, 720, 560):
                win.setWidth(w)
                app.processEvents()

        def finish():
            if warnings or errors:
                print(f"selftest FAILED: {len(warnings)} QML warning(s), {len(errors)} Python error(s)",
                      file=sys.stderr)
                app.exit(1)
            else:
                print("selftest ok: no QML warnings or Python errors", flush=True)
                app.exit(0)
        QTimer.singleShot(400, exercise)
        QTimer.singleShot(1800, finish)
    elif args.screenshot:
        def grab():
            img = win.grabWindow()
            ok = img.save(args.screenshot)
            print(f"screenshot {'saved' if ok else 'FAILED'}: {args.screenshot} {img.width()}x{img.height()}",
                  flush=True)
            app.exit(0 if ok and not warnings and not errors else 2)
        QTimer.singleShot(args.delay_ms, grab)

    try:
        return app.exec()
    finally:
        if sig_r is not None:
            if old_sigint is not None:
                signal.signal(signal.SIGINT, old_sigint)
            signal.set_wakeup_fd(old_wakeup)
            sig_r.close()
            sig_w.close()


if __name__ == "__main__":
    sys.exit(main())
