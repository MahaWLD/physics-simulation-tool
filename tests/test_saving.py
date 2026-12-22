"""Saving and opening projects: asking before replacing one, and showing what happened.

The app's queries run on an in-memory SQLite database standing in for MySQL, so a failed save
can be checked for leaving the saved project exactly as it was. Like MySQL's SMALLINT UNSIGNED columns in strict
mode, its positions refuse numbers outside 0 to 65535.
"""
import sqlite3
from datetime import datetime

import mysql.connector
import pytest
from PyQt5 import QtWidgets

from conftest import PROJECT_ROOT
from helpers import ball_data, block_data

SCHEMA = """
CREATE TABLE SavedProjects(
    projectID INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name TEXT NOT NULL,
    userID TEXT NOT NULL,
    FPS INT DEFAULT 60,
    date_created TEXT,
    gravity REAL);
CREATE TABLE Objects(
    objectID INTEGER PRIMARY KEY AUTOINCREMENT,
    object_name TEXT NOT NULL,
    projectID INT NOT NULL,
    object_type TEXT NOT NULL,
    position_x REAL NOT NULL CHECK (position_x > -0.5 AND position_x < 65535.5),
    position_y REAL CHECK (position_y > -0.5 AND position_y < 65535.5),
    velocity_x REAL, velocity_y REAL, force_x REAL, force_y REAL,
    angle REAL, mass REAL, friction REAL, elasticity REAL,
    radius REAL, width REAL, height REAL,
    UNIQUE(object_name, projectID));
"""


class SqliteCursor:
    """Runs the app's MySQL queries on SQLite. Set `fail_on` to make matching queries fail as MySQL would."""

    def __init__(self, connection):
        self._cursor = connection.cursor()
        self.fail_on = None     # e.g. "INSERT INTO OBJECTS"
        self.fail_after = 0     # let this many matching queries succeed first

    def execute(self, query, params=()):
        if self.fail_on and self.fail_on in " ".join(query.split()).upper():
            if self.fail_after == 0:
                raise mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server", errno=2013)
            self.fail_after -= 1
        params = [str(p) if isinstance(p, datetime) else p for p in params]
        self._cursor.execute(query.replace("%s", "?"), params)

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    @property
    def lastrowid(self):
        return self._cursor.lastrowid


@pytest.fixture
def database(monkeypatch):
    """Point saving, loading and the saved projects list at a fresh SQLite database."""
    import simulation
    import Pages.saved_projects_page

    connection = sqlite3.connect(":memory:")
    connection.executescript(SCHEMA)
    cursor = SqliteCursor(connection)
    monkeypatch.setattr(simulation, "cursor", cursor)
    monkeypatch.setattr(simulation, "db", connection)
    monkeypatch.setattr(Pages.saved_projects_page, "cursor", cursor)
    yield cursor
    connection.close()


def saved_projects(database):
    database.execute("SELECT project_name, userID FROM SavedProjects ORDER BY projectID")
    return database.fetchall()


def saved_object_names(database, project_name):
    database.execute("SELECT o.object_name FROM Objects o JOIN SavedProjects sp ON o.projectID = sp.projectID "
                     "WHERE sp.project_name = %s ORDER BY o.object_name", (project_name,))
    return [row[0] for row in database.fetchall()]


def user_objects(sim):
    """The balls and blocks a user added (not the projectile in a cannon)."""
    return [obj for obj in sim.objects if obj.kind in ("Ball", "Block")]


# ---- Simulation ---------------------------------------------------------------------------

def test_project_exists_only_for_the_same_name_and_user(make_sim, database):
    sim = make_sim()
    assert not sim.project_exists("Lab 1")

    sim.save_as_project("Lab 1")
    assert sim.project_exists("Lab 1")
    assert not sim.project_exists("Lab 2")

    other_user = make_sim()
    other_user.username = "someone else"
    assert not other_user.project_exists("Lab 1")   # projects belong to a user


def test_saving_under_an_existing_name_replaces_that_project(make_sim, database):
    sim = make_sim()
    sim.add_object(ball_data(), resolved=True)
    sim.save_as_project("Lab 1")
    first_ball = user_objects(sim)[0].name

    sim.add_object(block_data(), resolved=True)
    sim.save_as_project("Lab 1")

    assert saved_projects(database) == [("Lab 1", "tester")]   # replaced, not saved twice
    assert saved_object_names(database, "Lab 1") == sorted([first_ball, user_objects(sim)[1].name])


