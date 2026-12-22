"""The scene/object properties panel.

The object list keeps up with the scene by itself, a few times a second, without resetting the selection
or what the user is typing. Between refreshes the list can still show an object that has just gone; the
buttons must not act on it (that crashed the app), they refresh the list and say so instead.
One click on a vector checkbox must change the setting exactly once.
The property boxes show units, keep values within sensible limits, and every label and value fits.
The gravity box shows the gravity the scene is using, with its planet highlighted, whenever the panel is
opened or shown again; opening or showing the panel never changes the scene or applies edits.
"""
import sys
import time

import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QLabel, QPushButton,
                             QWidget)

from helpers import ball_data


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def panel(app, sim):
    from SimulationTabs.scene_object_properties_tab import SceneObjectProperties

    sim.add_object(ball_data(position=(300, 300)), resolved=True)
    sim.add_object(ball_data(position=(600, 300)), resolved=True)
    widget = SceneObjectProperties(sim)
    widget.show()
    app.processEvents()
    yield widget
    widget.close()


def select(panel, name):
    combo = panel.object_selected_combobox
    combo.setCurrentIndex(combo.findText(name))


def names_in_list(panel):
    combo = panel.object_selected_combobox
    return [combo.itemText(i) for i in range(combo.count())]


def wait_until(condition, timeout=1.0):
    """Let Qt run (and the panel's timer fire) until the condition holds or the time runs out."""
    deadline = time.monotonic() + timeout
    while not condition() and time.monotonic() < deadline:
        QTest.qWait(20)
    return condition()


@pytest.fixture
def slot_errors(monkeypatch):
    """Collect exceptions raised inside Qt slots. Without this, PyQt aborts the whole process."""
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, error, trace: errors.append(error))
    return errors


# ---- Vector checkboxes ----------------------------------------------------------------------

@pytest.mark.parametrize("switches", [3, 4])  # the old code ran the action once per refresh: an even total cancelled out
def test_one_click_changes_the_setting_once(panel, sim, switches):
    first, second = sim.objects
    for i in range(switches):  # switching objects refreshes the panel each time
        select(panel, second.name if i % 2 == 0 else first.name)
    selected = second if switches % 2 == 1 else first

    before = selected.show_velocity_vectors
    panel.velocity_vectors_checkbox.click()
    after_one_click = selected.show_velocity_vectors
    panel.velocity_vectors_checkbox.click()
    after_two_clicks = selected.show_velocity_vectors

    assert (after_one_click, after_two_clicks) == (not before, before)
    assert panel.velocity_vectors_checkbox.isChecked() == selected.show_velocity_vectors


def test_checkboxes_show_each_objects_own_setting(panel, sim):
    first, second = sim.objects
    first.show_velocity_vectors, second.show_velocity_vectors = True, False
    first.show_force_vectors, second.show_force_vectors = False, True

    select(panel, second.name)
    assert not panel.velocity_vectors_checkbox.isChecked()
    assert panel.force_vectors_checkbox.isChecked()

    select(panel, first.name)
    assert panel.velocity_vectors_checkbox.isChecked()
    assert not panel.force_vectors_checkbox.isChecked()


def test_showing_an_object_does_not_change_its_settings(panel, sim):
    first, second = sim.objects
    first.show_velocity_vectors, second.show_velocity_vectors = True, False
    for name in [second.name, first.name, second.name]:
        select(panel, name)
    assert (first.show_velocity_vectors, second.show_velocity_vectors) == (True, False)


# ---- Objects that have gone -----------------------------------------------------------------

@pytest.mark.parametrize("press", [
    lambda p: p.delete_object_button.click(),
    lambda p: p.apply_force_button.click(),
    lambda p: p.remove_all_forces_button.click(),
    lambda p: p.velocity_vectors_checkbox.click(),
    lambda p: p.force_vectors_checkbox.click(),
    lambda p: p.confirm_edits_button.click(),
], ids=["delete", "apply force", "remove forces", "velocity checkbox", "force checkbox", "confirm edits"])
def test_buttons_ignore_an_object_that_has_gone(panel, sim, press):
    gone, kept = sim.objects
    select(panel, gone.name)
    sim.scene.remove(gone)  # e.g. it left the screen; the panel isn't told

    press(panel)  # used to crash the app

    assert sim.objects == [kept]
    assert gone.name not in names_in_list(panel)
    assert panel.status_label.text() == f"{gone.name} is no longer in the scene"
    assert not hasattr(panel, "apply_force_window") or not panel.apply_force_window.isVisible()


