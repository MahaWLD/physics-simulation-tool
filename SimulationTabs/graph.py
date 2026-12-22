import csv
import math
from collections import deque
from typing import NamedTuple

import pygame

from PyQt5 import QtCore, QtGui, QtWidgets

from theme import DARK

# the measurements that can be plotted, and their units
UNITS = {
    "Height": "m",
    "Velocity": "m/s",
    "Vertical velocity": "m/s",
    "Horizontal velocity": "m/s",
    "Kinetic energy": "J",
    "Gravitational potential energy": "J"
}

SECONDS_SHOWN = 5
LONGEST_GAP = 0.03      # samples are 0.02 s apart: any further, and the object was out of the scene in between
SMALLEST_RANGE = 0.1    # so tiny changes, such as an object settling on the ground, aren't blown up to fill the graph


class GraphColours(NamedTuple):
    background: str
    text: str
    grid: str
    line: str


LIGHT_COLOURS = GraphColours(background="#ffffff", text="#000000", grid="#dcdcdc", line="#0000ff")
DARK_COLOURS = GraphColours(background="#0d1626", text="#eef3f8", grid="#2b3b54", line="#7db8ee")


def scale_marks(low, high):
    """The values to mark on an axis that covers low to high: about 4 of them, evenly spaced at 1, 2 or 5 times a
    power of 10. The first is at or below low and the last at or above high."""
    rough_gap = (high - low) / 4
    power = 10 ** math.floor(math.log10(rough_gap))
    gap = next(multiple * power for multiple in (1, 2, 5, 10) if multiple * power >= rough_gap * (1 - 1e-9))
    # the small allowance stops rounding error from adding a mark that isn't needed
    first, last = math.floor(low / gap + 1e-9), math.ceil(high / gap - 1e-9)
    return [i * gap for i in range(first, last + 1)]


def mark_text(value, gap):
    """A mark's label, with as many decimal places as the gap between marks needs."""
    if abs(value) >= 1e6:
        return f"{value:g}"
    decimal_places = max(0, -math.floor(math.log10(gap) + 1e-9))
    return f"{value:,.{decimal_places}f}"


