"""The simulator forms take numbers in SI units, within limits, and show any problem in the form.

The forms for adding an object and for a cannon stay open after they are used, so they can be used again.

The forms are shown offscreen (QT_QPA_PLATFORM=offscreen, set in conftest.py) and driven by typing into their
boxes and clicking their buttons, so the code sees the same sender() as in the app.
"""
import pygame
import pytest
from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt5.QtGui import QKeyEvent, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from helpers import PIXELS_PER_METRE, ball_data


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class Recorder:
    """Stands in for a simulation method and records each call."""

    def __init__(self, result=None):
        self.calls, self.result = [], result

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.result


def type_into(box, text):
    """Replace a box's text by typing, as a user would. Keys the box doesn't accept are ignored, as in the app."""
    box.selectAll()
    QTest.keyClick(box, Qt.Key_Backspace)
    QTest.keyClicks(box, text)


# ---- Add-object form ------------------------------------------------------------------

@pytest.fixture
def add_form(qapp, sim, monkeypatch):
    """Return a function that opens the add-object form, with add_object recorded."""
    from SimulationTabs.object_tab import AddObjectWindow

    add = Recorder()
    monkeypatch.setattr(sim, "add_object", add)

    def open_form(obj="ball"):
        form = AddObjectWindow(obj, sim)
        form.show()
        form.add = add
        return form

    yield open_form


def test_add_ball_valid_input(add_form, sim):
    form = add_form("ball")
    type_into(form.mass_spinbox, "2")
    type_into(form.x_spinbox, "3")
    type_into(form.y_spinbox, "-1")
    form.done_button.click()

    assert form.isVisible()
    assert form.add.calls == []     # it waits for the user to click in the scene
    sim.place_at((400, 300))
    assert len(form.add.calls) == 1
    (data,), kwargs = form.add.calls[0]
    assert kwargs == {"resolved": True}
    assert data == {"object": "ball", "mass": 2.0, "elasticity": 0.5, "friction": 0.5, "position": (400, 300),
                    "radius": 1.0, "initial_velocity_x": 3.0, "initial_velocity_y": -1.0}


def test_add_block_valid_input(add_form, sim):
    form = add_form("block")
    type_into(form.width_spinbox, "2.5")
    type_into(form.height_spinbox, "0.4")
    type_into(form.elasticity_spinbox, "0.8")
    type_into(form.friction_spinbox, "1.2")
    form.done_button.click()
    sim.place_at((400, 300))

    assert form.isVisible()
    (data,), kwargs = form.add.calls[0]
    assert kwargs == {"resolved": True}
    assert data == {"object": "block", "mass": 50.0, "elasticity": 0.8, "friction": 1.2, "position": (400, 300),
                    "width": 2.5, "height": 0.4, "initial_velocity_x": 0.0, "initial_velocity_y": 0.0}


def test_add_ball_at_an_angle_uses_that_tabs_boxes(add_form, sim):
    form = add_form("ball")
    type_into(form.x_spinbox, "9")  # on the other tab, so not used
    form.tabWidget.setCurrentWidget(form.tab_2)
    type_into(form.velocity_spinbox, "5")
    type_into(form.angle_spinbox, "-30")
    form.done_button.click()
    sim.place_at((400, 300))

    (data,), kwargs = form.add.calls[0]
    assert kwargs == {"resolved": False}
    assert data["initial_velocity"] == 5.0 and data["velocity_angle"] == -30.0
    assert "initial_velocity_x" not in data


def test_added_objects_have_the_sizes_and_velocity_entered_in_si_units(qapp, sim):
    # the form passes metres and m/s with up positive, as the scene has them
    from SimulationTabs.object_tab import AddObjectWindow

    form = AddObjectWindow("ball", sim)
    form.show()
    type_into(form.radius_spinbox, "0.5")
    type_into(form.x_spinbox, "2")
    type_into(form.y_spinbox, "3")
    form.done_button.click()
    sim.place_at((400, 300))
    ball = sim.objects[-1]
    assert ball.radius == 0.5
    assert ball.velocity == pytest.approx((2, 3))  # moving up and to the right

    form = AddObjectWindow("block", sim)
    form.show()
    type_into(form.width_spinbox, "2")
    type_into(form.height_spinbox, "0.5")
    form.tabWidget.setCurrentWidget(form.tab_2)
    type_into(form.velocity_spinbox, "4")
    type_into(form.angle_spinbox, "90")
    form.done_button.click()
    sim.place_at((400, 300))
    block = sim.objects[-1]
    assert (block.width, block.height) == (2, 0.5)
    assert block.velocity == pytest.approx((0, 4))  # straight up


