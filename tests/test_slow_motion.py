"""The speed button slows the simulation down on screen without changing its results: each frame covers less simulated
time, in the same time steps."""
import pygame
import pytest
from PyQt5.QtWidgets import QApplication

from helpers import ball_data

SPEEDS = [(0, "1x", 1), (1, "1/2x", 2), (2, "1/4x", 4), (3, "1/10x", 10)]  # presses, the button's text, times slower


@pytest.fixture
def page(sim, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    app = QApplication.instance() or QApplication([])  # noqa: F841  (the page is a Qt widget)
    monkeypatch.setattr(pygame.time, "set_timer", lambda *args, **kwargs: None)
    monkeypatch.setattr(pygame, "quit", lambda: None)  # run() calls this on exit; other tests share the display
    page = SimulatorPage(sim)
    yield page
    for window in QApplication.topLevelWidgets():
        window.close()


def press_speed_button(page, times=1):
    button = page.speed_button
    position = button.pos[0] + button.width // 2, button.pos[1] + button.height // 2
    for _ in range(times):
        pygame.event.clear()
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=position))
        pygame.event.post(pygame.event.Event(pygame.QUIT))  # the loop finishes the current frame, then stops
        page.run()


def status(page):
    return page.status_label.get_text()


def run(sim, frames, samples):
    """Run this many frames, adding the ball's position and speed to samples each time the graph is due one."""
    def record():
        samples.append((round(sim.simulated_time, 2), sim.objects[0].position, sim.objects[0].velocity))

    for _ in range(frames):
        sim.advance_frame(record)


def test_the_button_goes_through_the_speeds_and_back_to_normal(page, sim):
    for _, text, times_slower in SPEEDS:
        assert page.speed_button.text == f"Speed: {text}"
        assert sim.speed == pytest.approx(1 / times_slower)
        press_speed_button(page)
    assert page.speed_button.text == "Speed: 1x"
    assert sim.speed == 1


@pytest.mark.parametrize("presses, text, times_slower", SPEEDS)
def test_each_frame_covers_less_time_at_a_slower_speed(page, sim, presses, text, times_slower):
    press_speed_button(page, presses)
    for _ in range(60):     # a second at 60 frames a second
        sim.advance_frame()
    assert sim.simulated_time == pytest.approx(1 / times_slower)


@pytest.mark.parametrize("fps", [35, 60, 100])
def test_the_results_and_the_graphs_samples_are_the_same_at_every_speed(make_sim, fps):
    runs = []
    for _, _, times_slower in SPEEDS:
        sim = make_sim()
        sim.add_object(ball_data(position=(300, 450), initial_velocity_x=4, initial_velocity_y=2), resolved=True)
        sim.change_fps(fps)
        sim.speed = 1 / times_slower
        samples = []
        run(sim, 2 * fps * times_slower, samples)   # 2 seconds of simulated time, enough to bounce
        # rounding may leave the last sample to the next frame
        assert sim.simulated_time == pytest.approx(2, abs=1.01 * sim.DT)
        runs.append(samples[:100])
    assert len(runs[0]) == 100
    assert all(samples == runs[0] for samples in runs)


def test_changing_speed_while_running_does_not_change_the_results(make_sim):
    steady, changed = make_sim(), make_sim()
    for sim in (steady, changed):
        sim.add_object(ball_data(position=(300, 450), initial_velocity_x=4), resolved=True)
    for _ in range(90):     # 1.5 seconds
        steady.advance_frame()
    for speed, frames in [(1, 30), (0.5, 60), (0.25, 60), (0.1, 150)]:     # 0.5, 0.5, 0.25 and 0.25 seconds
        changed.speed = speed
        for _ in range(frames):
            changed.advance_frame()
    assert changed.simulated_time == pytest.approx(steady.simulated_time)
    assert changed.objects[0].position == steady.objects[0].position


def test_the_status_shows_the_speed_when_it_is_slowed_down(page, sim):
    assert status(page) == "Paused · t = 0.0 s"
    press_speed_button(page, 2)
    assert status(page) == "Paused at 1/4 speed · t = 0.0 s"
    sim.resume = True
    assert status(page) == "Running at 1/4 speed · t = 0.0 s"
    press_speed_button(page, 2)
    assert "speed" not in status(page)


def test_restart_keeps_the_speed_and_a_new_simulation_starts_at_normal_speed(page, sim, make_sim):
    press_speed_button(page, 3)
    sim.save_restart_point()    # as pressing play does
    sim.advance_frame()
    page._SimulatorPage__restart()
    assert sim.speed == pytest.approx(0.1) and page.speed_button.text == "Speed: 1/10x"
    assert make_sim().speed == 1


def test_the_speed_buttons_longest_text_fits_it(page):
    for _, text, _ in SPEEDS:
        assert page.speed_button.font.size(f"Speed: {text}")[0] <= page.speed_button.width - 10
