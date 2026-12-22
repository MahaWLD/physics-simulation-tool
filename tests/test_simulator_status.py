"""The simulator screen says what undo and redo did, fades them out when there's nothing to undo or redo,
shows whether the simulation is running and how much simulated time has passed, and uses Cmd for
shortcuts on a Mac and Ctrl elsewhere."""
import sys
from pathlib import Path

import pygame
import pytest
from PyQt5.QtWidgets import QApplication

import pygameUI
from helpers import ball_data

PROJECT_ROOT = Path(__file__).resolve().parent.parent
COMMAND = pygame.KMOD_META if sys.platform == "darwin" else pygame.KMOD_CTRL  # this machine's shortcut key


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def page(sim, app, monkeypatch):
    """A real simulator page, without showing its windows. Messages don't start a real timer."""
    from Pages.simulator_page import SimulatorPage

    monkeypatch.setattr(pygame.time, "set_timer", lambda *args, **kwargs: None)
    monkeypatch.setattr(pygame, "quit", lambda: None)  # run() calls this on exit; other tests share the display
    page = SimulatorPage(sim)
    yield page
    for window in QApplication.topLevelWidgets():
        window.close()


def add_ball(sim):
    return sim.add_object(ball_data(), resolved=True)


def names(sim):
    # redoing an add makes a new object with the same name, so the scene is checked by name
    return [obj.name for obj in sim.objects]


