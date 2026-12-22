import mysql.connector
from PyQt5 import QtWidgets

from SimulationTabs.panel import Panel
from theme import set_role

MAX_NAME_LENGTH = 50    # SavedProjects.project_name is VARCHAR(50)


class SaveProject(Panel):
    panel_title = "Save project"

    def __init__(self, simulation, on_saved=None):
        """on_saved: called with a message once the project is saved and this panel has closed. Without it, the message
        is shown in a box."""
        super().__init__()
        self.__on_saved = on_saved
        self.__simulation = simulation
        self.__initUI()

    def __initUI(self):
        self.save_label = QtWidgets.QLabel("Project name")

        # a one-line box: it never wraps or scrolls, and pressing Enter saves
        self.project_name_input = QtWidgets.QLineEdit(self.__simulation.project_name or "")
        self.project_name_input.setAccessibleName("Project name")
        self.save_label.setBuddy(self.project_name_input)

        self.invalid_label = QtWidgets.QLabel()
        self.invalid_label.setWordWrap(True)
        set_role(self.invalid_label, "error")

        # puts Save and Cancel in the order each platform expects
        self.save_button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel |
                                                          QtWidgets.QDialogButtonBox.Save)
        set_role(self.save_button_box.button(QtWidgets.QDialogButtonBox.Save), "primary")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for widget in (self.save_label, self.project_name_input, self.invalid_label, self.save_button_box):
            layout.addWidget(widget)

        self.__button_actions()

    def __button_actions(self):
        self.save_button_box.accepted.connect(self.__save)
        self.save_button_box.rejected.connect(self.close)
        self.project_name_input.returnPressed.connect(self.__save)

    def showEvent(self, event):
        super().showEvent(event)
        # ready to press Enter, or to type another name over this one
        self.project_name_input.setFocus()
        self.project_name_input.selectAll()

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
                return  # keep the panel open so another name can be chosen
            self.__simulation.save_as_project(project_name)
        except Exception as error:  # shown rather than raised, which would close the app
            self.__show_save_problem(project_name, error)
            return  # keep the panel open so saving can be tried again

        self.close()    # first, because on_saved can leave the simulator, which deletes its page
        message = f"Saved '{project_name}'"
        if self.__on_saved is not None:
            self.__on_saved(message)
        else:
            QtWidgets.QMessageBox.information(self, "Project saved", f"{message}.")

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