def test_failed_save_leaves_the_saved_project_as_it_was(make_sim, database):
    sim = make_sim()
    sim.add_object(ball_data(), resolved=True)
    sim.save_as_project("Lab 1")
    before = saved_object_names(database, "Lab 1")

    sim.add_object(block_data(), resolved=True)
    database.fail_on, database.fail_after = "INSERT INTO OBJECTS", 1   # the second object fails
    with pytest.raises(mysql.connector.Error):
        sim.save_as_project("Lab 1")

    database.fail_on = None
    assert saved_object_names(database, "Lab 1") == before


def test_failed_save_of_a_new_project_saves_nothing(make_sim, database):
    sim = make_sim()
    sim.add_object(ball_data(), resolved=True)
    database.fail_on = "INSERT INTO OBJECTS"
    with pytest.raises(mysql.connector.Error):
        sim.save_as_project("Lab 1")

    database.fail_on = None
    assert saved_projects(database) == []
    assert not sim.project_exists("Lab 1")


def test_saved_project_opens_with_its_objects(make_sim, database):
    sim = make_sim()
    sim.add_object(ball_data(position=(300, 300)), resolved=True)
    sim.add_object(block_data(position=(900, 300)), resolved=True)
    sim.save_as_project("Lab 1")

    loaded = make_sim()
    loaded.load_project("Lab 1")
    assert sorted(obj.kind for obj in user_objects(loaded)) == ["Ball", "Block"]


def test_failed_open_raises_instead_of_printing(make_sim, database):
    sim = make_sim()
    sim.save_as_project("Lab 1")
    database.fail_on = "FROM OBJECTS"
    with pytest.raises(mysql.connector.Error):
        sim.load_project("Lab 1")


def test_opening_a_project_is_not_undoable(make_sim, database):
    sim = make_sim()
    sim.add_object(ball_data(position=(300, 300)), resolved=True)
    sim.add_object(block_data(position=(900, 300)), resolved=True)
    sim.add_cannon(1200)
    sim.save_as_project("Lab 1")

    loaded = make_sim()
    loaded.load_project("Lab 1")
    assert not loaded.can_undo()    # the history starts empty, with the undo button faded
    assert loaded.undo_action() == "Nothing to undo"
    assert [obj.name for obj in loaded.objects] == ["Ball 1", "Block 1", "Projectile 1"]


def test_objects_added_after_opening_are_numbered_after_the_opened_ones(make_sim, database):
    sim = make_sim()
    sim.add_cannon(1200)    # a cannon no longer counts as one of the balls
    sim.add_object(ball_data(), resolved=True)
    assert [obj.name for obj in user_objects(sim)] == ["Ball 1"]
    sim.save_as_project("Lab 1")

    loaded = make_sim()
    loaded.load_project("Lab 1")
    added = loaded.add_object(ball_data(), resolved=True)
    assert added.name == "Ball 2"
    assert loaded.undo_action() == "Undid: add Ball 2"   # only what was done after opening is undone
    assert loaded.undo_action() == "Nothing to undo"


def test_a_cannon_keeps_its_position_and_angle_through_save_and_open(make_sim, database):
    sim = make_sim()
    cannon = sim.add_cannon(800)    # where the user clicked, in pixels: 16 m
    sim.scene.aim(cannon, 35)
    sim.save_as_project("Lab 1")

    loaded = make_sim()
    loaded.load_project("Lab 1")
    (opened,) = loaded.scene.models
    assert (opened.x, opened.angle_degrees) == (16, 35)
    assert loaded.scene.projectile_of(opened).position[0] == 16    # with its projectile in its barrel


def test_the_projectile_motion_model_can_be_saved(app, make_sim, database, monkeypatch):
    import Pages.prebuilt_models_page

    opened = []
    monkeypatch.setattr(Pages.prebuilt_models_page, "open_simulator", lambda stack, sim: opened.append(sim))
    monkeypatch.chdir(PROJECT_ROOT)
    page = Pages.prebuilt_models_page.PrebuiltModelsPage(QtWidgets.QStackedWidget(), "tester")
    page.model_list.itemClicked.emit(page.model_list.item(0))   # "Projectile Motion"
    (model,) = opened
    assert not model.has_unsaved_changes    # leaving it as it came doesn't ask about saving

    model.save_as_project("Projectile Motion")  # its cannon's picture starts left of the screen

    loaded = make_sim()
    loaded.load_project("Projectile Motion")
    (cannon,) = loaded.scene.models
    assert cannon.x == 3    # 150 pixels from the left, where the model puts it


