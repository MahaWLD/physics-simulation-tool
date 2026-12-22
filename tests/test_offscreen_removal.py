"""Objects that leave the scene are removed in the frame they leave it, and removing one doesn't skip the next."""
import pytest

from helpers import ball_data, run_frames


def test_objects_outside_the_scene_are_removed_without_skipping_the_next(page, sim):
    first_out = sim.add_object(ball_data(position=(-100, 300)), resolved=True)   # left of the left wall
    second_out = sim.add_object(ball_data(position=(1700, 300)), resolved=True)  # right after it in the list
    inside = sim.add_object(ball_data(position=(400, 300)), resolved=True)
    sim.apply_force_to_object(inside, {"force_x": 10, "force_y": 0}, resolved=True)
    sim.resume = True

    run_frames(page)

    assert sim.objects == [inside]
    assert first_out not in sim.objects and second_out not in sim.objects
    assert inside.velocity[0] == pytest.approx(10 / 2 / sim.FPS)  # its force still acted for the frame: v = Ft / m
