"""The column beside the scene: the toolbar opens a panel, a panel can open another, and closing one goes back."""
import gc
import weakref

import pytest
from PyQt5 import sip
from PyQt5.QtCore import QPoint, QPointF, Qt
from PyQt5.QtGui import QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from helpers import run_frames
from SimulationTabs.panel import Panel, SidePanel


class Named(Panel):
    def __init__(self, name):
        super().__init__()
        self.panel_title = name


@pytest.fixture
def side_panel(qt_app):
    side_panel = SidePanel()
    yield side_panel
    side_panel.close_all()
    side_panel.deleteLater()


def test_showing_a_panel_replaces_the_one_open(side_panel):
    first, second = Named("First"), Named("Second")
    side_panel.show_panel(first)
    assert side_panel.panel is first and side_panel.title_label.text() == "First"
    side_panel.show_panel(second)
    assert side_panel.panel is second and first.isHidden()


def test_a_panel_opened_from_another_goes_back_to_it(side_panel):
    first, second = Named("First"), Named("Second")
    side_panel.show_panel(first)
    assert side_panel.back_button.isHidden()
    first.opened.emit(second)
    assert side_panel.panel is second and side_panel.first_panel is first
    assert first.isHidden() and not side_panel.back_button.isHidden()
    side_panel.back_button.click()
    assert side_panel.panel is first and not first.isHidden()
    assert side_panel.back_button.isHidden()


def test_a_panel_that_closes_itself_goes_back(side_panel):
    first, second = Named("First"), Named("Second")
    side_panel.show_panel(first)
    first.opened.emit(second)
    second.close()
    assert side_panel.panel is first


def test_the_close_button_closes_every_panel(side_panel):
    first = Named("First")
    side_panel.show_panel(first)
    first.opened.emit(Named("Second"))
    side_panel.close_button.click()
    assert side_panel.panel is None and side_panel.isHidden()


def test_a_kept_panel_can_be_shown_again(side_panel):
    panel = Named("Kept")
    for _ in range(3):
        side_panel.show_panel(panel)
        assert side_panel.panel is panel and not panel.isHidden()
        side_panel.close_all()
        QTest.qWait(5)
        assert not sip.isdeleted(panel)


def test_a_closed_panel_is_not_kept(side_panel):
    panel = Named("Once")
    gone = weakref.ref(panel)
    side_panel.show_panel(panel)
    del panel
    side_panel.close_all()
    QTest.qWait(10)
    gc.collect()
    assert gone() is None


# ---- From the toolbar --------------------------------------------------------------------------------------------

BUTTONS = ["object_tab_button", "properties_button", "interactive_mode_button", "settings_button"]


@pytest.mark.parametrize("name", BUTTONS)
def test_a_toolbar_button_opens_its_panel_and_closes_it_again(page, name):
    button = getattr(page, name)
    button.click()
    assert page.side_panel.panel is not None and button.isChecked()
    assert not page.side_column.isHidden()
    button.click()
    assert page.side_panel.panel is None and not button.isChecked()
    assert page.side_column.isHidden()


def test_only_the_open_panels_button_looks_pressed(page):
    for name in BUTTONS:
        getattr(page, name).click()
        assert [other for other in BUTTONS if getattr(page, other).isChecked()] == [name]


def test_the_add_button_stays_pressed_while_a_form_is_open(page):
    page.object_tab_button.click()
    page.side_panel.panel.ball_button.click()
    assert page.object_tab_button.isChecked()
    page.object_tab_button.click()
    assert page.side_panel.panel is None


@pytest.mark.parametrize("name", BUTTONS)
def test_panels_fit_the_column_without_scrolling_sideways(page, name):
    page.resize(1366, 768)
    page.show()
    getattr(page, name).click()
    QTest.qWait(20)
    panel = page.side_panel.panel
    assert panel.minimumSizeHint().width() <= panel.width() <= page.side_column.width()


# ---- The keyboard and the mouse wheel ------------------------------------------------------------------------------

@pytest.fixture
def form(page):
    """The form for adding a ball, open beside the scene, in a window with the keyboard."""
    page.resize(1366, 768)
    page.show()
    page.activateWindow()
    QApplication.setActiveWindow(page)
    page.object_tab_button.click()
    page.side_panel.panel.ball_button.click()
    return page.side_panel.panel


def scroll(widget):
    """Turn the mouse wheel over a widget, and return whether it used it, rather than leaving it to scroll the column."""
    middle = widget.rect().center()
    event = QWheelEvent(QPointF(middle), QPointF(widget.mapToGlobal(middle)), QPoint(), QPoint(0, -120), Qt.NoButton,
                        Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(widget, event)
    return event.isAccepted()


def test_a_forms_first_box_can_be_typed_in_straight_away(form):
    assert form.mass_spinbox.hasFocus()
    QTest.keyClicks(form.mass_spinbox, "2.5")   # it was selected, so this replaces it
    assert form.mass_spinbox.value() == 2.5


def test_the_wheel_only_changes_the_box_being_used(form):
    form.friction_spinbox.setFocus()
    assert not scroll(form.mass_spinbox)
    assert form.mass_spinbox.value() == 50 and not form.mass_spinbox.hasFocus()
    assert scroll(form.friction_spinbox)
    assert form.friction_spinbox.value() == 0.4


def test_the_wheel_does_not_change_the_frame_rate_or_the_model_while_scrolling_past(form, page, sim):
    page.settings_button.click()
    assert not scroll(page.side_panel.panel.fps_slider)
    assert sim.FPS == 60
    page.interactive_mode_button.click()
    assert not scroll(page.side_panel.panel.comboBox)
    assert page.side_panel.panel.comboBox.currentText() == "Projectile"


def test_the_wheel_does_not_change_the_velocity_tab(form):
    assert not scroll(form.tabWidget.tabBar())
    assert form.tabWidget.currentWidget() is form.tab


def test_space_plays_and_pauses_from_a_number_box(form, page, sim):
    QTest.keyClick(form.mass_spinbox, Qt.Key_Space)
    assert sim.resume
    page.properties_button.click()
    box = page.side_panel.panel.gravitational_acceleration_spinbox
    box.setFocus()
    QTest.keyClick(box, Qt.Key_Space)
    assert not sim.resume


def test_a_second_shot_leaves_at_the_speed_entered(page, sim):
    cannon = sim.add_cannon(800)
    run_frames(page)
    page.cannon_controls(cannon).aim_button.click()
    form = page.side_panel.panel
    form.initial_velocity_spinbox.setValue(10)
    form.fire_button.click()
    form.fire_button.click()    # the first is still in the air
    projectile = sim.scene.projectile_of(cannon)
    assert projectile.velocity == pytest.approx((10, 0))
    assert projectile.position[0] == pytest.approx(cannon.x)
