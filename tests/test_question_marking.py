"""Marking answers to questions: numbers are compared as numbers and words as words, however they are typed."""
import math

import pytest

from conftest import PROJECT_ROOT
from SimulationTabs.InteractiveMode.question_tree import QuestionNode, QuestionTree


@pytest.mark.parametrize("right, typed", [
    (25, "25"), (25, "25.0"), (25, " 25 "), (7.5, "7.5"), (7.5, "7.50"), (0.05, ".05"), (0, "0"), (-3, "-3"),
    ("12.5", "12.50"),      # answers entered in the question editor are stored as text
    ("true", "TRUE"), ("True", "true"), (" True ", "true"), ("Newton", "newton ")])
def test_right_answers(right, typed):
    assert QuestionNode("question", right).is_correct(typed)


@pytest.mark.parametrize("right, typed", [
    (25, "24"), (25, "26"), (25, "-25"), (25, ""), (25, "abc"), (25, "nan"), (25, "inf"), (7.5, "7.4"), (7.5, "7"),
    (11.12, "11.1"), (11.12, "11.2"), (0.05, "0.06"), (0, "0.01"), ("true", "false"), ("true", ""), ("true", "1")])
def test_wrong_answers(right, typed):
    assert not QuestionNode("question", right).is_correct(typed)


# ---- The questions that come with the app ----------------------------------------------------------------------

def sin(degrees):
    return math.sin(math.radians(degrees))


# part of each question -> its answer, worked out here with gravity g
WORKED_ANSWERS = {
    "50 m/s, with an angle of 30°": lambda g: 50 * sin(30),
    "15 m/s, with an angle of 60°": lambda g: 15 * sin(90 - 60),
    "15 m/s with an angle of 80°": lambda g: (15 * sin(80)) ** 2 / (2 * g),     # the maximum height, u² / 2g
    "10 m/s with an angle of 60°": lambda g: 10 ** 2 * sin(2 * 60) / g,         # the range, v² sin 2θ / g
}


def questions_in_the_file():
    tree = QuestionTree.load_tree(PROJECT_ROOT / "question_tree.bin")
    return [node for level in ("Easy", "Intermediate", "Difficult") for node in tree.get_question("Projectile", level)]


def built_in_questions(make_sim, monkeypatch):
    # the ones in the code, which are used when the file is missing
    from SimulationTabs.InteractiveMode.interactive_mode_tab import InteractiveMode

    def missing(filename):
        raise FileNotFoundError(filename)

    monkeypatch.setattr(QuestionTree, "load_tree", staticmethod(missing))
    tree = InteractiveMode(make_sim(), "Guest").question_tree
    return [node for level in ("Easy", "Intermediate", "Difficult") for node in tree.get_question("Projectile", level)]


@pytest.mark.parametrize("g", [9.8, 9.81])  # the questions don't say which to use; the app starts with 9.8
@pytest.mark.parametrize("where", ["file", "code"])
@pytest.mark.parametrize("words", WORKED_ANSWERS)
def test_the_right_answers_to_the_built_in_questions_are_marked_correct(qt_app, make_sim, monkeypatch, where, g, words):
    nodes = questions_in_the_file() if where == "file" else built_in_questions(make_sim, monkeypatch)
    found = [node for node in nodes if words in node.data]
    if where == "file" and not found:
        pytest.skip("this question has been deleted with the question editor")
    question, = found
    assert question.is_correct(f"{WORKED_ANSWERS[words](g):.2f}")