def test_message_clears_when_another_object_is_chosen(panel, sim):
    gone, kept = sim.objects
    select(panel, gone.name)
    sim.scene.remove(gone)
    panel.delete_object_button.click()

    select(panel, "Platform")
    select(panel, kept.name)
    assert panel.status_label.text() == ""


def test_deleting_takes_the_object_out_of_the_list(panel, sim):
    first, second = sim.objects
    select(panel, first.name)
    panel.delete_object_button.click()

    assert sim.objects == [second]
    assert first.name not in names_in_list(panel)
    assert panel.status_label.text() == ""


def test_buttons_still_work_on_an_object_in_the_scene(panel, sim):
    first, _ = sim.objects
    sim.scene.apply_force(first, (2, -1))
    select(panel, first.name)

    panel.remove_all_forces_button.click()
    panel.apply_force_button.click()

    assert first.applied_force == (0, 0)
    assert panel.apply_force_window.isVisible()
    panel.apply_force_window.close()


# ---- The list keeps up with the scene -------------------------------------------------------

def test_added_objects_appear_by_themselves(panel, sim):
    sim.add_object(ball_data(position=(900, 300)), resolved=True)
    added = sim.objects[-1]
    assert wait_until(lambda: added.name in names_in_list(panel))


def test_a_cannon_and_its_projectile_appear_by_themselves(panel, sim):
    cannon = sim.add_cannon(800)
    projectile = sim.scene.projectile_of(cannon)
    assert wait_until(lambda: {cannon.name, projectile.name} <= set(names_in_list(panel)))


@pytest.mark.parametrize("remove", [
    lambda sim, obj: sim.delete_object(obj),
    lambda sim, obj: sim.undo_action(),  # undoes adding the last object
    lambda sim, obj: sim.scene.remove(obj),  # what happens when it leaves the screen
], ids=["deleted", "undone", "left the screen"])
def test_removed_objects_disappear_by_themselves(panel, sim, remove):
    kept, gone = sim.objects
    select(panel, kept.name)
    remove(sim, gone)
    assert sim.objects == [kept]

    assert wait_until(lambda: gone.name not in names_in_list(panel))
    assert panel.object_selected_combobox.currentText() == kept.name
    assert panel.status_label.text() == ""


def test_when_the_selected_object_goes_the_panel_says_so(panel, sim):
    gone, kept = sim.objects
    sim.scene.set_properties(kept, mass=4.0)
    select(panel, gone.name)
    sim.scene.remove(gone)

    assert wait_until(lambda: gone.name not in names_in_list(panel))
    assert panel.status_label.text() == f"{gone.name} is no longer in the scene"
    assert panel.object_selected_combobox.currentText() == kept.name  # the first in the list
    assert panel.mass_spinbox.value() == 4.0  # and its properties are shown


def test_refreshing_keeps_the_selection_and_what_the_user_is_typing(panel, sim):
    _, second = sim.objects
    select(panel, second.name)
    box = panel.mass_spinbox
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, "7.5")  # typed but not confirmed

    sim.add_object(ball_data(position=(900, 300)), resolved=True)
    assert wait_until(lambda: sim.objects[-1].name in names_in_list(panel))

    assert panel.object_selected_combobox.currentText() == second.name
    assert box.text() == "7.5 kg"
    assert second.mass == 2.0  # not applied until confirmed


def test_the_list_stops_refreshing_once_the_panel_is_closed(panel, sim):
    panel.close()
    sim.add_object(ball_data(position=(900, 300)), resolved=True)
    added = sim.objects[-1]
    QTest.qWait(400)  # longer than the time between checks
    assert added.name not in names_in_list(panel)

    panel.show()  # e.g. restored after being minimised: it catches up straight away
    assert added.name in names_in_list(panel)


def test_the_list_waits_while_the_user_is_choosing_from_it(panel, sim):
    combo = panel.object_selected_combobox
    combo.showPopup()
    sim.add_object(ball_data(position=(900, 300)), resolved=True)
    added = sim.objects[-1]
    QTest.qWait(400)
    assert added.name not in names_in_list(panel)  # the items don't move under the pointer

    combo.hidePopup()
    assert wait_until(lambda: added.name in names_in_list(panel))


def test_there_is_no_update_list_button(panel):
    assert "Update list" not in [button.text() for button in panel.findChildren(QPushButton)]


# ---- Units and limits -----------------------------------------------------------------------

def test_values_show_their_units(panel, sim):
    select(panel, sim.objects[0].name)
    assert panel.mass_spinbox.text().endswith(" kg")
    assert panel.gravitational_acceleration_spinbox.text().endswith(" m/s²")
    for ratio in (panel.elasticity_spinbox, panel.friction_spinbox):  # ratios have no unit
        assert ratio.text().replace(".", "").isdigit()


