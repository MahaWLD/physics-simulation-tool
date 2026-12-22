"""The simulator's colours, light and dark: the scene, the toolbar and the panels all take theirs from here.

Panels don't set colours of their own. A widget that needs to stand out is given a role, with set_role, and the page's
style sheet colours it to suit the theme:
 - buttons: "primary" (the main thing to do), "danger" (deletes something) and "chosen" (the option in use)
 - labels: "title", "heading", "hint" (quieter) and "error"
"""
from typing import NamedTuple

from PyQt5 import QtCore, QtGui


class Theme(NamedTuple):
    window: str     # behind everything
    panel: str      # the toolbar and the side column
    field: str      # boxes to type in, lists and plain buttons
    hover: str
    border: str
    text: str
    hint: str
    error: str
    primary: str
    on_primary: str     # text on a primary button
    danger: str
    on_danger: str
    chosen: str
    on_chosen: str
    scene: tuple    # the scene's background, grid and lines drawn on it, as pygame colours
    grid: tuple
    ink: tuple
    tick: str   # the picture of a checkbox's tick, in on_chosen's colour


LIGHT = Theme(window="#b4cede", panel="#e4ecf2", field="#ffffff", hover="#d6e4ee", border="#9fb3c2", text="#14191f",
              hint="#4d5b68", error="#b3261e", primary="#1f7a45", on_primary="#ffffff", danger="#b3261e",
              on_danger="#ffffff", chosen="#1f5f99", on_chosen="#ffffff",
              scene=(180, 206, 222), grid=(43, 90, 179), ink=(20, 25, 35),
              tick="Images/Simulator/Icons/TickLight.svg")
DARK = Theme(window="#09101d", panel="#141e2e", field="#223147", hover="#2d405b", border="#445a78", text="#eef3f8",
             hint="#a9b8c9", error="#ff9d94", primary="#2f9e5e", on_primary="#06130b", danger="#ff8a80",
             on_danger="#250503", chosen="#7db8ee", on_chosen="#081522",
             scene=(9, 16, 29), grid=(38, 62, 105), ink=(225, 232, 240),
             tick="Images/Simulator/Icons/TickDark.svg")


def theme_for(dark_mode):
    return DARK if dark_mode else LIGHT


def set_role(widget, role):
    """Give a button or label a role (see above), or None for a plain one."""
    if widget.property("role") != role:
        widget.setProperty("role", role)
        # Qt only looks at properties when it first styles a widget, so ask it to look again
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def style_sheet(theme):
    """The style sheet for a page and everything in it."""
    t = theme
    return f"""
        QWidget {{ color: {t.text}; font-size: 13px; }}
        #page {{ background-color: {t.window}; }}
        #toolbar, #sideColumn, #sideColumn QScrollArea, #panelArea {{ background-color: {t.panel}; }}
        QMessageBox, QDialog {{ background-color: {t.panel}; }}

        QLabel[role="title"] {{ font-size: 17px; font-weight: bold; }}
        QLabel[role="heading"] {{ font-size: 14px; font-weight: bold; }}
        QLabel[role="hint"] {{ color: {t.hint}; }}
        QLabel[role="error"] {{ color: {t.error}; }}
        #message {{ background-color: {t.text}; color: {t.panel}; font-size: 14px; border-radius: 6px;
                    padding: 8px 14px; }}

        QAbstractSpinBox, QLineEdit, QComboBox, QListWidget, QComboBox QAbstractItemView {{
            background-color: {t.field}; color: {t.text};
            selection-background-color: {t.chosen}; selection-color: {t.on_chosen}; }}
        QAbstractSpinBox:disabled, QLineEdit:disabled, QComboBox:disabled {{
            background-color: {t.panel}; color: {t.hint}; }}
        QCheckBox:disabled {{ color: {t.hint}; }}
        QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {t.hint}; border-radius: 3px;
                                background-color: {t.field}; }}
        QCheckBox::indicator:checked {{ background-color: {t.chosen}; border-color: {t.chosen};
                                        image: url("{t.tick}"); }}
        QCheckBox::indicator:focus {{ border: 2px solid {t.chosen}; }}
        QCheckBox::indicator:disabled {{ background-color: {t.panel}; border-color: {t.border}; }}

        QPushButton, QToolButton {{ background-color: {t.field}; border: 1px solid {t.border}; border-radius: 5px;
                                    padding: 5px 10px; }}
        QPushButton:hover, QToolButton:hover {{ background-color: {t.hover}; }}
        QPushButton:focus, QToolButton:focus {{ border: 2px solid {t.chosen}; padding: 4px 9px; }}
        QPushButton:disabled, QToolButton:disabled {{ color: {t.hint}; background-color: {t.panel}; }}
        QPushButton[role="primary"] {{ background-color: {t.primary}; color: {t.on_primary}; font-weight: bold; }}
        QPushButton[role="danger"] {{ background-color: {t.danger}; color: {t.on_danger}; }}
        QPushButton[role="primary"]:disabled, QPushButton[role="danger"]:disabled {{
            color: {t.hint}; background-color: {t.panel}; }}
        QPushButton[role="chosen"], QToolButton:checked {{ background-color: {t.chosen}; color: {t.on_chosen}; }}

        QTabWidget::pane {{ border: 1px solid {t.border}; }}
        QTabBar::tab {{ background-color: {t.panel}; border: 1px solid {t.border}; padding: 6px 10px; }}
        QTabBar::tab:selected {{ background-color: {t.chosen}; color: {t.on_chosen}; }}
        QToolTip {{ background-color: {t.field}; color: {t.text}; border: 1px solid {t.border}; }}
    """


def icon(path, theme):
    """An icon from an image file, drawn in the colour of the text on its button: plain, disabled or checked."""
    image = QtGui.QPixmap(path)
    result = QtGui.QIcon()
    for mode, state, colour, opacity in ((QtGui.QIcon.Normal, QtGui.QIcon.Off, theme.text, 1),
                                         (QtGui.QIcon.Normal, QtGui.QIcon.On, theme.on_chosen, 1),
                                         (QtGui.QIcon.Disabled, QtGui.QIcon.Off, theme.text, 0.3)):
        tinted = QtGui.QPixmap(image.size())
        tinted.fill(QtCore.Qt.transparent)
        painter = QtGui.QPainter(tinted)
        painter.setOpacity(opacity)
        painter.drawPixmap(0, 0, image)
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceIn)     # recolour what has been drawn
        painter.setOpacity(1)
        colour = QtGui.QColor(colour)
        colour.setAlphaF(opacity)
        painter.fillRect(tinted.rect(), colour)
        painter.end()
        result.addPixmap(tinted, mode, state)
    return result
