"""Behaviour that is correct today. These must keep passing through every phase of the plan."""
import pytest

from helpers import ball_data, step, velocity_m, PIXELS_PER_METRE


def test_free_fall_distance_after_one_second(sim):
    sim.add_object(ball_data(position=(800, 100)), resolved=True)
    ball = sim.objects[-1]
    start_y = ball.body.position.y

    step(sim, 1.0)

    fallen_m = (ball.body.position.y - start_y) / PIXELS_PER_METRE
    assert fallen_m == pytest.approx(0.5 * 9.8 * 1.0 ** 2, abs=0.15)  # s = ½gt²


def test_projectile_velocity_after_one_second(sim):
    sim.add_object(ball_data(position=(300, 500), initial_velocity_x=4, initial_velocity_y=10), resolved=True)
    ball = sim.objects[-1]

    step(sim, 1.0)

    vx, vy = velocity_m(ball)
    assert vx == pytest.approx(4, abs=0.01)  # no horizontal force
    assert vy == pytest.approx(10 - 9.8, abs=0.05)  # v = u - gt


def test_energy_is_conserved_in_flight(sim):
    sim.add_object(ball_data(position=(300, 500), initial_velocity_x=4, initial_velocity_y=10), resolved=True)
    ball = sim.objects[-1]

    def total_energy():
        data = sim.get_graph_data(ball)
        return data["Kinetic energy"] + data["Gravitational potential energy"]

    start = total_energy()
    for _ in range(60):
        step(sim, sim.DT)
        assert total_energy() == pytest.approx(start, rel=0.02)


def test_planet_gravity_presets(sim):
    assert sim.get_gravitational_acceleration("Moon") == 1.6
    sim.edit_gravitational_acceleration(sim.get_gravitational_acceleration("Moon"))
    assert sim.space.gravity.y == pytest.approx(1.6 * PIXELS_PER_METRE)
