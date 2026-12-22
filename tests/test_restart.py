"""Restart puts the scene back exactly as it was when play was last pressed, without writing any file.

An object that was still when play was pressed used to crash restart: its zero velocity was saved as [].
"""
import builtins

import pytest
from PyQt5.QtWidgets import QApplication

from helpers import ball_data, block_data


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])  # the page is a Qt widget


@pytest.fixture
def page(app, sim):
    from Pages.simulator_page import SimulatorPage

    return SimulatorPage(sim)


def press(page, button):
    getattr(page, f"_SimulatorPage__{button}")()


def run(sim, seconds):
    for _ in range(round(seconds * sim.FPS)):
        sim.advance_frame()


@pytest.mark.parametrize("make", [ball_data, block_data], ids=["ball", "block"])
def test_restart_after_pausing_with_an_object_that_was_still(page, sim, make):
    obj = sim.add_object(make(position=(400, 300)), resolved=True)
    start = obj.position

    press(page, "pause_resume")     # play
    run(sim, 1)
    press(page, "pause_resume")     # pause
    assert obj.position != start  # it fell

    press(page, "restart")

    assert sim.objects == [obj]     # the same object, put back
    assert obj.position == start
    assert obj.velocity == (0, 0)


def test_restart_puts_a_moving_object_back_as_it_was(page, sim):
    ball = sim.add_object(ball_data(position=(400, 300), initial_velocity_x=3, initial_velocity_y=4), resolved=True)
    sim.apply_force_to_object(ball, {"force_x": 5, "force_y": 0}, resolved=True)
    start = sim.scene.describe(ball)

    press(page, "pause_resume")
    run(sim, 0.5)
    press(page, "restart")

    assert sim.scene.describe(ball) == start    # position, velocity, angle, spin and force, exactly


def test_restart_can_be_pressed_again_and_again(page, sim):
    sim.add_object(ball_data(position=(400, 300)), resolved=True)
    for _ in range(3):
        press(page, "pause_resume")
        run(sim, 0.3)
        press(page, "pause_resume")
        press(page, "restart")
    assert sim.simulated_time == 0


def test_restart_brings_back_an_object_that_left_the_scene(page, sim):
    ball = sim.add_object(ball_data(position=(400, 300), initial_velocity_x=-50), resolved=True)
    press(page, "pause_resume")
    sim.scene.remove(ball)  # as the simulator page removes one that is outside the scene

    press(page, "restart")

    assert [obj.name for obj in sim.objects] == [ball.name]
    assert sim.objects[0].velocity == (-50, 0)


def test_restart_goes_back_to_before_changes_made_since_play_was_pressed(page, sim):
    kept = sim.add_object(ball_data(position=(400, 300)), resolved=True)
    press(page, "pause_resume")
    press(page, "pause_resume")
    sim.add_object(block_data(), resolved=True)
    sim.delete_object(kept)
    sim.edit_gravitational_acceleration(1.6)

    press(page, "restart")

    assert [obj.name for obj in sim.objects] == [kept.name]
    assert sim.get_current_gravitational_acceleration() == pytest.approx(9.8)


def test_restart_before_play_is_pressed_changes_nothing(page, sim):
    ball = sim.add_object(ball_data(position=(400, 300)), resolved=True)
    press(page, "restart")
    assert sim.objects == [ball]
    assert sim.simulated_time == 0


def test_restart_puts_a_cannon_and_its_projectile_back(page, sim):
    cannon = sim.add_cannon(800)
    projectile = sim.scene.projectile_of(cannon)
    start = projectile.position
    press(page, "pause_resume")
    sim.launch_projectile(cannon, 60, 15)
    run(sim, 0.5)

    press(page, "restart")

    assert cannon.angle_degrees == 0    # as it was aimed when play was pressed
    assert sim.scene.projectile_of(cannon) is projectile
    assert projectile.position == start and projectile.velocity == (0, 0)


def test_playing_and_restarting_write_no_file(page, sim, monkeypatch):
    written = []
    real_open = builtins.open

    def recording_open(file, mode="r", *args, **kwargs):
        if any(letter in mode for letter in "wax+"):
            written.append(file)
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", recording_open)
    sim.add_object(ball_data(), resolved=True)
    press(page, "pause_resume")
    run(sim, 0.2)
    press(page, "restart")
    assert written == []


def test_restart_forgets_where_objects_touched_before(page, sim):
    ball = sim.add_object(ball_data(position=(400, 300)), resolved=True)
    press(page, "pause_resume")
    run(sim, 2)     # long enough to land and rest on the ground
    touching = []
    ball.body.each_arbiter(touching.append)
    assert touching

    press(page, "restart")

    touching = []
    ball.body.each_arbiter(touching.append)
    assert touching == []   # back in the air, so no contact with the ground is drawn or used
