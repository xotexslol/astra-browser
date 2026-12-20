"""Генерация QSS-темы из настроек (акцент, стекло, радиус, компактность)."""
from string import Template

from PySide6.QtGui import QColor


def hex_to_rgb(value: str):
    h = str(value or "#8B5CF6").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) != 6:
        h = "8B5CF6"
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return 139, 92, 246


def rgba(value: str, alpha: float) -> str:
    r, g, b = hex_to_rgb(value)
    return "rgba(%d,%d,%d,%.3f)" % (r, g, b, max(0.0, min(1.0, alpha)))


def accent_qcolor(settings) -> QColor:
    r, g, b = hex_to_rgb(settings.get("accent", "#8B5CF6"))
    return QColor(r, g, b)


_QSS = Template("""
* { outline: none; }
QWidget { color: $text; font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif; font-size: ${font_size}px; }
QFrame#AppRoot { background-color: $bg; border: 1px solid $accent_line; border-radius: ${win_r}px; }
QFrame#AppRoot[maximized="true"] { border-radius: 0px; }
QWidget#topStrip { background-color: $chrome; border-bottom: 1px solid $brd; }
QWidget#topStrip[chromeTabs="true"] { background-color: $tabbar; border-bottom: none; border-top-left-radius: ${win_r}px; border-top-right-radius: ${win_r}px; }
QLabel#appName { color: $text; font-size: 13px; font-weight: 600; letter-spacing: 1px; }
QWidget#toolbar { background-color: $chrome; border-bottom: 1px solid $brd; }
QWidget#toolbar QToolButton { border-radius: 11px; padding: 0; }
QWidget#dock { background-color: $dock; border-right: 1px solid $brd; }
QWidget#tabsCol { background-color: $dock; border-right: 1px solid $brd; }
QWidget#addressCol { background-color: $dock; border-right: 1px solid $brd; }
QFrame#contentHost { background-color: $bg; }

QToolButton { background: transparent; border: none; border-radius: 11px; padding: 0; }
QToolButton:hover { background: $accent_soft; }
QToolButton:pressed { background: $accent_mid; }
QToolButton:disabled { background: transparent; }

QToolButton#navBtn { min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px; }
QToolButton#navBtn:hover { background: $accent_soft; }
QToolButton#navBtn:pressed { background: $accent_mid; }

QToolButton#toolBtn { min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px; }
QToolButton#toolBtn:hover { background: $accent_soft; }
QToolButton#toolBtn:pressed { background: $accent_mid; }
QToolButton#toolBtn[active="true"] { background: $accent_soft; }

QToolButton#dockBtn { min-width: 40px; max-width: 40px; min-height: 40px; max-height: 40px; border-radius: 13px; }
QToolButton#dockBtn:hover { background: $accent_soft; }
QToolButton#dockBtn[active="true"] { background: $accent_soft; border: 1px solid $accent_line; }

QToolButton#winBtn { min-width: 42px; max-width: 42px; min-height: 34px; max-height: 34px; border-radius: 10px; }
QToolButton#winBtn:hover { background: rgba(255,255,255,0.09); }
QToolButton#winBtn:pressed { background: rgba(255,255,255,0.15); }
QToolButton#winBtnClose { min-width: 42px; max-width: 42px; min-height: 34px; max-height: 34px; border-radius: 10px; }
QToolButton#winBtnClose:hover { background: rgba(255,77,109,0.9); }
QToolButton#winBtnClose:pressed { background: rgba(255,77,109,0.7); }

QToolButton#addTabBtn { min-width: 32px; max-width: 32px; min-height: 32px; max-height: 32px; border-radius: 10px; }
QToolButton#addTabBtn:hover { background: $accent_soft; }

QFrame#sidePanel { background-color: $panel_bg; border-left: 1px solid $accent_line; }
QFrame#sidePanel QLabel { background: transparent; }
QToolButton#sideAppBtn { min-width: 36px; max-width: 36px; min-height: 34px; max-height: 34px; border-radius: 10px; }
QToolButton#sideAppBtn:hover { background: $accent_soft; }
QToolButton#sideAppBtn[active="true"] { background: $accent_soft; border: 1px solid $accent_line; }

QLineEdit#omnibox {
    background-color: $glass;
    border: 1px solid $brd;
    border-radius: $input_r;
    padding: 0 14px;
    color: $text;
    font-size: ${font_size}px;
    selection-background-color: $accent_mid;
    selection-color: #ffffff;
}
QLineEdit#omnibox:hover { border: 1px solid $brd_strong; }
QLineEdit#omnibox:focus { border: 1px solid $accent_line; background-color: $glass_strong; }

QToolButton#engineBtn {
    min-height: 34px; max-height: 34px; padding: 0 12px 0 12px;
    border-radius: $input_r; border: 1px solid $brd;
    background-color: $glass; color: $text_dim;
    font-size: ${tab_font}px; font-weight: 600;
}
QToolButton#engineBtn:hover { color: $text; border-color: $accent_line; background-color: $accent_soft; }
QToolButton#engineBtn::menu-indicator { image: none; width: 0px; }
QMenu { background-color: #15131f; border: 1px solid $accent_line; border-radius: 10px; padding: 6px; color: $text; }
QMenu::item { padding: 7px 20px 7px 14px; border-radius: 7px; background: transparent; }
QMenu::item:selected { background-color: $accent_soft; color: $text; }

QFrame#tabItem {
    background-color: transparent;
    border: 1px solid transparent;
    border-bottom: none;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    border-bottom-left-radius: 0px;
    border-bottom-right-radius: 0px;
}
QFrame#tabItem[active="false"]:hover { background-color: rgba(255,255,255,0.07); }
QFrame#tabItem[active="true"] { background-color: $tab_active; border: 1px solid $brd; border-bottom: none; }
QFrame#tabItem QLabel { color: $text_dim; font-size: ${tab_font}px; background: transparent; }
QFrame#tabItem[active="true"] QLabel { color: $text; }
QToolButton#tabClose { min-width: 20px; max-width: 20px; min-height: 20px; max-height: 20px; border-radius: 10px; }
QToolButton#tabClose:hover { background-color: rgba(255,255,255,0.16); }

QFrame#limiterPanel { background-color: $glass_strong; border-left: 1px solid $accent_line; }
QFrame#limiterPanel QLabel { background: transparent; }
QLabel#panelTitle { font-size: 17px; font-weight: 600; color: $text; }
QLabel#panelSub { font-size: 12px; color: $text_dim; }
QLabel#statLabel { font-size: 11px; color: $text_dim; }
QLabel#statValue { font-size: 22px; font-weight: 600; color: $text; }
QLabel#statHint { font-size: 11px; color: $text_dim; }
QLabel#infoLabel { font-size: 12px; color: $text_dim; }
QLabel#limitValue { font-size: 12px; font-weight: 600; color: $accent; }
QFrame#statCard { background-color: rgba(255,255,255,0.045); border: 1px solid $brd; border-radius: $card_r; }
QFrame#statCard[alert="true"] { border: 1px solid rgba(255,77,109,0.65); background-color: rgba(255,77,109,0.10); }

QProgressBar#meter { background-color: rgba(255,255,255,0.08); border: none; border-radius: 4px; min-height: 8px; max-height: 8px; text-align: center; color: transparent; }
QProgressBar#meter::chunk { border-radius: 4px; background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent, stop:1 $accent_softest); }
QProgressBar#meter[alert="true"]::chunk { background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ff4d6d, stop:1 #ff8fa3); }

QSlider#limitSlider::groove:horizontal { height: 5px; background: rgba(255,255,255,0.12); border-radius: 3px; }
QSlider#limitSlider::sub-page:horizontal { background: $accent; border-radius: 3px; }
QSlider#limitSlider::handle:horizontal { width: 16px; height: 16px; margin: -6px 0; border-radius: 9px; background: #ffffff; border: 2px solid $accent; }

QToolButton#panelClose { min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px; border-radius: 11px; }
QToolButton#panelClose:hover { background-color: rgba(255,77,109,0.22); }

QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 0; }
QScrollBar::handle:vertical { background: rgba(255,255,255,0.14); border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: $accent_mid; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 9px; margin: 0; }
QScrollBar::handle:horizontal { background: rgba(255,255,255,0.14); border-radius: 4px; min-width: 28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

QToolTip { background-color: #17142a; color: $text; border: 1px solid $accent_line; padding: 6px 9px; border-radius: 6px; }
""")


