"""The simulator's frames, run one at a time for many frames: adding objects from their panel, running, a cannon and its
buttons, undo, restart and drawing all work together."""
import pytest

from helpers import click_scene, run_frames
from Pages.settings import preferences
from theme import LIGHT

BACKGROUND = LIGHT.scene


@pytest.fixture(autouse=True)
def no_grid():
    """A plain background, to tell what is drawn."""
    preferences.show_grid = False
    yield
    preferences.show_grid = True    # it is shared with the other tests


def pixel(sim, position):
    """The colour drawn at a position in the scene, in metres."""
    x, y = sim.transform.world_to_screen(position)
    return tuple(sim.window.get_at((round(x), round(y))))[:3]


def test_adding_running_firing_undoing_and_restarting(page, sim):
    # a ball from its form, placed by a click at (400, 300) pixels
    page.object_tab_button.click()
    page.side_panel.panel.ball_button.click()
    page.side_panel.panel.done_button.click()
    run_frames(page)
    click_scene(page, 400, 300)
    (ball,) = sim.objects
    assert ball.position == (8, 12)

    # a cannon, centred where the click was
    page.side_panel.back_button.click()
    page.side_panel.panel.cannon_button.click()
    run_frames(page)
    click_scene(page, 800, 500)
    (cannon,) = sim.scene.models
    projectile = sim.scene.projectile_of(cannon)
    assert cannon.x == 16

    run_frames(page)
    assert pixel(sim, ball.position) != BACKGROUND      # the ball is drawn where it is
    assert pixel(sim, projectile.position) != BACKGROUND
    controls = page.cannon_controls(cannon)
    rect = sim.drawer.cannon_rect(sim.scene, cannon)
    left, top = page.view.to_scene(controls.geometry().topLeft())
    assert rect.left < left < rect.right and top > 640     # under the cannon, on the ground

    # play, and run for half a second: the ball falls and the time advances
    page.pause_resume_button.click()
    run_frames(page, 30)
    assert sim.resume
    assert sim.simulated_time == pytest.approx(30 / sim.FPS)
    assert ball.position[1] < 12
    assert pixel(sim, ball.position) != BACKGROUND

    # fire the cannon from its form, opened by its button
    controls.aim_button.click()
    form = page.side_panel.panel
    form.angle_spinbox.setValue(60)
    form.initial_velocity_spinbox.setValue(15)
    form.fire_button.click()
    assert cannon.angle_degrees == 60
    run_frames(page, 20)
    assert projectile.position[1] > sim.scene.ground_top + 1   # in the air
    assert pixel(sim, projectile.position) != BACKGROUND

    # the reload button puts it back in the barrel
    controls.reload_button.click()
    assert projectile.position[0] == pytest.approx(16, abs=0.1)

    # pause, then undo the add
    page.pause_resume_button.click()
    page.undo_button.click()
    run_frames(page)
    assert not sim.resume
    assert page.message_label.text() == f"Undid: add {ball.name}"
    assert sim.objects == [projectile]
    assert pixel(sim, ball.position) == BACKGROUND      # no longer drawn

    # restart: back to when play was pressed, with the ball and the cannon as they were
    page.restart_button.click()
    run_frames(page)
    assert page.message_label.text() == "Simulation restarted"
    assert [obj.name for obj in sim.objects] == [ball.name, projectile.name]
    assert sim.find_object(ball.name).position == (8, 12)
    assert cannon.angle_degrees == 0 and projectile.velocity == (0, 0)
    assert sim.simulated_time == 0
    assert page.status_label.text() == "Paused · t = 0.0 s"

    # and it keeps running afterwards
    page.pause_resume_button.click()
    run_frames(page, 10)
    assert sim.simulated_time == pytest.approx(10 / sim.FPS)


def test_a_cannons_buttons_go_when_it_leaves_the_scene(page, sim):
    sim.save_restart_point()    # as pressing play does, before there is a cannon
    cannon = sim.add_cannon(800)
    run_frames(page)
    assert not page.cannon_controls(cannon).isHidden()
    page.restart_button.click()
    run_frames(page)
    assert sim.scene.models == []
    with pytest.raises(KeyError):
        page.cannon_controls(cannon)


@pytest.mark.parametrize("x", [10, 800, 1590])
def test_a_cannons_buttons_stay_inside_the_scene(page, sim, x):
    cannon = sim.add_cannon(x)
    for size in [(1600, 900), (560, 315)]:
        page.view.resize(*size)
        run_frames(page)
        assert page.view.rect().contains(page.cannon_controls(cannon).geometry())


def test_an_object_that_leaves_the_scene_is_removed_but_not_undone(page, sim):
    ball = sim.add_object({"object": "ball", "mass": 1.0, "elasticity": 0.5, "friction": 0.5,
                           "position": (1700, 300), "radius": 0.1, "initial_velocity_x": 0,
                           "initial_velocity_y": 0}, resolved=True)
    sim.resume = True
    run_frames(page, 30)
    assert ball not in sim.objects  # it was put beyond the right wall, as nothing can pass through one
    assert sim.undo_action() == f"Nothing undone: {ball.name} is no longer in the scene"
