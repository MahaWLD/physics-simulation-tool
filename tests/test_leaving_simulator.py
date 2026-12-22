"""Leaving the simulator, for the menu or by closing the window, asks about changes that haven't been saved."""
import pytest
from PyQt5.QtWidgets import QLabel, QMessageBox
from PyQt5.QtTest import QTest

from helpers import ball_data, run_frames


def add_ball(sim):
    return sim.add_object(ball_data(), resolved=True)


@pytest.fixture
def answer(monkeypatch):
    """Answers the question with the button whose text this holds, and lists the buttons each question had."""
    state = {"press": None, "asked": []}

    def exec_(box):
        buttons = {button.text(): button for button in box.buttons()}
        state["asked"].append(set(buttons))  # each system has its own order for them
        monkeypatch.setattr(QMessageBox, "clickedButton", lambda _: buttons[state["press"]])

    monkeypatch.setattr(QMessageBox, "exec_", exec_)
    return state


@pytest.fixture
def left():
    return []


@pytest.fixture
def page(make_page, sim, left):
    return make_page(sim, leave=lambda: left.append(True))


# ---- What counts as a change ---------------------------------------------------------------------------------------

def test_a_new_simulation_has_nothing_to_save(sim):
    assert not sim.has_unsaved_changes


def test_running_pausing_and_looking_around_change_nothing(page, sim):
    page.pause_resume_button.click()
    run_frames(page, 5)
    page.pause_resume_button.click()
    page.restart_button.click()
    page.speed_button.click()
    page.properties_button.click()
    page.graph_button.click()
    assert not sim.has_unsaved_changes


@pytest.mark.parametrize("change", [
    lambda sim, ball: sim.delete_object(ball),
    lambda sim, ball: sim.apply_force_to_object(ball, {"force_x": 5, "force_y": 0}, resolved=True),
    lambda sim, ball: sim.undo_action(),
    lambda sim, ball: sim.add_cannon(800),
    lambda sim, ball: sim.change_fps(30),
    lambda sim, ball: sim.edit_gravitational_acceleration(1.6),
], ids=["delete", "force", "undo", "cannon", "frame rate", "gravity"])
def test_changes_a_project_saves_are_unsaved_changes(sim, change):
    ball = add_ball(sim)
    assert sim.has_unsaved_changes
    sim.has_unsaved_changes = False     # as saving does
    change(sim, ball)
    assert sim.has_unsaved_changes


def test_choosing_the_gravity_already_in_use_changes_nothing(sim):
    sim.edit_gravitational_acceleration(sim.get_current_gravitational_acceleration())
    assert not sim.has_unsaved_changes


def test_restarting_to_a_gravity_that_isnt_the_one_saved_is_a_change(sim):
    sim.save_restart_point()    # as pressing play does, with Earth's gravity
    sim.edit_gravitational_acceleration(1.6)
    sim.has_unsaved_changes = False     # as saving does
    sim.restart()
    assert sim.get_current_gravitational_acceleration() == 9.8 and sim.has_unsaved_changes


def test_aiming_and_firing_a_cannon_are_changes(sim):
    cannon = sim.add_cannon(800)
    for change in (lambda: sim.aim_cannon(cannon, 45), lambda: sim.launch_projectile(cannon, 45, 10)):
        sim.has_unsaved_changes = False
        change()
        assert sim.has_unsaved_changes


# ---- The menu button -----------------------------------------------------------------------------------------------

def test_leaving_with_nothing_to_save_does_not_ask(page, left, answer):
    page.menu_button.click()
    assert left == [True] and answer["asked"] == []


def test_leaving_without_saving(page, sim, left, answer):
    add_ball(sim)
    answer["press"] = "Don't save"
    page.menu_button.click()
    assert answer["asked"] == [{"Save", "Don't save", "Cancel"}] and left == [True]


def test_cancelling_stays_and_carries_on_running(page, sim, left, answer):
    add_ball(sim)
    sim.resume = True
    answer["press"] = "Cancel"
    page.menu_button.click()
    assert left == [] and sim.resume and sim.has_unsaved_changes


def test_saving_first_opens_the_save_panel_then_leaves(page, sim, left, answer):
    add_ball(sim)
    answer["press"] = "Save"
    page.menu_button.click()
    assert left == [] and page.side_panel.panel.panel_title == "Save project"
    page.side_panel.panel._SaveProject__on_saved("Project saved")   # as saving does
    assert left == [True]


def test_giving_up_on_saving_stays(page, sim, left, answer):
    add_ball(sim)
    answer["press"] = "Save"
    page.menu_button.click()
    page.side_panel.close_all()
    assert left == []


def test_a_guest_cannot_save_but_is_still_asked(make_sim, make_page, left, answer, window):
    from simulation import Simulation

    sim = Simulation(1600, 900, window, "Guest")
    page = make_page(sim, leave=lambda: left.append(True))
    assert not page.save_button.isEnabled()
    add_ball(sim)
    answer["press"] = "Stay"
    page.menu_button.click()
    assert left == [] and answer["asked"] == [{"Leave", "Stay"}]
    answer["press"] = "Leave"
    page.menu_button.click()
    assert left == [True]


# ---- In the main window --------------------------------------------------------------------------------------------

@pytest.fixture
def main_window(qt_app):
    import main

    window = main.MainWindow()
    for name in ("login", "menu"):
        window.addWidget(QLabel(name))
    window.setCurrentIndex(1)
    window.show()
    yield window
    window.hide()
    window.deleteLater()


def test_leaving_goes_back_to_the_menu_and_removes_the_page(main_window, sim, answer):
    from Pages.simulator_page import open_simulator

    page = open_simulator(main_window, sim)
    assert main_window.currentWidget() is page and main_window.isVisible()
    page.menu_button.click()
    assert main_window.currentIndex() == 1 and main_window.count() == 2
    QTest.qWait(20)     # its timer has stopped, so nothing runs after it has gone


@pytest.mark.parametrize("press, closed", [("Cancel", False), ("Don't save", True)])
def test_closing_the_window_asks_too(main_window, sim, answer, press, closed):
    from Pages.simulator_page import open_simulator

    open_simulator(main_window, sim)
    add_ball(sim)
    answer["press"] = press
    assert main_window.close() is closed
    assert main_window.isVisible() is not closed


def test_saving_when_closing_the_window_then_closes_it(main_window, sim, answer):
    from Pages.simulator_page import open_simulator

    page = open_simulator(main_window, sim)
    add_ball(sim)
    answer["press"] = "Save"
    assert not main_window.close()
    sim.has_unsaved_changes = False     # as saving does
    page.side_panel.panel._SaveProject__on_saved("Project saved")
    assert not main_window.isVisible()
