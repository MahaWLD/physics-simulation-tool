"""Dark mode, still background and the grid are the app's own preferences: changing one in any page's Settings
window applies to every page, including pages created later, such as after signing in again.

The frame rate belongs to one simulation and the statistics to one signed-in user, so those stay with the
Settings window they were set on.
"""
import sys
from decimal import Decimal

import pygame
import pytest
from PyQt5 import sip
from PyQt5.QtCore import QEvent
from PyQt5.QtWidgets import QApplication, QStackedWidget

import Pages.main_menu
import Pages.question_editor_page
import Pages.saved_projects_page
import Pages.settings
import Pages.student_results_page
from conftest import PROJECT_ROOT

LIGHT = (180, 206, 222)     # the menu pages' background
DARK = (9, 16, 29)          # their background in dark mode
GRID = (43, 90, 179)


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def preferences(monkeypatch):
    """Start each test with the defaults, as a new run of the app does."""
    fresh = Pages.settings.Preferences()
    monkeypatch.setattr(Pages.settings, "preferences", fresh)
    return fresh


@pytest.fixture
def make_page(app, monkeypatch):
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


@pytest.fixture
def simulator_page(sim, app, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    monkeypatch.setattr(pygame.time, "set_timer", lambda *args, **kwargs: None)
    page = SimulatorPage(sim)
    yield page
    page.settings_window.close()


def background(page):
    """Draw the page's next frame and return its colour between the grid lines."""
    x = (25 - getattr(page, "_Page__step", 0)) % 50  # halfway between two of the moving grid's lines
    page._grid()
    return tuple(page.py_surface.get_at((x, 25)))[:3]


def shows_grid(page):
    """Draw the page's next frame and say whether it has grid lines."""
    page._grid()
    return tuple(page.py_surface.get_at((25, 0)))[:3] == GRID     # on the top line, which never moves


def grid_moves(page):
    page._grid()
    first = page.py_surface.copy()
    page._grid()
    return page.py_surface.get_view("2").raw != first.get_view("2").raw


def ticks(settings):
    return (settings.dark_mode_checkbox.isChecked(), settings.still_background_checkbox.isChecked(),
            settings.show_grid_checkbox.isChecked())


# ---- one change applies to every page --------------------------------------------------------------------

def test_dark_mode_ticked_on_one_page_darkens_every_menu_page(make_page):
    main_menu, saved_projects = make_page(), make_page()
    assert background(saved_projects) == LIGHT

    main_menu.settings_window.dark_mode_checkbox.setChecked(True)
    assert background(saved_projects) == DARK
    assert background(main_menu) == DARK

    saved_projects.settings_window.dark_mode_checkbox.setChecked(False)
    assert background(main_menu) == LIGHT


def test_still_background_ticked_on_one_page_stops_every_pages_grid(make_page):
    main_menu, saved_projects = make_page(), make_page()
    assert grid_moves(saved_projects)

    main_menu.settings_window.still_background_checkbox.setChecked(True)
    assert not grid_moves(saved_projects)


def test_grid_unticked_on_one_page_hides_it_on_every_page_and_the_simulator(make_page, simulator_page):
    main_menu, saved_projects = make_page(), make_page()
    assert shows_grid(saved_projects) and shows_grid(simulator_page)

    main_menu.settings_window.show_grid_checkbox.setChecked(False)
    assert not shows_grid(saved_projects)
    assert not shows_grid(simulator_page)

    simulator_page.settings_window.show_grid_checkbox.setChecked(True)
    assert shows_grid(main_menu)


def test_dark_mode_leaves_the_simulator_background_as_it_was(make_page, simulator_page):
    make_page().settings_window.dark_mode_checkbox.setChecked(True)
    simulator_page._grid()
    assert tuple(simulator_page.py_surface.get_at((25, 25)))[:3] == LIGHT    # only the menu pages change


# ---- every Settings window shows the shared values -------------------------------------------------------

def test_open_settings_windows_show_a_change_made_in_another(make_page):
    main_menu, saved_projects = make_page(), make_page()
    other_window = saved_projects.settings_window
    other_window.show()

    main_menu.settings_window.dark_mode_checkbox.setChecked(True)
    main_menu.settings_window.still_background_checkbox.setChecked(True)
    main_menu.settings_window.show_grid_checkbox.setChecked(False)

    assert ticks(other_window) == (True, True, False)


def test_pages_created_later_start_with_the_current_values(make_page):
    settings = make_page().settings_window
    settings.dark_mode_checkbox.setChecked(True)
    settings.show_grid_checkbox.setChecked(False)

    later = make_page()
    later.settings_window.show()
    assert ticks(later.settings_window) == (True, False, False)
    assert background(later) == DARK and not shows_grid(later)


def test_closed_pages_windows_are_left_alone(make_page, monkeypatch):
    errors = []     # Qt passes errors raised while handling a click here, rather than to the test
    monkeypatch.setattr(sys, "excepthook", lambda kind, error, traceback: errors.append(error))
    closed = make_page()
    window = closed.settings_window     # still referred to, as a test or a stray reference might
    sip.delete(closed)                  # Qt deletes a page, and its Settings window with it, after logging out
    assert sip.isdeleted(window)

    open_page = make_page()
    open_page.settings_window.dark_mode_checkbox.setChecked(True)     # mustn't fail on the deleted window
    assert errors == []
    assert background(open_page) == DARK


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
def stack(app, monkeypatch):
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
        assert background(page) == DARK and not shows_grid(page)


def test_statistics_are_the_signed_in_users_own(stack):
    alice_settings = sign_in(stack, "alice").settings_window
    assert alice_settings.correct_answers_label.text() == "Correct answers: 4"
    log_out(stack)

    settings = sign_in(stack, "bob").settings_window
    assert settings.username == "bob"
    assert settings.tab_widget.isTabEnabled(1)
    assert settings.questions_answered_label.text() == "Questions answered: 2/10"
    assert settings.correct_answers_label.text() == "Correct answers: 1"
    assert settings.accuracy_label.text() == "Accuracy: 50%"


# ---- the frame rate belongs to one simulation --------------------------------------------------------------

def test_frame_rate_controls_belong_to_their_own_simulation(make_page, make_sim):
    first, second = make_sim(), make_sim()
    first_settings, second_settings = make_page().settings_window, make_page().settings_window
    menu_settings = make_page().settings_window
    first_settings.set_simulation(first)
    second_settings.set_simulation(second)

    first_settings.fps_slider.setValue(30)
    assert (first.FPS, second.FPS) == (30, 60)
    assert second_settings.fps_label.text() == "FPS: 60" and second_settings.fps_slider.value() == 60
    assert menu_settings.simulation is None and not menu_settings.fps_slider.isEnabled()


def test_opening_settings_shows_the_frame_rate_without_changing_it(make_page, sim):
    sim.change_fps(120)     # more than the slider goes up to
    settings = make_page().settings_window
    settings.set_simulation(sim)
    settings.show()

    assert sim.FPS == 120
    assert settings.fps_label.text() == "FPS: 120"
    assert settings.fps_slider.value() == settings.fps_slider.maximum()
