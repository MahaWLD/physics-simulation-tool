"""Dark mode, still background and the grid are the app's own preferences: changing one in any page's Settings
applies to every page, including pages created later, such as after signing in again. Settings is a window on the menu
pages and a panel beside the scene in the simulator.

The frame rate belongs to one simulation and the statistics to one signed-in user, so those stay with the
Settings window they were set on.
"""
import sys
from decimal import Decimal

import pytest
from PyQt5 import sip
from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QStackedWidget, QWidget

import Pages.main_menu
import Pages.question_editor_page
import Pages.saved_projects_page
import Pages.settings
import Pages.simulator_page
import Pages.student_results_page
from conftest import PROJECT_ROOT
from theme import DARK, LIGHT


@pytest.fixture(autouse=True)
def preferences(monkeypatch):
    """Start each test with the defaults, as a new run of the app does."""
    fresh = Pages.settings.Preferences()
    for module in (Pages.settings, Pages.simulator_page):
        monkeypatch.setattr(module, "preferences", fresh)
    return fresh


@pytest.fixture
def make_menu_page(qt_app, monkeypatch):
    """Return a function that creates a menu page, which draws its own frames only when the test asks."""
    from Pages.page import Page

    monkeypatch.chdir(PROJECT_ROOT)
    pages = []

    def make():
        page = Page()
        page.timer.stop()
        pages.append(page)
        return page

    yield make
    for page in pages:
        if not sip.isdeleted(page):
            page.settings_window.close()


def background(page):
    """Draw the page's next frame and return its colour between the grid lines."""
    x = (25 - getattr(page, "_Page__step", 0)) % 50  # halfway between two of the moving grid's lines
    page._grid()
    return tuple(page.py_surface.get_at((x, 25)))[:3]


def shows_grid(page):
    """Draw the page's next frame and say whether it has grid lines."""
    page._grid()
    return tuple(page.py_surface.get_at((25, 0)))[:3] in (LIGHT.grid, DARK.grid)    # the top line, which never moves


def simulator_colours(page, sim):
    """Draw the simulator's next frame and return the scene's colours between two grid lines and on one."""
    page.frame()
    return tuple(sim.window.get_at((525, 325)))[:3], tuple(sim.window.get_at((525, 300)))[:3]


def grid_moves(page):
    page._grid()
    first = page.py_surface.copy()
    page._grid()
    return page.py_surface.get_view("2").raw != first.get_view("2").raw


def ticks(settings):
    return (settings.dark_mode_checkbox.isChecked(), settings.still_background_checkbox.isChecked(),
            settings.show_grid_checkbox.isChecked())


# ---- one change applies to every page --------------------------------------------------------------------

def test_dark_mode_ticked_on_one_page_darkens_every_menu_page(make_menu_page):
    main_menu, saved_projects = make_menu_page(), make_menu_page()
    assert background(saved_projects) == LIGHT.scene

    main_menu.settings_window.dark_mode_checkbox.setChecked(True)
    assert background(saved_projects) == DARK.scene
    assert background(main_menu) == DARK.scene

    saved_projects.settings_window.dark_mode_checkbox.setChecked(False)
    assert background(main_menu) == LIGHT.scene


def test_still_background_ticked_on_one_page_stops_every_pages_grid(make_menu_page):
    main_menu, saved_projects = make_menu_page(), make_menu_page()
    assert grid_moves(saved_projects)

    main_menu.settings_window.still_background_checkbox.setChecked(True)
    assert not grid_moves(saved_projects)


def test_grid_unticked_on_one_page_hides_it_on_every_page_and_the_simulator(make_menu_page, page, sim):
    main_menu, saved_projects = make_menu_page(), make_menu_page()
    assert shows_grid(saved_projects)
    assert simulator_colours(page, sim) == (LIGHT.scene, LIGHT.grid)

    main_menu.settings_window.show_grid_checkbox.setChecked(False)
    assert not shows_grid(saved_projects)
    assert simulator_colours(page, sim) == (LIGHT.scene, LIGHT.scene)

    page.settings_window.show_grid_checkbox.setChecked(True)
    assert shows_grid(main_menu)


def test_dark_mode_ticked_on_a_menu_page_darkens_the_simulator_too(make_menu_page, page, sim):
    make_menu_page().settings_window.dark_mode_checkbox.setChecked(True)
    assert simulator_colours(page, sim) == (DARK.scene, DARK.grid)


# ---- every Settings window shows the shared values -------------------------------------------------------