def build_qss(settings) -> str:
    accent = settings.get("accent", "#8B5CF6")
    glass = float(settings.get("glassOpacity", 0.55))
    chrome_op = float(settings.get("chromeOpacity", 0.92))
    radius = int(settings.get("radius", 16))
    font_size = int(settings.get("fontSize", 13))
    win_r = int(settings.get("windowRadius", 12))
    chrome = rgba("#181626", chrome_op)
    tabbar = rgba("#0B0A14", chrome_op)
    tab_active = rgba("#1D1A2E", min(1.0, chrome_op + 0.06))
    return _QSS.substitute(
        accent=accent,
        accent_soft=rgba(accent, 0.18),
        accent_mid=rgba(accent, 0.36),
        accent_line=rgba(accent, 0.46),
        accent_softest=rgba(accent, 0.62),
        text="#ECECF2",
        text_dim="rgba(236,236,242,0.64)",
        brd="rgba(255,255,255,0.09)",
        brd_strong="rgba(255,255,255,0.18)",
        bg="#0A0A0F",
        chrome=chrome,
        tabbar=tabbar,
        tab_active=tab_active,
        dock="rgba(11,10,19,0.92)",
        panel_bg=rgba("#12101c", min(0.98, glass + 0.32)),
        glass=rgba("#14121e", glass),
        glass_strong=rgba("#0e0c18", min(0.96, glass + 0.3)),
        input_r="%dpx" % max(8, radius - 6),
        tab_r="%dpx" % max(8, radius - 4),
        card_r="%dpx" % max(8, radius - 2),
        font_size=font_size,
        tab_font=max(11, font_size - 1),
        win_r=win_r,
    )
