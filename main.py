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


def main():
    app = QApplication(sys.argv)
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
