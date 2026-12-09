"""Graphite & amber theme (dark) and Paper & amber theme (light): warm neutrals, one amber accent,
no blue/purple. Call apply("light") BEFORE the UI modules are imported (main.py does this)."""

from . import netinfo

PALETTES = {
    "dark": dict(
        BG="#151514", SIDEBAR="#0F0F0E", SURFACE="#1C1C1A", SURFACE2="#232321", SURFACE3="#2C2C29",
        BORDER="#31312E", BORDER2="#3D3D39", TEXT="#EEEBE4", MUTED="#A09C92", FAINT="#6E6B64",
        ACCENT="#E8A23A", ACCENT_HI="#F3B656", ACCENT_DK="#B77B22", ON_ACCENT="#1B1305",
        GOOD="#86C08A", BAD="#E2685C", WARN="#E8C23A",
        HOVER="#353531", HOVER_BORDER="#4A4A45", PRESSED="#262624", SCROLL_HOVER="#45453F",
        CLIP_BG="#2A2418", CLIP_BORDER="#5A4520", PIECE_DONE="#8A8578",
        KIND=("#E8A23A", "#6CC2A4", "#E6795E", "#B7CB5C", "#E6795E", "#D9C4A0", "#C89A86"),
    ),
    "light": dict(
        BG="#F6F3EC", SIDEBAR="#EDE8DD", SURFACE="#FFFDF8", SURFACE2="#F3EFE6", SURFACE3="#E8E2D6",
        BORDER="#E0D9CB", BORDER2="#CFC6B5", TEXT="#26231D", MUTED="#6C665A", FAINT="#9A9384",
        ACCENT="#C9821A", ACCENT_HI="#DB9530", ACCENT_DK="#9E6512", ON_ACCENT="#FFFDF8",
        GOOD="#3F8A47", BAD="#C4453A", WARN="#B08A10",
        HOVER="#E3DCCD", HOVER_BORDER="#BFB5A2", PRESSED="#D8D0BF", SCROLL_HOVER="#BDB3A0",
        CLIP_BG="#FBEFD9", CLIP_BORDER="#E5C68E", PIECE_DONE="#A9A08E",
        KIND=("#C9821A", "#2F9A78", "#CC5A3E", "#7E9A22", "#CC5A3E", "#9C8456", "#A8705A"),
    ),
}

NAME = "dark"


def apply(name="dark"):
    """Set every colour constant (and the style sheet) for the chosen theme."""
    global NAME, KIND_COLORS, STATUS_COLORS, QSS
    NAME = name if name in PALETTES else "dark"
    p = PALETTES[NAME]
    g = globals()
    for k, v in p.items():
        if k != "KIND":
            g[k] = v
    kinds = (netinfo.ETHERNET, netinfo.WIFI, netinfo.HOTSPOT, netinfo.USB, netinfo.WWAN, netinfo.BLUETOOTH, netinfo.OTHER)
    KIND_COLORS = dict(zip(kinds, p["KIND"]))
    STATUS_COLORS = {
        "Downloading": ACCENT, "Connecting": ACCENT, "Fetching metadata": ACCENT, "Checking": ACCENT,
        "Choose files": ACCENT, "Verifying": ACCENT, "Scheduled": MUTED, "Completed": GOOD, "Seeding": GOOD,
        "Paused": MUTED, "Queued": MUTED, "Failed": BAD,
    }
    QSS = _qss()


KIND_ICONS = {
    netinfo.ETHERNET: "ethernet",
    netinfo.WIFI: "wifi",
    netinfo.HOTSPOT: "phone",
    netinfo.USB: "usb",
    netinfo.WWAN: "signal",
    netinfo.BLUETOOTH: "bluetooth",
    netinfo.OTHER: "network",
}


