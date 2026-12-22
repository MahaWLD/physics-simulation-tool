"""The simulator screen says what undo and redo did, fades them out when there's nothing to undo or redo,
shows whether the simulation is running and how much simulated time has passed, and has keyboard shortcuts."""
import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QShortcut, QToolButton

from helpers import ball_data, run_frames, step


def add_ball(sim):
    return sim.add_object(ball_data(), resolved=True)


def names(sim):
    # redoing an add makes a new object with the same name, so the scene is checked by name
    return [obj.name for obj in sim.objects]


def message(page):
    return page.message_label.text()


def status(page):
    run_frames(page)
    return page.status_label.text()


def play_pause(page):
    page.pause_resume_button.click()


# ---- messages for undo and redo -----------------------------------------------------------------

def test_undo_and_redo_buttons_say_what_they_did(page, sim):
    ball = add_ball(sim)
    run_frames(page)
    page.undo_button.click()
    assert message(page) == f"Undid: add {ball.name}"
    assert ball.name not in names(sim)

    run_frames(page)
    page.redo_button.click()
    assert message(page) == f"Redid: add {ball.name}"
    assert ball.name in names(sim)


def test_skipped_undo_is_shown(page, sim):
    ball = add_ball(sim)
    sim.scene.remove(ball)  # as when an object leaves the scene
    run_frames(page)
    page.undo_button.click()
    assert message(page) == f"Nothing undone: {ball.name} is no longer in the scene"


def test_undo_and_redo_are_disabled_only_when_there_is_nothing_to_undo_or_redo(page, sim):
    def enabled():
        run_frames(page)
        return page.undo_button.isEnabled(), page.redo_button.isEnabled()

    assert enabled() == (False, False)
    add_ball(sim)
    assert enabled() == (True, False)
    page.undo_button.click()
    assert enabled() == (False, True)
    page.redo_button.click()
    assert enabled() == (True, False)


# ---- running or paused, and simulated time ----------------------------------------------------------

def test_status_shows_running_or_paused_and_the_simulated_time(page, sim):
    assert status(page) == "Paused · t = 0.0 s"
    play_pause(page)
    assert status(page) == "Running · t = 0.0 s"
    step(sim, 3.2)
    assert status(page) == "Running · t = 3.2 s"
    play_pause(page)
    assert status(page) == "Paused · t = 3.2 s"


def test_time_advances_only_while_running(page, sim):
    run_frames(page)
    assert sim.simulated_time == 0
    play_pause(page)
    run_frames(page, 2)
    assert sim.simulated_time == pytest.approx(2 / sim.FPS)
    play_pause(page)
    run_frames(page)
    assert sim.simulated_time == pytest.approx(2 / sim.FPS)


def test_the_play_button_shows_what_it_will_do(page):
    run_frames(page)
    assert (page.pause_resume_button.text(), page.pause_resume_button.toolTip()) == ("Play", "Play (Space)")
    play_pause(page)
    run_frames(page)
    assert (page.pause_resume_button.text(), page.pause_resume_button.toolTip()) == ("Pause", "Pause (Space)")


def test_time_advances_by_one_frame_at_the_frame_rate_in_use(sim):
    sim.change_fps(30)
    for _ in range(30):
        sim.advance_frame()
    assert sim.simulated_time == pytest.approx(1.0)

    sim.set_to_default_fps()
    for _ in range(60):
        sim.advance_frame()
    assert sim.simulated_time == pytest.approx(2.0)


def test_each_simulation_starts_at_zero(make_sim):
    first = make_sim()
    first.step()
    assert make_sim().simulated_time == 0


def test_restart_resets_the_time(page, sim):
    play_pause(page)
    step(sim, 1.5)
    page.restart_button.click()
    assert status(page) == "Paused · t = 0.0 s"


def test_restart_goes_back_to_the_time_play_was_last_pressed(page, sim):
    """Restart restores the objects saved when play was last pressed, so the time goes back to then too."""
    play_pause(page)
    step(sim, 1.0)
    play_pause(page)  # pause at 1.0 s
    play_pause(page)  # play again: the state and the time are saved here
    step(sim, 0.5)
    page.restart_button.click()
    assert sim.simulated_time == pytest.approx(1.0)


def test_the_longest_status_fits_without_moving_the_buttons(page):
    longest = "Running at 1/10 speed · t = 9999.9 s"
    page.ensurePolished()
    assert page.status_label.fontMetrics().horizontalAdvance(longest) <= page.status_label.minimumWidth()


# ---- shortcuts ------------------------------------------------------------------------------------

@pytest.fixture
def shown(page):
    """The page in a window with the keyboard, as shortcuts need."""
    page.resize(1366, 768)
    page.show()
    page.activateWindow()
    QApplication.setActiveWindow(page)
    page._SimulatorPage__frame_timer.stop()     # the tests run its frames
    return page