def test_open_settings_windows_show_a_change_made_in_another(make_menu_page):
    main_menu, saved_projects = make_menu_page(), make_menu_page()
    other_window = saved_projects.settings_window
    other_window.show()

    main_menu.settings_window.dark_mode_checkbox.setChecked(True)
    main_menu.settings_window.still_background_checkbox.setChecked(True)
    main_menu.settings_window.show_grid_checkbox.setChecked(False)

    assert ticks(other_window) == (True, True, False)


def test_pages_created_later_start_with_the_current_values(make_menu_page):
    settings = make_menu_page().settings_window
    settings.dark_mode_checkbox.setChecked(True)
    settings.show_grid_checkbox.setChecked(False)

    later = make_menu_page()
    later.settings_window.show()
    assert ticks(later.settings_window) == (True, False, False)
    assert background(later) == DARK.scene and not shows_grid(later)


def test_closed_pages_windows_are_left_alone(make_menu_page, monkeypatch):
    errors = []     # Qt passes errors raised while handling a click here, rather than to the test
    monkeypatch.setattr(sys, "excepthook", lambda kind, error, traceback: errors.append(error))
    closed = make_menu_page()
    window = closed.settings_window     # still referred to, as a test or a stray reference might
    sip.delete(closed)                  # Qt deletes a page, and its Settings window with it, after logging out
    assert sip.isdeleted(window)

    open_page = make_menu_page()
    open_page.settings_window.dark_mode_checkbox.setChecked(True)     # mustn't fail on the deleted window
    assert errors == []
    assert background(open_page) == DARK.scene


class CountingWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.calls = 0

    def preferences_changed(self):
        self.calls += 1


def test_a_deleted_listener_is_dropped_though_python_still_holds_it(qt_app, preferences):
    deleted, still_open = CountingWidget(), CountingWidget()
    preferences.add_listener(deleted.preferences_changed)
    preferences.add_listener(still_open.preferences_changed)
    sip.delete(deleted)     # as Qt does to a page after leaving it; this test still refers to it

    preferences.dark_mode = True
    preferences.dark_mode = False
    assert (deleted.calls, still_open.calls) == (0, 2)


def test_a_listener_that_is_not_a_qt_object_is_called(preferences):
    class Listener:
        calls = 0

        def preferences_changed(self):
            self.calls += 1

    listener = Listener()
    preferences.add_listener(listener.preferences_changed)
    preferences.show_grid = False
    assert listener.calls == 1


# ---- a window on the menu pages, a panel in the simulator ---------------------------------------------------

def corner_colour(widget):
    return widget.grab().toImage().pixelColor(3, 3).name()


def test_the_window_suits_the_theme_and_follows_it_while_open(make_menu_page):
    settings = make_menu_page().settings_window
    settings.show()
    assert settings.isWindow() and settings.windowTitle() == "Settings"
    assert corner_colour(settings) == LIGHT.panel

    settings.dark_mode_checkbox.setChecked(True)
    assert corner_colour(settings) == DARK.panel


def test_a_window_opened_after_the_theme_changed_suits_it(make_menu_page, preferences):
    settings = make_menu_page().settings_window
    preferences.dark_mode = True    # while the window is closed
    settings.show()
    assert corner_colour(settings) == DARK.panel


def test_in_the_simulator_it_is_a_panel_in_the_pages_own_style(page, preferences):
    page.show()
    for _ in range(2):  # it's the same panel each time it is opened
        page.settings_button.click()
        assert page.side_panel.panel is page.settings_window
        assert not page.settings_window.isWindow()
        preferences.dark_mode = not preferences.dark_mode
        assert page.settings_window.styleSheet() == ""  # so the page's applies
        page.settings_button.click()
        assert page.side_panel.panel is None


def test_tab_goes_through_the_settings_in_reading_order(make_menu_page, sim, monkeypatch):
    monkeypatch.setattr(Pages.settings, "cursor", SignInCursor({}))
    settings = make_menu_page().settings_window
    settings.set_simulation(sim)
    settings.set_username("alice")
    settings.show()
    settings.activateWindow()
    expected = [settings.dark_mode_checkbox, settings.still_background_checkbox, settings.show_grid_checkbox,
                settings.fps_slider, settings.default_fps_button, settings.delete_stats_button]
    for widget in expected:     # Qt leaves buttons out of the Tab order on a Mac, unless the system says otherwise
        widget.setFocusPolicy(Qt.StrongFocus)

    expected[0].setFocus()
    visited = [settings.focusWidget()]
    for _ in expected[1:]:
        QTest.keyClick(settings.focusWidget(), Qt.Key_Tab)
        visited.append(settings.focusWidget())
    assert visited == expected
    assert settings.fps_slider.accessibleName() == "Frame rate (FPS)"


