"""The scene/object properties panel.

The panel's list doesn't refresh by itself, so it can show an object that has gone. Its buttons
must not act on such an object (that crashed the app); they refresh the list and say so instead.
Also, one click on a vector checkbox must change the setting exactly once.
"""
import pytest
from PyQt5.QtWidgets import QApplication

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
    sim.delete_object(gone, add_to_undo_list=False)  # e.g. it left the screen; the panel isn't told

    press(panel)  # used to crash the app

    assert sim.objects == [kept]
    assert gone.name not in names_in_list(panel)
    assert panel.status_label.text() == f"{gone.name} is no longer in the scene"
    assert not hasattr(panel, "apply_force_window") or not panel.apply_force_window.isVisible()


def test_message_clears_when_another_object_is_chosen(panel, sim):
    gone, kept = sim.objects
    select(panel, gone.name)
    sim.delete_object(gone, add_to_undo_list=False)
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
    first.force_x, first.force_y = 100, -50
    select(panel, first.name)

    panel.remove_all_forces_button.click()
    panel.apply_force_button.click()

    assert (first.force_x, first.force_y) == (0, 0)
    assert panel.apply_force_window.isVisible()
    panel.apply_force_window.close()
