"""Choosing where a new object goes: the simulator keeps running while it waits for the click, an outline follows the
mouse, and Esc cancels.

Clicks and key presses are posted to pygame's event queue, so run() handles them as it handles the user's. The mouse's
position is set directly, as the tests have no real mouse.
"""
import pygame
import pytest
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication

from helpers import ball_data, in_metres

OUTLINE = (20, 25, 35)
SKY = (180, 206, 222)
SOMEWHERE = (600, 300)      # in the scene, clear of the simulator's buttons


@pytest.fixture
def mouse(monkeypatch):
    """Where the mouse is, in screen pixels, and whether it is over the simulator's window."""
    state = {"position": SOMEWHERE, "over_window": True}
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: state["position"])
    monkeypatch.setattr(pygame.mouse, "get_focused", lambda: state["over_window"])
    return state


@pytest.fixture
def page(sim, mouse, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    app = QApplication.instance() or QApplication([])  # noqa: F841  (the page is a Qt widget)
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


def click(position, button=1):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=position)


def middle_of(button):
    return button.pos[0] + button.width // 2, button.pos[1] + button.height // 2


ESCAPE = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0)
SPACE = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0)


def choose(page, kind, **sizes):
    """Open the objects tab and choose a ball or block, filling in its form, or a cannon."""
    page._SimulatorPage__show_object_tab()
    tab = page.objects_tab
    if kind == "cannon":
        tab.model1.click()
        return None
    {"ball": tab.object_button1, "block": tab.object_button2}[kind].click()
    form = tab.add_object_window
    for name, size in sizes.items():
        getattr(form, f"{name}_spinbox").setValue(size)
    form.done_button.click()
    return form


def message(page):
    return page.message_box.text if hasattr(page, "message_box") else None


# ---- Placing ---------------------------------------------------------------------------------------------------

def test_the_simulator_keeps_running_until_the_click(page, sim):
    falling = sim.add_object(ball_data(position=(1000, 200)), resolved=True)
    sim.resume = True
    choose(page, "ball")
    run_frames(page, 30)
    assert sim.simulated_time == pytest.approx(30 / sim.FPS)
    assert falling.position[1] < 14
    assert sim.objects == [falling]     # still waiting

    run_frames(page, events=[click(SOMEWHERE)])
    assert len(sim.objects) == 2


@pytest.mark.parametrize("kind", ["ball", "block"])
def test_a_click_places_the_object_there_and_undo_takes_it_away(page, sim, kind):
    choose(page, kind)
    run_frames(page, 2)
    run_frames(page, events=[click((700, 250))])
    (obj,) = sim.objects
    assert obj.kind.lower() == kind
    assert obj.position == pytest.approx(in_metres((700, 250)))
    run_frames(page, events=[click((900, 250))])    # only the first click places it
    assert sim.objects == [obj]

    assert sim.undo_action() == f"Undid: add {obj.name}"
    assert sim.objects == []


def test_a_cannon_is_placed_across_from_the_click_and_is_not_an_undo_step(page, sim):
    choose(page, "cannon")
    run_frames(page)
    assert sim.scene.models == []
    run_frames(page, events=[click((800, 200))])
    (cannon,) = sim.scene.models
    assert cannon.x == 16
    assert not sim.can_undo()


def test_only_a_left_click_places_it(page, sim):
    choose(page, "ball")
    run_frames(page)
    run_frames(page, events=[click(SOMEWHERE, button) for button in (2, 3, 4, 5)])  # middle, right and the wheel
    assert sim.objects == []
    run_frames(page, events=[click(SOMEWHERE)])
    assert len(sim.objects) == 1


def test_a_click_already_waiting_when_done_is_pressed_does_not_place_it(page, sim):
    page._SimulatorPage__show_object_tab()
    page.objects_tab.object_button1.click()
    # Done is pressed while the loop lets Qt handle its events, with a click in the scene still waiting to be handled
    QTimer.singleShot(0, page.objects_tab.add_object_window.done_button.click)
    run_frames(page, events=[click((300, 300))])
    assert sim.placing is not None
    assert sim.objects == []
    run_frames(page, events=[click(SOMEWHERE)])
    assert sim.objects[0].position == pytest.approx(in_metres(SOMEWHERE))


def test_choosing_something_else_replaces_the_one_waiting(page, sim):
    choose(page, "ball")
    run_frames(page)
    choose(page, "block")
    run_frames(page)
    assert message(page) == "Choose where to place the block, or press Esc to cancel"
    run_frames(page, events=[click(SOMEWHERE), click((900, 300))])
    assert [obj.kind for obj in sim.objects] == ["Block"]


def test_an_object_that_cannot_be_added_reopens_its_form(page, sim, monkeypatch):
    def fail(data, resolved):
        raise RuntimeError("physics engine refused")

    form = choose(page, "ball")
    run_frames(page)
    monkeypatch.setattr(sim, "add_object", fail)
    run_frames(page, events=[click(SOMEWHERE)])
    assert form.isVisible()
    assert form.invalid_label.text() == "Could not add the ball: physics engine refused"
    assert sim.placing is None


# ---- Cancelling, and using the simulator while placing ------------------------------------------------------------

@pytest.mark.parametrize("kind", ["ball", "block", "cannon"])
def test_escape_cancels(page, sim, kind):
    choose(page, kind)
    run_frames(page)
    run_frames(page, events=[ESCAPE])
    assert message(page) == f"Cancelled: the {kind} wasn't added"
    run_frames(page, events=[click(SOMEWHERE)])
    assert sim.objects == [] and sim.scene.models == []


