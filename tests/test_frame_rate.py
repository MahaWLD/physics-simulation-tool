"""The frame rate sets only how often the screen is redrawn: the physics gives the same results at any frame rate."""
import pygame
import pytest
from PyQt5.QtWidgets import QApplication

from helpers import ball_data, block_data

FRAME_RATES = [10, 30, 60, 100]     # the slider goes from 10 to 100


def run_frames(sim, count):
    for _ in range(count):
        sim.advance_frame()


def busy_scene(sim):
    """A ball that is thrown, pushed and bounces, and a block that falls and lands."""
    ball = sim.add_object(ball_data(position=(300, 400), initial_velocity_x=6, initial_velocity_y=5), resolved=True)
    sim.apply_force_to_object(ball, {"force_x": 3, "force_y": 0}, resolved=True)
    sim.add_object(block_data(position=(900, 400), initial_velocity_x=-2), resolved=True)


def state(sim):
    return [(obj.name, obj.position, obj.velocity) for obj in sim.objects]


def test_every_frame_rate_gives_exactly_the_same_results(make_sim):
    results = []
    for fps in FRAME_RATES:
        sim = make_sim()
        busy_scene(sim)
        sim.change_fps(fps)
        run_frames(sim, 3 * fps)    # 3 seconds, long enough to bounce and land
        assert sim.simulated_time == pytest.approx(3)
        results.append(state(sim))
    assert all(result == results[0] for result in results)


@pytest.mark.parametrize("fps", range(10, 101))
def test_time_runs_at_the_same_speed_at_every_setting_of_the_slider(sim, fps):
    sim.change_fps(fps)
    run_frames(sim, 2 * fps)
    # a frame that isn't a whole number of steps leaves the rest for the next one, so nothing is lost
    assert sim.simulated_time == pytest.approx(2, abs=1.01 * sim.DT)


def test_changing_the_frame_rate_while_running_does_not_change_the_results(make_sim):
    steady, changed = make_sim(), make_sim()
    busy_scene(steady)
    busy_scene(changed)

    run_frames(steady, 120)
    for fps in (60, 10, 100, 30):   # half a second at each
        changed.change_fps(fps)
        run_frames(changed, fps // 2)

    assert state(changed) == state(steady)


def test_restart_gives_the_same_run_again(sim):
    sim.change_fps(35)  # its frames aren't a whole number of steps
    busy_scene(sim)
    sim.save_restart_point()
    run_frames(sim, 50)
    first = state(sim)

    sim.restart()
    run_frames(sim, 50)

    assert state(sim) == first


@pytest.mark.parametrize("fps", FRAME_RATES)
def test_a_thrown_ball_is_where_the_equations_say(sim, fps):
    ball = sim.add_object(ball_data(position=(200, 500), initial_velocity_x=8, initial_velocity_y=9), resolved=True)
    sim.change_fps(fps)
    run_frames(sim, fps)    # 1 second
    x, y = ball.position
    assert x == pytest.approx(4 + 8, abs=0.01)                      # s = ut
    assert y == pytest.approx(8 + 9 - 0.5 * 9.8, abs=0.01)          # s = ut + ½at², to 1 cm


@pytest.mark.parametrize("fps", FRAME_RATES)
def test_a_fast_ball_does_not_pass_through_a_wall(sim, fps):
    sim.change_fps(fps)
    balls = [sim.add_object(ball_data(position=(1000 + 7 * i, 100 + 45 * i), radius=0.25, initial_velocity_x=50),
                            resolved=True) for i in range(10)]
    for _ in range(fps):
        sim.advance_frame()
        assert all(ball.position[0] < 32 for ball in balls)
    assert all(ball.velocity[0] < 0 for ball in balls)      # they all bounced back


def test_each_frame_of_the_simulator_advances_time_by_one_frame(sim, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    app = QApplication.instance() or QApplication([])  # noqa: F841  (the page is a Qt widget)
    monkeypatch.setattr(pygame, "quit", lambda: None)   # run() calls this on exit; other tests share the display
    page = SimulatorPage(sim)
    sim.resume = True
    sim.change_fps(10)
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.QUIT))  # the loop finishes the current frame, then stops
    page.run()
    assert sim.simulated_time == pytest.approx(0.1)
