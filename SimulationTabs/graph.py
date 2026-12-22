import math
from collections import deque

import pygame

from PyQt5.QtWidgets import QWidget
from PyQt5 import QtCore, QtGui, QtWidgets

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

TEXT_COLOUR = (0, 0, 0)
GRID_COLOUR = (220, 220, 220)
LINE_COLOUR = (0, 0, 255)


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
        self.__surface = pygame.Surface((400, 200))
        self.__rect = self.__surface.get_rect(topleft=(1000, 675))
        self.__font = pygame.font.SysFont("Calibre", 16)
        self.__title_font = pygame.font.SysFont("Calibre", 20)
        self.__changed = True   # whether it needs drawing again
        self.show_graph = False

    def toggle_graph(self):
        self.show_graph = not self.show_graph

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
        self.__surface.fill("white")
        self.__surface.blit(self.__title_font.render(self.__title, True, TEXT_COLOUR), (8, 5))

        # the times across the graph: the line grows from the left, then scrolls once it is as wide as the graph
        start = self.__samples[0][0] if self.__samples else 0
        end = start + SECONDS_SHOWN

        # the values up it: zero is always included, so the height of the line can be read against it
        values = [value for _, value in self.__samples] or [1]
        low, high = min(0, *values), max(0, *values)
        marks = scale_marks(low, max(high, low + SMALLEST_RANGE))
        labels = [self.__font.render(mark_text(mark, marks[1] - marks[0]), True, TEXT_COLOUR) for mark in marks]

        left = max(label.get_width() for label in labels) + 10
        plot = pygame.Rect(left, 27, self.__rect.width - left - 14, self.__rect.height - 27 - 32)

        def x_of(time):
            return plot.left + (time - start) / (end - start) * plot.width

        def y_of(value):
            return plot.bottom - (value - marks[0]) / (marks[-1] - marks[0]) * plot.height

        for mark, label in zip(marks, labels):
            y = y_of(mark)
            pygame.draw.line(self.__surface, GRID_COLOUR, (plot.left, y), (plot.right, y))
            self.__surface.blit(label, label.get_rect(midright=(plot.left - 5, y)))

        for second in range(math.ceil(start), math.floor(end) + 1):
            x = x_of(second)
            pygame.draw.line(self.__surface, TEXT_COLOUR, (x, plot.bottom), (x, plot.bottom + 3))
            label = self.__font.render(str(second), True, TEXT_COLOUR)
            self.__surface.blit(label, label.get_rect(midtop=(x, plot.bottom + 5)))
        axis_name = self.__font.render("Time (s)", True, TEXT_COLOUR)
        self.__surface.blit(axis_name, axis_name.get_rect(midbottom=(plot.centerx, self.__rect.height - 1)))

        pygame.draw.line(self.__surface, TEXT_COLOUR, plot.topleft, plot.bottomleft, 2)
        pygame.draw.line(self.__surface, TEXT_COLOUR, (plot.left, y_of(0)), (plot.right, y_of(0)), 2)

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
            pygame.draw.lines(self.__surface, LINE_COLOUR, False, points, 2)

    def draw_on(self, screen):
        if self.show_graph:
            if self.__changed:
                self.__draw()
                self.__changed = False
            screen.blit(self.__surface, self.__rect.topleft)


class GraphDataInput(QWidget):
    def __init__(self, simulation):
        super().__init__()
        self.__WIDTH, self.__HEIGHT = 460, 212
        self.__simulation = simulation
        self.graph = Graph()
        self.object_selected = None
        self.variable = None
        self.__initUI()

    def __initUI(self):
        self.resize(self.__WIDTH, self.__HEIGHT)
        self.setStyleSheet("background-color: #d1dbe3")
        self.setWindowTitle("Graph Input")

        self.object_selected_label = QtWidgets.QLabel(self)
        self.object_selected_label.setGeometry(QtCore.QRect(40, 30, 161, 31))
        font = QtGui.QFont()
        font.setPointSize(14)
        self.object_selected_label.setFont(font)

        self.variable_label = QtWidgets.QLabel(self)
        self.variable_label.setGeometry(QtCore.QRect(40, 70, 161, 31))
        font = QtGui.QFont()
        font.setPointSize(14)
        self.variable_label.setFont(font)

        self.plot_button = QtWidgets.QPushButton(self)
        self.plot_button.setGeometry(QtCore.QRect(230, 130, 161, 41))
        font = QtGui.QFont()
        font.setPointSize(14)
        self.plot_button.setFont(font)
        self.plot_button.setStyleSheet("background-color: #ffffff")

        self.update_object_list_button = QtWidgets.QPushButton(self)
        self.update_object_list_button.setGeometry(QtCore.QRect(60, 140, 151, 21))
        font = QtGui.QFont()
        font.setPointSize(10)
        self.update_object_list_button.setFont(font)
        self.update_object_list_button.setStyleSheet("background-color: #ffffff")

        self.variable_combobox = QtWidgets.QComboBox(self)
        self.variable_combobox.setGeometry(QtCore.QRect(220, 70, 171, 31))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.variable_combobox.setFont(font)
        self.variable_combobox.setStyleSheet("background-color: #ffffff")

        self.object_selected_combobox = QtWidgets.QComboBox(self)
        self.object_selected_combobox.setGeometry(QtCore.QRect(220, 30, 171, 31))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.object_selected_combobox.setFont(font)
        self.object_selected_combobox.setStyleSheet("background-color: #ffffff")

        self.object_selected_label.setText("Object selected:")
        self.variable_label.setText("Variable to plot:")
        self.update_object_list_button.setText("Update object list")
        self.plot_button.setText("Plot graph")

        self.__update_object_combobox()

        self.variable_combobox.addItems(UNITS)

        self.__button_actions()

    def __button_actions(self):
        self.plot_button.clicked.connect(self.__plot_graph)
        self.update_object_list_button.clicked.connect(self.__update_object_combobox)

    def __plot_graph(self):
        # the object's name: the simulator finds it by name each frame, so if undo puts back a new object with
        # the same name, its graph carries on
        before = (self.object_selected, self.variable)
        self.object_selected = self.object_selected_combobox.currentText() or None
        self.variable = self.variable_combobox.currentText()
        if (self.object_selected, self.variable) != before:     # otherwise the line carries on
            self.graph.start(f"{self.object_selected}: {self.variable.lower()} ({UNITS[self.variable]})")

    def __update_object_combobox(self):
        self.object_selected_combobox.clear()

        for obj in self.__simulation.objects:
            self.object_selected_combobox.addItem(obj.name)