def press_keys(widget, sequence):
    """Press a shortcut's keys, given as Qt names them on this machine, such as QKeySequence.Undo."""
    keys = QKeySequence(sequence)[0]
    modifiers = Qt.KeyboardModifiers(keys & int(Qt.KeyboardModifierMask))
    QTest.keyClick(widget, Qt.Key(keys & ~int(Qt.KeyboardModifierMask)), modifiers)


def test_space_plays_and_pauses(shown, sim):
    QTest.keyClick(shown.view, Qt.Key_Space)
    assert sim.resume
    QTest.keyClick(shown.view, Qt.Key_Space)
    assert not sim.resume


def test_space_presses_a_button_reached_with_tab(shown, sim):
    shown.graph_button.setFocus(Qt.TabFocusReason)
    QTest.keyClick(shown.graph_button, Qt.Key_Space)
    assert not shown.graph_panel.isHidden() and not sim.resume


def test_space_plays_and_pauses_after_a_button_is_clicked(shown, sim):
    cannon = sim.add_cannon(800)
    run_frames(shown)
    shown.object_tab_button.click()
    for button in (shown.cannon_controls(cannon).reload_button, shown.speed_button,
                   shown.side_panel.panel.cannon_button):
        QTest.mouseClick(button, Qt.LeftButton)
        was_running = sim.resume
        QTest.keyClick(QApplication.focusWidget(), Qt.Key_Space)
        assert sim.resume is not was_running, button.text()


def test_shortcuts_undo_and_redo(shown, sim):
    ball = add_ball(sim)
    press_keys(shown.view, QKeySequence.Undo)
    assert ball.name not in names(sim)
    press_keys(shown.view, QKeySequence.Redo)
    assert ball.name in names(sim)
    assert message(shown) == f"Redid: add {ball.name}"


def test_shortcuts_with_nothing_to_do_say_so(shown, sim):
    press_keys(shown.view, QKeySequence.Undo)
    assert message(shown) == "Nothing to undo"
    press_keys(shown.view, "Ctrl+Shift+Z")
    assert message(shown) == "Nothing to redo"


def test_the_save_shortcut_opens_the_save_panel(shown):
    press_keys(shown.view, QKeySequence.Save)
    assert shown.side_panel.panel.panel_title == "Save project"


def test_each_shortcut_is_only_set_once(page):
    # Qt does nothing at all when two shortcuts share the same keys
    keys = [shortcut.key().toString() for shortcut in page.findChildren(QShortcut)]
    assert sorted(keys) == sorted(set(keys))


def test_typing_in_a_box_does_not_use_the_shortcuts(shown, sim):
    add_ball(sim)
    shown.show_save_panel()
    box = shown.side_panel.panel.project_name_input
    box.clear()
    box.setFocus()
    QTest.keyClicks(box, "my project")
    assert box.text() == "my project" and not sim.resume
    press_keys(box, QKeySequence.Undo)
    assert len(sim.objects) == 1    # it undid the typing instead


def test_every_button_on_the_toolbar_has_a_tool_tip_and_a_name(page):
    run_frames(page)
    buttons = page.findChild(object, "toolbar").findChildren(QToolButton)
    assert len(buttons) >= 12
    for button in buttons:
        assert button.toolTip(), button.text()
        assert button.accessibleName() or button.text()
    undo = QKeySequence(QKeySequence.Undo).toString(QKeySequence.NativeText)
    assert page.undo_button.toolTip() == f"Undo ({undo})"   # Cmd on a Mac, Ctrl elsewhere


# ---- saving graph data as CSV -----------------------------------------------------------------------

def test_save_as_csv_says_whether_it_saved(page, sim, tmp_path, monkeypatch):
    ball = add_ball(sim)
    graph_panel = page.graph_panel
    monkeypatch.chdir(tmp_path)
    assert graph_panel.save_as_csv() == "Saved object_data.csv, but no graph data has been recorded yet"

    graph_panel.object_data = {ball.name: [sim.get_graph_data(ball)]}
    assert graph_panel.save_as_csv() == "Graph data saved to object_data.csv"

    (tmp_path / "object_data.csv").unlink()
    (tmp_path / "object_data.csv").mkdir()  # can't be written, like a file another program has locked
    assert (graph_panel.save_as_csv()
            == "Couldn't save object_data.csv. If it's open in another program, close it and try again")


def test_save_as_csv_button_shows_the_result(page, sim, tmp_path, monkeypatch):
    page.graph_button.click()
    monkeypatch.chdir(tmp_path)
    page.graph_panel.save_as_csv_button.click()
    assert message(page) == "Saved object_data.csv, but no graph data has been recorded yet"
    assert (tmp_path / "object_data.csv").exists()
