from PyQt5.QtWidgets import QWidget
from PyQt5 import QtCore, QtGui, QtWidgets

import mysql.connector

MAX_NAME_LENGTH = 50    # SavedProjects.project_name is VARCHAR(50)


class SaveProject(QWidget):
    def __init__(self, simulation, on_saved=None):
        # on_saved(message) shows the confirmation, e.g. in the simulator's message bar; without it a box is shown
        super().__init__()
        self.__on_saved = on_saved
        self.__WIDTH, self.__HEIGHT = 336, 194
        self.__simulation = simulation
        self.__initUI()

    def __initUI(self):
        self.resize(self.__WIDTH, self.__HEIGHT)
        self.setStyleSheet("background-color: #d1dbe3")
        self.setWindowTitle("Save project")

        self.save_button_box = QtWidgets.QDialogButtonBox(self)
        self.save_button_box.setGeometry(QtCore.QRect(90, 120, 151, 61))
        self.save_button_box.setStyleSheet("background-color: #ffffff")
        self.save_button_box.setStandardButtons(QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Save)

        self.save_label = QtWidgets.QLabel(self)
        self.save_label.setGeometry(QtCore.QRect(30, 20, 241, 31))

        font = QtGui.QFont()
        font.setPointSize(16)

        self.save_label.setFont(font)

        # a one-line box: it never wraps or scrolls, and pressing Enter saves
        self.project_name_input = QtWidgets.QLineEdit(self)
        self.project_name_input.setGeometry(QtCore.QRect(50, 70, 231, 31))

        font = QtGui.QFont()
        font.setPointSize(11)

        self.project_name_input.setFont(font)
        self.project_name_input.setStyleSheet("background-color: #ffffff")

        self.invalid_label = QtWidgets.QLabel(self)
        self.invalid_label.setGeometry(QtCore.QRect(55, 103, 226, 18))
        font = QtGui.QFont()
        font.setPointSize(11)
        self.invalid_label.setFont(font)

        self.save_label.setText("Save project as:")

        self.__button_actions()

    def __button_actions(self):
        self.save_button_box.accepted.connect(self.__save)
        self.save_button_box.rejected.connect(self.close)
        self.project_name_input.returnPressed.connect(self.__save)

    def __save(self):
        project_name = self.project_name_input.text().strip()
        if project_name == "":
            self.invalid_label.setText("Enter a project name")
            return
        if len(project_name) > MAX_NAME_LENGTH:
            self.invalid_label.setText(f"Use {MAX_NAME_LENGTH} characters or fewer")
            return
        self.invalid_label.setText("")

        try:
            if self.__simulation.project_exists(project_name) and not self.__confirm_replace(project_name):
                return  # keep the window open so another name can be chosen
            self.__simulation.save_as_project(project_name)
        except Exception as error:  # shown rather than raised, which would close the app
            self.__show_save_problem(project_name, error)
            return  # keep the window open so saving can be tried again

        message = f"Saved '{project_name}'"
        if self.__on_saved is not None:
            self.__on_saved(message)
        else:
            QtWidgets.QMessageBox.information(self, "Project saved", f"{message}.")
        self.close()

    def __confirm_replace(self, project_name):
        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Question)
        box.setWindowTitle("Replace project?")
        box.setText(f"Replace '{project_name}'?")
        box.setInformativeText("You already have a project with this name. Replacing it can't be undone.")
        replace_button = box.addButton("Replace", QtWidgets.QMessageBox.DestructiveRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        box.setDefaultButton(QtWidgets.QMessageBox.Cancel)  # replacing can't be undone, so don't make it easy
        box.exec_()
        return box.clickedButton() is replace_button

    def __show_save_problem(self, project_name, error):
        if isinstance(error, mysql.connector.Error):
            advice = "Check that MySQL is running, then try again."
        else:
            advice = "Try again."
        QtWidgets.QMessageBox.warning(self, "Couldn't save project",
                                      f"Couldn't save '{project_name}'. {advice}\n\nDetails: {error}")
