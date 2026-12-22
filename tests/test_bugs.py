"""Regression tests: each checks behaviour that used to be broken, so it stays fixed.

A test for a bug that isn't fixed yet can be marked with the `bug` helper below (xfail). When a fix
makes it pass, pytest reports a failure (xfail_strict), as a reminder to delete the marker.

Tests that need Qt widgets or the simulator loop are in their own files, named after the feature.
"""
import math
from decimal import Decimal

import pytest

from engine import ObjectDescription
from helpers import ball_data, block_data, step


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
    sim.delete_object(sim.objects[-1])
    sim.undo_action()
    sim.redo_action()
    assert sim.objects == []


def test_undo_after_object_leaves_the_screen(sim):
    sim.add_object(ball_data(), resolved=True)
    sim.scene.remove(sim.objects[-1])  # as the simulator page removes an object that leaves the scene
    sim.undo_action()


@pytest.mark.parametrize("mass", [2.7, 0.5, Decimal("2.70")], ids=["2.7", "0.5", "2.70-from-database"])
def test_ball_keeps_entered_mass(sim, mass):
    sim.add_object(ball_data(mass=mass), resolved=True)
    ball = sim.objects[-1]
    assert ball.mass == pytest.approx(float(mass))
    step(sim, 0.1)  # pressing play must not crash


def test_csv_export(sim, tmp_path, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    sim.add_object(ball_data(), resolved=True)
    ball = sim.objects[-1]
    page = SimulatorPage.__new__(SimulatorPage)  # the export only needs the recorded data
    page.object_data = {ball.name: [sim.get_graph_data(ball), sim.get_graph_data(ball)]}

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
    vx, vy = sim.objects[-1].velocity
    assert vx == pytest.approx(10 * math.cos(math.radians(angle)), abs=0.01)
    assert vy == pytest.approx(10 * math.sin(math.radians(angle)), abs=0.01)


def test_ball_and_block_move_the_same_way(sim):
    sim.add_object(ball_data(initial_velocity_y=5), resolved=True)
    sim.add_object(block_data(initial_velocity_y=5), resolved=True)
    ball, block = sim.objects[-2:]
    assert ball.velocity == pytest.approx((0, 5), abs=0.01)
    assert block.velocity == pytest.approx((0, 5), abs=0.01)


@pytest.mark.parametrize("angle", [30, 90, 210])
def test_force_from_magnitude_and_angle(sim, angle):
    sim.add_object(ball_data(position=(400, 300)), resolved=True)
    sim.add_object(ball_data(position=(700, 300)), resolved=True)
    by_angle, by_parts = sim.objects[-2:]

    rad = math.radians(angle)
    sim.apply_force_to_object(by_angle, {"force": 10, "angle": angle}, resolved=False)
    sim.apply_force_to_object(by_parts, {"force_x": 10 * math.cos(rad), "force_y": 10 * math.sin(rad)},
                              resolved=True)

    assert by_angle.applied_force == pytest.approx(by_parts.applied_force)


def test_velocity_survives_save_and_load(make_sim, fake_db):
    sim = make_sim()
    sim.add_object(ball_data(initial_velocity_x=3, initial_velocity_y=4), resolved=True)
    sim.save_as_project("test project")

    loaded = make_sim()
    loaded.load_project("test project")
    assert loaded.objects[-1].velocity == pytest.approx((3, 4), abs=0.01)


def test_forces_and_angle_survive_save_and_load(make_sim, fake_db):
    sim = make_sim()
    sim.scene.add_from(ObjectDescription(kind="Ball", name="Ball 1", position=(8, 12), angle=1.0, mass=2,
                                         elasticity=0.5, friction=0.5, radius=0.5))
    ball = sim.objects[-1]
    sim.apply_force_to_object(ball, {"force_x": 10, "force_y": 5}, resolved=True)
    sim.save_as_project("test project")

    loaded = make_sim()
    loaded.load_project("test project")
    restored = loaded.objects[-1]
    assert restored.applied_force == pytest.approx((10, 5), abs=0.01)   # newtons, up positive
    assert restored.angle == pytest.approx(1.0, abs=0.01)


# ---- Other ----------------------------------------------------------------------------------

def test_reload_stops_projectile(sim):
    cannon = sim.add_cannon(800)
    projectile = sim.scene.projectile_of(cannon)
    sim.launch_projectile(cannon, angle=45, initial_velocity=10)
    step(sim, 0.2)

    sim.reload_cannon(cannon)
    assert projectile.velocity == pytest.approx((0, 0))
    assert projectile.angular_velocity == pytest.approx(0)


def test_five_actions_can_be_undone(sim):
    for _ in range(7):
        sim.add_object(ball_data(), resolved=True)
    for _ in range(5):
        sim.undo_action()
    assert len(sim.objects) == 2


def test_left_wall_matches_window_height(sim):
    left_wall = sim.scene.find("Left wall")
    assert sim.transform.length_to_screen(left_wall.size[1]) == pytest.approx(sim.HEIGHT, abs=1)


def test_reload_puts_the_projectile_in_the_barrel(sim):
    cannon = sim.add_cannon(800)
    projectile = sim.scene.projectile_of(cannon)
    loaded_at = projectile.position
    sim.launch_projectile(cannon, angle=30, initial_velocity=20)
    step(sim, 0.5)

    sim.reload_cannon(cannon)
    assert projectile.position == loaded_at     # at the cannon's centre, not 76 pixels to its left
    assert projectile.position[0] == cannon.x


def test_launch_speed_is_as_entered_after_the_projectiles_mass_is_edited(sim):
    cannon = sim.add_cannon(800)
    projectile = sim.scene.projectile_of(cannon)
    sim.edit_object_properties(projectile, {"mass": 5.0})   # it starts at 50 kg

    sim.launch_projectile(cannon, angle=90, initial_velocity=12)
    assert projectile.velocity == pytest.approx((0, 12))    # not 120 m/s


def test_names_are_numbered_per_scene_and_kind(make_sim):
    first = make_sim()
    first.add_cannon(800)
    assert first.add_object(ball_data(), resolved=True).name == "Ball 1"    # a cannon's projectile isn't a ball
    assert first.add_object(block_data(), resolved=True).name == "Block 1"
    assert make_sim().add_object(ball_data(), resolved=True).name == "Ball 1"   # each scene counts from 1