@pytest.mark.parametrize("obj, field, minimum, maximum", [
    ("ball", "mass", 0.001, 10000),
    ("ball", "elasticity", 0, 1),
    ("ball", "friction", 0, 5),
    ("ball", "radius", 0.1, 5),
    ("block", "width", 0.1, 30),
    ("block", "height", 0.1, 12),
    ("ball", "x", -50, 50),
    ("ball", "y", -50, 50),
    ("ball", "velocity", 0, 50),
    ("ball", "angle", -360, 360),
])
def test_add_object_limits(add_form, obj, field, minimum, maximum):
    form = add_form(obj)  # keep the form, or Qt deletes it and its boxes
    box = getattr(form, f"{field}_spinbox")
    assert (box.minimum(), box.maximum()) == (minimum, maximum)

    box.setValue(maximum + 1)
    assert box.value() == maximum
    box.setValue(minimum - 1)
    assert box.value() == minimum


def test_add_object_defaults(add_form):
    ball, block = add_form("ball"), add_form("block")
    assert (ball.mass_spinbox.value(), ball.elasticity_spinbox.value(), ball.friction_spinbox.value()) == (50, 0.5, 0.5)
    assert ball.radius_spinbox.value() == 1
    assert (block.width_spinbox.value(), block.height_spinbox.value()) == (1, 1)
    assert ball.mass_spinbox.text() == "50" and ball.elasticity_spinbox.text() == "0.5"  # no trailing zeros


@pytest.mark.parametrize("typed, left", [
    ("abc", ""), ("nan", ""), ("inf", ""), ("-inf", ""),  # letters, and a minus sign where the minimum is above 0
    ("1e5", "15"),
    ("50000", "5000"),  # a digit that would take it over 10000 kg
])
def test_only_numbers_within_the_limits_can_be_typed(add_form, typed, left):
    form = add_form("ball")
    type_into(form.mass_spinbox, typed)
    assert form.mass_spinbox.text() == left


@pytest.mark.parametrize("obj, field, typed, message", [
    ("ball", "mass", "0", "Mass must be a number between 0.001 and 10000 kg"),
    ("ball", "mass", "", "Mass must be a number between 0.001 and 10000 kg"),
    ("ball", "elasticity", "", "Elasticity must be a number between 0 and 1"),
    ("ball", "radius", "0.0", "Radius must be a number between 0.1 and 5 m"),
    ("block", "height", "0", "Height must be a number between 0.1 and 12 m"),
    ("ball", "y", "-", "Vertical velocity must be a number between -50 and 50 m/s"),
])
def test_add_object_unfinished_number_keeps_form_open(add_form, sim, obj, field, typed, message):
    form = add_form(obj)
    type_into(getattr(form, f"{field}_spinbox"), typed)
    form.done_button.click()

    assert form.isVisible()
    assert form.invalid_label.text() == message
    assert sim.placing is None  # the user is not asked to click in the scene
    assert form.add.calls == []


def test_add_object_message_clears_once_the_number_is_fixed(add_form, sim):
    form = add_form("ball")
    form.tabWidget.setCurrentWidget(form.tab_2)
    type_into(form.angle_spinbox, "-")
    form.done_button.click()
    assert form.isVisible()
    assert form.invalid_label.text() == "Angle must be a number between -360 and 360°"

    type_into(form.angle_spinbox, "45")
    form.done_button.click()
    assert form.invalid_label.text() == ""
    sim.place_at((400, 300))
    (data,), kwargs = form.add.calls[0]
    assert data["velocity_angle"] == 45.0


def test_unfinished_number_is_kept_when_the_box_loses_focus(add_form, qapp):
    # on Windows, clicking Done takes the focus first; Qt would then quietly put the last valid number back
    form = add_form("ball")
    QApplication.setActiveWindow(form)
    form.mass_spinbox.setFocus()
    type_into(form.mass_spinbox, "0")
    form.elasticity_spinbox.setFocus()  # the focus moves, as when Done takes it
    qapp.processEvents()
    assert not form.mass_spinbox.hasFocus()

    assert form.mass_spinbox.text() == "0"
    form.done_button.click()
    assert form.isVisible()
    assert form.invalid_label.text() == "Mass must be a number between 0.001 and 10000 kg"
    assert form.add.calls == []


def test_add_object_unexpected_error_is_shown_in_the_form(add_form, sim, monkeypatch):
    def fail(data, resolved):
        raise RuntimeError("physics engine refused")

    form = add_form("ball")
    monkeypatch.setattr(sim, "add_object", fail)
    form.done_button.click()
    sim.place_at((400, 300))

    assert form.isVisible()
    assert form.invalid_label.text() == "Could not add the ball: physics engine refused"


