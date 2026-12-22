import weakref
from decimal import Decimal, ROUND_HALF_UP

import mysql.connector
from PyQt5 import QtCore, QtWidgets, sip

from database import db, cursor
from SimulationTabs.panel import Panel
from theme import set_role, style_sheet, theme_for


class Preferences:
    """The display preferences, shared by every page and its Settings window for as long as the app runs.

    A change made in any page's Settings window applies to every page, including pages created later (such as
    after signing in again). They aren't saved, so each run of the app starts with the defaults.
    The frame rate and the statistics aren't here: they belong to one simulation and one user.
    """

    def __init__(self):
        self.__dark_mode = False    # changes the menu pages' background, and all of the simulator
        self.__still_background = False     # stops the menu pages' grid moving
        self.__show_grid = True
        self.__listeners = []   # weak references to the methods to call after a change

    def add_listener(self, method):
        # held weakly, so a closed page's Settings window isn't kept alive by this list
        self.__listeners.append(weakref.WeakMethod(method))

    def __changed(self):
        for listener in list(self.__listeners):
            method = listener()
            if method is None or self.__is_deleted(method.__self__):
                self.__listeners.remove(listener)
            else:
                method()

    @staticmethod
    def __is_deleted(owner):
        # Qt can delete a page or window, such as after logging out, while Python still holds its object: calling it
        # then would raise an error. isdeleted only accepts Qt's objects
        return isinstance(owner, sip.simplewrapper) and sip.isdeleted(owner)

    @property
    def dark_mode(self):
        return self.__dark_mode

    @dark_mode.setter
    def dark_mode(self, on):
        if on != self.__dark_mode:
            self.__dark_mode = on
            self.__changed()

    @property
    def still_background(self):
        return self.__still_background

    @still_background.setter
    def still_background(self, on):
        if on != self.__still_background:
            self.__still_background = on
            self.__changed()

    @property
    def show_grid(self):
        return self.__show_grid

    @show_grid.setter
    def show_grid(self, on):
        if on != self.__show_grid:
            self.__show_grid = on
            self.__changed()


preferences = Preferences()     # the one set of display preferences the whole app shares


