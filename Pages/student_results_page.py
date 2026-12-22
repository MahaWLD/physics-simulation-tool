from Pages.page import Page
from PyQt5 import QtCore, QtGui, QtWidgets

from database import cursor


class StudentProgressPage(Page):
    def __init__(self, stack):
        super().__init__()
        self.__stack = stack
        self.__initUI()

    def __initUI(self):
        self.title = QtWidgets.QLabel(self)
        self.title.setEnabled(True)
        self.title.setGeometry(QtCore.QRect(0, 50, 1601, 171))
        font = QtGui.QFont()
        font.setPointSize(48)
        font.setBold(True)
        font.setWeight(75)
        self.title.setFont(font)
        self.title.setCursor(QtGui.QCursor(QtCore.Qt.ArrowCursor))
        self.title.setLayoutDirection(QtCore.Qt.LeftToRight)
        self.title.setAutoFillBackground(False)
        self.title.setTextFormat(QtCore.Qt.PlainText)
        self.title.setAlignment(QtCore.Qt.AlignCenter)

        self.back_button = QtWidgets.QPushButton(self)
        self.back_button.setGeometry(QtCore.QRect(75, 50, 75, 75))
        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap("Images/BackButtonIcon.png"), QtGui.QIcon.Normal, QtGui.QIcon.Off)
        self.back_button.setIcon(icon)
        self.back_button.setIconSize(QtCore.QSize(60, 60))

        self.student_results_table = QtWidgets.QTableWidget(self)
        self.student_results_table.setGeometry(QtCore.QRect(810, 250, 511, 491))
        self.student_results_table.setColumnCount(4)
        self.student_results_table.setHorizontalHeaderLabels(["Question Number", "User ID", "Answer", "Result"])

        self.question_table = QtWidgets.QTableWidget(self)
        self.question_table.setGeometry(QtCore.QRect(210, 250, 521, 491))
        self.question_table.setColumnCount(4)
        self.question_table.setHorizontalHeaderLabels(["Question Number", "Model", "Difficulty Level", "Question"])

        for table in (self.student_results_table, self.question_table):
            # wide enough for the headings and what's under them, whatever size the text is
            table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
            table.horizontalHeader().setStretchLastSection(True)

        # says why the tables are empty if they couldn't be loaded
        self.message_label = QtWidgets.QLabel(self)
        self.message_label.setGeometry(QtCore.QRect(210, 750, 1111, 81))
        font = QtGui.QFont()
        font.setPointSize(14)
        self.message_label.setFont(font)
        self.message_label.setAlignment(QtCore.Qt.AlignCenter)
        self.message_label.setWordWrap(True)

        self.title.setText("Student Progress")

        self._add_background_text(self.title, self.message_label)
        self.__button_actions()

    def showEvent(self, event):
        if not event.spontaneous():     # the user came to the page, rather than bringing back a minimised window
            self.__load_results()   # including any answers given since the page was last open
        super().showEvent(event)

    def __load_results(self):
        self.message_label.setText("")
        try:
            self.__populate_question_table()
            self.__populate_student_results_table()
        except Exception as error:  # shown rather than raised, which would close the app
            self.question_table.setRowCount(0)
            self.student_results_table.setRowCount(0)
            self.message_label.setText(f"Couldn't load the results. Check that MySQL is running, then go back and open "
                                       f"this page again.\n\nDetails: {error}")

    def __populate_question_table(self):
        self.question_table.clearContents()  # clear table, keeping its headings
        query = "SELECT * FROM Questions"
        cursor.execute(query)
        questions = cursor.fetchall()

        self.question_table.setRowCount(len(questions))
        for i, question in enumerate(questions):
            for j, data in enumerate(question):
                item = QtWidgets.QTableWidgetItem(str(data))
                self.question_table.setItem(i, j, item)

    def __populate_student_results_table(self):
        self.student_results_table.clearContents()  # clear table, keeping its headings
        query = "SELECT * FROM ProgressTracker"
        cursor.execute(query)
        results = cursor.fetchall()

        self.student_results_table.setRowCount(len(results))
        for i, result in enumerate(results):
            for j, data in enumerate(result):
                item = QtWidgets.QTableWidgetItem(str(data))
                self.student_results_table.setItem(i, j, item)

    def __button_actions(self):
        self.back_button.clicked.connect(lambda: self.__stack.setCurrentIndex(1))
