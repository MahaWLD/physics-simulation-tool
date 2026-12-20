"""Invalid input in the simulator forms must be shown in the form, which stays open.

The forms are shown offscreen (QT_QPA_PLATFORM=offscreen, set in conftest.py) and driven
by clicking their buttons, so the code sees the same sender() as in the app.
"""
import pytest
from PyQt5.QtWidgets import QApplication

from helpers import ball_data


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


# ---- Add-object form ------------------------------------------------------------------

@pytest.fixture
def add_form(qapp, sim, monkeypatch):
    """Return a function that opens the add-object form, with the scene click and add_object recorded."""
    from SimulationTabs.object_tab import AddObjectWindow

    mouse = Recorder(result=(400, 300))
    add = Recorder()
    monkeypatch.setattr(sim, "get_mouse_position", mouse)  # the real one waits for a click in the scene
    monkeypatch.setattr(sim, "add_object", add)

    def open_form(obj="ball"):
        form = AddObjectWindow(obj, sim)
        form.show()
        form.mouse, form.add = mouse, add
        return form

    yield open_form


@pytest.mark.parametrize("field, value, message", [
    ("mass", "abc", "Mass must be a number"),
    ("mass", "", "Mass must be a number"),
    ("mass", "0", "Mass must be greater than 0"),
    ("elasticity", "1.5", "Elasticity must be between 0 and 1"),
    ("friction", "-1", "Friction must be greater than or equal to 0"),
    ("radius", "0", "Radius must be greater than 0"),
    ("x", "fast", "Horizontal velocity must be a number"),
    ("y", "up", "Vertical velocity must be a number"),
    ("mass", "nan", "Mass must be a number"),     # float() accepts these, so they need their own check
    ("mass", "inf", "Mass must be a number"),
    ("y", "-inf", "Vertical velocity must be a number"),
])
def test_add_ball_invalid_input_keeps_form_open(add_form, field, value, message):
    form = add_form("ball")
    getattr(form, f"{field}_text_edit").setPlainText(value)
    form.done_button.click()

    assert form.isVisible()
    assert message in form.invalid_label.text()
    assert form.mouse.calls == []  # the user is not asked to click in the scene
    assert form.add.calls == []


def test_add_ball_valid_input(add_form):
    form = add_form("ball")
    form.mass_text_edit.setPlainText("2")
    form.x_text_edit.setPlainText("3")
    form.y_text_edit.setPlainText("-1")
    form.done_button.click()

    assert not form.isVisible()
    assert len(form.mouse.calls) == 1
    assert len(form.add.calls) == 1
    (data,), kwargs = form.add.calls[0]
    assert kwargs == {"resolved": True}
    assert data == {"object": "ball", "mass": 2.0, "elasticity": 0.5, "friction": 0.5, "position": (400, 300),
                    "radius": 1.0, "initial_velocity_x": 3.0, "initial_velocity_y": -1.0}


def test_add_ball_at_an_angle_checks_that_tabs_fields(add_form):
    form = add_form("ball")
    form.x_text_edit.setPlainText("ignored on this tab")
    form.angle_text_edit.setPlainText("steep")
    form.done_button_2.click()

    assert form.isVisible()
    assert "Angle must be a number" in form.invalid_label.text()
    assert form.mouse.calls == [] and form.add.calls == []

    form.angle_text_edit.setPlainText("30")
    form.velocity_text_edit.setPlainText("5")
    form.done_button_2.click()

    assert not form.isVisible()
    assert form.invalid_label.text() == ""  # cleared once the input is valid
    (data,), kwargs = form.add.calls[0]
    assert kwargs == {"resolved": False}
    assert data["initial_velocity"] == 5.0 and data["velocity_angle"] == 30.0
    assert "initial_velocity_x" not in data


@pytest.mark.parametrize("field, message", [("width", "Width"), ("height", "Height")])
def test_add_block_invalid_size(add_form, field, message):
    form = add_form("block")
    getattr(form, f"{field}_text_edit").setPlainText("-2")
    form.done_button.click()

    assert form.isVisible()
    assert f"{message} must be greater than 0" in form.invalid_label.text()
    assert form.mouse.calls == [] and form.add.calls == []


def test_add_object_unexpected_error_reopens_form(add_form, sim, monkeypatch):
    def fail(data, resolved):
        raise RuntimeError("physics engine refused")

    form = add_form("ball")
    monkeypatch.setattr(sim, "add_object", fail)
    form.done_button.click()

    assert form.isVisible()
    assert "physics engine refused" in form.invalid_label.text()