# ---- signing in again ------------------------------------------------------------------------------------

class SignInCursor:
    """Answers the queries signing in and the statistics make. Each user has their own answers to questions."""

    def __init__(self, results):
        self.results = results      # username: the `result` of each question they answered (0 or 1)
        self.last = None

    def execute(self, query, params=()):
        self.last = (" ".join(query.split()).upper(), params)

    def fetchone(self):
        query, params = self.last
        if "ACCOUNT_TYPE" in query:
            return ("S",)
        if "FROM QUESTIONS" in query:
            return (10,)
        results = self.results.get(params[0], [])
        if "COUNT(*)" in query:
            return (len(results),)
        if "SUM(RESULT)" in query:
            return (Decimal(sum(results)) if results else None,)
        if "AVG(RESULT)" in query:
            return (Decimal(sum(results)) / len(results) if results else None,)
        raise AssertionError(f"unexpected query: {query}")

    def fetchall(self):
        return []   # no saved projects


@pytest.fixture
def stack(qt_app, monkeypatch):
    from Pages.login_page import LoginPage

    monkeypatch.chdir(PROJECT_ROOT)
    cursor = SignInCursor({"alice": [1, 1, 1, 1], "bob": [0, 1]})
    for module in (Pages.main_menu, Pages.question_editor_page, Pages.saved_projects_page, Pages.settings,
                   Pages.student_results_page):
        monkeypatch.setattr(module, "cursor", cursor)
    stack = QStackedWidget()
    stack.addWidget(LoginPage(stack))
    yield stack
    stack.close()


def sign_in(stack, username):
    from Pages.add_user_window import AddUser

    AddUser(stack)._AddUser__open_main_menu(username, "S")
    return stack.currentWidget()    # the main menu


def log_out(stack):
    stack.currentWidget()._MainMenu__logout()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # Qt deletes the removed pages


def test_preferences_carry_over_to_the_next_sign_in(stack):
    main_menu = sign_in(stack, "alice")
    main_menu.settings_window.dark_mode_checkbox.setChecked(True)
    main_menu.settings_window.show_grid_checkbox.setChecked(False)
    log_out(stack)

    main_menu = sign_in(stack, "bob")
    for i in range(1, stack.count()):
        page = stack.widget(i)
        page.timer.stop()
        assert ticks(page.settings_window) == (True, False, False)
        assert background(page) == DARK.scene and not shows_grid(page)


def test_statistics_are_the_signed_in_users_own(stack):
    alice_settings = sign_in(stack, "alice").settings_window
    alice_settings.show()   # they're loaded each time it is shown
    assert alice_settings.correct_answers_label.text() == "Correct answers: 4"
    log_out(stack)

    settings = sign_in(stack, "bob").settings_window
    settings.show()
    assert settings.username == "bob"
    assert settings.delete_stats_button.isVisible()
    assert settings.questions_answered_label.text() == "Questions answered: 2/10"
    assert settings.correct_answers_label.text() == "Correct answers: 1"
    assert settings.accuracy_label.text() == "Accuracy: 50%"


# ---- the frame rate belongs to one simulation --------------------------------------------------------------

def test_frame_rate_controls_belong_to_their_own_simulation(make_menu_page, make_sim):
    first, second = make_sim(), make_sim()
    first_settings, second_settings = make_menu_page().settings_window, make_menu_page().settings_window
    menu_settings = make_menu_page().settings_window
    first_settings.set_simulation(first)
    second_settings.set_simulation(second)

    first_settings.fps_slider.setValue(30)
    assert (first.FPS, second.FPS) == (30, 60)
    assert second_settings.fps_label.text() == "FPS: 60" and second_settings.fps_slider.value() == 60
    assert menu_settings.simulation is None and not menu_settings.fps_slider.isEnabled()


def test_opening_settings_shows_the_frame_rate_without_changing_it(make_menu_page, sim):
    sim.change_fps(120)     # more than the slider goes up to
    settings = make_menu_page().settings_window
    settings.set_simulation(sim)
    settings.show()

    assert sim.FPS == 120
    assert settings.fps_label.text() == "FPS: 120"
    assert settings.fps_slider.value() == settings.fps_slider.maximum()
