"""The questions panel: choosing and answering questions, and what it says when an answer can't be recorded.

Its queries run on an in-memory SQLite database standing in for MySQL. Like MySQL's cursor, it refuses another query
while there are rows left to read.
"""
import sqlite3

import mysql.connector
import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest

import SimulationTabs.InteractiveMode.interactive_mode_tab as questions
from SimulationTabs.InteractiveMode.question_tree import QuestionTree
from SimulationTabs.panel import SidePanel

QUESTIONS = {"Projectile": {"Easy": {"E1": "true", "E2": "false", "E3": "true"}, "Intermediate": {"I1": "true"},
                            "Difficult": {}}}


class SqliteCursor:
    def __init__(self, connection):
        self.__cursor = connection.cursor()
        self.rows = []
        self.queries = 0
        self.fail = False   # as MySQL would when it isn't running

    def execute(self, query, params=()):
        self.queries += 1
        if self.fail:
            raise mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server", errno=2013)
        if self.rows:
            raise mysql.connector.errors.InternalError("Unread result found")
        self.rows = self.__cursor.execute(query.replace("%s", "?"), params).fetchall()

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None


@pytest.fixture
def database(monkeypatch):
    connection = sqlite3.connect(":memory:")
    connection.executescript("""
        CREATE TABLE Questions(questionID INTEGER PRIMARY KEY, question TEXT NOT NULL);
        CREATE TABLE ProgressTracker(questionID INT, userID TEXT, answer TEXT, result INT,
                                     PRIMARY KEY (userID, questionID));
        INSERT INTO Questions(question) VALUES ('E1'), ('E2'), ('E3'), ('I1');""")
    cursor = SqliteCursor(connection)
    cursor.connection = connection
    monkeypatch.setattr(questions, "cursor", cursor)
    monkeypatch.setattr(questions, "db", connection)
    yield cursor
    connection.close()


def answers(database):
    return database.connection.execute("SELECT questionID, userID, answer, result FROM ProgressTracker").fetchall()


@pytest.fixture
def make_panel(qt_app, database, sim, monkeypatch):
    """Return a function that opens the panel with these questions rather than the ones in the project's file."""
    side_panels = []

    def make(data=QUESTIONS, username="student1"):
        tree = QuestionTree()
        tree.build_question_tree(data)
        monkeypatch.setattr(QuestionTree, "load_tree", staticmethod(lambda filename: tree))
        side_panel = SidePanel()
        side_panel.setFixedWidth(400)   # as in the simulator
        side_panel.show_panel(questions.InteractiveMode(sim, username))
        side_panels.append(side_panel)
        return side_panel.panel

    yield make
    for side_panel in side_panels:
        side_panel.close_all()


def answer(panel, text):
    panel.answer_text_edit.setText(text)
    panel.submit_button.click()


# ---- answering ----------------------------------------------------------------------------------------------

def test_answers_are_marked_and_recorded(make_panel, database):
    panel = make_panel()
    assert panel.question_label.text() == "E1"
    answer(panel, "TRUE")   # capitals don't matter
    assert panel.result_label.text() == "Correct!" and panel.message_label.text() == ""

    panel.next_button.click()
    assert panel.result_label.text() == "" and panel.answer_text_edit.text() == ""
    second = panel.question_label.text()
    answer(panel, "perhaps")
    assert panel.result_label.text() == "Incorrect."
    assert answers(database) == [(1, "student1", "TRUE", 1), (int(second[1]), "student1", "perhaps", 0)]


def test_answering_again_replaces_the_recorded_answer(make_panel, database):
    panel = make_panel()
    answer(panel, "false")
    answer(panel, "true")
    assert answers(database) == [(1, "student1", "true", 1)]


def test_enter_in_the_answer_box_submits(make_panel, database):
    panel = make_panel()
    QTest.keyClicks(panel.answer_text_edit, "true")
    QTest.keyClick(panel.answer_text_edit, Qt.Key_Return)
    assert panel.result_label.text() == "Correct!"
    assert len(answers(database)) == 1


# ---- choosing questions -------------------------------------------------------------------------------------

def test_the_difficulty_in_use_stands_out(make_panel):
    panel = make_panel()
    buttons = (panel.easy_button, panel.intermediate_button, panel.difficult_button)
    assert [button.property("role") for button in buttons] == ["chosen", None, None]

    for _ in range(2):  # clicking the one in use leaves it in use
        panel.intermediate_button.click()
        assert [button.property("role") for button in buttons] == [None, "chosen", None]
        assert [button.isChecked() for button in buttons] == [False, True, False]
        assert panel.question_label.text() == "I1"


def test_another_difficulty_starts_at_its_first_question(make_panel):
    panel = make_panel()
    panel.next_button.click()
    panel.next_button.click()
    assert panel.question_label.text() == "E3"

    panel.intermediate_button.click()   # which has fewer questions than that
    assert panel.question_label.text() == "I1"


def assert_no_question(panel):
    for widget in (panel.answer_text_edit, panel.submit_button, panel.next_button):
        assert not widget.isEnabled()