class Settings(Panel):
    """A window of its own on the menu pages, and a panel beside the scene in the simulator."""

    panel_title = "Settings"

    def __init__(self, stack):
        super().__init__(stack)
        self.setWindowFlags(QtCore.Qt.Window)   # until the simulator's side column takes it in
        self.setWindowTitle(self.panel_title)
        self.resize(400, 440)
        self.username = None
        self.simulation = None

        self.__initUI()

        self.fps_slider.setEnabled(False)       # disable when there is no simulation attribute
        self.default_fps_button.setEnabled(False)

        # another page's Settings window can change the shared preferences while this one is open
        preferences.add_listener(self.__show_preferences)

    # the display preferences are the app's shared ones, so every page reads the same values
    @property
    def dark_mode(self):
        return preferences.dark_mode

    @property
    def still_background(self):
        return preferences.still_background

    @property
    def show_grid(self):
        return preferences.show_grid

    def showEvent(self, event):
        # show the current values each time the window opens
        self.__show_preferences()
        self.__show_fps()
        self.__show_stats()
        super().showEvent(event)

    def __initUI(self):
        # the side column's background, which the window has too
        self.setObjectName("panelArea")
        self.setAttribute(QtCore.Qt.WA_StyledBackground)

        self.dark_mode_checkbox = QtWidgets.QCheckBox("Dark mode")
        self.still_background_checkbox = QtWidgets.QCheckBox("Still background")
        self.still_background_checkbox.setToolTip("Stop the grid moving on the menu pages")
        self.show_grid_checkbox = QtWidgets.QCheckBox("Show grid")

        self.fps_label = QtWidgets.QLabel()
        self.default_fps_button = QtWidgets.QPushButton("Default FPS")
        self.fps_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.fps_slider.setRange(10, 100)
        self.fps_slider.setAccessibleName("Frame rate (FPS)")
        self.fps_hint = self.__make_text("hint")

        self.stats_message = self.__make_text("hint")   # why there are no statistics to show
        self.questions_answered_label = QtWidgets.QLabel()
        self.correct_answers_label = QtWidgets.QLabel()
        self.accuracy_label = QtWidgets.QLabel()
        self.delete_stats_button = QtWidgets.QPushButton("Delete statistics")
        set_role(self.delete_stats_button, "danger")

        self.__layout = QtWidgets.QVBoxLayout(self)
        self.__layout.addWidget(self.__make_heading("Display"))
        for checkbox in (self.dark_mode_checkbox, self.still_background_checkbox, self.show_grid_checkbox):
            self.__layout.addWidget(checkbox)

        self.__layout.addSpacing(12)
        self.__layout.addWidget(self.__make_heading("Frame rate"))
        self.__layout.addWidget(self.fps_label)
        self.__layout.addWidget(self.fps_slider)
        self.__layout.addWidget(self.fps_hint)
        self.__layout.addWidget(self.default_fps_button, 0, QtCore.Qt.AlignLeft)

        self.statistics = QtWidgets.QWidget()   # hidden when it isn't known who the user is
        section = QtWidgets.QVBoxLayout(self.statistics)
        section.setContentsMargins(0, 12, 0, 0)
        section.addWidget(self.__make_heading("Question statistics"))
        section.addWidget(self.stats_message)
        self.__figures = QtWidgets.QWidget()
        figures = QtWidgets.QVBoxLayout(self.__figures)
        figures.setContentsMargins(0, 0, 0, 0)
        for label in (self.questions_answered_label, self.correct_answers_label, self.accuracy_label):
            figures.addWidget(label)
        figures.addWidget(self.delete_stats_button, 0, QtCore.Qt.AlignLeft)
        section.addWidget(self.__figures)
        self.__layout.addWidget(self.statistics)
        self.__layout.addStretch(1)

        self.__show_fps()
        self.__show_preferences()
        self.__show_stats_message("")
        self.statistics.hide()

        self.__button_actions()

    @staticmethod
    def __make_heading(text):
        label = QtWidgets.QLabel(text)
        set_role(label, "heading")
        return label

    @staticmethod
    def __make_text(role):
        label = QtWidgets.QLabel()
        label.setTextFormat(QtCore.Qt.PlainText)
        label.setWordWrap(True)
        set_role(label, role)
        return label

    def __suit_surroundings(self):
        # as a window it needs the theme's style sheet itself; in the side column the page's applies, and the column
        # already has a margin
        in_window = self.isWindow()
        sheet = style_sheet(theme_for(preferences.dark_mode)) if in_window else ""
        if self.styleSheet() != sheet:
            self.setStyleSheet(sheet)
        margin = 16 if in_window else 0
        self.__layout.setContentsMargins(margin, margin, margin, margin)

    def __button_actions(self):
        self.dark_mode_checkbox.stateChanged.connect(self.__toggle_dark_mode)
        self.still_background_checkbox.stateChanged.connect(self.__toggle_still_background)
        self.show_grid_checkbox.stateChanged.connect(self.__toggle_grid)
        self.delete_stats_button.clicked.connect(self.__delete_stats)
        self.fps_slider.valueChanged.connect(self.__change_fps)
        self.default_fps_button.clicked.connect(self.__set_default_fps)

    def __toggle_grid(self):
        preferences.show_grid = self.show_grid_checkbox.isChecked()

    def __toggle_dark_mode(self):
        preferences.dark_mode = self.dark_mode_checkbox.isChecked()

    def __toggle_still_background(self):
        preferences.still_background = self.still_background_checkbox.isChecked()

    def __show_preferences(self):
        # tick the boxes, and colour the window, to match the shared preferences
        self.dark_mode_checkbox.setChecked(preferences.dark_mode)
        self.still_background_checkbox.setChecked(preferences.still_background)
        self.show_grid_checkbox.setChecked(preferences.show_grid)
        if self.isVisible():
            self.__suit_surroundings()

    def __show_fps(self):
        # show the simulation's frame rate, which is a saved project's own when one has been opened
        fps = self.simulation.FPS if self.simulation else 60
        self.fps_slider.blockSignals(True)  # only showing the value, so the simulation isn't changed
        self.fps_slider.setValue(fps)
        self.fps_slider.blockSignals(False)
        self.fps_label.setText(f"FPS: {fps}")
        self.fps_hint.setText("How often the scene is redrawn. It doesn't change the results." if self.simulation
                              else "Open a simulation to change its frame rate.")

    def set_username(self, username):
        """Whose statistics to show. They're loaded each time the settings are shown."""
        self.username = username
        if self.isVisible():
            self.__show_stats()

    def set_simulation(self, simulation):
        self.simulation = simulation
        self.__show_fps()

        # enable fps settings when simulation scene opened
        self.fps_slider.setEnabled(True)
        self.default_fps_button.setEnabled(True)

    def __show_stats(self):
        self.statistics.setVisible(self.username is not None)
        if self.username is None:
            return
        if self.username == "Guest":
            self.__show_stats_message("Sign in to keep statistics on the questions you answer.")
            return

        try:
            total_questions, answered_questions, correct_answers, accuracy = self.__load_stats()
        except Exception as error:  # shown rather than raised, which would close the app
            self.__show_stats_message(f"Couldn't load your statistics. {self.__advice(error)}\n\nDetails: {error}",
                                      "error")
            return

        self.questions_answered_label.setText(f"Questions answered: {answered_questions}/{total_questions}")
        self.correct_answers_label.setText(f"Correct answers: {correct_answers}")
        self.accuracy_label.setText(f"Accuracy: {accuracy}%")
        self.__show_stats_message("")

    def __show_stats_message(self, text, role="hint"):
        # in place of the figures, or "" to show the figures
        set_role(self.stats_message, role)
        self.stats_message.setText(text)
        self.stats_message.setVisible(text != "")
        self.__figures.setVisible(text == "")

    @staticmethod
    def __advice(error):
        if isinstance(error, mysql.connector.Error):
            return "Check that MySQL is running, then try again."
        return "Try again."

    def __load_stats(self):     # aggregate SQL functions
        """The number of questions, how many the user has answered, how many of those are correct, and the percentage."""
        query = "SELECT COUNT(*) as total_questions FROM Questions"
        cursor.execute(query)
        total_questions = cursor.fetchone()[0]

        query = "SELECT COUNT(*) as answered_questions FROM ProgressTracker " \
                "WHERE userID = %s"
        cursor.execute(query, (self.username,))
        answered_questions = cursor.fetchone()[0]

        query = "SELECT SUM(result) as correct_answers FROM ProgressTracker " \
                "WHERE userID = %s"
        cursor.execute(query, (self.username,))
        correct_answers = cursor.fetchone()[0]
        if correct_answers is None:     # SUM returns NULL when the user has no answers
            correct_answers = 0

        query = "SELECT AVG(result) as accuracy FROM ProgressTracker " \
                "WHERE userID = %s"
        cursor.execute(query, (self.username,))
        accuracy = cursor.fetchone()[0]
        if accuracy is None:    # AVG returns NULL when the user has no answers
            percentage = 0
        else:
            # x 100 to make it a percentage, rounded to a whole number (halves round up)
            percentage = (Decimal(str(accuracy)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)

        return total_questions, answered_questions, correct_answers, percentage

    def __delete_stats(self):
        if not self.__confirm_delete():
            return
        query = "DELETE FROM ProgressTracker " \
                "WHERE userID = %s"
        try:
            cursor.execute(query, (self.username,))
            db.commit()
        except Exception as error:  # shown rather than raised, which would close the app
            QtWidgets.QMessageBox.warning(self, "Couldn't delete statistics",
                                          f"Couldn't delete your statistics. {self.__advice(error)}\n\n"
                                          f"Details: {error}")
            return
        self.__show_stats()

    def __confirm_delete(self):
        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Question)
        box.setWindowTitle("Delete statistics?")
        box.setText("Delete your question statistics?")
        box.setInformativeText("This deletes every answer you've given. It can't be undone.")
        delete_button = box.addButton("Delete", QtWidgets.QMessageBox.DestructiveRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        box.setDefaultButton(QtWidgets.QMessageBox.Cancel)  # deleting can't be undone, so don't make it easy
        box.exec_()
        return box.clickedButton() is delete_button

    def __change_fps(self, value):
        self.fps_label.setText(f"FPS: {value}")
        self.simulation.change_fps(value)

    def __set_default_fps(self):
        self.fps_label.setText("FPS: 60")
        self.fps_slider.setValue(60)
        self.simulation.set_to_default_fps()