# ---- Frame rate ---------------------------------------------------------------------------

def test_opening_a_project_restores_its_frame_rate(make_sim, database):
    sim = make_sim()
    sim.change_fps(30)
    sim.save_as_project("Lab 1")

    loaded = make_sim()
    loaded.load_project("Lab 1")
    assert loaded.FPS == 30


def test_frame_rate_is_restored_for_a_project_with_no_objects(make_sim, database):
    sim = make_sim()
    sim.change_fps(45)
    sim.save_as_project("Empty")

    loaded = make_sim()
    loaded.load_project("Empty")
    assert loaded.FPS == 45


def test_each_project_opens_at_its_own_frame_rate(make_sim, database):
    for name, fps in [("Slow", 10), ("Fast", 100)]:
        sim = make_sim()
        sim.change_fps(fps)
        sim.save_as_project(name)
    other_user = make_sim()
    other_user.username = "someone else"
    other_user.change_fps(20)
    other_user.save_as_project("Slow")   # same name, another user's project

    for name, fps in [("Slow", 10), ("Fast", 100)]:
        loaded = make_sim()
        loaded.load_project(name)
        assert loaded.FPS == fps


def test_velocities_and_forces_keep_their_units_at_a_restored_frame_rate(make_sim, database):
    sim = make_sim()
    sim.change_fps(25)
    sim.add_object(ball_data(initial_velocity_x=3, initial_velocity_y=4), resolved=True)
    ball = user_objects(sim)[0]
    sim.apply_force_to_object(ball, {"force_x": 10, "force_y": 5}, resolved=True)
    sim.save_as_project("Lab 1")

    loaded = make_sim()
    loaded.load_project("Lab 1")
    restored = user_objects(loaded)[0]
    assert loaded.FPS == 25
    assert restored.velocity == pytest.approx((3, 4), abs=0.01)     # m/s, up positive
    assert restored.applied_force == pytest.approx((10, 5), abs=0.01)     # newtons, up positive


def test_the_properties_panel_shows_the_opened_projects_gravity(app, make_sim, database):
    from SimulationTabs.scene_object_properties_tab import SceneObjectProperties

    sim = make_sim()
    sim.edit_gravitational_acceleration(1.6)
    sim.save_as_project("Moon")
    assert not sim.has_unsaved_changes

    loaded = make_sim()
    loaded.load_project("Moon")
    assert loaded.get_current_gravitational_acceleration() == 1.6 and not loaded.has_unsaved_changes
    panel = SceneObjectProperties(loaded)
    assert panel.gravitational_acceleration_spinbox.value() == 1.6
    panel.deleteLater()


def save_with_fps(sim, database, name, fps):
    """Save a project, then change its stored frame rate, as editing the database by hand would."""
    sim.save_as_project(name)
    database.execute("UPDATE SavedProjects SET FPS = %s WHERE project_name = %s", (fps, name))


@pytest.mark.parametrize("saved, opened", [(500, "maximum"), (101, "maximum"), (9, "minimum"), (0, "minimum"),
                                           (-30, "minimum"), (None, 60)])
def test_saved_frame_rate_outside_the_slider_is_brought_within_it(app, make_sim, database, saved, opened):
    from Pages.settings import Settings

    parent = QtWidgets.QWidget()    # the app passes its page window as the parent
    slider = Settings(parent).fps_slider
    expected = {"maximum": slider.maximum(), "minimum": slider.minimum()}.get(opened, opened)
    save_with_fps(make_sim(), database, "Lab 1", saved)

    loaded = make_sim()
    loaded.load_project("Lab 1")
    assert loaded.FPS == expected


