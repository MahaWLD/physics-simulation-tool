"""The whole app in its one window, used as a new user would use it: create an account, build and run a scene, save it, go
back to the menu, open it again and leave. Its queries run on an in-memory SQLite database standing in for MySQL."""
import csv
import sqlite3
from importlib import import_module

import pytest
from PyQt5 import QtWidgets
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest

from conftest import PROJECT_ROOT
from helpers import click_scene, run_frames
from test_saving import SCHEMA, SqliteCursor

OTHER_TABLES = """
CREATE TABLE Credentials(username TEXT PRIMARY KEY NOT NULL, password TEXT NOT NULL, account_type TEXT NOT NULL);
CREATE TABLE Questions(questionID INTEGER PRIMARY KEY AUTOINCREMENT, model TEXT, difficulty_level TEXT, question TEXT,
                       correct_answer TEXT);
CREATE TABLE ProgressTracker(questionID INT, userID TEXT, answer TEXT, result BOOLEAN, PRIMARY KEY (userID, questionID));
"""
USERS_OF_THE_DATABASE = ["questions", "simulation", "Pages.add_user_window", "Pages.main_menu", "Pages.saved_projects_page",
                         "Pages.settings", "SimulationTabs.InteractiveMode.interactive_mode_tab"]


@pytest.fixture
def window(qt_app, monkeypatch, tmp_path):
    """The app as it starts, on the login page."""
    import main
    from Pages.login_page import LoginPage

    connection = sqlite3.connect(":memory:")
    connection.executescript(SCHEMA + OTHER_TABLES)
    for name in USERS_OF_THE_DATABASE:
        module = import_module(name)
        monkeypatch.setattr(module, "cursor", SqliteCursor(connection))
        if hasattr(module, "db"):
            monkeypatch.setattr(module, "db", connection)
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *args: None)   # "Account created"
    monkeypatch.chdir(PROJECT_ROOT)

    window = main.MainWindow()
    window.addWidget(LoginPage(window))
    window.resize(1366, 768)
    window.show()
    yield window
    window.hide()
    window.deleteLater()
    connection.close()


def click(widget):
    assert widget.isVisible() and widget.isEnabled()
    QTest.mouseClick(widget, Qt.LeftButton)


def shown(widget_type):
    """The window of this type that is open."""
    found, = [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, widget_type) and w.isVisible()]
    return found


def place(page, position):
    click(page.side_panel.panel.done_button)
    run_frames(page)
    click_scene(page, *position)
    run_frames(page)


def create_account(window):
    """Create an account, which signs in. Returns the menu it goes to."""
    from Pages.add_user_window import AddUser

    click(window.currentWidget().sign_in_button)
    sign_up = shown(AddUser)
    sign_up.tabWidget.setCurrentWidget(sign_up.SignupTab)
    sign_up.username_entry_2.setText("sam")
    sign_up.password_entry_2.setText("a long password")
    sign_up.confirm_password_entry.setText("a long password")
    click(sign_up.register_button)
    assert window.currentIndex() == 1
    return window.currentWidget()


def test_a_new_students_answers_count_in_their_statistics_with_a_new_database(window):
    import questions

    questions.add_missing_to_database(questions.load_questions())   # as main.py does when the app starts
    total = len(list(questions.load_questions().all_questions()))
    menu = create_account(window)
    click(menu.new_project_button)
    page = window.currentWidget()
    click(page.interactive_mode_button)
    panel = page.side_panel.panel
    panel.answer_text_edit.setText("false")
    click(panel.submit_button)
    assert (panel.result_label.text(), panel.message_label.text()) == ("Correct!", "")

    click(page.settings_button)
    settings = page.side_panel.panel
    assert settings.questions_answered_label.text() == f"Questions answered: 1/{total}"
    assert settings.correct_answers_label.text() == "Correct answers: 1"


def test_a_new_user_can_do_everything_in_one_window(window, tmp_path, monkeypatch):
    menu = create_account(window)

    # add a ball and a block
    click(menu.new_project_button)
    page = window.currentWidget()
    assert window.isVisible() and page is not menu
    click(page.object_tab_button)
    click(page.side_panel.panel.ball_button)
    place(page, (400, 300))
    click(page.side_panel.back_button)
    click(page.side_panel.panel.block_button)
    place(page, (700, 300))
    simulation = page._SimulatorPage__simulation
    ball, block = simulation.objects

    # apply a force to the ball
    click(page.properties_button)
    page.side_panel.panel.object_selected_combobox.setCurrentText(ball.name)
    click(page.side_panel.panel.apply_force_button)
    page.side_panel.panel.x_spinbox.setValue(100)
    click(page.side_panel.panel.done_button)
    assert ball.applied_force == (100, 0)

    # add a cannon, then fire and reload it
    click(page.object_tab_button)
    click(page.side_panel.panel.cannon_button)
    run_frames(page)
    click_scene(page, 1100, 300)
    run_frames(page)
    cannon, = simulation.scene.models
    projectile = simulation.scene.projectile_of(cannon)
    click(page.cannon_controls(cannon).aim_button)
    page.side_panel.panel.angle_spinbox.setValue(45)
    click(page.side_panel.panel.fire_button)
    click(page.graph_button)
    click(page.pause_resume_button)
    run_frames(page, 30)
    assert projectile.position[1] > 5
    click(page.cannon_controls(cannon).reload_button)
    click(page.pause_resume_button)

    # export the graph's data
    monkeypatch.chdir(tmp_path)
    click(page.graph_panel.save_as_csv_button)
    with open(tmp_path / "object_data.csv", newline="") as file:
        assert len(list(csv.DictReader(file))) >= 20
    monkeypatch.chdir(PROJECT_ROOT)

    # save it, then go back to the menu, which has nothing to ask about
    click(page.save_button)
    page.side_panel.panel.project_name_input.setText("My project")
    QTest.keyClick(page.side_panel.panel.project_name_input, Qt.Key_Return)
    assert page.message_label.text() == "Saved 'My project'"
    click(page.menu_button)
    assert window.currentWidget() is menu

    # open it again
    click(menu.load_project_button)
    saved_projects = window.currentWidget().project_list
    item, = [saved_projects.item(i) for i in range(saved_projects.count())]
    assert item.text() == "My project"
    QTest.mouseClick(saved_projects.viewport(), Qt.LeftButton, pos=saved_projects.visualItemRect(item).center())
    reopened = window.currentWidget()._SimulatorPage__simulation
    assert {obj.name for obj in reopened.objects} >= {ball.name, block.name}
    assert reopened.find_object(ball.name).applied_force == (100, 0)
    assert reopened.scene.models[0].angle_degrees == 45

    # and leave
    click(window.currentWidget().menu_button)
    assert window.currentWidget() is menu
    assert window.close()