def test_escape_does_nothing_when_nothing_is_being_placed(page, sim):
    before = message(page)
    run_frames(page, events=[ESCAPE])
    assert message(page) == before


def test_a_click_on_a_button_presses_it_and_places_nothing(page, sim):
    choose(page, "ball")
    run_frames(page)
    run_frames(page, events=[click(middle_of(page.pause_resume_button))])
    assert sim.resume
    assert sim.objects == []
    run_frames(page, events=[click(SOMEWHERE)])     # it was still waiting
    assert len(sim.objects) == 1


def test_the_placing_click_presses_nothing(page, sim, monkeypatch):
    pressed = []
    monkeypatch.setattr(type(page.undo_button), "clicked", lambda self, event: pressed.append(event.type))
    choose(page, "ball")
    run_frames(page)
    pressed.clear()
    run_frames(page, events=[click(SOMEWHERE)])
    assert pygame.MOUSEBUTTONDOWN not in pressed


def test_a_message_does_not_stop_a_click_placing_the_object_under_it(page, sim):
    choose(page, "ball")
    run_frames(page)
    run_frames(page, events=[click(middle_of(page.message_box))])
    assert len(sim.objects) == 1


def test_pause_undo_and_restart_leave_it_waiting(page, sim):
    first = sim.add_object(ball_data(position=(1000, 200)), resolved=True)
    choose(page, "ball")
    run_frames(page, events=[SPACE])
    run_frames(page, 3)
    run_frames(page, events=[SPACE])
    run_frames(page, events=[click(middle_of(page.undo_button))])
    assert sim.objects == []    # undid the first ball
    run_frames(page, events=[click(middle_of(page.restart_button))])
    assert [obj.name for obj in sim.objects] == [first.name]
    assert sim.placing is not None
    run_frames(page, events=[click(SOMEWHERE)])
    assert len(sim.objects) == 2


def test_the_simulator_can_be_closed_while_placing(page, sim):
    choose(page, "ball")
    run_frames(page)    # ends with the window's close button: it returned
    assert sim.objects == []


def test_the_prompt_says_what_to_do_and_goes_once_it_is_placed(page, sim):
    choose(page, "ball")
    assert message(page) == "Choose an object or model to add"
    run_frames(page)
    assert message(page) == "Choose where to place the ball, or press Esc to cancel"
    run_frames(page, events=[click(SOMEWHERE)])
    assert message(page) is None


def test_the_prompt_comes_back_after_another_message(page, sim):
    choose(page, "ball")
    run_frames(page)
    run_frames(page, events=[click(middle_of(page.undo_button))])
    assert message(page) == "Nothing to undo"
    timer = pygame.event.Event(pygame.USEREVENT)    # sent 10 seconds after a message appears
    run_frames(page, events=[timer])
    assert message(page) == "Choose where to place the ball, or press Esc to cancel"
    run_frames(page, events=[ESCAPE])
    run_frames(page, events=[timer])
    assert message(page) is None


# ---- The outline ---------------------------------------------------------------------------------------------------

def outline(sim):
    """The rectangle around the outline's pixels in the sky, below the simulator's top row of buttons, or None."""
    area = pygame.Rect(0, 170, 1600, 470)
    colours = pygame.image.tostring(sim.window.subsurface(area), "RGB")     # 3 bytes a pixel, a row at a time
    found = [divmod(i, area.width) for i in range(len(colours) // 3) if colours[3 * i:3 * i + 3] == bytes(OUTLINE)]
    if not found:
        return None
    rows, columns = [row for row, _ in found], [column for _, column in found]
    return pygame.Rect(min(columns), min(rows) + area.top, max(columns) - min(columns) + 1, max(rows) - min(rows) + 1)


@pytest.mark.parametrize("kind, sizes, width, height", [("ball", {"radius": 1.5}, 150, 150),
                                                        ("block", {"width": 4, "height": 0.6}, 200, 30)])
def test_the_outline_follows_the_mouse_at_the_objects_size(page, sim, mouse, kind, sizes, width, height):
    choose(page, kind, **sizes)
    for position in [(600, 400), (1100, 350)]:
        mouse["position"] = position
        run_frames(page)
        shown = outline(sim)
        assert shown.center == pytest.approx(position, abs=1)
        assert shown.size == pytest.approx((width, height), abs=2)


def test_a_cannons_outline_is_where_it_will_be_drawn_whatever_the_mouses_height(page, sim, mouse):
    choose(page, "cannon")
    shown = []
    for y in (200, 500):
        mouse["position"] = (800, y)
        run_frames(page)
        shown.append(outline(sim))
    assert shown[0] == shown[1]

    run_frames(page, events=[click((800, 200))])
    rect = sim.drawer.cannon_rect(sim.scene, sim.scene.models[0])
    drawn = pygame.mask.from_surface(pygame.image.load("Images/Simulator/Models/Cannon.png")).get_bounding_rects()
    cannon = drawn[0].unionall(drawn[1:]).move(rect.topleft)
    assert (shown[0].left, shown[0].top, shown[0].right) == pytest.approx((cannon.left, cannon.top, cannon.right), abs=2)


def test_there_is_no_outline_off_the_window_over_a_button_or_once_placed(page, sim, mouse):
    choose(page, "ball", radius=3)
    run_frames(page)
    assert outline(sim)
    mouse["over_window"] = False
    run_frames(page)
    assert outline(sim) is None
    mouse.update(over_window=True, position=middle_of(page.undo_button))    # a click there would press it
    run_frames(page)
    assert outline(sim) is None
    mouse["position"] = SOMEWHERE
    run_frames(page, events=[ESCAPE])
    assert outline(sim) is None
