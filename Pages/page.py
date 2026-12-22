from PyQt5.QtWidgets import QMainWindow, QLabel
from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QPixmap, QImage
from PyQt5 import QtCore, QtGui, QtWidgets

import pygame

from Pages.settings import Settings
from theme import theme_for

GRID_SPACING = 50
SMALLEST_TEXT = 11  # pixels: text isn't made smaller than this, unless it was designed smaller


class Page(QMainWindow):
    """A menu page: a moving grid with the page's widgets on it.

    Widgets are given positions, sizes, fonts and icon sizes for a page of 1600x900. Whenever the page is resized they
    are all scaled in proportion and centred, so the page works at any size and a subclass needs no layouts. Widgets
    have to be made before the page is first shown, as that is when their designed sizes are noted.
    """

    def __init__(self):
        super().__init__()
        self._WIDTH, self._HEIGHT = 1600, 900   # the size pages are designed at
        # this page's own Settings window; the display preferences it shows (dark mode, still background and
        # the grid) are shared by every page, so a change on one page applies to them all
        self.settings_window = Settings(self)
        self.__step = 0
        self.__designs = None   # each widget as it was designed, noted when the page is first shown
        self.__background_text = []     # widgets whose words have nothing but the page behind them
        self.__initUI()

    def __initUI(self):
        self.setMinimumSize(960, 540)
        self.resize(self._WIDTH, self._HEIGHT)

        # shows the background, which is drawn by pygame and fills the page
        self.label = QLabel(self)
        self.label.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored)
        self.setCentralWidget(self.label)
        self.__new_surface()

        # QTimer to update the Pygame surface and PyQt5 label, while the page is showing
        self.timer = QTimer(self)
        self.timer.setInterval(1000 // 60)  # update every 1/60th of a second (60 FPS)
        self.timer.timeout.connect(self._grid)

        self.settings_button = QtWidgets.QPushButton(self)
        self.settings_button.setGeometry(QtCore.QRect(1420, 710, 75, 75))

        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap("Images/Simulator/Icons/SettingsIcon.png"), QtGui.QIcon.Normal,
                       QtGui.QIcon.Off)

        self.settings_button.setIcon(icon)
        self.settings_button.setIconSize(QtCore.QSize(75, 75))

        self.__button_actions()

    def __button_actions(self):
        self.settings_button.clicked.connect(self._toggle_settings)

    def _add_background_text(self, *widgets):
        """Keep the words of these labels or headings readable on the background, which is light or dark."""
        self.__background_text += widgets
        self.__colour_background_text()

    # ---- Showing and resizing ----------------------------------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        self.__scale_widgets()
        self._grid()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.__new_surface()
        self.__scale_widgets()
        self._grid()

    def __scale_widgets(self):
        if self.__designs is None:
            self.__designs = [WidgetDesign(widget, placed) for widget, placed in widgets_in(self)
                              if widget is not self.label]

        scale = min(self.width() / self._WIDTH, self.height() / self._HEIGHT)
        # the part of the page the widgets go in: as large as fits, in the middle
        left, top = (self.width() - self._WIDTH * scale) / 2, (self.height() - self._HEIGHT * scale) / 2
        for design in self.__designs:
            on_page = design.widget.parent() is self
            design.apply(scale, left if on_page else 0, top if on_page else 0)

    # ---- Drawing the background --------------------------------------------------------------------------------

    def __new_surface(self):
        self.py_surface = pygame.Surface((self.width(), self.height()), depth=32)

    def __colour_background_text(self):
        colour = QtGui.QColor(theme_for(self.settings_window.dark_mode).text)
        for widget in self.__background_text:
            palette = widget.palette()
            if palette.color(QtGui.QPalette.WindowText) != colour:
                palette.setColor(QtGui.QPalette.WindowText, colour)     # for labels
                palette.setColor(QtGui.QPalette.ButtonText, colour)     # for headings that can be clicked
                widget.setPalette(palette)

    def _grid(self):
        colours = theme_for(self.settings_window.dark_mode)
        self.__colour_background_text()
        self.py_surface.fill(colours.scene)

        width, height = self.py_surface.get_size()
        if self.settings_window.show_grid:

            for x in range(0 - self.__step, width, GRID_SPACING):
                pygame.draw.line(self.py_surface, colours.grid, (x, 0), (x, height))
            for y in range(0, height, GRID_SPACING):
                pygame.draw.line(self.py_surface, colours.grid, (0, y), (width, y))

            if not self.settings_window.still_background:
                self.__step += 1    # change position of grid lines
                if self.__step >= GRID_SPACING:
                    self.__step = 0     # reset

        img = QImage(self.py_surface.get_buffer(), width, height, self.py_surface.get_pitch(), QImage.Format_RGB32)
        pixmap = QPixmap.fromImage(img)
        self.label.setPixmap(pixmap)

    def _toggle_settings(self):
        self.settings_window.show()


class WidgetDesign:
    """A widget's position, size, font and icon size on a page of the size it was designed for."""

    def __init__(self, widget, placed):
        """placed: whether the widget has a position of its own, rather than one a layout or container gives it."""
        self.widget = widget
        self.__geometry = QtCore.QRectF(widget.geometry()) if placed else None
        self.__font = QtGui.QFont(widget.font())
        self.__icon_size = widget.iconSize() if isinstance(widget, QtWidgets.QAbstractButton) else None

    def apply(self, scale, left, top):
        if self.__geometry is not None:
            designed = self.__geometry
            self.widget.setGeometry(QtCore.QRectF(left + designed.x() * scale, top + designed.y() * scale,
                                                  designed.width() * scale, designed.height() * scale).toRect())
        if self.__icon_size is not None:
            self.widget.setIconSize(self.__icon_size * scale)

        points = self.__font.pointSizeF()
        if points > 0:  # not a font sized in pixels, which no page uses
            smallest = SMALLEST_TEXT * 72 / self.widget.logicalDpiY()
            font = QtGui.QFont(self.__font)
            font.setPointSizeF(max(points * scale, min(points, smallest)))
            self.widget.setFont(font)


def widgets_in(container):
    """Every widget a page has put in a container, at any depth, and whether each has a position of its own.

    Leaves out windows, such as Settings, and the parts Qt makes its own widgets from, such as a list's scroll bars.
    """
    if isinstance(container, (QtWidgets.QToolBox, QtWidgets.QTabWidget, QtWidgets.QStackedWidget)):
        children = [container.widget(i) for i in range(container.count())]
        layout = None
        placed = False  # the container gives its pages their size
    elif isinstance(container, (QtWidgets.QAbstractScrollArea, QtWidgets.QAbstractButton, QtWidgets.QLineEdit,
                                QtWidgets.QComboBox, QtWidgets.QAbstractSpinBox)):
        return
    else:
        children = [child for child in container.children()
                    if isinstance(child, QtWidgets.QWidget) and not child.isWindow()]
        layout = container.layout()
        placed = True

    for child in children:
        yield child, placed and (layout is None or layout.indexOf(child) == -1)
        yield from widgets_in(child)