def test_simulator_settings_show_the_opened_projects_frame_rate(app, make_sim, make_page, database):
    sim = make_sim()
    sim.change_fps(30)
    sim.save_as_project("Lab 1")
    loaded = make_sim()
    loaded.load_project("Lab 1")

    settings = make_page(loaded).settings_window
    settings.show()
    try:
        assert settings.fps_label.text() == "FPS: 30"
        assert settings.fps_slider.value() == 30
        assert loaded.FPS == 30     # showing the value doesn't change it

        settings.fps_slider.setValue(50)    # and the slider still changes it
        assert loaded.FPS == 50 and settings.fps_label.text() == "FPS: 50"
    finally:
        settings.close()


# ---- Save window --------------------------------------------------------------------------

@pytest.fixture
def app(qt_app):
    return qt_app


@pytest.fixture
def dialogs(monkeypatch):
    """Record message boxes instead of showing them. Set `answer` to the button to click when asked."""
    class Dialogs:
        answer = "Cancel"
        questions, information, warnings = [], [], []

    shown = Dialogs()

    def exec_(box):
        shown.questions.append({"title": box.windowTitle(), "text": box.text(),
                                "buttons": [b.text() for b in box.buttons()],
                                "default": box.defaultButton().text() if box.defaultButton() else None})
        next(b for b in box.buttons() if b.text() == shown.answer).click()

    monkeypatch.setattr(QtWidgets.QMessageBox, "exec_", exec_)
    monkeypatch.setattr(QtWidgets.QMessageBox, "information",
                        lambda parent, title, text, *rest: shown.information.append((title, text)))
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning",
                        lambda parent, title, text, *rest: shown.warnings.append((title, text)))
    return shown


def open_save_window(sim, name):
    from SimulationTabs.save_project_tab import SaveProject

    window = SaveProject(sim)
    window.show()
    window.project_name_input.setText(name)
    return window


def click_save(window):
    window.save_button_box.button(QtWidgets.QDialogButtonBox.Save).click()


def test_new_project_saves_without_asking_and_says_so(app, sim, database, dialogs):
    window = open_save_window(sim, "Lab 1")
    click_save(window)

    assert dialogs.questions == []
    assert saved_projects(database) == [("Lab 1", "tester")]
    assert dialogs.information == [("Project saved", "Saved 'Lab 1'.")]
    assert not window.isVisible()


def test_pressing_enter_in_the_name_box_saves(app, sim, database, dialogs):
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest

    window = open_save_window(sim, "")
    QTest.keyClicks(window.project_name_input, "Lab 1")
    QTest.keyClick(window.project_name_input, Qt.Key_Return)  # a one-line box: Enter saves, no new line

    assert saved_projects(database) == [("Lab 1", "tester")]
    assert not window.isVisible()


def test_simulator_shows_the_confirmation_in_its_message_bar(app, sim, database, dialogs):
    from SimulationTabs.save_project_tab import SaveProject

    shown = []
    window = SaveProject(sim, on_saved=shown.append)  # the simulator passes its message bar
    window.show()
    window.project_name_input.setText("Lab 1")
    click_save(window)

    assert shown == ["Saved 'Lab 1'"]
    assert dialogs.information == []    # no box to click OK on
    assert not window.isVisible()


def test_panel_has_closed_before_the_simulator_is_told(page, sim, database, dialogs):
    # saving on the way out of the simulator goes on to leave it, which deletes the page and everything in it
    showing = []
    page.show_save_panel(then=lambda: showing.append(page.side_panel.panel))
    panel = page.side_panel.panel
    panel.project_name_input.setText("Lab 1")
    click_save(panel)

    assert saved_projects(database) == [("Lab 1", "tester")]
    assert showing == [None]


def test_saving_while_leaving_can_delete_the_page_straight_away(page, sim, database, dialogs, monkeypatch):
    import sys
    from PyQt5 import sip

    errors = []     # Qt passes errors raised while handling a click here, rather than to the test
    monkeypatch.setattr(sys, "excepthook", lambda kind, error, traceback: errors.append(error))
    page.show_save_panel(then=lambda: sip.delete(page.side_panel))
    panel = page.side_panel.panel
    panel.project_name_input.setText("Lab 1")
    click_save(panel)
    assert saved_projects(database) == [("Lab 1", "tester")]
    assert errors == []


def test_name_box_starts_with_the_projects_name_selected(app, sim, database, dialogs):
    from SimulationTabs.save_project_tab import SaveProject

    sim.save_as_project("Lab 1")
    window = SaveProject(sim)
    window.show()
    assert window.project_name_input.text() == "Lab 1"
    assert window.project_name_input.selectedText() == "Lab 1"  # so typing replaces it


