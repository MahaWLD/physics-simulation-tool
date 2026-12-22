"""Arrows are in proportion to their value, but never too short to see.

Forces are drawn at 0.1 pixels per newton, so a 2 kg ball's weight (19.6 N) was a 2-pixel arrow, hidden under its
own arrowhead. A shown component is now at least 20 pixels long; its label still gives the real value.
"""
import math

import pygame
import pytest

from helpers import ball_data

SHORTEST = 20


@pytest.fixture
def lines(monkeypatch):
    drawn = []
    real_line = pygame.draw.line

    def record(surface, colour, start, end, width=1):
        drawn.append((colour, tuple(start), tuple(end)))
        return real_line(surface, colour, start, end, width)

    monkeypatch.setattr(pygame.draw, "line", record)
    return drawn


def lengths(lines, colour):
    return sorted(round(math.dist(start, end), 1) for c, start, end in lines if c == colour)


def add_ball(sim, mass=2.0, velocity=(0, 0), shown="force"):
    """Add a ball with only its velocity or only its force arrows shown."""
    ball = sim.add_object(ball_data(mass=mass, initial_velocity_x=velocity[0], initial_velocity_y=velocity[1]),
                          resolved=True)
    ball.show_velocity_vectors, ball.show_force_vectors = shown == "velocity", shown == "force"
    return ball


def draw_arrows(sim):
    sim.drawer.draw_vectors(pygame.Surface((1600, 900)), sim.scene)  # as the simulator draws them each frame


def test_small_weight_is_drawn_long_enough_to_see(sim, lines):
    add_ball(sim, mass=2.0)  # weight 19.6 N: 2 pixels at the force scale
    draw_arrows(sim)
    assert lengths(lines, "grey") == [0, SHORTEST]  # no horizontal part; the vertical part at the minimum


def test_large_weight_stays_in_proportion(sim, lines):
    add_ball(sim, mass=100.0)  # weight 980 N: 98 pixels
    draw_arrows(sim)
    assert lengths(lines, "grey") == [0, pytest.approx(98, abs=0.5)]


@pytest.mark.parametrize("speed, expected", [(0.2, SHORTEST), (1, SHORTEST), (5, 50)])
def test_velocity_arrows_have_the_same_minimum(sim, lines, speed, expected):
    add_ball(sim, velocity=(speed, 0), shown="velocity")
    draw_arrows(sim)
    assert lengths(lines, "blue") == [0, pytest.approx(expected, abs=0.5)]


def test_small_applied_force_is_drawn_long_enough_to_see(sim, lines):
    ball = add_ball(sim)
    sim.apply_force_to_object(ball, {"force_x": -10, "force_y": 0}, resolved=True)  # 10 N left: 1 pixel
    draw_arrows(sim)
    assert lengths(lines, "red") == [0, SHORTEST]