@pytest.mark.parametrize("box, entered, kept_to", [
    ("mass_spinbox", 0, 0.001),  # the physics needs a mass above 0
    ("mass_spinbox", -3, 0.001),
    ("elasticity_spinbox", 1.5, 1),  # above 1 an object would gain energy on every bounce
    ("elasticity_spinbox", -0.5, 0),
    ("friction_spinbox", -0.5, 0),
    ("gravitational_acceleration_spinbox", -9.8, 0),
    ("gravitational_acceleration_spinbox", 250, 100),
])
def test_boxes_keep_values_within_limits(panel, box, entered, kept_to):
    spinbox = getattr(panel, box)
    spinbox.setValue(entered)
    assert spinbox.value() == pytest.approx(kept_to)


@pytest.mark.parametrize("mass", [0.057, 1500])  # a tennis ball, a car
def test_everyday_masses_are_shown_exactly(panel, sim, mass):
    first, second = sim.objects
    sim.scene.set_properties(first, mass=mass)
    select(panel, second.name)
    select(panel, first.name)
    assert panel.mass_spinbox.value() == pytest.approx(mass)


# ---- Editing properties ---------------------------------------------------------------------

def test_confirm_edits_applies_the_new_values(panel, sim):
    first, _ = sim.objects
    select(panel, first.name)
    panel.mass_spinbox.setValue(3.5)
    panel.elasticity_spinbox.setValue(0.8)
    panel.friction_spinbox.setValue(0.2)
    panel.confirm_edits_button.click()

    assert (first.mass, first.elasticity, first.friction) == pytest.approx((3.5, 0.8, 0.2))


def show_object_with_unusual_values(panel, sim):
    """An object whose values a box can't show exactly: above the mass limit, and with three decimal places."""
    first, second = sim.objects
    sim.scene.set_properties(first, mass=20000, friction=0.555)
    select(panel, second.name)
    select(panel, first.name)
    return first


def test_confirm_edits_leaves_values_the_user_did_not_change(panel, sim):
    obj = show_object_with_unusual_values(panel, sim)
    panel.elasticity_spinbox.setValue(0.9)
    panel.confirm_edits_button.click()

    assert obj.elasticity == pytest.approx(0.9)
    assert (obj.mass, obj.friction) == (20000, 0.555)  # not kept to the limit, not rounded


def test_choosing_a_planet_leaves_the_selected_object_alone(panel, sim):
    obj = show_object_with_unusual_values(panel, sim)
    panel.moon_gravitational_acceleration_button.click()

    assert sim.scene.gravity == pytest.approx(sim.get_gravitational_acceleration("Moon"))
    assert (obj.mass, obj.friction) == (20000, 0.555)


def test_a_platform_has_no_mass_but_its_surface_can_be_edited(panel, sim):
    platform = sim.scene.find("Platform")
    select(panel, "Platform")
    assert not panel.mass_spinbox.isEnabled()
    assert panel.elasticity_spinbox.isEnabled() and panel.friction_spinbox.isEnabled()
    assert panel.friction_spinbox.value() == pytest.approx(platform.friction)

    panel.friction_spinbox.setValue(0.9)
    panel.confirm_edits_button.click()
    assert platform.friction == pytest.approx(0.9)


def test_a_cannon_has_no_properties_to_edit(panel, sim, slot_errors):
    cannon = sim.add_cannon(800)
    assert wait_until(lambda: cannon.name in names_in_list(panel))
    select(panel, cannon.name)
    assert not any(box.isEnabled() for box in (panel.mass_spinbox, panel.elasticity_spinbox, panel.friction_spinbox))

    panel.confirm_edits_button.click()  # these used to crash the app
    panel.moon_gravitational_acceleration_button.click()

    assert slot_errors == []
    assert sim.scene.gravity == pytest.approx(sim.get_gravitational_acceleration("Moon"))


# ---- Layout ---------------------------------------------------------------------------------

def show_longest_values(panel, sim, selected):
    sim.scene.set_properties(sim.objects[0], mass=10000)  # the largest mass the box allows
    select(panel, sim.objects[1].name)
    select(panel, sim.objects[0].name if selected == "a ball" else "Platform")
    panel.gravitational_acceleration_spinbox.setValue(100)
    panel.status_label.setText("Projectile 100 is no longer in the scene")


