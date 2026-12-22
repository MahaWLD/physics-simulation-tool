"""The scene/object properties panel, and the form it opens for applying a force, in the simulator's side column.

The object list keeps up with the scene by itself, a few times a second, without resetting the selection
or what the user is typing. Between refreshes the list can still show an object that has just gone; the
buttons must not act on it (that crashed the app), they refresh the list and say so instead.
One click on a vector checkbox must change the setting exactly once.
The property boxes show units, keep values within sensible limits, and every label and value fits the column's width.
The gravity box shows the gravity the scene is using, with its planet highlighted, whenever the panel is
opened or shown again; opening or showing the panel never changes the scene or applies edits.
"""
import sys
import time

import pytest
from PyQt5.QtCore import QPoint, QPointF, Qt
from PyQt5.QtGui import QColor, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QLabel, QPushButton,
                             QWidget)

from helpers import ball_data
from theme import DARK, LIGHT, style_sheet

COLUMN_WIDTH = 400  # the simulator page's


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def column(app):
    """The simulator's side column, on its own."""
    from SimulationTabs.panel import SidePanel

    column = SidePanel()
    column.setObjectName("sideColumn")
    column.setStyleSheet(style_sheet(LIGHT))
    column.setFixedWidth(COLUMN_WIDTH)
    column.resize(COLUMN_WIDTH, 640)
    yield column
    column.close_all()
    column.close()


@pytest.fixture
def panel(app, sim, column):
    from SimulationTabs.scene_object_properties_tab import SceneObjectProperties

    sim.add_object(ball_data(position=(300, 300)), resolved=True)
    sim.add_object(ball_data(position=(600, 300)), resolved=True)
    widget = SceneObjectProperties(sim)
    column.show_panel(widget)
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
    assert panel.status_label.text() == f"Deleted {first.name}"

    QTest.qWait(400)  # longer than the time between checks of the list
    assert panel.status_label.text() == f"Deleted {first.name}"
    select(panel, "Platform")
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


def test_the_list_stops_refreshing_while_another_panel_covers_it(panel, sim):
    form = open_force_form(panel, sim, sim.objects[0].name)
    assert not panel.isVisible()
    sim.add_object(ball_data(position=(900, 300)), resolved=True)
    added = sim.objects[-1]
    QTest.qWait(400)
    assert added.name not in names_in_list(panel)

    form.close()
    assert panel.isVisible()
    assert added.name in names_in_list(panel)  # it catches up straight away

    sim.scene.remove(added)
    assert wait_until(lambda: added.name not in names_in_list(panel))  # and goes on refreshing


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


def fields_showing(panel):
    kinds = (QLabel, QAbstractSpinBox, QComboBox, QCheckBox, QPushButton)
    return [w for w in panel.findChildren(QWidget) if isinstance(w, kinds) and w.isVisible()]


def place(widget, panel):
    """Where a widget is, in the panel's coordinates."""
    return widget.rect().translated(widget.mapTo(panel, QPoint(0, 0)))


def check_layout(panel):
    fields = fields_showing(panel)
    assert len(fields) > 3
    assert panel.width() <= COLUMN_WIDTH - 24  # the column's margins
    assert [describe(w) for w in fields if not is_fully_visible(w)] == []
    assert [describe(w) for w in fields if not panel.rect().contains(place(w, panel))] == []
    assert [(describe(a), describe(b)) for i, a in enumerate(fields) for b in fields[i + 1:]
            if place(a, panel).intersects(place(b, panel))] == []


def test_the_panel_fits_the_column(app, panel, sim):
    show_longest_values(panel, sim, "a ball")
    app.processEvents()
    check_layout(panel)


@pytest.mark.parametrize("tab", [0, 1])
def test_the_force_form_fits_the_column(app, panel, sim, tab):
    form = open_force_form(panel, sim, sim.objects[0].name)
    form.tabWidget.setCurrentIndex(tab)
    form.invalid_label.setText("Horizontal force must be a number between -10000 and 10000 N")
    app.processEvents()
    check_layout(form)


# ---- Keyboard, mouse wheel and screen readers -----------------------------------------------

def in_tab_order(panel, kinds=(QAbstractSpinBox, QComboBox, QCheckBox, QPushButton)):
    """The fields and buttons showing, in the order that Tab reaches them."""
    found = []
    widget = panel.nextInFocusChain()
    while widget is not panel:
        if isinstance(widget, kinds) and panel.isAncestorOf(widget) and widget.isVisible():
            found.append(widget)
        widget = widget.nextInFocusChain()
    return found