def test_name_box_starts_empty_for_a_new_project(app, sim, database):
    from SimulationTabs.save_project_tab import SaveProject

    assert SaveProject(sim).project_name_input.text() == ""


def test_existing_name_asks_before_replacing(app, sim, database, dialogs):
    sim.save_as_project("Lab 1")
    window = open_save_window(sim, "Lab 1")
    click_save(window)

    assert len(dialogs.questions) == 1
    question = dialogs.questions[0]
    assert question["text"] == "Replace 'Lab 1'?"
    assert sorted(question["buttons"]) == ["Cancel", "Replace"]  # Qt orders them as each platform expects
    assert question["default"] == "Cancel"     # replacing can't be undone, so it isn't the default


def test_cancel_keeps_the_saved_project_and_the_window(app, sim, database, dialogs):
    sim.save_as_project("Lab 1")
    sim.add_object(ball_data(), resolved=True)
    window = open_save_window(sim, "Lab 1")
    dialogs.answer = "Cancel"
    click_save(window)

    assert saved_object_names(database, "Lab 1") == []     # still the empty scene saved first
    assert dialogs.information == []
    assert window.isVisible()   # so another name can be chosen


def test_replace_saves_over_the_project(app, sim, database, dialogs):
    sim.save_as_project("Lab 1")
    sim.add_object(ball_data(), resolved=True)
    window = open_save_window(sim, "Lab 1")
    dialogs.answer = "Replace"
    click_save(window)

    assert saved_projects(database) == [("Lab 1", "tester")]
    assert saved_object_names(database, "Lab 1") == [user_objects(sim)[0].name]
    assert dialogs.information == [("Project saved", "Saved 'Lab 1'.")]
    assert not window.isVisible()


def test_database_error_while_saving_is_shown_not_raised(app, sim, database, dialogs):
    sim.add_object(ball_data(), resolved=True)
    database.fail_on = "INSERT INTO OBJECTS"
    window = open_save_window(sim, "Lab 1")
    click_save(window)

    assert dialogs.information == []
    assert len(dialogs.warnings) == 1
    title, text = dialogs.warnings[0]
    assert title == "Couldn't save project"
    assert "Couldn't save 'Lab 1'" in text
    assert "MySQL" in text and "Lost connection to MySQL server" in text
    assert window.isVisible()   # so saving can be tried again


def test_database_error_while_checking_the_name_is_shown(app, sim, database, dialogs):
    database.fail_on = "FROM SAVEDPROJECTS"
    window = open_save_window(sim, "Lab 1")
    click_save(window)

    assert len(dialogs.warnings) == 1
    assert dialogs.questions == [] and dialogs.information == []


@pytest.mark.parametrize("name, message", [("", "Enter a project name"),
                                           ("   \n", "Enter a project name"),
                                           ("x" * 51, "Use 50 characters or fewer")])
def test_unusable_names_are_explained_and_not_saved(app, sim, database, dialogs, name, message):
    window = open_save_window(sim, name)
    click_save(window)

    assert window.invalid_label.text() == message
    assert saved_projects(database) == []
    assert window.isVisible()


def test_name_is_saved_without_surrounding_spaces(app, sim, database, dialogs):
    click_save(open_save_window(sim, "  Lab 1 \n"))
    assert saved_projects(database) == [("Lab 1", "tester")]


# ---- Saved projects page ------------------------------------------------------------------

@pytest.fixture
def stack(app):
    """The main window, with nothing in the places of the login page and main menu."""
    from main import MainWindow

    stack = MainWindow()
    for _ in range(2):
        stack.addWidget(QtWidgets.QWidget())
    stack.setCurrentIndex(1)
    stack.show()
    yield stack
    stack.hide()    # rather than close it, which can ask about unsaved changes
    stack.deleteLater()


def open_saved_projects_page(stack, monkeypatch, username="tester"):
    from Pages.saved_projects_page import SavedProjectsPage

    monkeypatch.chdir(PROJECT_ROOT)
    page = SavedProjectsPage(stack, username)
    stack.addWidget(page)
    stack.setCurrentWidget(page)
    return page


def listed(page):
    return [page.project_list.item(i).text() for i in range(page.project_list.count())]