def click(button):
    x, y = button.pos
    button.clicked(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=(x + button.width // 2, y + button.height // 2)))


def key(k, mods=0):
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=mods)


def run_one_frame(page, *events):
    """Run SimulatorPage.run() for exactly one frame, handling the given events in it."""
    pygame.event.clear()
    for event in events:
        pygame.event.post(event)
    pygame.event.post(pygame.event.Event(pygame.QUIT))  # the loop finishes the current frame, then stops
    page.run()


def message(page):
    return page.message_box.text


def status(page):
    return page.status_label.get_text()


def play_pause(page):
    page._SimulatorPage__pause_resume()


# ---- messages for undo and redo -----------------------------------------------------------------

def test_undo_and_redo_buttons_say_what_they_did(page, sim):
    ball = add_ball(sim)

    click(page.undo_button)
    assert message(page) == f"Undid: add {ball.name}"
    assert ball.name not in names(sim)

    click(page.redo_button)
    assert message(page) == f"Redid: add {ball.name}"
    assert ball.name in names(sim)


def test_disabled_buttons_say_there_is_nothing_to_do_and_change_nothing(page, sim):
    click(page.undo_button)
    assert message(page) == "Nothing to undo"
    click(page.redo_button)
    assert message(page) == "Nothing to redo"
    assert sim.objects == []

    ball = add_ball(sim)  # the history still works afterwards
    click(page.undo_button)
    assert message(page) == f"Undid: add {ball.name}"


def test_skipped_undo_is_shown(page, sim):
    ball = add_ball(sim)
    sim.scene.remove(ball)  # what run() does when an object leaves the screen
    click(page.undo_button)
    assert message(page) == f"Nothing undone: {ball.name} is no longer in the scene"


# ---- undo and redo look disabled when there's nothing to undo or redo -------------------------------

def enabled(page):
    return page.undo_button.is_enabled(), page.redo_button.is_enabled()


def test_undo_and_redo_are_disabled_only_when_there_is_nothing_to_undo_or_redo(page, sim):
    assert enabled(page) == (False, False)
    add_ball(sim)  # e.g. from the objects tab, outside the page
    assert enabled(page) == (True, False)
    click(page.undo_button)
    assert enabled(page) == (False, True)
    click(page.redo_button)
    assert enabled(page) == (True, False)


def darkest(surface):
    width, height = surface.get_size()
    return min(sum(surface.get_at((x, y))[:3]) for x in range(width) for y in range(height))


def test_disabled_icon_is_drawn_faded(monkeypatch):
    monkeypatch.chdir(PROJECT_ROOT)  # images are loaded relative to the project folder
    state = {"enabled": True}
    button = pygameUI.IconButton((0, 0), 71, 71, "Images/Simulator/Icons/UndoIcon.svg",
                                 enabled_when=lambda: state["enabled"])
    screen = pygame.Surface((71, 71))

    screen.fill("white")
    button.draw(screen)
    enabled_darkest = darkest(screen)

    state["enabled"] = False  # checked again each time the button is drawn
    screen.fill("white")
    button.draw(screen)
    disabled_darkest = darkest(screen)

    assert enabled_darkest < 255 * 3 / 2  # the icon is dark
    assert disabled_darkest > enabled_darkest + 255  # and much lighter when faded


def test_buttons_without_a_condition_are_always_enabled(page):
    assert page.pause_resume_button.is_enabled()
    assert page.restart_button.is_enabled()


# ---- running or paused, and simulated time ----------------------------------------------------------

def test_status_shows_running_or_paused_and_the_simulated_time(page, sim):
    assert status(page) == "Paused · t = 0.0 s"
    play_pause(page)
    assert status(page) == "Running · t = 0.0 s"
    for _ in range(192):  # 3.2 s at 60 steps a second
        sim.step()
    assert status(page) == "Running · t = 3.2 s"
    play_pause(page)
    assert status(page) == "Paused · t = 3.2 s"


def test_time_advances_only_while_running(page, sim):
    run_one_frame(page)
    assert sim.simulated_time == 0

    run_one_frame(page, key(pygame.K_SPACE))  # space still plays and pauses
    assert sim.resume
    run_one_frame(page)
    assert sim.simulated_time == pytest.approx(2 * sim.DT)

    run_one_frame(page, key(pygame.K_SPACE))
    assert not sim.resume
    run_one_frame(page)
    assert sim.simulated_time == pytest.approx(2 * sim.DT)


def test_time_advances_by_the_time_step_in_use(sim):
    sim.change_fps(30)
    for _ in range(30):
        sim.step()
    assert sim.simulated_time == pytest.approx(1.0)

    sim.set_to_default_fps()
    for _ in range(60):
        sim.step()
    assert sim.simulated_time == pytest.approx(2.0)


def test_each_simulation_starts_at_zero(make_sim):
    first = make_sim()
    first.step()
    assert make_sim().simulated_time == 0


def test_restart_resets_the_time(page, sim):
    play_pause(page)
    for _ in range(90):
        sim.step()
    page._SimulatorPage__restart()
    assert status(page) == "Paused · t = 0.0 s"


def test_restart_goes_back_to_the_time_play_was_last_pressed(page, sim):
    """Restart restores the objects saved when play was last pressed, so the time goes back to then too."""
    play_pause(page)
    for _ in range(60):
        sim.step()
    play_pause(page)  # pause at 1.0 s
    play_pause(page)  # play again: the state and the time are saved here
    for _ in range(30):
        sim.step()
    page._SimulatorPage__restart()
    assert sim.simulated_time == pytest.approx(1.0)


def test_status_is_drawn_clear_of_the_other_buttons(page):
    assert page.status_label in page.buttons  # drawn every frame with the buttons
    label = pygame.Rect(page.status_label.pos, page.status_label.font.size("Running · t = 9999.9 s"))
    for button in page.buttons:
        if button is not page.status_label:
            assert not label.colliderect(pygame.Rect(button.pos, (button.width, button.height))), button


# ---- shortcuts ------------------------------------------------------------------------------------

CTRL, META, SHIFT, ALT = pygame.KMOD_CTRL, pygame.KMOD_META, pygame.KMOD_SHIFT, pygame.KMOD_ALT


@pytest.mark.parametrize("platform, k, mods, expected", [
    ("darwin", pygame.K_z, META, "undo"),
    ("darwin", pygame.K_z, pygame.KMOD_RMETA, "undo"),
    ("darwin", pygame.K_z, META | SHIFT, "redo"),
    ("darwin", pygame.K_z, CTRL, None),  # Ctrl isn't the shortcut key on a Mac
    ("darwin", pygame.K_y, META, None),
    ("win32", pygame.K_z, CTRL, "undo"),
    ("win32", pygame.K_z, pygame.KMOD_LCTRL, "undo"),
    ("win32", pygame.K_z, CTRL | SHIFT, "redo"),
    ("win32", pygame.K_y, CTRL, "redo"),
    ("win32", pygame.K_z, META, None),
    ("win32", pygame.K_z, CTRL | ALT, None),  # AltGr on some keyboards, for typing characters
    ("win32", pygame.K_z, 0, None),
    ("win32", pygame.K_x, CTRL, None),
    ("linux", pygame.K_z, CTRL, "undo"),
    ("linux", pygame.K_y, CTRL, "redo"),
])
def test_shortcut_keys(platform, k, mods, expected):
    from Pages.simulator_page import SimulatorPage

    assert SimulatorPage.shortcut_for(k, mods, platform) == expected


def test_shortcuts_undo_and_redo_in_the_simulator(page, sim):
    ball = add_ball(sim)

    run_one_frame(page, key(pygame.K_z, COMMAND))
    assert ball.name not in names(sim)
    assert message(page) == f"Undid: add {ball.name}"

    run_one_frame(page, key(pygame.K_z, COMMAND | SHIFT))
    assert ball.name in names(sim)
    assert message(page) == f"Redid: add {ball.name}"


# ---- saving graph data as CSV -----------------------------------------------------------------------

def test_save_as_csv_says_whether_it_saved(sim, tmp_path, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    ball = add_ball(sim)
    page = SimulatorPage.__new__(SimulatorPage)  # saving only needs the recorded data
    save = page._SimulatorPage__save_as_csv
    monkeypatch.chdir(tmp_path)

    page.object_data = {}
    assert save() == "Saved object_data.csv, but no graph data has been recorded yet"

    page.object_data = {ball.name: [sim.get_graph_data(ball)]}
    assert save() == "Graph data saved to object_data.csv"

    (tmp_path / "object_data.csv").unlink()
    (tmp_path / "object_data.csv").mkdir()  # can't be written, like a file another program has locked
    assert save() == "Couldn't save object_data.csv. If it's open in another program, close it and try again"


def test_save_as_csv_button_shows_the_result(page, sim, tmp_path, monkeypatch):
    page._SimulatorPage__toggle_graph()  # shows the graph and its "Save as CSV" button
    monkeypatch.chdir(tmp_path)
    click(page.save_as_csv_button)
    assert message(page) == "Saved object_data.csv, but no graph data has been recorded yet"
    assert (tmp_path / "object_data.csv").exists()
