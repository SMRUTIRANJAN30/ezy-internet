"""Ezy Internet - multi-connection download manager (Windows / Linux)."""

import json
import os
import sys

if getattr(sys, "frozen", False):
    os.chdir(os.path.dirname(sys.executable))


def _settings():
    from ezy.manager import CONFIG_DIR
    try:
        return json.loads((CONFIG_DIR / "settings.json").read_text("utf-8"))
    except Exception:
        return {}


def main():
    # command-line control of the running app:  EzyInternet --cli status
    if "--cli" in sys.argv:
        from ezy import cli
        i = sys.argv.index("--cli")
        sys.exit(cli.main(sys.argv[i + 1:]))

    # already running? hand over the links (magnet click, "Open with", second launch) and quit
    from ezy import api
    conf = _settings()
    args = [os.path.abspath(a) if os.path.isfile(a) else a for a in sys.argv[1:] if not a.startswith("--")]
    if api.send_to_running(int(conf.get("api_port", 17780)), args):
        return

    # theme and language must be chosen before any screen is built
    from ezy import i18n
    from ezy import theme as T
    T.apply(conf.get("theme", "dark"))
    i18n.set_language(conf.get("language", "en"))

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QFont, QPalette
    from PySide6.QtWidgets import QApplication

    from ezy import APP_NAME
    from ezy.icons import app_icon
    from ezy.manager import Manager
    from ezy.window import MainWindow

    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("EzyInternet.App")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())

    pal = QPalette()
    for role, col in ((QPalette.Window, T.BG), (QPalette.Base, T.SURFACE2), (QPalette.AlternateBase, T.SURFACE),
                      (QPalette.Text, T.TEXT), (QPalette.WindowText, T.TEXT), (QPalette.Button, T.SURFACE3),
                      (QPalette.ButtonText, T.TEXT), (QPalette.Highlight, T.ACCENT), (QPalette.HighlightedText, T.ON_ACCENT),
                      (QPalette.ToolTipBase, T.SURFACE3), (QPalette.ToolTipText, T.TEXT), (QPalette.PlaceholderText, T.FAINT)):
        pal.setColor(role, QColor(col))
    app.setPalette(pal)

    f = QFont()
    f.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Nirmala UI", "Inter", "Cantarell", "Ubuntu", "Noto Sans",
                   "Noto Sans Devanagari", "DejaVu Sans"])
    f.setPointSizeF(10)
    app.setFont(f)
    app.setStyleSheet(T.QSS)

    mgr = Manager()
    win = MainWindow(mgr)
    if "--minimized" in sys.argv and win.tray:
        win.hide()          # started with Windows: wait quietly in the tray
    else:
        win.show()
    # anything passed on the command line (a link, magnet or .torrent) is added straight away
    for arg in args:
        win.external_add(arg, {})
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
