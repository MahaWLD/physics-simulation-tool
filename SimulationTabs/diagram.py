from PyQt5 import QtCore, QtGui, QtWidgets


class Diagram(QtWidgets.QWidget):
    """A picture of black lines on a clear background, with the lines drawn in the colour of the text around it so that
    they show up in the light and dark themes. The blue that fills an angle stays blue."""

    __FILL = QtGui.QColor(0, 162, 232)

    def __init__(self, path, width, description):
        """width: in pixels; the height follows from the picture's shape."""
        super().__init__()
        self.__lines = QtGui.QPixmap(path)
        self.__fill = QtGui.QPixmap(path)
        self.__fill.setMask(self.__fill.createMaskFromColor(self.__FILL, QtCore.Qt.MaskOutColor))   # only the blue
        self.setFixedSize(width, round(width * self.__lines.height() / self.__lines.width()))
        self.setAccessibleName(description)
        self.setToolTip(description)

    def paintEvent(self, event):
        # recolour a copy at the screen's own resolution: the style sheet keeps this widget's palette up to date
        ratio = self.devicePixelRatioF()
        picture = QtGui.QPixmap(self.size() * ratio)
        picture.fill(QtCore.Qt.transparent)
        painter = QtGui.QPainter(picture)
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        painter.drawPixmap(picture.rect(), self.__lines)
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceIn)     # recolour what has been drawn
        painter.fillRect(picture.rect(), self.palette().color(QtGui.QPalette.WindowText))
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceOver)
        painter.drawPixmap(picture.rect(), self.__fill)
        painter.end()
        picture.setDevicePixelRatio(ratio)
        QtGui.QPainter(self).drawPixmap(0, 0, picture)