def _qss():
    return f"""
* {{ outline: none; }}
QWidget {{ background: transparent; color: {TEXT}; font-size: 13px; }}
QMainWindow, #Root {{ background: {BG}; }}
#Sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
#Card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}
#Row {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}
#Row[hover="true"] {{ background: {SURFACE2}; border-color: {BORDER2}; }}
QLabel#H1 {{ font-size: 22px; font-weight: 650; }}
QLabel#H2 {{ font-size: 15px; font-weight: 600; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#Faint {{ color: {FAINT}; font-size: 12px; }}
QLabel#Big {{ font-size: 34px; font-weight: 650; }}
QLabel#Mono {{ font-family: "Cascadia Mono", "JetBrains Mono", "DejaVu Sans Mono", monospace; color: {MUTED}; font-size: 12px; }}

QLineEdit, QPlainTextEdit {{
    background: {SURFACE2}; border: 1px solid {BORDER2}; border-radius: 9px;
    padding: 0 12px; min-height: 40px; selection-background-color: {ACCENT}; selection-color: {ON_ACCENT};
}}
QPlainTextEdit {{ padding: 8px 10px; }}
QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {ACCENT}; background: {SURFACE3}; }}
QLineEdit#Address {{ font-size: 14px; min-height: 46px; padding-left: 40px; border-radius: 11px; }}

QPushButton {{
    background: {SURFACE3}; border: 1px solid {BORDER2}; border-radius: 9px;
    padding: 0 14px; min-height: 36px; font-weight: 550;
}}
QPushButton:hover {{ background: {HOVER}; border-color: {HOVER_BORDER}; }}
QPushButton:pressed {{ background: {PRESSED}; }}
QPushButton:disabled {{ color: {FAINT}; }}
QPushButton#Primary {{ background: {ACCENT}; color: {ON_ACCENT}; border: 1px solid {ACCENT}; font-weight: 650; }}
QPushButton#Primary:hover {{ background: {ACCENT_HI}; border-color: {ACCENT_HI}; }}
QPushButton#Primary:pressed {{ background: {ACCENT_DK}; }}
QPushButton#Ghost {{ background: transparent; border: 1px solid transparent; }}
QPushButton#Ghost:hover {{ background: {SURFACE3}; border-color: {BORDER2}; }}
QPushButton#Icon {{ background: transparent; border: none; border-radius: 8px; min-height: 32px; min-width: 32px; max-width: 32px; padding: 0; }}
QPushButton#Icon:hover {{ background: {SURFACE3}; }}
QPushButton#Nav {{
    background: transparent; border: none; border-radius: 9px; text-align: left;
    padding: 0 14px; min-height: 42px; color: {MUTED}; font-weight: 550; font-size: 14px;
}}
QPushButton#Nav:hover {{ background: {SURFACE2}; color: {TEXT}; }}
QPushButton#Nav:checked {{ background: {SURFACE2}; color: {TEXT}; }}
QPushButton#Seg {{ background: transparent; border: none; border-radius: 7px; min-height: 30px; padding: 0 12px; color: {MUTED}; }}
QPushButton#Seg:hover {{ color: {TEXT}; }}
QPushButton#Seg:checked {{ background: {SURFACE3}; color: {TEXT}; }}
#SegBox {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}
#Chip {{ background: {SURFACE2}; border: 1px solid {BORDER}; border-radius: 13px; }}
#Clip {{ background: {CLIP_BG}; border: 1px solid {CLIP_BORDER}; border-radius: 10px; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {SURFACE3}; border-radius: 3px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: {SCROLL_HOVER}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; }}

QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox {{
    background: {SURFACE2}; border: 1px solid {BORDER2}; border-radius: 8px; padding: 0 8px; min-height: 36px; min-width: 90px;
}}
QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button, QTimeEdit::up-button, QTimeEdit::down-button {{ width: 18px; border: none; background: transparent; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {SURFACE2}; border: 1px solid {BORDER2}; selection-background-color: {SURFACE3}; selection-color: {TEXT}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {BORDER2}; background: {SURFACE2}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QToolTip {{ background: {SURFACE3}; color: {TEXT}; border: 1px solid {BORDER2}; padding: 6px 8px; border-radius: 6px; }}
QDialog {{ background: {BG}; }}
QPushButton#Swatch {{ min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; padding: 0; border-radius: 13px; }}
QMenu {{ background: {SURFACE2}; border: 1px solid {BORDER2}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {SURFACE3}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}
QMessageBox {{ background: {SURFACE}; }}
QFileDialog {{ background: {SURFACE}; }}
QTreeWidget, QTableWidget {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px; gridline-color: {BORDER}; }}
QTreeWidget::item, QTableWidget::item {{ padding: 3px; }}
QTreeWidget::item:selected, QTableWidget::item:selected {{ background: {SURFACE3}; color: {TEXT}; }}
QHeaderView::section {{ background: {SURFACE2}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER}; padding: 6px; font-weight: 600; }}
"""


apply("dark")
