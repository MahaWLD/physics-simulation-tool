"""Regression tests: each checks behaviour that used to be broken, so it stays fixed.

A test for a bug that isn't fixed yet can be marked with the `bug` helper below (xfail). When a fix
makes it pass, pytest reports a failure (xfail_strict), as a reminder to delete the marker.

Tests that need Qt widgets or the simulator loop are in their own files, named after the feature.
"""
import math
from decimal import Decimal

import pytest

from helpers import ball_data, block_data, step, velocity_m


def bug(reason):
    return pytest.mark.xfail(reason=reason)


# ---- Used to crash --------------------------------------------------------------------------

def test_undo_after_redo_removes_the_added_object(sim):
    sim.add_object(ball_data(), resolved=True)
    sim.undo_action()
    sim.redo_action()
    sim.undo_action()
    assert sim.objects == []


def test_redo_delete_after_undoing_it(sim):
    sim.add_object(ball_data(), resolved=True)
    sim.delete_object(sim.objects[-1], add_to_undo_list=True)
    sim.undo_action()
    sim.redo_action()
    assert sim.objects == []


def test_undo_after_object_leaves_the_screen(sim):
    sim.add_object(ball_data(), resolved=True)
    sim.delete_object(sim.objects[-1], add_to_undo_list=False)  # what simulator_page does off-screen
    sim.undo_action()


@pytest.mark.parametrize("mass", [2.7, 0.5, Decimal("2.70")], ids=["2.7", "0.5", "2.70-from-database"])
def test_ball_keeps_entered_mass(sim, mass):
    sim.add_object(ball_data(mass=mass), resolved=True)
    ball = sim.objects[-1]
    assert ball.body.mass == pytest.approx(float(mass))
    step(sim, 0.1)  # pressing play must not crash


def test_csv_export(sim, tmp_path, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    sim.add_object(ball_data(), resolved=True)
    ball = sim.objects[-1]
    page = SimulatorPage.__new__(SimulatorPage)  # the export only needs the recorded data
    page.object_data = {ball: [sim.get_graph_data(ball), sim.get_graph_data(ball)]}

    monkeypatch.chdir(tmp_path)
    page._SimulatorPage__save_as_csv()

    rows = (tmp_path / "object_data.csv").read_text().splitlines()
    assert len(rows) == 3  # header + one row per sample
    assert rows[1].startswith(ball.name)


# ---- Used to give wrong physics -------------------------------------------------------------

@pytest.mark.parametrize("make", [ball_data, block_data], ids=["ball", "block"])
@pytest.mark.parametrize("angle", [0, 30, 90, 180])
def test_initial_velocity_from_speed_and_angle(sim, make, angle):
    data = make(initial_velocity=10, velocity_angle=angle)
    sim.add_object(data, resolved=False)
    vx, vy = velocity_m(sim.objects[-1])
    assert vx == pytest.approx(10 * math.cos(math.radians(angle)), abs=0.01)
    assert vy == pytest.approx(10 * math.sin(math.radians(angle)), abs=0.01)


def test_ball_and_block_move_the_same_way(sim):
    sim.add_object(ball_data(initial_velocity_y=5), resolved=True)
    sim.add_object(block_data(initial_velocity_y=5), resolved=True)
    ball, block = sim.objects[-2:]
    assert velocity_m(ball) == pytest.approx((0, 5), abs=0.01)
    assert velocity_m(block) == pytest.approx((0, 5), abs=0.01)


@pytest.mark.parametrize("angle", [30, 90, 210])
def test_force_from_magnitude_and_angle(sim, angle):
    sim.add_object(ball_data(position=(400, 300)), resolved=True)
    sim.add_object(ball_data(position=(700, 300)), resolved=True)
    by_angle, by_parts = sim.objects[-2:]

    rad = math.radians(angle)
    sim.apply_force_to_object(by_angle, {"force": 10, "angle": angle}, resolved=False)
    sim.apply_force_to_object(by_parts, {"force_x": 10 * math.cos(rad), "force_y": 10 * math.sin(rad)},
                              resolved=True)

    assert (by_angle.force_x, by_angle.force_y) == pytest.approx((by_parts.force_x, by_parts.force_y))


def test_velocity_survives_save_and_load(make_sim, fake_db):
    sim = make_sim()
    sim.add_object(ball_data(initial_velocity_x=3, initial_velocity_y=4), resolved=True)
    sim.save_as_project("test project")

    loaded = make_sim()
    loaded.load_project("test project")
    assert velocity_m(loaded.objects[-1]) == pytest.approx((3, 4), abs=0.01)


def test_forces_and_angle_survive_save_and_load(make_sim, fake_db):
    sim = make_sim()
    sim.add_object(ball_data(), resolved=True)
    ball = sim.objects[-1]
    sim.apply_force_to_object(ball, {"force_x": 10, "force_y": 5}, resolved=True)
    ball.body.angle = 1.0
    sim.save_as_project("test project")

    loaded = make_sim()
    loaded.load_project("test project")
    restored = loaded.objects[-1]
    assert (restored.force_x, restored.force_y) == pytest.approx((ball.force_x, ball.force_y), abs=0.01)
    assert restored.body.angle == pytest.approx(1.0, abs=0.01)


# ---- Other ----------------------------------------------------------------------------------

def test_reload_stops_projectile(sim):
    sim.add_cannon(800)
    cannon = sim.models[-1]
    projectile = sim.cannon_projectile_mapping[cannon]
    sim.launch_projectile(projectile, angle=45, initial_velocity=10)
    step(sim, 0.2)

    sim.reload_cannon(cannon, projectile)
    assert velocity_m(projectile) == pytest.approx((0, 0))
    assert projectile.body.angular_velocity == pytest.approx(0)


def test_five_actions_can_be_undone(sim):
    for _ in range(7):
        sim.add_object(ball_data(), resolved=True)
    for _ in range(5):
        sim.undo_action()
    assert len(sim.objects) == 2


def test_left_wall_matches_window_height(sim):
    left_wall = next(m for m in sim.models if m.name == "Left wall")
    bb = left_wall.shape.cache_bb()
    assert bb.top - bb.bottom == pytest.approx(sim.HEIGHT, abs=1)