def test_a_model_or_difficulty_without_questions_says_so(make_panel, database):
    panel = make_panel()
    panel.difficult_button.click()
    assert "no questions" in panel.question_label.text()
    assert_no_question(panel)

    panel.easy_button.click()
    assert panel.submit_button.isEnabled()
    panel.comboBox.setCurrentText("Other")
    assert "no questions" in panel.question_label.text()
    assert_no_question(panel)


def test_submitting_with_no_question_showing_records_nothing(make_panel, database):
    panel = make_panel()    # the question before was E1
    panel.difficult_button.click()
    panel.answer_text_edit.returnPressed.emit()
    assert panel.result_label.text() == ""
    assert database.queries == 0


def test_all_answered_correctly(make_panel):
    panel = make_panel()
    panel.intermediate_button.click()
    answer(panel, "true")
    assert panel.question_label.text() == "I1"  # still there to look at
    panel.next_button.click()
    assert panel.question_label.text() == "All questions have been answered correctly!"
    assert_no_question(panel)


# ---- answers that can't be recorded -------------------------------------------------------------------------

def test_question_missing_from_the_database_is_explained(make_panel, database):
    database.connection.execute("DELETE FROM Questions")
    panel = make_panel()
    answer(panel, "true")
    assert panel.result_label.text() == "Correct!"
    assert "isn't in the database" in panel.message_label.text()
    assert answers(database) == []


def test_question_in_the_database_twice_is_recorded_once(make_panel, database):
    database.connection.execute("INSERT INTO Questions(question) VALUES ('E1')")
    panel = make_panel()
    answer(panel, "true")
    assert panel.message_label.text() == ""
    assert len(answers(database)) == 1


def test_database_error_is_shown_not_raised(make_panel, database):
    database.fail = True
    panel = make_panel()
    answer(panel, "true")
    assert panel.result_label.text() == "Correct!"
    assert "couldn't be recorded" in panel.message_label.text()
    assert "Lost connection to MySQL server" in panel.message_label.text()
    assert panel.message_label.property("role") == "error"

    database.fail = False
    answer(panel, "true")   # trying again
    assert panel.message_label.text() == ""
    assert len(answers(database)) == 1


def test_guests_answers_are_marked_but_not_recorded(make_panel, database):
    panel = make_panel(username="Guest")
    answer(panel, "true")
    assert panel.result_label.text() == "Correct!"
    assert "Sign in" in panel.message_label.text()
    assert database.queries == 0


# ---- the questions' file ------------------------------------------------------------------------------------

@pytest.mark.parametrize("contents", [None, b"", b"not a question tree", b"\x80\x04N."])   # the last holds None
def test_a_missing_or_damaged_file_gives_the_built_in_questions(qt_app, sim, tmp_path, monkeypatch, contents):
    monkeypatch.chdir(tmp_path)
    file = tmp_path / "question_tree.bin"
    if contents is not None:
        file.write_bytes(contents)
    panel = questions.InteractiveMode(sim, "student1")

    assert panel.question_label.text().startswith("True or false? The motion of the projectile")
    assert (file.read_bytes() if file.exists() else None) == contents   # opening the panel writes nothing


# ---- fitting the column -------------------------------------------------------------------------------------

def test_a_long_question_wraps_to_the_column(make_panel):
    long_question = "What is the range of a projectile launched at 60° to the horizontal? " * 6
    panel = make_panel({"Projectile": {"Easy": {long_question: "1"}, "Intermediate": {}, "Difficult": {}}})
    QTest.qWait(1)  # lays it out
    label = panel.question_label
    assert panel.width() <= 376
    assert label.height() >= label.heightForWidth(label.width()) > 3 * label.fontMetrics().height()


def test_a_question_is_shown_as_it_was_written(make_panel):
    question = "Is <b>a</b> < b?"
    panel = make_panel({"Projectile": {"Easy": {question: "1"}, "Intermediate": {}, "Difficult": {}}})
    assert panel.question_label.textFormat() == Qt.PlainText


def test_tab_goes_through_the_panel_in_reading_order(make_panel):
    panel = make_panel()
    panel.window().activateWindow()
    expected = [panel.comboBox, panel.easy_button, panel.intermediate_button, panel.difficult_button,
                panel.answer_text_edit, panel.submit_button, panel.next_button]
    for widget in expected:     # Qt leaves buttons out of the Tab order on a Mac, unless the system says otherwise
        widget.setFocusPolicy(Qt.StrongFocus)

    expected[0].setFocus()
    visited = [panel.window().focusWidget()]
    for _ in expected[1:]:
        QTest.keyClick(panel.window().focusWidget(), Qt.Key_Tab)
        visited.append(panel.window().focusWidget())
    assert visited == expected
    assert panel.comboBox.accessibleName() == "Model"
    assert panel.answer_text_edit.accessibleName() == "Your answer"


def test_a_right_number_is_marked_and_recorded_as_correct(make_panel, database):
    panel = make_panel({"Projectile": {"Easy": {"E1": 25}, "Intermediate": {}, "Difficult": {}}})
    answer(panel, "25")
    assert panel.result_label.text() == "Correct!"
    assert answers(database) == [(1, "student1", "25", 1)]
