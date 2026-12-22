import mysql.connector
from PyQt5 import QtCore, QtWidgets

from SimulationTabs.InteractiveMode.question_tree import QuestionTree
from SimulationTabs.panel import Panel
from database import cursor, db
from theme import set_role


class InteractiveMode(Panel):
    panel_title = "Questions"

    def __init__(self, simulation, username):
        super().__init__()
        self.__simulation = simulation
        self.__username = username
        self.current_model = "Projectile"
        self.current_difficulty = "Easy"
        self.question_node = None   # the question showing, or None
        self.current_index = 0      # its place among the unanswered questions

        self.preset_questions_data = {
            "Projectile": {
                "Easy": {"True or false? The motion of the projectile is dependent on the mass of it.": "false",
                         "True or false? The distance the projectile travels is dependent on the angle of projection.":
                             "true"},
                "Intermediate": {
                    "If the projectile is launched with a velocity of 50 m/s, with an angle of 30° to the positive "
                    "horizontal, what would the vertical velocity component be in m/s?": 25,
                    "If the projectile is launched with a velocity of 15 m/s, with an angle of 60° to the positive "
                    "horizontal, what would the horizontal velocity component be in m/s?": 7.5},
                "Difficult": {
                    "The projectile is launched with a velocity of 15 m/s with an angle of 80° to the positive "
                    "horizontal, what is the maximum height it reaches in m to 2 d.p.?": 11.12,
                    "The projectile is launched with a velocity of 10 m/s with an angle of 60° to the positive "
                    "horizontal, what is its range of flight in m to 2 d.p.?": 8.83
                }
            }
        }

        self.question_tree = self.__load_questions()

        # self.__insert_preset_questions()  # run once to insert preset questions into the database
        self.__initUI()
        self.__display_question(self.current_model, self.current_difficulty)

    def __load_questions(self):
        try:
            tree = QuestionTree.load_tree("question_tree.bin")
        except Exception:   # missing or damaged: unpickling a damaged file can raise almost any error
            tree = QuestionTree()
        if tree.root is None:
            tree.build_question_tree(self.preset_questions_data)
        return tree

    def __initUI(self):
        model_label = QtWidgets.QLabel("Model")
        self.comboBox = QtWidgets.QComboBox()
        self.comboBox.setAccessibleName("Model")
        self.comboBox.addItems(["Projectile", "Other"])
        model_label.setBuddy(self.comboBox)

        self.easy_button = QtWidgets.QPushButton("Easy")
        self.intermediate_button = QtWidgets.QPushButton("Intermediate")
        self.difficult_button = QtWidgets.QPushButton("Difficult")
        self.__difficulty_buttons = QtWidgets.QButtonGroup(self)
        self.__difficulty_buttons.setExclusive(False)   # __show_difficulty checks the one in use
        difficulties = QtWidgets.QHBoxLayout()
        for button in (self.easy_button, self.intermediate_button, self.difficult_button):
            button.setCheckable(True)   # so a screen reader says which is in use
            self.__difficulty_buttons.addButton(button)
            difficulties.addWidget(button)

        # plain text, so a question such as "Is a < b?" is shown as it was written
        self.question_label = QtWidgets.QLabel()
        self.question_label.setTextFormat(QtCore.Qt.PlainText)
        self.question_label.setWordWrap(True)
        set_role(self.question_label, "heading")

        answer_label = QtWidgets.QLabel("Your answer")
        self.answer_text_edit = QtWidgets.QLineEdit()
        self.answer_text_edit.setAccessibleName("Your answer")
        answer_label.setBuddy(self.answer_text_edit)

        self.submit_button = QtWidgets.QPushButton("Submit")
        set_role(self.submit_button, "primary")
        self.next_button = QtWidgets.QPushButton("Next question")
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self.submit_button)
        buttons.addWidget(self.next_button)

        self.result_label = QtWidgets.QLabel()
        set_role(self.result_label, "heading")
        self.message_label = QtWidgets.QLabel()     # why an answer wasn't recorded
        self.message_label.setTextFormat(QtCore.Qt.PlainText)
        self.message_label.setWordWrap(True)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(model_label)
        layout.addWidget(self.comboBox)
        layout.addLayout(difficulties)
        layout.addSpacing(10)
        layout.addWidget(self.question_label)
        layout.addSpacing(10)
        layout.addWidget(answer_label)
        layout.addWidget(self.answer_text_edit)
        layout.addLayout(buttons)
        layout.addWidget(self.result_label)
        layout.addWidget(self.message_label)

        self.__show_difficulty()
        self.__button_actions()

    def __button_actions(self):
        self.__difficulty_buttons.buttonClicked[QtWidgets.QAbstractButton].connect(self.__edit_question_difficulty)
        self.comboBox.currentIndexChanged.connect(self.__edit_model)
        self.answer_text_edit.returnPressed.connect(self.__submit_question)
        self.submit_button.clicked.connect(self.__submit_question)
        self.next_button.clicked.connect(self.__next_question)

    def __show_difficulty(self):
        for button in self.__difficulty_buttons.buttons():
            chosen = button.text() == self.current_difficulty
            button.setChecked(chosen)
            set_role(button, "chosen" if chosen else None)

    def __edit_question_difficulty(self, button):
        self.current_difficulty = button.text()
        self.__show_difficulty()
        self.current_index = 0  # start at first question
        self.__display_question(self.current_model, self.current_difficulty)

    def __edit_model(self):
        self.current_model = self.comboBox.currentText()
        self.current_index = 0
        self.__display_question(self.current_model, self.current_difficulty)

    def __insert_preset_questions(self):
        for model, difficulty_levels in self.preset_questions_data.items():
            for difficulty, questions in difficulty_levels.items():
                for question, answer in questions.items():
                    self.__insert_questions(model, difficulty, question, answer)

    @staticmethod
    def __insert_questions(model, difficulty, question, correct_answer):
        insert_question_query = '''
            INSERT INTO Questions(model, difficulty_level, question, correct_answer)
            VALUES (%s, %s, %s, %s)'''

        cursor.execute(insert_question_query, (model, difficulty, question, correct_answer))

        db.commit()

    def __display_question(self, model, difficulty):
        # show the unanswered question at current_index, or say why there isn't one
        self.answer_text_edit.clear()
        self.result_label.clear()
        self.message_label.clear()

        question_nodes = self.__get_unanswered_questions(model, difficulty)
        if question_nodes:
            self.question_node = question_nodes[self.current_index]
            self.question_label.setText(self.question_node.data)
        else:
            self.question_node = None
            if self.question_tree.get_question(model, difficulty):
                self.question_label.setText("All questions have been answered correctly!")
            else:
                self.question_label.setText("There are no questions here yet. Choose another model or difficulty.")

        for widget in (self.answer_text_edit, self.submit_button, self.next_button):
            widget.setEnabled(self.question_node is not None)

    def __submit_question(self):
        if self.question_node is None:
            return  # the panel already says that there is no question to answer

        answer = self.answer_text_edit.text()
        if self.question_node.is_correct(answer):
            self.result_label.setText("Correct!")
            self.question_node.answered_correctly = True
            result = 1
        else:
            self.result_label.setText("Incorrect.")
            result = 0

        try:
            problem = self.__record_answer(answer, result)
            role = "hint"
        except Exception as error:  # shown rather than raised, which would close the app
            advice = " Check that MySQL is running." if isinstance(error, mysql.connector.Error) else ""
            problem = f"Your answer couldn't be recorded.{advice}\n\nDetails: {error}"
            role = "error"
        set_role(self.message_label, role)
        self.message_label.setText(problem)

    def __record_answer(self, answer, result):
        """Save the answer for the user's statistics. Returns why it wasn't saved, or "" if it was."""
        if self.__username == "Guest":
            return "Sign in to keep a record of your answers."

        # LIMIT 1 because a question can be in the table twice, and MySQL refuses another query while a row is unread
        query = "SELECT questionID FROM Questions WHERE question = %s LIMIT 1"
        cursor.execute(query, (self.question_node.data,))
        record = cursor.fetchone()
        if record is None:
            return "This question isn't in the database, so your answer wasn't recorded."
        question_id = record[0]

        # check if primary key exists
        check_query = "SELECT COUNT(*) FROM ProgressTracker WHERE questionID = %s AND userID = %s"
        cursor.execute(check_query, (question_id, self.__username))
        record_count = cursor.fetchone()[0]

        if record_count > 0:
            # update the existing record if primary key exists
            update_progress_query = '''
                UPDATE ProgressTracker
                SET answer = %s, result = %s
                WHERE questionID = %s AND userID = %s'''
            cursor.execute(update_progress_query, (answer, result, question_id, self.__username))
        else:
            # insert a new record
            insert_progress_query = '''
                INSERT INTO ProgressTracker(questionID, userID, answer, result)
                VALUES (%s, %s, %s, %s)'''
            cursor.execute(insert_progress_query, (question_id, self.__username, answer, result))

        db.commit()
        return ""

    def __get_unanswered_questions(self, model, difficulty):
        question_nodes = []
        questions = self.question_tree.get_question(model, difficulty)
        for question in questions:
            if not question.answered_correctly:
                question_nodes.append(question)
        return question_nodes

    def __next_question(self):
        question_nodes = self.__get_unanswered_questions(self.current_model, self.current_difficulty)
        if question_nodes:
            # index of the question remains within the bounds
            self.current_index = (self.current_index + 1) % len(question_nodes)
        self.__display_question(self.current_model, self.current_difficulty)
