"""One test per bug in docs/improvement-plan.md, checking the *required* behaviour.

Each is marked xfail while the bug exists. When a fix makes one pass, pytest reports
it as a failure (xfail_strict), as a reminder to delete its marker.

Not tested here, as they need the real window: B12, B14, B15, B16, B17 (manual checks).
"""
import math

import pytest

from helpers import ball_data, block_data, step, velocity_m


def bug(reason):
    return pytest.mark.xfail(reason=reason)


# ---- Priority 1: crashes -------------------------------------------------------------

@bug("B5: undo after redo removes an object that is no longer in the scene")
def test_b5_add_undo_redo_undo(sim):
    sim.add_object(ball_data(), resolved=True)
    sim.undo_action()
    sim.redo_action()
    sim.undo_action()
    assert sim.objects == []


@bug("B5: redoing a delete removes an object that is no longer in the scene")
def test_b5_add_delete_undo_redo(sim):
    sim.add_object(ball_data(), resolved=True)
    sim.delete_object(sim.objects[-1], add_to_undo_list=True)
    sim.undo_action()
    sim.redo_action()
    assert sim.objects == []


@bug("B6: undo crashes after an object has been removed for leaving the screen")
def test_b6_undo_after_automatic_removal(sim):
    sim.add_object(ball_data(), resolved=True)
    sim.delete_object(sim.objects[-1], add_to_undo_list=False)  # what simulator_page does off-screen
    sim.undo_action()


@bug("B7: ball mass is rounded down to a whole number (0.5 kg becomes 0 and crashes)")
@pytest.mark.parametrize("mass", [2.7, 0.5])
def test_b7_ball_keeps_entered_mass(sim, mass):
    sim.add_object(ball_data(mass=mass), resolved=True)
    ball = sim.objects[-1]
    assert ball.body.mass == pytest.approx(mass)
    step(sim, 0.1)  # pressing play must not crash


@bug("B9: Save as CSV raises TypeError whenever data has been recorded")
def test_b9_csv_export(sim, tmp_path, monkeypatch):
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


# ---- Priority 1: wrong physics --------------------------------------------------------

@bug("B1: speed + angle input uses the horizontal speed for the vertical part")
@pytest.mark.parametrize("make", [ball_data, block_data], ids=["ball", "block"])
@pytest.mark.parametrize("angle", [0, 30, 90, 180])
def test_b1_initial_velocity_from_speed_and_angle(sim, make, angle):
    data = make(initial_velocity=10, velocity_angle=angle)
    sim.add_object(data, resolved=False)
    vx, vy = velocity_m(sim.objects[-1])
    assert vx == pytest.approx(10 * math.cos(math.radians(angle)), abs=0.01)
    assert vy == pytest.approx(10 * math.sin(math.radians(angle)), abs=0.01)


@bug("B2: a block given the same input as a ball moves the opposite way vertically")
def test_b2_ball_and_block_move_the_same_way(sim):
    sim.add_object(ball_data(initial_velocity_y=5), resolved=True)
    sim.add_object(block_data(initial_velocity_y=5), resolved=True)
    ball, block = sim.objects[-2:]
    assert velocity_m(ball) == pytest.approx((0, 5), abs=0.01)
    assert velocity_m(block) == pytest.approx((0, 5), abs=0.01)


@bug("B10: a force entered as magnitude + angle points the wrong way vertically")
@pytest.mark.parametrize("angle", [30, 90, 210])
def test_b10_force_from_magnitude_and_angle(sim, angle):
    sim.add_object(ball_data(position=(400, 300)), resolved=True)
    sim.add_object(ball_data(position=(700, 300)), resolved=True)
    by_angle, by_parts = sim.objects[-2:]

    rad = math.radians(angle)
    sim.apply_force_to_object(by_angle, {"force": 10, "angle": angle}, resolved=False)
    sim.apply_force_to_object(by_parts, {"force_x": 10 * math.cos(rad), "force_y": 10 * math.sin(rad)},
                              resolved=True)

    assert (by_angle.force_x, by_angle.force_y) == pytest.approx((by_parts.force_x, by_parts.force_y))


@bug("B3: loading a project makes velocities 50 times too fast and flips them vertically")
def test_b3_velocity_survives_save_and_load(make_sim, fake_db):
    sim = make_sim()
    sim.add_object(ball_data(initial_velocity_x=3, initial_velocity_y=4), resolved=True)
    sim.save_as_project("test project")

    loaded = make_sim()
    loaded.load_project("test project")
    assert velocity_m(loaded.objects[-1]) == pytest.approx((3, 4), abs=0.01)


@bug("B4: loading a project loses applied forces and the object's angle")
def test_b4_forces_and_angle_survive_save_and_load(make_sim, fake_db):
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


# ---- Priority 2 -----------------------------------------------------------------------

@bug("B8: reloading the cannon leaves the projectile moving")
def test_b8_reload_stops_projectile(sim):
    sim.add_cannon(800)
    cannon = sim.models[-1]
    projectile = sim.cannon_projectile_mapping[cannon]
    sim.launch_projectile(projectile, angle=45, initial_velocity=10)
    step(sim, 0.2)

    sim.reload_cannon(cannon, projectile)
    assert velocity_m(projectile) == pytest.approx((0, 0))
    assert projectile.body.angular_velocity == pytest.approx(0)


@bug("B11: only 4 actions can be undone, not 5")
def test_b11_five_actions_can_be_undone(sim):
    for _ in range(7):
        sim.add_object(ball_data(), resolved=True)
    for _ in range(5):
        sim.undo_action()
    assert len(sim.objects) == 2


@bug("B13: the left wall uses the window's width as its height")
def test_b13_left_wall_matches_window_height(sim):
    left_wall = next(m for m in sim.models if m.name == "Left wall")
    bb = left_wall.shape.cache_bb()
    assert bb.top - bb.bottom == pytest.approx(sim.HEIGHT, abs=1)
