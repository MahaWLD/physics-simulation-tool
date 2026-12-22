from Pages.page import Page

from PyQt5 import QtCore, QtGui, QtWidgets

import mysql.connector
from database import cursor

from Pages.simulator_page import new_simulation, open_simulator


class SavedProjectsPage(Page):
    def __init__(self, stack, username):
        super().__init__()
        self.__stack = stack
        self.__username = username
        self.__initUI()

    def __initUI(self):
        self.project_list = QtWidgets.QListWidget(self)
        self.project_list.setGeometry(QtCore.QRect(400, 280, 811, 301))
        font = QtGui.QFont()
        font.setPointSize(26)
        self.project_list.setFont(font)

        self.title = QtWidgets.QLabel(self)
        self.title.setGeometry(QtCore.QRect(0, 90, 1601, 141))
        font = QtGui.QFont()
        font.setPointSize(48)
        font.setBold(True)
        font.setWeight(75)
        self.title.setFont(font)
        self.title.setAlignment(QtCore.Qt.AlignCenter)

        self.back_button = QtWidgets.QPushButton(self)
        self.back_button.setGeometry(QtCore.QRect(75, 50, 75, 75))
        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap("Images/BackButtonIcon.png"), QtGui.QIcon.Normal, QtGui.QIcon.Off)
        self.back_button.setIcon(icon)
        self.back_button.setIconSize(QtCore.QSize(60, 60))

        self.title.setText("Saved Projects")

        # says when there are no projects to list, or why they couldn't be listed; it sits inside the empty
        # list (where the grid lines don't cross it) and lets clicks through to the list
        self.message_label = QtWidgets.QLabel(self)
        self.message_label.setGeometry(QtCore.QRect(430, 280, 751, 301))
        font = QtGui.QFont()
        font.setPointSize(16)
        self.message_label.setFont(font)
        self.message_label.setAlignment(QtCore.Qt.AlignCenter)
        self.message_label.setWordWrap(True)
        self.message_label.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)

        self._add_background_text(self.title)
        self.__button_actions()

    def showEvent(self, event):
        if not event.spontaneous():     # the user came to the page, rather than bringing back a minimised window
            self.__get_saved_projects()     # including any saved since the page was last open
        super().showEvent(event)

    def __button_actions(self):
        self.back_button.clicked.connect(lambda: self.__stack.setCurrentIndex(1))
        self.project_list.itemClicked.connect(self.__open_project)

    def __get_saved_projects(self):
        self.project_list.clear()
        self.message_label.setText("")
        try:
            query = "SELECT project_name FROM SavedProjects WHERE userID = %s"
            cursor.execute(query, (self.__username,))
            project_names = [row[0] for row in cursor.fetchall()]
        except Exception as error:
            self.message_label.setText(f"Couldn't load your saved projects. Check that MySQL is running, "
                                       f"then go back and open this page again.\n\nDetails: {error}")
            return

        for project in project_names:
            item = QtWidgets.QListWidgetItem()
            self.project_list.addItem(item)  # create list item
            item.setText(project)  # name list item

        if not project_names:
            self.message_label.setText("No saved projects yet.")

    def __open_project(self, project):
        project_name = project.text()
        simulation = new_simulation(self.__username)
        try:
            simulation.load_project(project_name)
        except Exception as error:  # shown rather than raised, which would close the app
            if isinstance(error, mysql.connector.Error):
                advice = "Check that MySQL is running, then try again."
            else:
                advice = "Try again."
            QtWidgets.QMessageBox.warning(self, "Couldn't open project",
                                          f"Couldn't open '{project_name}'. {advice}\n\nDetails: {error}")
            return

        open_simulator(self.__stack, simulation)