def open_project(page, row=0):
    page.project_list.itemClicked.emit(page.project_list.item(row))


def test_saved_projects_are_listed(make_sim, database, stack, monkeypatch):
    make_sim().save_as_project("Lab 1")
    page = open_saved_projects_page(stack, monkeypatch)

    assert listed(page) == ["Lab 1"]
    assert page.message_label.text() == ""
    # the message sits over the list, so clicks must go through it to the list
    clicked = page.childAt(page.project_list.geometry().center())
    assert clicked is page.project_list or page.project_list.isAncestorOf(clicked)


def test_no_saved_projects_says_so(database, stack, monkeypatch):
    page = open_saved_projects_page(stack, monkeypatch)
    assert page.message_label.text() == "No saved projects yet."


def test_error_listing_projects_is_shown_on_the_page(database, stack, monkeypatch):
    database.fail_on = "FROM SAVEDPROJECTS"
    page = open_saved_projects_page(stack, monkeypatch)

    assert page.project_list.count() == 0
    assert "Couldn't load your saved projects" in page.message_label.text()
    assert "Lost connection to MySQL server" in page.message_label.text()


def test_opening_a_project_shows_it_in_the_simulator(make_sim, database, stack, dialogs, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    sim = make_sim()
    sim.add_object(ball_data(), resolved=True)
    sim.save_as_project("Lab 1")
    page = open_saved_projects_page(stack, monkeypatch)
    open_project(page)

    simulator = stack.currentWidget()
    assert isinstance(simulator, SimulatorPage) and stack.isVisible()
    opened = simulator._SimulatorPage__simulation
    assert opened.project_name == "Lab 1" and len(user_objects(opened)) == 1
    assert dialogs.warnings == []

    simulator.menu_button.click()   # nothing has been changed, so it doesn't ask
    assert dialogs.questions == []
    assert stack.currentIndex() == 1 and stack.indexOf(simulator) == -1


def test_error_opening_a_project_is_shown_and_the_page_stays(make_sim, database, stack, dialogs, monkeypatch):
    make_sim().save_as_project("Lab 1")
    page = open_saved_projects_page(stack, monkeypatch)
    database.fail_on = "FROM OBJECTS"
    open_project(page)

    assert stack.currentWidget() is page and stack.count() == 3     # no simulator page was added
    assert len(dialogs.warnings) == 1
    title, text = dialogs.warnings[0]
    assert title == "Couldn't open project"
    assert "Couldn't open 'Lab 1'" in text and "Lost connection to MySQL server" in text

    database.fail_on = None
    open_project(page)      # trying again works
    assert stack.count() == 4 and stack.currentWidget() is not page


def save_in_panel(simulator, name):
    panel = simulator.side_panel.panel
    panel.project_name_input.setText(name)
    click_save(panel)


def test_project_saved_on_the_way_out_is_listed(make_sim, database, stack, dialogs, monkeypatch):
    make_sim().save_as_project("Lab 1")
    page = open_saved_projects_page(stack, monkeypatch)
    open_project(page)
    simulator = stack.currentWidget()
    simulator._SimulatorPage__simulation.add_object(ball_data(), resolved=True)

    dialogs.answer = "Save"
    simulator.menu_button.click()
    assert stack.currentWidget() is simulator   # until it is saved
    save_in_panel(simulator, "Lab 2")
    assert stack.currentIndex() == 1 and stack.indexOf(simulator) == -1

    stack.setCurrentWidget(page)
    assert listed(page) == ["Lab 1", "Lab 2"]
    assert len(saved_object_names(database, "Lab 2")) == 1


def test_closing_the_window_can_save_first(make_sim, database, stack, dialogs, monkeypatch):
    make_sim().save_as_project("Lab 1")
    open_project(open_saved_projects_page(stack, monkeypatch))
    simulator = stack.currentWidget()
    simulator._SimulatorPage__simulation.add_object(ball_data(), resolved=True)

    dialogs.answer = "Cancel"
    assert not stack.close()
    assert stack.isVisible() and stack.currentWidget() is simulator

    dialogs.answer = "Save"
    assert not stack.close()    # it stays open until the project is saved
    assert stack.isVisible()
    save_in_panel(simulator, "Lab 2")
    assert not stack.isVisible()
    assert saved_projects(database) == [("Lab 1", "tester"), ("Lab 2", "tester")]
