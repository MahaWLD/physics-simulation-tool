"""Objects that leave the scene are removed in the frame they leave it, and removing one doesn't skip the next."""
from types import SimpleNamespace

import pygame
import pytest

from helpers import ball_data


def run_one_frame(page, monkeypatch):
    """Run SimulatorPage.run() for exactly one frame, without closing pygame for later tests."""
    monkeypatch.setattr(pygame, "quit", lambda: None)
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.QUIT))  # loop finishes the current frame, then stops
    page.run()


def bare_page(sim):
    """A SimulatorPage with only what run() reads, so no Qt window is created."""
    from Pages.simulator_page import SimulatorPage

    page = SimulatorPage.__new__(SimulatorPage)
    page._SimulatorPage__simulation = sim
    page._SimulatorPage__graph_input = SimpleNamespace(graph=SimpleNamespace(show_graph=False),
                                                       object_selected=None)
    page._SimulatorPage__cannon_buttons = {}
    page.settings_window = SimpleNamespace(dark_mode=False, show_grid=False)
    page.buttons = []
    page.object_data = {}
    page.py_surface = pygame.Surface((1600, 900))
    page.scale_image = pygame.Surface((1, 1))
    page.positive_direction_image = pygame.Surface((1, 1))
    return page


def test_objects_outside_the_scene_are_removed_without_skipping_the_next(sim, monkeypatch):
    first_out = sim.add_object(ball_data(position=(-100, 300)), resolved=True)   # left of the left wall
    second_out = sim.add_object(ball_data(position=(1700, 300)), resolved=True)  # right after it in the list
    inside = sim.add_object(ball_data(position=(400, 300)), resolved=True)
    sim.apply_force_to_object(inside, {"force_x": 10, "force_y": 0}, resolved=True)
    sim.resume = True

    run_one_frame(bare_page(sim), monkeypatch)

    assert sim.objects == [inside]
    assert first_out not in sim.objects and second_out not in sim.objects
    assert inside.velocity[0] == pytest.approx(10 / 2 / sim.FPS)  # its force still acted for the frame: v = Ft / m