def is_fully_visible(widget):
    if isinstance(widget, QLabel) and widget.wordWrap():
        return widget.heightForWidth(widget.width()) <= widget.height()
    if isinstance(widget, (QLabel, QCheckBox, QAbstractSpinBox)):
        # a spin box's size hint allows for its longest value, suffix and arrows
        return widget.sizeHint().width() <= widget.width() and widget.fontMetrics().height() <= widget.height()
    if isinstance(widget, QPushButton):
        return widget.fontMetrics().horizontalAdvance(widget.text()) + 8 <= widget.width()
    if isinstance(widget, QComboBox):  # room for a long name and the arrow
        return widget.fontMetrics().horizontalAdvance("Projectile 100") + 30 <= widget.width()
    return True


@pytest.mark.parametrize("selected", ["a ball", "Platform"])
def test_every_label_and_value_is_fully_visible(app, panel, sim, selected):
    show_longest_values(panel, sim, selected)
    app.processEvents()

    hidden = [describe(w) for w in panel.findChildren(QWidget) if w.isVisibleTo(panel) and not is_fully_visible(w)]
    assert hidden == []


def describe(widget):
    text = widget.currentText() if isinstance(widget, QComboBox) else getattr(widget, "text", lambda: "")()
    return f"{type(widget).__name__} {text!r}"


def test_nothing_overlaps_or_sticks_out(panel):
    def overlaps(widgets):
        return [(describe(a), describe(b))
                for i, a in enumerate(widgets) for b in widgets[i + 1:] if a.geometry().intersects(b.geometry())]

    groups = [panel.groupBox, panel.groupBox_2]
    assert overlaps(groups) == []
    assert all(panel.rect().contains(group.geometry()) for group in groups)
    for group in groups:
        children = [child for child in group.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)
                    if child.isVisibleTo(panel)]
        assert overlaps(children) == []
        assert [describe(child) for child in children if not group.rect().contains(child.geometry())] == []


# ---- Scene gravity --------------------------------------------------------------------------

@pytest.fixture
def open_panel(app, sim):
    """Open a new panel, as the simulator page does each time its button is pressed."""
    from SimulationTabs.scene_object_properties_tab import SceneObjectProperties
    opened = []

    def open_new():
        widget = SceneObjectProperties(sim)
        widget.show()
        app.processEvents()
        opened.append(widget)
        return widget

    yield open_new
    for widget in opened:
        widget.close()


def highlighted_planets(panel):
    buttons = [panel.earth_gravitational_acceleration_button, panel.moon_gravitational_acceleration_button,
               panel.mars_gravitational_acceleration_button, panel.jupiter_gravitational_acceleration_button]
    return [button.text() for button in buttons if "rgb(96, 220, 137)" in button.styleSheet()]


def shown_gravity(panel):
    return panel.gravitational_acceleration_spinbox.value()


def test_the_scene_reports_its_gravity_in_metres_per_second_squared(sim):
    assert sim.get_current_gravitational_acceleration() == pytest.approx(9.8)  # Earth's, to start with
    sim.edit_gravitational_acceleration(1.6)
    assert sim.scene.gravity == pytest.approx(1.6)  # the scene's, positive downwards
    assert sim.get_current_gravitational_acceleration() == pytest.approx(1.6)


@pytest.mark.parametrize("planet", ["Earth", "Moon", "Mars", "Jupiter"])
def test_the_panel_opens_showing_the_scenes_gravity(open_panel, sim, planet):
    sim.edit_gravitational_acceleration(sim.get_gravitational_acceleration(planet))
    panel = open_panel()
    assert shown_gravity(panel) == pytest.approx(sim.get_gravitational_acceleration(planet))
    assert highlighted_planets(panel) == [planet]


def test_a_planet_chosen_is_still_shown_when_the_panel_is_opened_again(open_panel, panel, sim):
    panel.moon_gravitational_acceleration_button.click()
    assert highlighted_planets(panel) == ["Moon"]
    panel.close()

    reopened = open_panel()
    assert shown_gravity(reopened) == pytest.approx(1.6)  # used to say Earth's 9.8
    assert highlighted_planets(reopened) == ["Moon"]
    assert sim.get_current_gravitational_acceleration() == pytest.approx(1.6)  # objects still fall with it


def test_the_panel_catches_up_when_shown_again(panel, sim):
    panel.close()
    sim.edit_gravitational_acceleration(sim.get_gravitational_acceleration("Mars"))
    panel.show()  # e.g. restored after being minimised
    assert shown_gravity(panel) == pytest.approx(3.7)
    assert highlighted_planets(panel) == ["Mars"]


def test_a_gravity_of_the_users_own_highlights_no_planet(open_panel, sim):
    sim.edit_gravitational_acceleration(5.0)
    panel = open_panel()
    assert shown_gravity(panel) == pytest.approx(5.0)
    assert highlighted_planets(panel) == []