def test_the_same_object_can_be_placed_again_and_cancelling_keeps_its_values(add_form, sim):
    form = add_form("ball")
    type_into(form.mass_spinbox, "7")
    form.done_button.click()
    sim.cancel_placing()    # as Esc does
    assert form.isVisible() and form.mass_spinbox.text() == "7"

    for position in ((400, 300), (600, 300)):
        form.done_button.click()
        sim.place_at(position)
    assert [data["mass"] for (data,), _ in form.add.calls] == [7.0, 7.0]
    assert [data["position"] for (data,), _ in form.add.calls] == [(400, 300), (600, 300)]


def test_a_change_made_while_placing_applies_to_the_object_and_its_outline(add_form, sim):
    form = add_form("ball")
    form.done_button.click()
    sim.placing.announced = True    # the page has shown its message

    type_into(form.radius_spinbox, "2")
    scene, colour = pygame.Surface((1600, 900)), (255, 255, 255)
    sim.placing.draw_outline(scene, sim, (400, 300), colour)
    assert scene.get_at((400 + 2 * PIXELS_PER_METRE - 1, 300))[:3] == colour
    form.tabWidget.setCurrentWidget(form.tab_2)
    type_into(form.velocity_spinbox, "6")
    assert sim.placing.announced    # so the message isn't shown again for every key
    sim.place_at((400, 300))

    (data,), kwargs = form.add.calls[0]
    assert (data["radius"], data["initial_velocity"], kwargs) == (2.0, 6.0, {"resolved": False})
    type_into(form.radius_spinbox, "3")
    assert sim.placing is None      # nothing is waiting any more, so a change doesn't start placing again


def test_a_change_leaves_something_else_that_is_being_placed_alone(add_form, sim):
    from placement import Placement

    form = add_form("ball")
    form.done_button.click()
    cannon = Placement("cannon", lambda position: None)
    sim.start_placing(cannon)
    type_into(form.radius_spinbox, "2")
    assert sim.placing is cannon


def test_pressing_the_button_with_a_mistake_stops_the_placing(add_form, sim):
    form = add_form("ball")
    form.done_button.click()
    type_into(form.mass_spinbox, "0")
    form.done_button.click()
    assert form.invalid_label.text() == "Mass must be a number between 0.001 and 10000 kg"
    assert sim.placing is None


def test_enter_in_a_box_presses_the_forms_button_once(add_form, sim):
    form = add_form("block")
    presses = []
    form.done_button.clicked.connect(lambda: presses.append(1))
    QTest.keyClick(form.width_spinbox, Qt.Key_Return)
    assert presses == [1] and sim.placing is not None

    held = QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier, "\r", True)    # as repeated while it is held down
    QApplication.sendEvent(form.width_spinbox, held)
    assert presses == [1]


def test_enter_after_an_unfinished_number_says_what_is_wrong(add_form, sim):
    form = add_form("ball")
    type_into(form.mass_spinbox, "0")
    QTest.keyClick(form.mass_spinbox, Qt.Key_Return)
    assert form.mass_spinbox.text() == "0"
    assert form.invalid_label.text() == "Mass must be a number between 0.001 and 10000 kg"
    assert sim.placing is None


# ---- What can be added ----------------------------------------------------------------

@pytest.mark.parametrize("kind", ["ball", "block"])
def test_choosing_an_object_opens_its_form(qapp, sim, kind):
    from SimulationTabs.object_tab import AddObjectWindow, ObjectTab

    tab, opened = ObjectTab(sim), []
    tab.opened.connect(opened.append)
    getattr(tab, f"{kind}_button").click()
    form, = opened
    assert isinstance(form, AddObjectWindow)
    assert (form.panel_title, form.done_button.text()) == (f"Add {kind}", f"Place {kind}")


def test_choosing_a_cannon_places_it_with_a_click_and_the_panel_stays_open(qapp, sim):
    from SimulationTabs.object_tab import ObjectTab

    tab = ObjectTab(sim)
    tab.show()
    tab.cannon_button.click()
    assert tab.isVisible() and sim.scene.models == []
    sim.place_at((800, 300))
    assert len(sim.scene.models) == 1


# ---- Apply-force form -----------------------------------------------------------------

