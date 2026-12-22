import sys
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QGuiApplication
from PyQt5.QtWidgets import QApplication, QStackedWidget, QMessageBox
import mysql.connector

import database
import questions
from Pages.login_page import LoginPage
from Pages.simulator_page import SimulatorPage


def database_available():
    # connect up front so a missing database gives a clear message, not a crash part-way through
    try:
        database.get_connection()
        return True
    except mysql.connector.Error as error:
        settings = database.connection_settings()
        QMessageBox.critical(
            None, "Can't connect to the database",
            f"Couldn't connect to MySQL at {settings['host']}:{settings['port']} as '{settings['user']}' "
            f"(database '{settings['database']}').\n\n"
            f"Check that MySQL is running, then start the app again.\n\n"
            f"Details: {error}")
        return False


def use_light_colours(app):
    # the windows were designed with light colours and many set only some of them (e.g. a white background
    # but not the text colour), so they break when macOS is in dark mode; use Qt's Fusion style with its
    # light colours so every window looks the same on a Mac (in light or dark mode) and on Windows
    app.setStyle("Fusion")
    app.setPalette(app.style().standardPalette())


def use_display_scaling():
    # draw everything larger when the display is set to, such as 150% on Windows, so text keeps fitting its place; this
    # has to be set before the app is made
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)


DESIGN_WIDTH, DESIGN_HEIGHT = 1600, 900
TITLE_BAR = 40  # room for the window's title bar, whose height isn't known before the window is shown


class MainWindow(QStackedWidget):
    """The app's one window, which shows a page at a time."""

    def open(self):
        """Show the window at the size the pages are designed for, or filling the screen if that doesn't fit."""
        available = QGuiApplication.primaryScreen().availableGeometry()     # without the task bar or menu bar
        if available.width() >= DESIGN_WIDTH and available.height() >= DESIGN_HEIGHT + TITLE_BAR:
            self.resize(DESIGN_WIDTH, DESIGN_HEIGHT)
            self.show()
        else:
            self.resize(available.size() * 0.8)     # its size if the user stops it filling the screen
            self.showMaximized()

    def closeEvent(self, event):
        page = self.currentWidget()
        if isinstance(page, SimulatorPage) and not page.may_leave(then=self.close):
            event.ignore()  # the user chose to stay, or to save first
        else:
            super().closeEvent(event)


def main():
    use_display_scaling()
    app = QApplication(sys.argv)
    use_light_colours(app)
    if not database_available():
        sys.exit(1)
    questions.add_missing_to_database(questions.load_questions())

    stack = MainWindow()

    login_page = LoginPage(stack)   # instance of the login page class
    stack.addWidget(login_page)  # adding login page to page stack

    stack.setWindowTitle("Physics Simulation Tool")
    stack.open()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
