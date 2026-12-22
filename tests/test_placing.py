"""Choosing where a new object goes: the simulator keeps running while it waits for the click, an outline follows the
mouse, and Esc cancels."""
import pygame
import pytest
from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtTest import QTest

from helpers import ball_data, click_scene, in_metres, run_frames
from Pages.settings import preferences
from theme import LIGHT

SOMEWHERE = (600, 300)      # in the scene, clear of the objects these tests add


@pytest.fixture(autouse=True)
def no_grid():
    """A plain background, to tell what is drawn."""
    preferences.show_grid = False
    yield
    preferences.show_grid = True    # it is shared with the other tests


def move_mouse(page, x, y):
    """Move the mouse to a position in the scene, in its own pixels."""
    point = QPointF(page.view.from_scene((x, y)))
    page.view.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, point, Qt.NoButton, Qt.NoButton, Qt.NoModifier))


def press(page, name):
    """Do what a toolbar button or a shortcut does."""
    getattr(page, f"_SimulatorPage__{name}")()


def place(page, position):
    click_scene(page, *position)
    run_frames(page)


def choose(page, kind, **sizes):
    """Open the panel for adding things and choose a ball or block, filling in its form, or a cannon."""
    page.side_panel.close_all()
    page.object_tab_button.click()
    panel = page.side_panel.panel
    if kind == "cannon":
        panel.cannon_button.click()
        return None
    {"ball": panel.ball_button, "block": panel.block_button}[kind].click()
    form = page.side_panel.panel
    for name, size in sizes.items():
        getattr(form, f"{name}_spinbox").setValue(size)
    form.done_button.click()
    return form


def message(page):
    return None if page.message_label.isHidden() else page.message_label.text()


# ---- Placing ---------------------------------------------------------------------------------------------------

def test_the_simulator_keeps_running_until_the_click(page, sim):
    falling = sim.add_object(ball_data(position=(1000, 200)), resolved=True)
    sim.resume = True
    choose(page, "ball")
    run_frames(page, 30)
    assert sim.simulated_time == pytest.approx(30 / sim.FPS)
    assert falling.position[1] < 14
    assert sim.objects == [falling]     # still waiting

    place(page, SOMEWHERE)
    assert len(sim.objects) == 2


@pytest.mark.parametrize("kind", ["ball", "block"])
def test_a_click_places_the_object_there_and_undo_takes_it_away(page, sim, kind):
    choose(page, kind)
    run_frames(page, 2)
    place(page, (700, 250))
    (obj,) = sim.objects
    assert obj.kind.lower() == kind
    assert obj.position == pytest.approx(in_metres((700, 250)))
    place(page, (900, 250))    # only the first click places it
    assert sim.objects == [obj]

    assert sim.undo_action() == f"Undid: add {obj.name}"
    assert sim.objects == []


def test_a_cannon_is_placed_across_from_the_click_and_is_not_an_undo_step(page, sim):
    choose(page, "cannon")
    run_frames(page)
    assert sim.scene.models == []
    place(page, (800, 200))
    (cannon,) = sim.scene.models
    assert cannon.x == 16
    assert not sim.can_undo()


def test_only_a_left_click_places_it(page, sim):
    choose(page, "ball")
    run_frames(page)
    for button in (Qt.RightButton, Qt.MiddleButton):
        click_scene(page, *SOMEWHERE, button)
    assert sim.objects == []
    place(page, SOMEWHERE)
    assert len(sim.objects) == 1


def test_choosing_something_else_replaces_the_one_waiting(page, sim):
    choose(page, "ball")
    run_frames(page)
    choose(page, "block")
    run_frames(page)
    assert message(page) == "Choose where to place the block, or press Esc to cancel"
    place(page, SOMEWHERE)
    place(page, (900, 300))
    assert [obj.kind for obj in sim.objects] == ["Block"]


def test_an_object_that_cannot_be_added_says_why_in_its_form(page, sim, monkeypatch):
    def fail(data, resolved):
        raise RuntimeError("physics engine refused")

    form = choose(page, "ball")
    run_frames(page)
    monkeypatch.setattr(sim, "add_object", fail)
    place(page, SOMEWHERE)
    assert page.side_panel.panel is form
    assert form.invalid_label.text() == "Could not add the ball: physics engine refused"
    assert sim.placing is None


# ---- Cancelling, and using the simulator while placing ------------------------------------------------------------

@pytest.mark.parametrize("kind", ["ball", "block", "cannon"])
def test_escape_cancels(page, sim, kind):
    choose(page, kind)
    run_frames(page)
    press(page, "cancel_placing")
    run_frames(page)
    assert message(page) == f"Cancelled: the {kind} wasn't added"
    place(page, SOMEWHERE)
    assert sim.objects == [] and sim.scene.models == []


def test_escape_does_nothing_when_nothing_is_being_placed(page, sim):
    before = message(page)
    press(page, "cancel_placing")
    run_frames(page)
    assert message(page) == before


def test_cancelling_keeps_the_values_in_the_form(page, sim):
    form = choose(page, "ball", mass=3.5, radius=0.7)
    run_frames(page)
    press(page, "cancel_placing")
    assert page.side_panel.panel is form
    assert (form.mass_spinbox.value(), form.radius_spinbox.value()) == (3.5, 0.7)