@pytest.fixture
def force_form(qapp, sim, monkeypatch):
    from SimulationTabs.scene_object_properties_tab import ForceInput

    sim.add_object(ball_data(), resolved=True)
    apply = Recorder()
    monkeypatch.setattr(sim, "apply_force_to_object", apply)
    form = ForceInput(sim, sim.objects[-1].name)
    form.show()
    form.apply = apply
    return form


def test_apply_force_horizontal_and_vertical(force_form):
    type_into(force_form.x_spinbox, "5")
    type_into(force_form.y_spinbox, "-2.5")
    force_form.done_button.click()

    assert not force_form.isVisible()
    (obj, data), kwargs = force_form.apply.calls[0]
    assert (data["force_x"], data["force_y"]) == (5.0, -2.5)
    assert kwargs == {"resolved": True}


def test_apply_force_at_an_angle_unfinished_then_valid(force_form):
    force_form.tabWidget.setCurrentWidget(force_form.tab_2)
    type_into(force_form.force_spinbox, "10")
    type_into(force_form.angle_spinbox, "")
    force_form.done_button.click()

    assert force_form.isVisible()
    assert force_form.invalid_label.text() == "Angle must be a number between -360 and 360°"
    assert force_form.apply.calls == []

    type_into(force_form.angle_spinbox, "45")
    force_form.done_button.click()

    assert not force_form.isVisible()
    assert force_form.invalid_label.text() == ""
    (obj, data), kwargs = force_form.apply.calls[0]
    assert data["force"] == 10.0 and data["angle"] == 45.0
    assert kwargs == {"resolved": False}


def test_apply_force_boxes_start_at_zero(force_form):
    type_into(force_form.x_spinbox, "5")
    force_form.done_button.click()

    (obj, data), kwargs = force_form.apply.calls[0]
    assert (data["force_x"], data["force_y"]) == (5.0, 0.0)


def test_apply_force_unfinished_number_keeps_form_open(force_form):
    type_into(force_form.x_spinbox, "-")
    force_form.done_button.click()

    assert force_form.isVisible()
    assert force_form.invalid_label.text() == "Horizontal force must be a number between -10000 and 10000 N"
    assert force_form.apply.calls == []


@pytest.mark.parametrize("field, minimum, maximum", [
    ("x", -10000, 10000), ("y", -10000, 10000), ("force", 0, 10000), ("angle", -360, 360),
])
def test_apply_force_limits(force_form, field, minimum, maximum):
    box = getattr(force_form, f"{field}_spinbox")
    assert (box.minimum(), box.maximum()) == (minimum, maximum)


def test_apply_force_error_keeps_form_open(force_form, sim, monkeypatch):
    def fail(obj, data, resolved):
        raise RuntimeError("object has gone")

    monkeypatch.setattr(sim, "apply_force_to_object", fail)
    force_form.done_button.click()

    assert force_form.isVisible()
    assert force_form.invalid_label.text() == "Could not apply the force: object has gone"


def test_applied_force_is_in_newtons_with_up_positive(qapp, sim):
    from SimulationTabs.scene_object_properties_tab import ForceInput

    sim.add_object(ball_data(), resolved=True)
    ball = sim.objects[-1]
    form = ForceInput(sim, ball.name)
    form.show()
    type_into(form.y_spinbox, "10")
    form.done_button.click()

    # newtons with up positive, as the scene has them
    assert ball.applied_force == (0, 10)


# ---- Projectile input form ------------------------------------------------------------

@pytest.fixture
def projectile_form(qapp, sim, monkeypatch):
    """Return a function that opens the projectile form for a cannon in the scene, with the cannon's aiming and
    the launch recorded."""
    from SimulationTabs.projectile_input_tab import ProjectileInput

    launch = Recorder()
    monkeypatch.setattr(sim, "launch_projectile", launch)
    aims = []
    real_aim = sim.scene.aim
    monkeypatch.setattr(sim.scene, "aim", lambda cannon, angle: (aims.append(angle), real_aim(cannon, angle)))

    def open_form(cannon_angle=0):
        cannon = sim.add_cannon(800)
        real_aim(cannon, cannon_angle)
        form = ProjectileInput(sim, cannon)
        form.show()
        form.cannon, form.launch, form.aims = cannon, launch, aims
        return form

    return open_form


def test_projectile_rotates_and_launches(projectile_form):
    form = projectile_form()
    type_into(form.angle_spinbox, "30")
    type_into(form.initial_velocity_spinbox, "12")
    form.fire_button.click()

    assert form.isVisible()
    assert form.invalid_label.text() == ""
    assert form.aims == [30.0]
    assert form.cannon.angle_degrees == 30
    assert form.launch.calls == [((form.cannon, 30.0, 12.0), {})]