def test_typing_a_gravity_highlights_the_matching_planet_or_none(panel, sim):
    box = panel.gravitational_acceleration_spinbox
    for typed, planets in [("5", []), ("1.6", ["Moon"])]:
        box.setFocus()
        box.selectAll()
        QTest.keyClicks(box, typed)
        assert sim.get_current_gravitational_acceleration() == pytest.approx(float(typed))  # applied as typed
        assert highlighted_planets(panel) == planets


def test_opening_or_showing_the_panel_changes_nothing(panel, sim, monkeypatch):
    first, _ = sim.objects
    select(panel, first.name)
    box = panel.mass_spinbox
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, "7.5")  # typed but not confirmed
    panel.close()

    sim.edit_gravitational_acceleration(sim.get_gravitational_acceleration("Moon"))  # changed while closed
    gravity_edits = []
    monkeypatch.setattr(sim, "edit_gravitational_acceleration", gravity_edits.append)
    panel.show()

    assert shown_gravity(panel) == pytest.approx(1.6)
    assert gravity_edits == []
    assert sim.get_current_gravitational_acceleration() == pytest.approx(1.6)
    assert first.mass == 2.0  # the typed mass isn't applied either


@pytest.mark.parametrize("gravity", [150, -9.8, 9.876], ids=["above the limit", "upwards", "three decimal places"])
def test_confirm_edits_keeps_a_gravity_the_box_cannot_show(open_panel, sim, gravity):
    sim.add_object(ball_data(position=(300, 300)), resolved=True)
    sim.edit_gravitational_acceleration(gravity)
    panel = open_panel()
    obj = sim.objects[0]
    select(panel, obj.name)

    panel.mass_spinbox.setValue(3.5)
    panel.confirm_edits_button.click()

    assert obj.mass == pytest.approx(3.5)
    assert sim.get_current_gravitational_acceleration() == pytest.approx(gravity)  # not kept to the box's limits


# ---- What the panel does can be undone ------------------------------------------------------

def test_deleting_from_the_panel_can_be_undone(panel, sim):
    first, second = sim.objects
    select(panel, first.name)
    panel.delete_object_button.click()

    assert sim.undo_action() == f"Undid: delete {first.name}"
    assert [obj.name for obj in sim.objects] == [second.name, first.name]


def test_confirmed_edits_can_be_undone(panel, sim):
    first, _ = sim.objects
    select(panel, first.name)
    panel.mass_spinbox.setValue(3.5)
    panel.confirm_edits_button.click()

    assert sim.undo_action() == f"Undid: edit {first.name}"
    assert first.mass == 2.0
    assert sim.redo_action() == f"Redid: edit {first.name}"
    assert first.mass == 3.5


def test_removing_all_forces_from_the_panel_can_be_undone(panel, sim):
    first, _ = sim.objects
    sim.apply_force_to_object(first, {"force_x": 30, "force_y": -20}, resolved=True)
    select(panel, first.name)
    panel.remove_all_forces_button.click()

    assert first.applied_force == (0, 0)
    assert sim.undo_action() == f"Undid: remove forces from {first.name}"
    assert first.applied_force == (30, -20)


def open_force_form(panel, sim, name):
    select(panel, name)
    panel.apply_force_button.click()
    form = panel.apply_force_window
    form.x_spinbox.setValue(40)
    return form


def test_a_force_applied_from_the_form_can_be_undone(panel, sim):
    first, _ = sim.objects
    form = open_force_form(panel, sim, first.name)
    form.done_button.click()

    assert not form.isVisible()
    assert first.applied_force == (40, 0)
    assert sim.undo_action() == f"Undid: force on {first.name}"
    assert first.applied_force == (0, 0)


def test_the_force_form_applies_to_an_object_undo_has_put_back(panel, sim):
    first, _ = sim.objects
    form = open_force_form(panel, sim, first.name)
    sim.delete_object(first)
    sim.undo_action()   # puts back a new object with the same name
    restored = sim.find_object(first.name)
    assert restored is not first

    form.done_button.click()

    assert not form.isVisible()
    assert restored.applied_force == (40, 0)


def test_the_force_form_says_when_its_object_has_gone(panel, sim):
    first, _ = sim.objects
    form = open_force_form(panel, sim, first.name)
    sim.scene.remove(first)     # it left the screen while the form was open

    form.done_button.click()

    assert form.isVisible()     # so the message can be read
    assert form.invalid_label.text() == f"{first.name} is no longer in the scene"
    assert first.applied_force == (0, 0)
    form.close()
