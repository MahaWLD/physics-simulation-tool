import sys
from PyQt5.QtWidgets import QApplication, QStackedWidget, QMessageBox
import pygame
import mysql.connector

import database
from Pages.login_page import LoginPage
from simulation import Simulation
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
    # every QPlainTextEdit in the app is a one-line input box; unlike macOS, Fusion shows their scrollbars,
    # which take up most of a small box and cut its value off
    app.setStyleSheet("QPlainTextEdit QScrollBar:vertical { width: 0px; } "
                      "QPlainTextEdit QScrollBar:horizontal { height: 0px; }")


def main():
    app = QApplication(sys.argv)
    use_light_colours(app)
    if not database_available():
        sys.exit(1)

    stack = QStackedWidget()  # instance of the page class

    login_page = LoginPage(stack)   # instance of the login page class
    stack.addWidget(login_page)  # adding login page to page stack

    stack.setWindowTitle("Physics Simulation Tool")
    stack.show()

    # quit Pygame when the simulation ends
    pygame.quit()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
