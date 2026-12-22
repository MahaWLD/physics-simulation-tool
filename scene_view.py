"""The simulator's scene as part of a Qt window: it shows a pygame surface, scaled to fit, and reports clicks on it."""
import pygame
from PyQt5 import QtCore, QtGui, QtWidgets


class SceneView(QtWidgets.QWidget):
    """Shows a pygame surface as large as fits, keeping its shape. Positions it gives and takes are in the surface's own
    pixels, whatever size it is shown at."""

    clicked = QtCore.pyqtSignal(int, int)   # where the left button was pressed on the scene

    def __init__(self, surface, parent=None):
        super().__init__(parent)
        self.__surface = surface
        self.setMouseTracking(True)     # so the mouse's position is known without a button held down
        self.setFocusPolicy(QtCore.Qt.ClickFocus)   # clicking the scene takes the keyboard away from the panels
        self.setMinimumSize(480, 270)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.__mouse = None     # where the mouse is in this widget, or None when it is outside

    def sizeHint(self):
        return QtCore.QSize(*self.__surface.get_size())

    # ---- Between the widget and the scene ----------------------------------------------------------------------

    @property
    def scale(self):
        """How many of this widget's pixels one of the surface's pixels covers."""
        width, height = self.__surface.get_size()
        return min(self.width() / width, self.height() / height)

    def scene_area(self):
        """The part of this widget that the surface is drawn in: in the middle, with a plain border on two sides unless
        the widget is exactly its shape."""
        width, height = (size * self.scale for size in self.__surface.get_size())
        return QtCore.QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    def to_scene(self, point):
        """A point in this widget as (x, y) in the surface's pixels, or None if it is outside the surface."""
        area = self.scene_area()
        x, y = round((point.x() - area.x()) / self.scale), round((point.y() - area.y()) / self.scale)
        width, height = self.__surface.get_size()
        return (x, y) if 0 <= x < width and 0 <= y < height else None

    def from_scene(self, position):
        """A position (x, y) in the surface's pixels, as a point in this widget."""
        area = self.scene_area()
        return QtCore.QPoint(round(area.x() + position[0] * self.scale), round(area.y() + position[1] * self.scale))

    @property
    def mouse_position(self):
        """Where the mouse is, in the surface's pixels, or None if it isn't on the scene, such as over a button on it."""
        if self.__mouse is None or self.childAt(self.__mouse) is not None:
            return None
        return self.to_scene(self.__mouse)

    # ---- Qt's events -------------------------------------------------------------------------------------------

    def mousePressEvent(self, event):
        position = self.to_scene(event.pos())
        if event.button() == QtCore.Qt.LeftButton and position is not None:
            self.clicked.emit(*position)

    def mouseMoveEvent(self, event):
        self.__mouse = event.pos()

    def leaveEvent(self, event):
        self.__mouse = None

    def paintEvent(self, event):
        width, height = self.__surface.get_size()
        image = QtGui.QImage(self.__surface.get_buffer(), width, height, self.__surface.get_pitch(),
                             QtGui.QImage.Format_RGB32)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        painter.drawImage(self.scene_area(), image)


def new_scene_surface(size):
    """A pygame surface that SceneView can show. It needs no pygame window."""
    return pygame.Surface(size, depth=32)
