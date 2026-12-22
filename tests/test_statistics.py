"""The question statistics in Settings: the figures, when they're loaded, and deleting them."""
from decimal import Decimal

import mysql.connector
import pytest
from PyQt5.QtWidgets import QMessageBox, QWidget


class StatsCursor:
    """Answers the statistics queries the way MySQL would for the given ProgressTracker rows."""

    def __init__(self, total_questions, results):
        self.total_questions = total_questions
        self.results = results      # the user's `result` values (BOOLEAN stored as 0/1)
        self.queries = []
        self.fail = False           # as MySQL would when it isn't running
        self._row = None

    def execute(self, query, params=()):
        if self.fail:
            raise mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server", errno=2013)
        self.queries.append((query, params))
        q = query.upper()
        n = len(self.results)
        if q.startswith("DELETE"):
            self.results = []
        elif "FROM QUESTIONS" in q:
            self._row = (self.total_questions,)
        elif "COUNT(*)" in q:
            self._row = (n,)
        elif "SUM(RESULT)" in q:
            self._row = (Decimal(sum(self.results)) if n else None,)    # SUM over no rows is NULL
        elif "AVG(RESULT)" in q:
            # MySQL's AVG of an integer column is a DECIMAL with 4 more decimal places; over no rows it is NULL
            self._row = ((Decimal(sum(self.results)) / n).quantize(Decimal("0.0001")) if n else None,)
        else:
            raise AssertionError(f"unexpected query: {query}")

    def fetchone(self):
        return self._row


class FakeConnection:
    commits = 0

    def commit(self):
        self.commits += 1


def open_settings(monkeypatch, cursor, username="student1"):
    import Pages.settings

    monkeypatch.setattr(Pages.settings, "cursor", cursor)
    monkeypatch.setattr(Pages.settings, "db", FakeConnection())
    parent = QWidget()      # the app passes its page window as the parent
    settings = Pages.settings.Settings(parent)
    if username is not None:
        settings.set_username(username)
    settings.show()
    return parent, settings


@pytest.fixture
def dialogs(monkeypatch):
    """Record message boxes instead of showing them. Set `answer` to the button to click when asked."""
    class Dialogs:
        answer = "Cancel"

        def __init__(self):
            self.questions, self.warnings = [], []

    shown = Dialogs()

    def exec_(box):
        shown.questions.append((box.text(), box.defaultButton().text()))
        next(b for b in box.buttons() if b.text() == shown.answer).click()

    monkeypatch.setattr(QMessageBox, "exec_", exec_)
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text, *rest: shown.warnings.append((title, text)))
    return shown


def test_user_with_no_answers_sees_zero_not_none(qt_app, monkeypatch):
    cursor = StatsCursor(total_questions=5, results=[])
    parent, settings = open_settings(monkeypatch, cursor)

    assert settings.questions_answered_label.text() == "Questions answered: 0/5"
    assert settings.correct_answers_label.text() == "Correct answers: 0"
    assert settings.accuracy_label.text() == "Accuracy: 0%"
    assert all(params in ((), ("student1",)) for _, params in cursor.queries)


@pytest.mark.parametrize("results, accuracy", [
    ([1, 1, 0, 1], "75%"),
    ([1, 1, 0], "67%"),          # 66.67% rounds to the nearest whole percent
    ([1] + [0] * 7, "13%"),      # 12.5%: halves round up
])
def test_user_with_answers_shows_whole_percent(qt_app, monkeypatch, results, accuracy):
    cursor = StatsCursor(total_questions=10, results=results)
    parent, settings = open_settings(monkeypatch, cursor)

    assert settings.questions_answered_label.text() == f"Questions answered: {len(results)}/10"
    assert settings.correct_answers_label.text() == f"Correct answers: {sum(results)}"
    assert settings.accuracy_label.text() == f"Accuracy: {accuracy}"


# ---- when they're loaded ------------------------------------------------------------------------------------

def test_statistics_are_loaded_each_time_settings_is_shown(qt_app, monkeypatch):
    cursor = StatsCursor(total_questions=5, results=[1])
    parent, settings = open_settings(monkeypatch, cursor)
    settings.close()
    cursor.results = [1, 0]     # another question is answered while it's closed

    settings.show()
    assert settings.questions_answered_label.text() == "Questions answered: 2/5"
    assert settings.accuracy_label.text() == "Accuracy: 50%"


def test_signing_in_does_not_load_them(qt_app, monkeypatch):
    cursor = StatsCursor(total_questions=5, results=[1])
    parent, settings = open_settings(monkeypatch, cursor, username=None)
    settings.close()
    settings.set_username("student1")
    assert cursor.queries == []


def test_unreachable_database_is_explained_in_place_of_the_figures(qt_app, monkeypatch):
    cursor = StatsCursor(total_questions=5, results=[1])
    cursor.fail = True
    parent, settings = open_settings(monkeypatch, cursor)
    assert "Couldn't load your statistics" in settings.stats_message.text()
    assert "Lost connection to MySQL server" in settings.stats_message.text()
    assert settings.stats_message.isVisible()
    assert not settings.accuracy_label.isVisible() and not settings.delete_stats_button.isVisible()

    settings.close()
    cursor.fail = False     # it's running again
    settings.show()
    assert settings.accuracy_label.isVisible() and settings.accuracy_label.text() == "Accuracy: 100%"
    assert not settings.stats_message.isVisible()


def test_guest_is_told_to_sign_in(qt_app, monkeypatch):
    cursor = StatsCursor(total_questions=5, results=[])
    parent, settings = open_settings(monkeypatch, cursor, username="Guest")
    assert "Sign in" in settings.stats_message.text() and settings.stats_message.isVisible()
    assert not settings.delete_stats_button.isVisible()
    assert cursor.queries == []


def test_no_statistics_where_the_user_is_not_known(qt_app, monkeypatch):
    parent, settings = open_settings(monkeypatch, StatsCursor(total_questions=5, results=[]), username=None)
    assert not settings.statistics.isVisible()


# ---- deleting them ------------------------------------------------------------------------------------------

def test_deleting_statistics_asks_first_and_cancel_keeps_them(qt_app, monkeypatch, dialogs):
    cursor = StatsCursor(total_questions=5, results=[1, 1])
    parent, settings = open_settings(monkeypatch, cursor)
    settings.delete_stats_button.click()

    assert dialogs.questions == [("Delete your question statistics?", "Cancel")]    # Cancel is the default
    assert cursor.results == [1, 1]
    assert settings.correct_answers_label.text() == "Correct answers: 2"


def test_deleting_statistics_once_confirmed(qt_app, monkeypatch, dialogs):
    import Pages.settings

    cursor = StatsCursor(total_questions=5, results=[1, 1])
    parent, settings = open_settings(monkeypatch, cursor)
    dialogs.answer = "Delete"
    settings.delete_stats_button.click()

    assert cursor.results == [] and Pages.settings.db.commits == 1
    assert next(params for query, params in cursor.queries if query.startswith("DELETE")) == ("student1",)
    assert settings.questions_answered_label.text() == "Questions answered: 0/5"


def test_database_error_while_deleting_is_shown_not_raised(qt_app, monkeypatch, dialogs):
    cursor = StatsCursor(total_questions=5, results=[1, 1])
    parent, settings = open_settings(monkeypatch, cursor)
    dialogs.answer = "Delete"
    cursor.fail = True
    settings.delete_stats_button.click()

    (title, text), = dialogs.warnings
    assert title == "Couldn't delete statistics" and "Lost connection to MySQL server" in text
    assert cursor.results == [1, 1]