class Graph:
    """The last few seconds of one measurement of one object, drawn as a line against simulated time."""

    def __init__(self):
        self.__samples = deque()    # (time in seconds, value), oldest first
        self.__title = ""
        self.__surface = pygame.Surface((400, 200), depth=32)
        self.__colours = LIGHT_COLOURS
        pygame.font.init()  # does nothing if it has been already
        self.__set_scale(1)
        self.__changed = True   # whether it needs drawing again

    def __set_scale(self, scale):
        self.__scale = scale    # the sizes in __draw are for a scale of 1
        self.__font = pygame.font.SysFont("Calibre", round(16 * scale))
        self.__title_font = pygame.font.SysFont("Calibre", round(20 * scale))

    def set_theme(self, theme):
        self.__colours = DARK_COLOURS if theme is DARK else LIGHT_COLOURS
        self.__changed = True

    def start(self, title):
        """Start a new line, for something else."""
        self.__title = title
        self.clear()

    def clear(self):
        self.__samples.clear()
        self.__changed = True

    def add_sample(self, time, value):
        self.__samples.append((time, value))
        while self.__samples[0][0] < time - SECONDS_SHOWN:
            self.__samples.popleft()
        self.__changed = True

    def __draw(self):
        def scaled(size):
            return round(size * self.__scale)

        colours = self.__colours
        self.__surface.fill(colours.background)
        self.__surface.blit(self.__title_font.render(self.__title, True, colours.text), (scaled(8), scaled(5)))

        # the times across the graph: the line grows from the left, then scrolls once it is as wide as the graph
        start = self.__samples[0][0] if self.__samples else 0
        end = start + SECONDS_SHOWN

        # the values up it: zero is always included, so the height of the line can be read against it
        values = [value for _, value in self.__samples] or [1]
        low, high = min(0, *values), max(0, *values)
        marks = scale_marks(low, max(high, low + SMALLEST_RANGE))
        labels = [self.__font.render(mark_text(mark, marks[1] - marks[0]), True, colours.text) for mark in marks]

        left = max(label.get_width() for label in labels) + scaled(10)
        plot = pygame.Rect(left, scaled(27), self.__surface.get_width() - left - scaled(14),
                           self.__surface.get_height() - scaled(27) - scaled(32))

        def x_of(time):
            return plot.left + (time - start) / (end - start) * plot.width

        def y_of(value):
            return plot.bottom - (value - marks[0]) / (marks[-1] - marks[0]) * plot.height

        for mark, label in zip(marks, labels):
            y = y_of(mark)
            pygame.draw.line(self.__surface, colours.grid, (plot.left, y), (plot.right, y), scaled(1))
            self.__surface.blit(label, label.get_rect(midright=(plot.left - scaled(5), y)))

        for second in range(math.ceil(start), math.floor(end) + 1):
            x = x_of(second)
            pygame.draw.line(self.__surface, colours.text, (x, plot.bottom), (x, plot.bottom + scaled(3)), scaled(1))
            label = self.__font.render(str(second), True, colours.text)
            self.__surface.blit(label, label.get_rect(midtop=(x, plot.bottom + scaled(5))))
        axis_name = self.__font.render("Time (s)", True, colours.text)
        self.__surface.blit(axis_name, axis_name.get_rect(midbottom=(plot.centerx, self.__surface.get_height() - 1)))

        pygame.draw.line(self.__surface, colours.text, plot.topleft, plot.bottomleft, scaled(2))
        pygame.draw.line(self.__surface, colours.text, (plot.left, y_of(0)), (plot.right, y_of(0)), scaled(2))

        # the line, broken where the object was out of the scene
        points, previous = [], None
        for time, value in self.__samples:
            if previous is not None and time - previous > LONGEST_GAP:
                self.__draw_line(points)
                points = []
            points.append((x_of(time), y_of(value)))
            previous = time
        self.__draw_line(points)

    def __draw_line(self, points):
        if len(points) >= 2:
            pygame.draw.lines(self.__surface, self.__colours.line, False, points, round(2 * self.__scale))

    def surface_of(self, size, scale=1):
        """The graph drawn on a pygame surface of this size, in pixels, with its text and lines this many times their
        usual size. It is only drawn again when it has changed."""
        if scale != self.__scale:
            self.__set_scale(scale)
            self.__changed = True
        if size != self.__surface.get_size():
            self.__surface = pygame.Surface(size, depth=32)
            self.__changed = True
        if self.__changed:
            self.__draw()
            self.__changed = False
        return self.__surface


