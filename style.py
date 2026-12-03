from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPixmap

ACCENT = "#7F8CFF"

APP_QSS = f"""
QWidget {{ background: #15151c; color: #ECECF4; font-family: 'Segoe UI'; font-size: 10pt; }}
QTabWidget::pane {{ border: 1px solid #2a2a36; border-radius: 10px; top: -1px; }}
QTabBar::tab {{ background: transparent; padding: 9px 16px; color: #9a9ab0; border: none; }}
QTabBar::tab:selected {{ color: white; border-bottom: 2px solid {ACCENT}; }}
QTabBar::tab:hover {{ color: white; }}
QPushButton {{ background: #262633; border: 1px solid #343445; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: #30304a; border-color: {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; color: #0f0f16; border: none; font-weight: 600; }}
QPushButton#primary:hover {{ background: #9aa4ff; }}
QComboBox, QLineEdit, QSpinBox {{ background: #20202a; border: 1px solid #343445; border-radius: 7px; padding: 5px 8px; }}
QComboBox QAbstractItemView {{ background: #20202a; selection-background-color: {ACCENT}; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; }}
QSlider::groove:horizontal {{ height: 4px; background: #343445; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {ACCENT}; width: 14px; margin: -6px 0; border-radius: 7px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QLabel#hint {{ color: #8e8ea6; font-size: 9pt; }}
QLabel#title {{ font-size: 13pt; font-weight: 600; }}
QFrame#card {{ background: #1c1c26; border: 1px solid #2a2a36; border-radius: 12px; }}
QFrame#card QLabel, QFrame#card QCheckBox, QFrame#card QRadioButton {{ background: transparent; }}
QScrollArea {{ border: none; }}
QMenu {{ background: #20202a; border: 1px solid #343445; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {ACCENT}; color: #0f0f16; }}
"""


def make_app_icon(size=64):
    from core.paths import asset
    pm = QPixmap(asset("logo.png"))
    if not pm.isNull():
        return QIcon(pm)
    # запасной вариант, если файла нет
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, QColor("#5FF8FF"))
    g.setColorAt(1, QColor("#8C7BFF"))
    path = QPainterPath()
    path.addRoundedRect(QRectF(2, 2, size - 4, size - 4), size * 0.2, size * 0.2)
    p.fillPath(path, g)
    f = QFont("Segoe UI", int(size * 0.5))
    p.setFont(f)
    p.setPen(QColor("white"))
    p.drawText(pm.rect(), Qt.AlignCenter, "\u221E")
    p.end()
    return QIcon(pm)


def logo_pixmap(name="logo_text.png", height=40):
    from core.paths import asset
    pm = QPixmap(asset(name))
    if pm.isNull():
        return pm
    pm = pm.scaledToHeight(height * 2, Qt.SmoothTransformation)
    pm.setDevicePixelRatio(2)
    return pm
