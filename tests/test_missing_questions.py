"""When the app starts, it adds the questions that the database doesn't have, so that students' answers to them are kept.

The queries run on an in-memory SQLite database standing in for MySQL."""
import sqlite3
from types import SimpleNamespace

import mysql.connector
import pytest

import questions
from conftest import PROJECT_ROOT
from SimulationTabs.InteractiveMode.question_tree import QuestionTree

SCHEMA = """
CREATE TABLE Questions(questionID INTEGER PRIMARY KEY AUTOINCREMENT, model TEXT NOT NULL CHECK (length(model) <= 50),
                       difficulty_level TEXT NOT NULL, question TEXT NOT NULL, correct_answer TEXT NOT NULL);
"""
DATA = {"Projectile": {"Easy": {"E1": "true"}, "Intermediate": {"I1": 25, "I2": 7.5}, "Difficult": {}},
        "Pendulum": {"Easy": {"P1": "Newton"}, "Intermediate": {}, "Difficult": {}}}     # a teacher's own model
ROWS = [("Projectile", "Easy", "E1", "true"), ("Projectile", "Intermediate", "I1", "25"),
        ("Projectile", "Intermediate", "I2", "7.5"), ("Pendulum", "Easy", "P1", "Newton")]


class SqliteCursor:
    def __init__(self, connection):
        self.__cursor = connection.cursor()
        self.fail = False

    def execute(self, query, params=()):
        if self.fail:
            raise mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server", errno=2013)
        try:
            self.__cursor.execute(query.replace("%s", "?"), params)
        except sqlite3.IntegrityError as error:     # as MySQL's strict mode refuses a value too long for its column
            raise mysql.connector.errors.DataError(msg=str(error), errno=1406) from error

    def fetchall(self):
        return self.__cursor.fetchall()


@pytest.fixture
def database(monkeypatch):
    connection = sqlite3.connect(":memory:")
    connection.executescript(SCHEMA)
    cursor = SqliteCursor(connection)
    monkeypatch.setattr(questions, "cursor", cursor)
    monkeypatch.setattr(questions, "db", connection)
    yield SimpleNamespace(cursor=cursor, connection=connection)
    connection.close()


def stored(database):
    database.connection.rollback()  # leaves only what was committed
    return database.connection.execute("SELECT model, difficulty_level, question, correct_answer FROM Questions "
                                       "ORDER BY questionID").fetchall()


def tree_of(data):
    tree = QuestionTree()
    tree.build_question_tree(data)
    return tree


def test_an_empty_database_is_given_every_question(database):
    questions.add_missing_to_database(tree_of(DATA))
    assert stored(database) == ROWS


def test_starting_again_adds_nothing(database):
    for _ in range(3):
        questions.add_missing_to_database(tree_of(DATA))
    assert stored(database) == ROWS


def test_questions_already_there_are_left_as_they_are(database):
    # students' answers are linked to a question by its ID, so it must stay the same row
    database.connection.execute("INSERT INTO Questions VALUES (7, 'Projectile', 'Easy', 'I1', '24')")
    database.connection.execute("INSERT INTO Questions VALUES (9, 'Other', 'Easy', 'Not in the file', 'yes')")
    database.connection.commit()
    questions.add_missing_to_database(tree_of(DATA))
    assert stored(database) == [("Projectile", "Easy", "I1", "24"), ("Other", "Easy", "Not in the file", "yes"),
                                ROWS[0], ROWS[2], ROWS[3]]
    assert database.connection.execute("SELECT questionID FROM Questions WHERE question = 'I1'").fetchall() == [(7,)]


def test_a_question_in_the_file_twice_is_added_once(database):
    # an answer is recorded against the question with the same words, wherever it is in the file
    questions.add_missing_to_database(tree_of({"Projectile": {"Easy": {"E1": "true"}, "Difficult": {"E1": "true"}}}))
    assert stored(database) == [ROWS[0]]


def test_a_question_the_database_refuses_doesnt_stop_the_others(database):
    too_long = {"M" * 51: {"Easy": {"Long": "true"}}}
    questions.add_missing_to_database(tree_of({**too_long, **DATA}))
    assert stored(database) == ROWS


def test_the_app_still_starts_if_the_connection_is_lost(database):
    database.cursor.fail = True
    questions.add_missing_to_database(tree_of(DATA))
    database.cursor.fail = False
    assert stored(database) == []
    questions.add_missing_to_database(tree_of(DATA))    # the next start
    assert stored(database) == ROWS


@pytest.fixture
def started(qt_app, database, monkeypatch):
    """Start the app as main.py does, without showing its window or waiting for it to be closed."""
    import main

    def start():
        monkeypatch.setattr(main, "QApplication", lambda arguments: SimpleNamespace(exec_=lambda: 0))
        monkeypatch.setattr(main, "use_display_scaling", lambda: None)
        monkeypatch.setattr(main, "use_light_colours", lambda app: None)
        monkeypatch.setattr(main.MainWindow, "open", lambda window: None)
        with pytest.raises(SystemExit) as stopped:
            main.main()
        return stopped.value.code

    return SimpleNamespace(main=main, start=start)


def test_starting_the_app_adds_the_questions_in_the_file(started, database, monkeypatch):
    monkeypatch.chdir(PROJECT_ROOT)
    monkeypatch.setattr(started.main, "database_available", lambda: True)
    assert started.start() == 0
    in_the_file = [node.data for _, _, node in questions.load_questions().all_questions()]
    assert len(in_the_file) >= 6 and [row[2] for row in stored(database)] == in_the_file


@pytest.mark.parametrize("contents", [None, b"not a question tree"])
def test_starting_without_a_usable_file_adds_the_built_in_questions(started, database, tmp_path, monkeypatch, contents):
    if contents is not None:
        (tmp_path / "question_tree.bin").write_bytes(contents)
    monkeypatch.setattr(started.main, "database_available", lambda: True)
    monkeypatch.setattr(started.main, "LoginPage", lambda window: started.main.QStackedWidget())
    monkeypatch.chdir(tmp_path)
    assert started.start() == 0
    assert len(stored(database)) == 6


def test_nothing_is_added_when_the_app_cant_connect(started, database, monkeypatch):
    monkeypatch.setattr(started.main, "database_available", lambda: False)
    assert started.start() == 1
    assert stored(database) == []
