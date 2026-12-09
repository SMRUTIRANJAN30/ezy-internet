"""Renders the app logo to assets/ezy.ico and assets/ezy.png (used by the build scripts)."""
import os, sys
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
from ezy.icons import logo_pixmap
os.makedirs("assets", exist_ok=True)
logo_pixmap(256, 1.0).save("assets/ezy.png")
logo_pixmap(256, 1.0).save("assets/ezy.ico")
print("icon written")
