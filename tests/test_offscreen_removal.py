"""Removing an off-screen object must not skip the next object in the same frame."""
from types import SimpleNamespace

import pygame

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
    page.settings_window = SimpleNamespace(dark_mode=False, show_grid=False)
    page.buttons = []
    page.object_data = {}
    page.py_surface = pygame.Surface((1600, 900))
    page.scale_image = pygame.Surface((1, 1))
    page.positive_direction_image = pygame.Surface((1, 1))
    return page


def test_object_after_removed_one_is_still_processed(sim, monkeypatch):
    sim.add_object(ball_data(position=(-100, 300)), resolved=True)  # off-screen: removed this frame
    sim.add_object(ball_data(position=(400, 300)), resolved=True)   # on-screen: must still be processed
    off_screen, on_screen = sim.objects[-2], sim.objects[-1]
    assert sim.objects.index(off_screen) + 1 == sim.objects.index(on_screen)  # adjacent, removed one first

    processed = []
    real_apply_force = sim.apply_force
    monkeypatch.setattr(sim, "apply_force",
                        lambda obj, force: (processed.append(obj), real_apply_force(obj, force)))

    run_one_frame(bare_page(sim), monkeypatch)

    assert off_screen not in sim.objects
    assert on_screen in sim.objects
    assert on_screen in processed  # its force was re-applied this frame, not skipped
