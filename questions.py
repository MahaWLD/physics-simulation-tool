"""The questions students answer in the simulator's Questions panel, and keeping the database's copy of them complete.

The panel shows the questions in question_tree.bin, which the Question Editor adds to. The database has a copy of each
in its Questions table, because each student's answers are linked to the question's row there. Without that row an
answer can't be recorded.
"""
import mysql.connector

from database import cursor, db
from SimulationTabs.InteractiveMode.question_tree import QuestionTree

QUESTIONS_FILE = "question_tree.bin"

# used when there is no file, or it is damaged
BUILT_IN_QUESTIONS = {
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


def load_questions():
    """The questions in the file as a QuestionTree, or the built-in ones if it is missing or damaged."""
    try:
        tree = QuestionTree.load_tree(QUESTIONS_FILE)
    except Exception:   # unpickling a damaged file can raise almost any error
        tree = QuestionTree()
    if tree.root is None:
        tree.build_question_tree(BUILT_IN_QUESTIONS)
    return tree


def add_missing_to_database(tree):
    """Add the tree's questions that the database doesn't have. The app does this each time it starts, so a new database
    is filled in, as is one missing some. Questions already there are left as they are.

    It never raises a database error, because the app can be used without this: a question that couldn't be added is
    tried again at the next start, and until then the panel tells students that their answer to it wasn't recorded."""
    try:
        cursor.execute("SELECT question FROM Questions")
        stored = {question for (question,) in cursor.fetchall()}
        for model, difficulty, node in tree.all_questions():
            if node.data in stored:
                continue
            stored.add(node.data)
            try:
                cursor.execute("INSERT INTO Questions(model, difficulty_level, question, correct_answer) "
                               "VALUES (%s, %s, %s, %s)", (model, difficulty, node.data, str(node.answer)))
            except mysql.connector.DataError:
                pass    # one that doesn't fit, such as a model's name over 50 characters, doesn't stop the others
        db.commit()
    except mysql.connector.Error:
        pass
