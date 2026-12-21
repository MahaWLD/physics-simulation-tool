import sys

from PyQt5.QtWidgets import QMainWindow
from PyQt5 import QtCore, QtGui, QtWidgets

import mysql.connector
from mysql.connector import errorcode
from database import cursor, db
from passwords import MIN_LENGTH, hash_password, needs_rehash, reject_unknown_user, verify_password

from Pages.main_menu import MainMenu
from Pages.saved_projects_page import SavedProjectsPage
from Pages.prebuilt_models_page import PrebuiltModelsPage
from Pages.question_editor_page import QuestionEditorPage
from Pages.student_results_page import StudentProgressPage
from Pages.user_pages import remove_user_pages


class AddUser(QMainWindow):
    __WRONG_SIGN_IN = "Username or password incorrect"

    def __init__(self, stack):
        super().__init__(stack)
        self.__stack = stack
        self.__WIDTH, self.__HEIGHT = 800, 450
        self.__account_type = "S"     # student account by default
        self.__initUI()

    def __initUI(self):
        self.setWindowTitle("Add User")
        self.setGeometry(100, 100, self.__WIDTH, self.__HEIGHT)
        self.setStyleSheet("background-color: #d1dbe3;")

        self.tabWidget = QtWidgets.QTabWidget(self)
        self.tabWidget.setGeometry(QtCore.QRect(10, 10, 781, 431))
        font = QtGui.QFont()
        font.setPointSize(16)
        self.tabWidget.setFont(font)
        self.tabWidget.setStyleSheet("background-color: #d1dbe3")

        self.LoginTab = QtWidgets.QWidget()

        self.login_button = QtWidgets.QPushButton(self.LoginTab)
        self.login_button.setGeometry(QtCore.QRect(330, 250, 111, 31))
        font = QtGui.QFont()
        font.setPointSize(14)
        self.login_button.setFont(font)
        self.login_button.setStyleSheet("background-color: #ffffff")

        self.password_label = QtWidgets.QLabel(self.LoginTab)
        self.password_label.setGeometry(QtCore.QRect(230, 120, 141, 31))
        font = QtGui.QFont()
        font.setPointSize(16)
        self.password_label.setFont(font)

        self.username_entry = QtWidgets.QLineEdit(self.LoginTab)
        self.username_entry.setGeometry(QtCore.QRect(370, 80, 191, 31))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.username_entry.setFont(font)
        self.username_entry.setStyleSheet("background-color: #ffffff")

        self.password_entry = QtWidgets.QLineEdit(self.LoginTab)
        self.password_entry.setGeometry(QtCore.QRect(370, 120, 191, 31))
        self.password_entry.setEchoMode(QtWidgets.QLineEdit.Password)
        font = QtGui.QFont()
        font.setPointSize(12)
        self.password_entry.setFont(font)
        self.password_entry.setStyleSheet("background-color: #ffffff")

        self.invalid_label = QtWidgets.QLabel(self.LoginTab)
        self.invalid_label.setGeometry(QtCore.QRect(230, 160, 331, 31))
        font = QtGui.QFont()
        font.setPointSize(11)
        self.invalid_label.setFont(font)
        self.invalid_label.setAlignment(QtCore.Qt.AlignCenter)

        self.username_label = QtWidgets.QLabel(self.LoginTab)
        self.username_label.setGeometry(QtCore.QRect(230, 80, 141, 31))
        font = QtGui.QFont()
        font.setPointSize(16)
        self.username_label.setFont(font)

        self.tabWidget.addTab(self.LoginTab, "Login")

        self.SignupTab = QtWidgets.QWidget()

        self.password_label_2 = QtWidgets.QLabel(self.SignupTab)
        self.password_label_2.setGeometry(QtCore.QRect(210, 120, 141, 31))
        font = QtGui.QFont()
        font.setPointSize(16)
        self.password_label_2.setFont(font)

        self.password_entry_2 = QtWidgets.QLineEdit(self.SignupTab)
        self.password_entry_2.setGeometry(QtCore.QRect(400, 120, 191, 31))
        self.password_entry_2.setEchoMode(QtWidgets.QLineEdit.Password)
        self.password_entry_2.setPlaceholderText(f"At least {MIN_LENGTH} characters")
        font = QtGui.QFont()
        font.setPointSize(12)
        self.password_entry_2.setFont(font)
        self.password_entry_2.setStyleSheet("background-color: #ffffff")

        self.username_entry_2 = QtWidgets.QLineEdit(self.SignupTab)
        self.username_entry_2.setGeometry(QtCore.QRect(400, 80, 191, 31))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.username_entry_2.setFont(font)
        self.username_entry_2.setStyleSheet("background-color: #ffffff")

        self.register_button = QtWidgets.QPushButton(self.SignupTab)
        self.register_button.setGeometry(QtCore.QRect(330, 270, 111, 31))
        font = QtGui.QFont()
        font.setPointSize(14)
        self.register_button.setFont(font)
        self.register_button.setStyleSheet("background-color: #ffffff")

        self.confirm_password_label = QtWidgets.QLabel(self.SignupTab)
        self.confirm_password_label.setGeometry(QtCore.QRect(210, 160, 191, 31))
        font = QtGui.QFont()
        font.setPointSize(16)
        self.confirm_password_label.setFont(font)

        self.confirm_password_entry = QtWidgets.QLineEdit(self.SignupTab)
        self.confirm_password_entry.setGeometry(QtCore.QRect(400, 160, 191, 31))
        self.confirm_password_entry.setEchoMode(QtWidgets.QLineEdit.Password)
        font = QtGui.QFont()
        font.setPointSize(12)
        self.confirm_password_entry.setFont(font)
        self.confirm_password_entry.setStyleSheet("background-color: #ffffff")

        self.invalid_label_2 = QtWidgets.QLabel(self.SignupTab)
        self.invalid_label_2.setGeometry(QtCore.QRect(210, 200, 381, 31))
        font = QtGui.QFont()
        font.setPointSize(11)
        self.invalid_label_2.setFont(font)
        self.invalid_label_2.setAlignment(QtCore.Qt.AlignCenter)

        self.username_label_2 = QtWidgets.QLabel(self.SignupTab)
        self.username_label_2.setGeometry(QtCore.QRect(210, 80, 141, 31))
        font = QtGui.QFont()
        font.setPointSize(16)
        self.username_label_2.setFont(font)

        self.student_button = QtWidgets.QPushButton(self.SignupTab)
        self.student_button.setGeometry(QtCore.QRect(560, 340, 81, 23))
        self.student_button.setStyleSheet("background-color: #9ba2a8")

        self.teacher_button = QtWidgets.QPushButton(self.SignupTab)
        self.teacher_button.setGeometry(QtCore.QRect(640, 340, 81, 23))
        self.teacher_button.setStyleSheet("background-color: #ffffff")

        self.tabWidget.addTab(self.SignupTab, "Sign up")

        self.login_button.setText("Login")
        self.password_label.setText("Password:")
        self.username_label.setText("Username:")
        self.password_label_2.setText("Password:")
        self.username_label_2.setText("Username:")
        self.register_button.setText("Register")
        self.confirm_password_label.setText("Confirm password:")
        self.student_button.setText("Student")
        self.teacher_button.setText("Teacher")

        self.__button_actions()

    def __button_actions(self):
        self.login_button.clicked.connect(self.__login)
        self.register_button.clicked.connect(self.__signup)

        self.student_button.clicked.connect(self.__edit_account_type)
        self.teacher_button.clicked.connect(self.__edit_account_type)

    def __edit_account_type(self):
        button = self.sender()

        if button == self.student_button:
            self.student_button.setStyleSheet("background-color: #9ba2a8")
            self.teacher_button.setStyleSheet("background-color: #ffffff")
            self.__account_type = "S"   # student
        else:
            self.student_button.setStyleSheet("background-color: #ffffff")
            self.teacher_button.setStyleSheet("background-color: #9ba2a8")
            self.__account_type = "T"   # teacher

    # LOGIN LOGIC

    def __login(self):
        # fetch username and password
        username = self.username_entry.text()
        password = self.password_entry.text()

        if username == "":
            self.invalid_label.setText("Enter a username")
            return

        try:
            # find username in Credentials table
            query = "SELECT * FROM Credentials WHERE username = %s"
            cursor.execute(query, (username,))
            user = cursor.fetchone()

            # A wrong password and an unknown username look the same, in message and in time taken,
            # so sign-in can't be used to find out which usernames exist
            if user is None:
                reject_unknown_user(password)
                self.invalid_label.setText(self.__WRONG_SIGN_IN)
            elif verify_password(password, user[1]):  # if password entered matches the stored hash
                if needs_rehash(user[1]):
                    self.__upgrade_stored_password(username, password)
                account_type = user[2]  # assign account type
                self.__open_main_menu(username, account_type)   # showing their name confirms the sign-in
            else:
                self.invalid_label.setText(self.__WRONG_SIGN_IN)
        except mysql.connector.Error as error:  # shown rather than raised, which would close the app
            self.__show_database_problem("Couldn't sign in", error)

    def __upgrade_stored_password(self, username, password):
        """Replace an older, weaker stored hash with a new one, now the password is known to be right.

        The old hash still works, so if this fails the user is signed in anyway and it's tried again next time.
        """
        try:
            query = "UPDATE Credentials SET password = %s WHERE username = %s"
            cursor.execute(query, (hash_password(password), username))
            db.commit()
        except mysql.connector.Error as error:
            try:
                db.rollback()
            except mysql.connector.Error:
                pass    # the connection has probably gone, which ends the transaction anyway
            print(f"Warning: couldn't update the stored password for '{username}'. "
                  f"It will be tried again at the next sign-in. Details: {error}", file=sys.stderr)

    def __signup(self):
        username = self.username_entry_2.text()
        password = self.password_entry_2.text()
        confirm_password = self.confirm_password_entry.text()

        if username == "":
            self.invalid_label_2.setText("Enter a username")
            return

        if username == "Guest":
            self.invalid_label_2.setText("Invalid username")
            return

        if password == "":
            self.invalid_label_2.setText("Enter a password")
            return

        if len(password) < MIN_LENGTH:
            self.invalid_label_2.setText(f"Password must be at least {MIN_LENGTH} characters")
            return

        if password != confirm_password:
            self.invalid_label_2.setText("Passwords do not match")
        else:
            hashed_password = hash_password(password)

            try:
                query = "INSERT INTO Credentials (username, password, account_type) VALUES (%s, %s, %s)"
                cursor.execute(query, (username, hashed_password, self.__account_type))
                db.commit()
            except mysql.connector.Error as error:
                if error.errno == errorcode.ER_DUP_ENTRY:
                    # username is the primary key, so it is already taken
                    self.invalid_label_2.setText("Username already exists - pick another")
                else:
                    self.__show_database_problem("Couldn't create the account", error)
                return

            try:
                self.__open_main_menu(username, self.__account_type)
            except mysql.connector.Error as error:
                # the account exists now, so signing up again would say the username is taken
                self.__show_database_problem("Couldn't sign in", error,
                                             "Your account was created, but couldn't sign in. "
                                             "Check that MySQL is running, then sign in on the Login tab.")
                return
            QtWidgets.QMessageBox.information(self.__stack, "Account created",
                                              f"Account created. You're signed in as '{username}'.")

    def __open_main_menu(self, username, account_type):
        remove_user_pages(self.__stack)  # start from just the login page, whoever used the app before
        self.__create_pages(username)
        if account_type == "T":
            self.__create_teacher_pages()
        self.close()
        self.__stack.setCurrentIndex(1)  # continue to main menu

    def __show_database_problem(self, title, error, message=None):
        if message is None:
            message = f"{title}. Check that MySQL is running, then try again."
        QtWidgets.QMessageBox.warning(self, title, f"{message}\n\nDetails: {error}")

    def __create_pages(self, username):
        # instantiate default pages and pass in username
        main_menu = MainMenu(self.__stack, username)
        self.__stack.addWidget(main_menu)

        saved_projects_page = SavedProjectsPage(self.__stack, username)
        self.__stack.addWidget(saved_projects_page)

        prebuilt_models_page = PrebuiltModelsPage(self.__stack, username)
        self.__stack.addWidget(prebuilt_models_page)

    def __create_teacher_pages(self):
        # instantiate teacher pages
        question_editor_page = QuestionEditorPage(self.__stack)
        self.__stack.addWidget(question_editor_page)

        student_progress_page = StudentProgressPage(self.__stack)
        self.__stack.addWidget(student_progress_page)
