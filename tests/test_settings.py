"""Settings can stop the menu pages' moving grid, leaving a still one."""
import pytest
from PyQt5 import QtWidgets

from conftest import PROJECT_ROOT


@pytest.fixture
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture(autouse=True)
def fresh_preferences(monkeypatch):
    """Start each test with the default preferences: every page shares them while the app runs."""
    import Pages.settings

    monkeypatch.setattr(Pages.settings, "preferences", Pages.settings.Preferences())


@pytest.fixture
def page(app, monkeypatch):
    from Pages.page import Page

    monkeypatch.chdir(PROJECT_ROOT)
    page = Page()
    page.timer.stop()   # frames are drawn by the test instead
    return page


def frame(page):
    """Draw the next frame of the page's background and return a copy of it."""
    page._grid()
    return page.label.pixmap().toImage().copy()     # the pixmap can share memory with the next frame


def test_still_background_checkbox_sits_next_to_dark_mode(page):
    settings = page.settings_window
    checkbox = settings.still_background_checkbox

    assert checkbox.text() == "Still background"
    assert not checkbox.isChecked() and settings.still_background is False
    assert checkbox.parent() is settings.dark_mode_checkbox.parent()
    assert checkbox.y() == settings.dark_mode_checkbox.y()      # same row
    assert checkbox.x() >= settings.dark_mode_checkbox.geometry().right()   # to its right, not on top of it


def test_ticking_still_background_sets_the_setting(page):
    settings = page.settings_window
    settings.still_background_checkbox.setChecked(True)
    assert settings.still_background is True
    settings.still_background_checkbox.setChecked(False)
    assert settings.still_background is False


def test_grid_moves_by_default(page):
    assert frame(page) != frame(page)


def test_still_background_stops_the_grid_moving(page):
    page.settings_window.still_background_checkbox.setChecked(True)
    first = frame(page)
    assert all(frame(page) == first for _ in range(5))


def test_grid_moves_again_when_unticked(page):
    page.settings_window.still_background_checkbox.setChecked(True)
    frame(page)
    page.settings_window.still_background_checkbox.setChecked(False)
    assert frame(page) != frame(page)


def test_still_background_still_shows_the_grid_and_dark_mode(page):
    settings = page.settings_window
    settings.still_background_checkbox.setChecked(True)
    with_grid = frame(page)
    settings.show_grid_checkbox.setChecked(False)
    assert frame(page) != with_grid
    settings.show_grid_checkbox.setChecked(True)
    settings.dark_mode_checkbox.setChecked(True)
    assert frame(page) != with_grid
