"""Restart puts every object back where it was, moving as it was, when play was last pressed.

An object that was still when play was pressed used to crash restart: its zero velocity was saved as [].
"""
import pytest
from PyQt5.QtWidgets import QApplication

from helpers import ball_data, block_data


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])  # the page is a Qt widget


@pytest.fixture
def page(app, sim, tmp_path):
    from Pages.simulator_page import SimulatorPage

    sim.state_file = str(tmp_path / "state.json")  # keep the test's state out of the project folder
    return SimulatorPage(sim)


def press(page, button):
    getattr(page, f"_SimulatorPage__{button}")()


def run(sim, seconds):
    for _ in range(round(seconds * sim.FPS)):
        sim.step()


@pytest.mark.parametrize("make", [ball_data, block_data], ids=["ball", "block"])
def test_restart_after_pausing_with_an_object_that_was_still(page, sim, make):
    sim.add_object(make(position=(400, 300)), resolved=True)
    obj = sim.objects[0]
    start = tuple(obj.body.position)

    press(page, "pause_resume")     # play
    run(sim, 1)
    press(page, "pause_resume")     # pause
    assert tuple(obj.body.position) != start  # it fell

    press(page, "restart")

    assert tuple(obj.body.position) == pytest.approx(start, abs=1)
    assert tuple(obj.body.velocity) == pytest.approx((0, 0), abs=20)  # restart takes one small step afterwards


def test_restart_puts_a_moving_object_back_as_it_was(page, sim):
    sim.add_object(ball_data(position=(400, 300), initial_velocity_x=3, initial_velocity_y=4), resolved=True)
    ball = sim.objects[0]
    start, start_velocity = tuple(ball.body.position), tuple(ball.body.velocity)

    press(page, "pause_resume")
    run(sim, 0.5)
    press(page, "restart")

    assert tuple(ball.body.position) == pytest.approx(start, abs=5)  # restart takes one small step afterwards
    assert tuple(ball.body.velocity) == pytest.approx(start_velocity, abs=20)


def test_restart_can_be_pressed_again_and_again(page, sim):
    sim.add_object(ball_data(position=(400, 300)), resolved=True)
    for _ in range(3):
        press(page, "pause_resume")
        run(sim, 0.3)
        press(page, "pause_resume")
        press(page, "restart")
    assert sim.simulated_time == 0