# ---- Apply-force form -----------------------------------------------------------------

@pytest.fixture
def force_form(qapp, sim, monkeypatch):
    from SimulationTabs.scene_object_properties_tab import ForceInput

    sim.add_object(ball_data(), resolved=True)
    apply = Recorder()
    monkeypatch.setattr(sim, "apply_force_to_object", apply)
    form = ForceInput(sim, sim.objects[-1])
    form.show()
    form.apply = apply
    return form


def test_apply_force_invalid_input_keeps_form_open(force_form):
    force_form.x_text_edit.setPlainText("lots")
    force_form.done_button.click()

    assert force_form.isVisible()
    assert "Horizontal force must be a number" in force_form.invalid_label.text()
    assert force_form.apply.calls == []


def test_apply_force_at_an_angle_invalid_then_valid(force_form):
    force_form.force_text_edit.setPlainText("10")
    force_form.angle_text_edit.setPlainText("north")
    force_form.done_button_2.click()

    assert force_form.isVisible()
    assert "Angle must be a number" in force_form.invalid_label.text()
    assert force_form.apply.calls == []

    force_form.angle_text_edit.setPlainText("45")
    force_form.done_button_2.click()

    assert not force_form.isVisible()
    assert force_form.invalid_label.text() == ""
    (obj, data), kwargs = force_form.apply.calls[0]
    assert data["force"] == 10.0 and data["angle"] == 45.0
    assert kwargs == {"resolved": False}


def test_apply_force_empty_boxes_count_as_zero(force_form):
    force_form.x_text_edit.setPlainText("5")
    force_form.done_button.click()

    assert not force_form.isVisible()
    (obj, data), kwargs = force_form.apply.calls[0]
    assert (data["force_x"], data["force_y"]) == (5.0, 0.0)
    assert kwargs == {"resolved": True}


# ---- Projectile input form ------------------------------------------------------------

class FakeCannon:
    def __init__(self):
        self.angle, self.rotations = 0, []

    def rotate_cannon(self, angle):
        self.rotations.append(angle)
        self.angle = angle


@pytest.fixture
def projectile_form(qapp, sim, monkeypatch):
    from SimulationTabs.projectile_input_tab import ProjectileInput

    launch = Recorder()
    monkeypatch.setattr(sim, "launch_projectile", launch)
    cannon = FakeCannon()
    form = ProjectileInput(sim, cannon, projectile="projectile")
    form.show()
    form.cannon, form.launch = cannon, launch
    return form


def test_projectile_invalid_velocity_changes_nothing(projectile_form):
    projectile_form.angle_text_edit.setPlainText("30")
    projectile_form.initial_velocity_text_edit.setPlainText("quick")
    projectile_form.confirm_button_box.accepted.emit()

    assert projectile_form.isVisible()
    assert "Initial velocity must be a number" in projectile_form.invalid_label.text()
    assert projectile_form.cannon.rotations == []  # the cannon is not half-updated
    assert projectile_form.launch.calls == []


def test_projectile_valid_input(projectile_form):
    projectile_form.angle_text_edit.setPlainText("wide")
    projectile_form.confirm_button_box.accepted.emit()
    assert "Angle must be a number" in projectile_form.invalid_label.text()

    projectile_form.angle_text_edit.setPlainText("30")
    projectile_form.initial_velocity_text_edit.setPlainText("12")
    projectile_form.confirm_button_box.accepted.emit()

    assert not projectile_form.isVisible()
    assert projectile_form.invalid_label.text() == ""
    assert projectile_form.cannon.rotations == [30.0]
    assert projectile_form.launch.calls == [(("projectile", 30.0, 12.0), {})]


def test_apply_force_rejects_nan(force_form):
    force_form.x_text_edit.setPlainText("nan")
    force_form.done_button.click()

    assert force_form.isVisible()
    assert "Horizontal force must be a number" in force_form.invalid_label.text()
    assert force_form.apply.calls == []


def test_projectile_rejects_infinite_velocity(projectile_form):
    projectile_form.angle_text_edit.setPlainText("30")
    projectile_form.initial_velocity_text_edit.setPlainText("inf")
    projectile_form.confirm_button_box.accepted.emit()

    assert projectile_form.isVisible()
    assert "Initial velocity must be a number" in projectile_form.invalid_label.text()
    assert projectile_form.launch.calls == []