class GraphPanel(QtWidgets.QWidget):
    """The graph, under the panels in the side column: what to plot, the line, and saving its data as a CSV file.

    It carries on recording whichever panel is open above it, until it is closed."""

    message = QtCore.pyqtSignal(str)    # something to tell the user

    def __init__(self, simulation, parent=None):
        super().__init__(parent)
        self.__simulation = simulation
        self.graph = Graph()
        self.object_selected = None     # by name, so an object that undo puts back carries on with its own samples
        self.variable = None
        self.object_data = {}   # each plotted object's name -> its samples, for the CSV file

        self.object_selected_combobox = QtWidgets.QComboBox()
        self.object_selected_combobox.setToolTip("The object to plot")
        self.variable_combobox = QtWidgets.QComboBox()
        self.variable_combobox.setToolTip("What to plot")
        self.variable_combobox.addItems(UNITS)
        for combobox in (self.object_selected_combobox, self.variable_combobox):
            combobox.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combobox.setMinimumContentsLength(8)

        self.graph_view = GraphView(self.graph)

        self.save_as_csv_button = QtWidgets.QPushButton("Save as CSV")
        self.save_as_csv_button.clicked.connect(lambda: self.message.emit(self.save_as_csv()))
        self.close_button = QtWidgets.QToolButton()
        self.close_button.setText("✕")
        self.close_button.setToolTip("Close the graph and clear its data")
        self.close_button.setAccessibleName("Close the graph")
        self.close_button.clicked.connect(self.close)

        controls = QtWidgets.QHBoxLayout()
        controls.addWidget(self.object_selected_combobox, 2)
        controls.addWidget(self.variable_combobox, 3)
        controls.addWidget(self.save_as_csv_button)
        controls.addWidget(self.close_button)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.addLayout(controls)
        layout.addWidget(self.graph_view)

        self.object_selected_combobox.currentIndexChanged.connect(self.__plot)
        self.variable_combobox.currentIndexChanged.connect(self.__plot)
        self.hide()

    def closeEvent(self, event):
        super().closeEvent(event)
        self.clear()
        self.object_selected = None

    def set_theme(self, theme):
        self.graph.set_theme(theme)
        self.graph_view.update()

    def refresh(self):
        """Keep the list of objects up to date with the scene, and redraw the line. Called once a frame."""
        combobox = self.object_selected_combobox
        names = [obj.name for obj in self.__simulation.objects]
        # an object that is out of the scene for now (deleted, say) stays in the list while it is the one plotted
        if self.object_selected is not None and self.object_selected not in names:
            names.append(self.object_selected)
        if names != [combobox.itemText(i) for i in range(combobox.count())] and not combobox.view().isVisible():
            selected = combobox.currentText()
            combobox.blockSignals(True)
            combobox.clear()
            combobox.addItems(names)
            combobox.setCurrentIndex(max(combobox.findText(selected), 0))
            combobox.blockSignals(False)
        self.__plot()
        self.graph_view.update()

    def __plot(self):
        # start a new line if a different object or measurement has been chosen
        chosen = (self.object_selected_combobox.currentText() or None, self.variable_combobox.currentText())
        if not self.isHidden() and chosen != (self.object_selected, self.variable):
            self.object_selected, self.variable = chosen
            name = f"{chosen[0]}: " if chosen[0] else ""
            self.graph.start(f"{name}{chosen[1].lower()} ({UNITS[chosen[1]]})")

    def record_sample(self):
        """Add the plotted object's measurements now to the graph and to the data for the CSV file."""
        if self.isHidden() or self.object_selected is None:
            return
        obj = self.__simulation.find_object(self.object_selected)
        if obj is not None:     # while it is out of the scene (deleted, say) its graph waits for it
            measurements = self.__simulation.get_graph_data(obj)
            time = round(self.__simulation.simulated_time, 2)
            self.graph.add_sample(time, measurements[self.variable])
            self.object_data.setdefault(self.object_selected, []).append({"Time": time, **measurements})

    def clear(self):
        """Forget everything recorded."""
        self.object_data = {}
        self.graph.clear()

    def save_as_csv(self):
        """Save every sample recorded, and return a short message saying whether it was saved."""
        filename = "object_data.csv"
        try:
            with open(filename, "w", newline="") as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=["Object", "Time", *UNITS])
                writer.writeheader()
                for name, samples in self.object_data.items():
                    for sample in samples:
                        writer.writerow({"Object": name, **sample})
        except OSError:  # e.g. the file is open in a spreadsheet program, which locks it on Windows
            return f"Couldn't save {filename}. If it's open in another program, close it and try again"

        if any(self.object_data.values()):
            return f"Graph data saved to {filename}"
        return f"Saved {filename}, but no graph data has been recorded yet"


class GraphView(QtWidgets.QWidget):
    """Shows the graph's pygame surface at its own size, as wide as the column."""

    def __init__(self, graph, parent=None):
        super().__init__(parent)
        self.__graph = graph
        self.setFixedHeight(200)
        self.setMinimumWidth(320)

    def paintEvent(self, event):
        # drawn at the screen's own resolution, so its text is sharp on one that is scaled up
        ratio = self.devicePixelRatioF()
        surface = self.__graph.surface_of((round(self.width() * ratio), round(self.height() * ratio)), ratio)
        image = QtGui.QImage(surface.get_buffer(), *surface.get_size(), surface.get_pitch(), QtGui.QImage.Format_RGB32)
        image.setDevicePixelRatio(ratio)
        QtGui.QPainter(self).drawImage(0, 0, image)