def test_the_same_object_can_be_placed_again_from_its_form(page, sim):
    form = choose(page, "ball", radius=0.7)
    place(page, SOMEWHERE)
    form.done_button.click()
    place(page, (900, 300))
    assert [ball.radius for ball in sim.objects] == [0.7, 0.7]


def test_a_button_in_the_scene_can_be_pressed_while_placing(page, sim):
    cannon = sim.add_cannon(800)
    choose(page, "ball")
    run_frames(page)
    page.cannon_controls(cannon).reload_button.click()
    assert sim.placing is not None and len(sim.objects) == 1    # only the cannon's projectile


def test_a_message_does_not_stop_a_click_placing_the_object_under_it(page, sim):
    choose(page, "ball")
    run_frames(page)
    under = page.message_label.geometry().center()
    assert page.view.childAt(under) is None     # so the click is the scene's
    place(page, page.view.to_scene(under))
    assert len(sim.objects) == 1


def test_a_click_beside_the_scene_places_nothing(page, sim):
    page.view.resize(1600, 1100)    # taller than the scene, which leaves a border above and below it
    choose(page, "ball")
    run_frames(page)
    QTest.mouseClick(page.view, Qt.LeftButton, pos=QPoint(5, 5))
    assert sim.objects == [] and sim.placing is not None


def test_pause_undo_and_restart_leave_it_waiting(page, sim):
    first = sim.add_object(ball_data(position=(1000, 200)), resolved=True)
    choose(page, "ball")
    press(page, "pause_resume")
    run_frames(page, 3)
    press(page, "pause_resume")
    press(page, "undo_action")
    assert sim.objects == []    # undid the first ball
    press(page, "restart")
    assert [obj.name for obj in sim.objects] == [first.name]
    assert sim.placing is not None
    place(page, SOMEWHERE)
    assert len(sim.objects) == 2


def test_the_prompt_says_what_to_do_and_goes_once_it_is_placed(page, sim):
    choose(page, "ball")
    assert message(page) is None
    run_frames(page)
    assert message(page) == "Choose where to place the ball, or press Esc to cancel"
    place(page, SOMEWHERE)
    assert message(page) is None


def test_the_prompt_comes_back_after_another_message(page, sim):
    choose(page, "ball")
    run_frames(page)
    press(page, "undo_action")
    assert message(page) == "Nothing to undo"
    press(page, "message_expired")      # 10 seconds after a message appears
    assert message(page) == "Choose where to place the ball, or press Esc to cancel"
    press(page, "cancel_placing")
    run_frames(page)
    press(page, "message_expired")
    assert message(page) is None


# ---- The outline ---------------------------------------------------------------------------------------------------

def outline(sim):
    """The rectangle around the outline's pixels in the sky, or None."""
    area = pygame.Rect(0, 170, 1600, 470)
    colours = pygame.image.tostring(sim.window.subsurface(area), "RGB")     # 3 bytes a pixel, a row at a time
    found = [divmod(i, area.width) for i in range(len(colours) // 3) if colours[3 * i:3 * i + 3] == bytes(LIGHT.ink)]
    if not found:
        return None
    rows, columns = [row for row, _ in found], [column for _, column in found]
    return pygame.Rect(min(columns), min(rows) + area.top, max(columns) - min(columns) + 1, max(rows) - min(rows) + 1)


@pytest.mark.parametrize("kind, sizes, width, height", [("ball", {"radius": 1.5}, 150, 150),
                                                        ("block", {"width": 4, "height": 0.6}, 200, 30)])
def test_the_outline_follows_the_mouse_at_the_objects_size(page, sim, kind, sizes, width, height):
    choose(page, kind, **sizes)
    for position in [(600, 400), (1100, 350)]:
        move_mouse(page, *position)
        run_frames(page)
        shown = outline(sim)
        assert shown.center == pytest.approx(position, abs=1)
        assert shown.size == pytest.approx((width, height), abs=2)


def test_a_cannons_outline_is_where_it_will_be_drawn_whatever_the_mouses_height(page, sim):
    choose(page, "cannon")
    run_frames(page)
    shown = []
    for y in (200, 500):
        move_mouse(page, 800, y)
        run_frames(page)
        shown.append(outline(sim))
    assert shown[0] == shown[1]

    place(page, (800, 200))
    rect = sim.drawer.cannon_rect(sim.scene, sim.scene.models[0])
    drawn = pygame.mask.from_surface(pygame.image.load("Images/Simulator/Models/Cannon.png")).get_bounding_rects()
    cannon = drawn[0].unionall(drawn[1:]).move(rect.topleft)
    assert (shown[0].left, shown[0].top, shown[0].right) == pytest.approx((cannon.left, cannon.top, cannon.right), abs=2)


def test_there_is_no_outline_off_the_scene_over_a_button_or_once_cancelled(page, sim):
    cannon = sim.add_cannon(400)
    choose(page, "ball", radius=3)
    move_mouse(page, 1100, 400)
    run_frames(page)
    assert outline(sim)
    page.view.leaveEvent(QEvent(QEvent.Leave))
    run_frames(page)
    assert outline(sim) is None
    button = page.cannon_controls(cannon).aim_button    # a click there would press it
    move_mouse(page, *page.view.to_scene(button.mapTo(page.view, button.rect().center())))
    run_frames(page)
    assert outline(sim) is None
    move_mouse(page, 1100, 400)
    press(page, "cancel_placing")
    run_frames(page)
    assert outline(sim) is None
