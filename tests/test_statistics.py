"""The statistics tab showed "None" for a user who had not answered any questions."""
from decimal import Decimal

import pytest
from PyQt5.QtWidgets import QApplication, QWidget


class StatsCursor:
    """Answers the statistics queries the way MySQL would for the given ProgressTracker rows."""

    def __init__(self, total_questions, results):
        self.total_questions = total_questions
        self.results = results      # the user's `result` values (BOOLEAN stored as 0/1)
        self.queries = []
        self._row = None

    def execute(self, query, params=()):
        self.queries.append((query, params))
        q = query.upper()
        n = len(self.results)
        if "FROM QUESTIONS" in q:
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


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def open_settings(monkeypatch, cursor):
    import Pages.settings

    monkeypatch.setattr(Pages.settings, "cursor", cursor)
    parent = QWidget()      # the app passes its page window as the parent
    settings = Pages.settings.Settings(parent)
    settings.set_username("student1")
    return parent, settings


def test_user_with_no_answers_sees_zero_not_none(app, monkeypatch):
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
def test_user_with_answers_shows_whole_percent(app, monkeypatch, results, accuracy):
    cursor = StatsCursor(total_questions=10, results=results)
    parent, settings = open_settings(monkeypatch, cursor)

    assert settings.questions_answered_label.text() == f"Questions answered: {len(results)}/10"
    assert settings.correct_answers_label.text() == f"Correct answers: {sum(results)}"
    assert settings.accuracy_label.text() == f"Accuracy: {accuracy}"