def in_reading_order(widgets, panel):
    return sorted(widgets, key=lambda w: (place(w, panel).center().y() // 10, place(w, panel).x()))


def test_tab_follows_the_reading_order(app, panel, sim):
    widgets = in_tab_order(panel)
    assert len(widgets) == 15
    assert [describe(w) for w in widgets] == [describe(w) for w in in_reading_order(widgets, panel)]

    form = open_force_form(panel, sim, sim.objects[0].name)
    for tab, boxes in enumerate([[form.x_spinbox, form.y_spinbox], [form.force_spinbox, form.angle_spinbox]]):
        form.tabWidget.setCurrentIndex(tab)
        app.processEvents()
        assert in_tab_order(form) == boxes + [form.done_button]


def test_every_field_has_a_name_for_screen_readers(panel, sim):
    form = open_force_form(panel, sim, sim.objects[0].name)
    for widget in (panel, form):
        fields = [w for w in widget.findChildren(QWidget) if isinstance(w, (QAbstractSpinBox, QComboBox))]
        names = [w.accessibleName() for w in fields]
        assert len(fields) == (5 if widget is panel else 4)
        assert all(names) and len(set(names)) == len(names)


def turn_wheel(widget):
    """Turn the mouse wheel over a widget. Returns True if the widget used it, or False if it is left for the column."""
    event = QWheelEvent(QPointF(5, 5), QPointF(widget.mapToGlobal(QPoint(5, 5))), QPoint(), QPoint(0, 120),
                        Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(widget, event)
    return event.isAccepted()


@pytest.mark.parametrize("name", ["gravitational_acceleration_spinbox", "mass_spinbox", "elasticity_spinbox",
                                  "friction_spinbox"])
def test_the_wheel_changes_a_box_only_while_it_is_being_used(app, panel, column, sim, name):
    sim.scene.set_properties(sim.objects[0], elasticity=0.5)
    select(panel, sim.objects[1].name)
    select(panel, sim.objects[0].name)
    box = getattr(panel, name)
    app.setActiveWindow(column)
    panel.object_selected_combobox.setFocus()
    before = box.value()

    assert not turn_wheel(box)
    assert box.value() == before
    assert not box.focusPolicy() & Qt.WheelFocus & ~Qt.StrongFocus  # nor does it take the keyboard

    box.setFocus()
    assert turn_wheel(box)
    assert box.value() > before


def test_the_wheel_does_not_choose_another_object_while_scrolling_past_the_list(app, panel, column, sim):
    combo = panel.object_selected_combobox
    select(panel, sim.objects[1].name)
    app.setActiveWindow(column)
    panel.mass_spinbox.setFocus()

    assert not turn_wheel(combo)
    assert combo.currentText() == sim.objects[1].name

    combo.setFocus()
    turn_wheel(combo)
    assert combo.currentText() == sim.objects[0].name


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
    return [button.text() for button in buttons if button.property("role") == "chosen"]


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


def test_applying_a_force_goes_back_to_the_properties(panel, column, sim):
    form = open_force_form(panel, sim, sim.objects[1].name)
    assert column.panel is form
    assert sim.objects[1].name in form.apply_force_label.text()  # says which object it is for

    form.done_button.click()

    assert column.panel is panel and panel.isVisible()
    assert panel.object_selected_combobox.currentText() == sim.objects[1].name


@pytest.mark.parametrize("tab, applied", [(0, (40, -5)), (1, (0, 50))], ids=["horizontal and vertical", "at an angle"])
def test_the_tab_showing_decides_the_force(panel, sim, tab, applied):
    first, _ = sim.objects
    form = open_force_form(panel, sim, first.name)
    for box, value in ((form.x_spinbox, 40), (form.y_spinbox, -5), (form.force_spinbox, 50), (form.angle_spinbox, 90)):
        box.setValue(value)
    form.tabWidget.setCurrentIndex(tab)
    form.done_button.click()

    assert first.applied_force == pytest.approx(applied)


@pytest.mark.parametrize("name, tab, applied", [("x_spinbox", 0, (7, 0)), ("y_spinbox", 0, (0, 7)),
                                                ("force_spinbox", 1, (7, 0))])
def test_enter_in_a_box_applies_the_force_once(panel, sim, name, tab, applied):
    first, _ = sim.objects
    form = open_force_form(panel, sim, first.name)
    form.x_spinbox.setValue(0)
    form.tabWidget.setCurrentIndex(tab)
    box = getattr(form, name)
    box.selectAll()
    QTest.keyClicks(box, "7")
    QTest.keyClick(box, Qt.Key_Return)

    assert first.applied_force == pytest.approx(applied)
    assert not form.isVisible()


def test_enter_on_an_unfinished_number_says_what_is_wrong(panel, sim):
    first, _ = sim.objects
    form = open_force_form(panel, sim, first.name)
    form.x_spinbox.selectAll()
    QTest.keyClicks(form.x_spinbox, "-")
    QTest.keyClick(form.x_spinbox, Qt.Key_Return)

    assert form.isVisible()
    assert form.invalid_label.text() == "Horizontal force must be a number between -10000 and 10000 N"
    assert first.applied_force == (0, 0)


def test_the_pictures_show_up_in_both_themes(app, panel, column, sim):
    form = open_force_form(panel, sim, sim.objects[0].name)

    def colours(picture):
        image = picture.grab().toImage()
        return {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}

    for theme in (LIGHT, DARK, LIGHT):  # the theme can change while the form is open
        column.setStyleSheet(style_sheet(theme))
        for tab, picture in enumerate([form.positive_direction_image, form.angle_image]):
            form.tabWidget.setCurrentIndex(tab)
            app.processEvents()
            assert QColor(theme.text).name() in colours(picture)
        assert "#00a2e8" in colours(form.angle_image)  # the angle itself stays blue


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
