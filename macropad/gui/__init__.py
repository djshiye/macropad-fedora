"""Macropad settings app (PySide6 + Qt Quick)."""


def main(argv=None):
    """Entry point for the launchers: runs the app and exits with its status. Qt is imported only
    when this is called, so `import macropad.gui` stays cheap."""
    from .app import main as run
    raise SystemExit(run(argv))