def test_projectile_angle_starts_at_the_cannons_angle_and_is_not_redrawn_if_unchanged(projectile_form):
    form = projectile_form(cannon_angle=60)
    assert form.angle_spinbox.value() == 60

    type_into(form.initial_velocity_spinbox, "8")
    form.fire_button.click()

    assert form.aims == []  # it already points there
    assert form.launch.calls == [((form.cannon, 60, 8.0), {})]


def test_projectile_zero_velocity_only_rotates(projectile_form):
    form = projectile_form()
    type_into(form.angle_spinbox, "45")
    type_into(form.initial_velocity_spinbox, "0")
    form.fire_button.click()

    assert form.isVisible()
    assert form.aims == [45.0]
    assert form.launch.calls == []


def test_projectile_launches_at_10_m_s_by_default(projectile_form):
    form = projectile_form()
    type_into(form.angle_spinbox, "45")
    form.fire_button.click()

    assert form.isVisible()
    assert len(form.launch.calls) == 1
    (projectile, angle, speed), _ = form.launch.calls[0]
    assert (angle, speed) == (45.0, 10.0)


def test_projectile_unfinished_velocity_changes_nothing(projectile_form):
    form = projectile_form()
    type_into(form.angle_spinbox, "30")
    type_into(form.initial_velocity_spinbox, "")
    form.fire_button.click()

    assert form.isVisible()
    assert form.invalid_label.text() == "Initial velocity must be a number between 0 and 50 m/s"
    assert form.aims == [] and form.cannon.angle_degrees == 0  # the cannon is not half-updated
    assert form.launch.calls == []


@pytest.mark.parametrize("field, minimum, maximum", [("angle", 0, 90), ("initial_velocity", 0, 50)])
def test_projectile_limits(projectile_form, field, minimum, maximum):
    form = projectile_form()
    box = getattr(form, f"{field}_spinbox")
    assert (box.minimum(), box.maximum()) == (minimum, maximum)


def test_projectile_launch_error_keeps_form_open(projectile_form, sim, monkeypatch):
    def fail(cannon, angle, initial_velocity):
        raise RuntimeError("no projectile loaded")

    form = projectile_form()
    monkeypatch.setattr(sim, "launch_projectile", fail)
    type_into(form.initial_velocity_spinbox, "10")
    form.fire_button.click()

    assert form.isVisible()
    assert form.invalid_label.text() == "Could not launch the projectile: no projectile loaded"


def test_projectile_launches_in_metres_per_second_with_up_positive(qapp, sim):
    from SimulationTabs.projectile_input_tab import ProjectileInput

    cannon = sim.add_cannon(800)
    projectile = sim.scene.projectile_of(cannon)
    form = ProjectileInput(sim, cannon)
    form.show()
    type_into(form.angle_spinbox, "90")
    type_into(form.initial_velocity_spinbox, "12")
    form.fire_button.click()

    assert cannon.angle_degrees == 90
    assert projectile.velocity == pytest.approx((0, 12))  # straight up


def test_aim_only_turns_the_cannon_without_firing(projectile_form):
    form = projectile_form()
    type_into(form.angle_spinbox, "35")
    type_into(form.initial_velocity_spinbox, "")    # not used, so it doesn't matter
    form.aim_button.click()

    assert form.isVisible() and form.invalid_label.text() == ""
    assert form.cannon.angle_degrees == 35
    assert form.launch.calls == []


def test_aim_only_says_what_is_wrong_with_the_angle(projectile_form):
    form = projectile_form()
    type_into(form.angle_spinbox, "")
    form.aim_button.click()
    assert form.invalid_label.text() == "Angle must be a number between 0 and 90°"
    assert form.aims == []


def test_enter_fires_the_cannon_once_however_long_it_is_held(projectile_form):
    form = projectile_form()
    QTest.keyClick(form.initial_velocity_spinbox, Qt.Key_Return)
    held = QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier, "\r", True)
    QApplication.sendEvent(form.initial_velocity_spinbox, held)
    assert len(form.launch.calls) == 1


@pytest.mark.parametrize("button", ["fire_button", "aim_button"])
def test_a_cannon_that_has_left_the_scene_is_not_used(projectile_form, sim, button):
    sim.save_restart_point()    # as pressing play does, so that restart goes back to a scene without the cannon
    form = projectile_form()
    sim.restart()
    assert sim.scene.models == []

    type_into(form.angle_spinbox, "30")
    getattr(form, button).click()
    assert form.isVisible()
    assert form.invalid_label.text() == "Cannon 1 is no longer in the scene"
    assert form.aims == [] and form.launch.calls == []
