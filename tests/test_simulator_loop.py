"""The simulator's real frame loop, run without a window for many frames: adding objects from the objects tab,
running, a cannon and its buttons, undo, restart and drawing all work together.

Clicks and key presses are posted to pygame's event queue, so run() handles them as it handles the user's.
"""
import sys

import pygame
import pytest
from PyQt5.QtWidgets import QApplication

COMMAND = pygame.KMOD_META if sys.platform == "darwin" else pygame.KMOD_CTRL  # this machine's shortcut key
BACKGROUND = (180, 206, 222)


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def page(sim, app, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    monkeypatch.setattr(pygame.time, "set_timer", lambda *args, **kwargs: None)  # messages stay up
    monkeypatch.setattr(pygame, "quit", lambda: None)  # run() calls this on exit; other tests share the display
    page = SimulatorPage(sim)
    page.settings_window.show_grid_checkbox.setChecked(False)  # a plain background, to tell what is drawn
    yield page
    page.settings_window.show_grid_checkbox.setChecked(True)  # the preference is shared with other tests
    for window in QApplication.topLevelWidgets():
        window.close()


def run_frames(page, count=1, events=()):
    """Run the loop for count frames, handling the events in the first."""
    for frame in range(count):
        pygame.event.clear()
        for event in events if frame == 0 else ():
            pygame.event.post(event)
        pygame.event.post(pygame.event.Event(pygame.QUIT))  # the loop finishes the current frame, then stops
        page.run()


def click_at(x, y):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(x, y))


def click(button):
    x, y = button.pos
    return click_at(x + button.width // 2, y + button.height // 2)


def key(k, mods=0):
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=mods)


def place_from_the_objects_tab(page, sim, monkeypatch, choose, at):
    """Open the objects tab, choose an object or model, and click in the scene at a pixel position."""
    monkeypatch.setattr(sim, "get_mouse_position", lambda: at)  # the real one waits for a click in the scene
    page._SimulatorPage__show_object_tab()
    choose(page.objects_tab)


def pixel(sim, position):
    """The colour drawn at a position in the scene, in metres."""
    x, y = sim.transform.world_to_screen(position)
    return tuple(sim.window.get_at((round(x), round(y))))[:3]


def test_adding_running_firing_undoing_and_restarting(page, sim, monkeypatch):
    # a ball from the add-object form, placed by a click at (400, 300) pixels
    place_from_the_objects_tab(page, sim, monkeypatch, lambda tab: tab.object_button1.click(), at=(400, 300))
    page.objects_tab.add_object_window.done_button.click()
    (ball,) = sim.objects
    assert ball.position == (8, 12)

    # a cannon from the prebuilt models tab, centred where the click was
    place_from_the_objects_tab(page, sim, monkeypatch, lambda tab: tab.model1.click(), at=(800, 500))
    (cannon,) = sim.scene.models
    projectile = sim.scene.projectile_of(cannon)
    assert cannon.x == 16

    run_frames(page)
    assert pixel(sim, ball.position) != BACKGROUND      # the ball is drawn where it is
    assert pixel(sim, projectile.position) != BACKGROUND
    input_button, reload_button = page.projectile_input_button, page.reload_button
    assert input_button.pos == (sim.drawer.cannon_rect(sim.scene, cannon).left + 100, 700)
    assert input_button.pos == (800 - 176 + 100, 700)   # under the cannon, as the buttons have always been
    assert tuple(sim.window.get_at((input_button.pos[0] + 2, 702)))[:3] != (39, 174, 96)  # drawn on the ground in the first frame

    # play, with space, and run for half a second: the ball falls and the time advances
    run_frames(page, events=[key(pygame.K_SPACE)])
    run_frames(page, 29)
    assert sim.resume
    assert sim.simulated_time == pytest.approx(30 * sim.DT)
    assert ball.position[1] < 12
    assert pixel(sim, ball.position) != BACKGROUND

    # fire the cannon from its form, opened by its button
    run_frames(page, events=[click(input_button)])
    form = page.projectile_input
    form.angle_spinbox.setValue(60)
    form.initial_velocity_spinbox.setValue(15)
    form.confirm_button_box.accepted.emit()
    assert cannon.angle_degrees == 60
    run_frames(page, 20)
    assert projectile.position[1] > sim.scene.ground_top + 1   # in the air
    assert pixel(sim, projectile.position) != BACKGROUND

    # the reload button puts it back in the barrel
    run_frames(page, events=[click(reload_button)])
    assert projectile.position[0] == pytest.approx(16, abs=0.1)

    # pause, then undo the add with the shortcut
    run_frames(page, events=[key(pygame.K_SPACE), key(pygame.K_z, COMMAND)])
    assert not sim.resume
    assert page.message_box.text == f"Undid: add {ball.name}"
    assert sim.objects == [projectile]
    assert pixel(sim, ball.position) == BACKGROUND      # no longer drawn

    # restart: back to when play was pressed, with the ball and the cannon as they were
    run_frames(page, events=[click(page.restart_button)])
    assert page.message_box.text == "Simulation restarted"
    assert [obj.name for obj in sim.objects] == [ball.name, projectile.name]
    assert sim.find_object(ball.name).position == (8, 12)
    assert cannon.angle_degrees == 0 and projectile.velocity == (0, 0)
    assert sim.simulated_time == 0
    assert page.status_label.get_text() == "Paused · t = 0.0 s"

    # and it keeps running afterwards
    run_frames(page, events=[key(pygame.K_SPACE)])
    run_frames(page, 9)
    assert sim.simulated_time == pytest.approx(10 * sim.DT)


def test_arrows_are_drawn_on_top_of_the_buttons(page, sim, monkeypatch):
    # a ball right under the "Objects tab" button, moving to the right: its arrow is drawn over the button
    ball = sim.add_object({"object": "ball", "mass": 2.0, "elasticity": 0.5, "friction": 0.5,
                           "position": (800, 860), "radius": 0.3, "initial_velocity_x": 3, "initial_velocity_y": 0},
                          resolved=True)
    run_frames(page)
    arrow_x, arrow_y = sim.transform.world_to_screen(ball.position)
    assert tuple(sim.window.get_at((round(arrow_x) + 25, round(arrow_y))))[:3] == (0, 0, 255)   # blue


def test_an_object_that_leaves_the_scene_is_removed_but_not_undone(page, sim):
    ball = sim.add_object({"object": "ball", "mass": 1.0, "elasticity": 0.5, "friction": 0.5,
                           "position": (1580, 300), "radius": 0.1, "initial_velocity_x": 50,
                           "initial_velocity_y": 0}, resolved=True)
    sim.resume = True
    run_frames(page, 30)
    assert ball not in sim.objects  # it tunnelled through the right wall
    assert sim.undo_action() == f"Nothing undone: {ball.name} is no longer in the scene"
