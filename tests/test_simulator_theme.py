"""Dark mode applies to the scene, the toolbar and the panels together, including those already open."""
import pytest
from PyQt5.QtGui import QColor

from helpers import ball_data, run_frames
from Pages.settings import preferences
from theme import DARK, LIGHT


@pytest.fixture(autouse=True)
def light_afterwards():
    yield
    preferences.dark_mode = False   # it is shared with the other tests


def contrast(first, second):
    """The contrast ratio between two colours, from 1 to 21. Text needs at least 4.5 to be easy to read."""
    def luminance(colour):
        channels = [c / 255 for c in QColor(*colour if isinstance(colour, tuple) else (colour,)).getRgb()[:3]]
        r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


@pytest.mark.parametrize("theme", [LIGHT, DARK], ids=["light", "dark"])
@pytest.mark.parametrize("text, background", [
    ("text", "window"), ("text", "panel"), ("text", "field"), ("text", "hover"), ("hint", "panel"), ("error", "panel"),
    ("on_primary", "primary"), ("on_danger", "danger"), ("on_chosen", "chosen"), ("ink", "scene")])
def test_text_is_easy_to_read(theme, text, background):
    assert contrast(getattr(theme, text), getattr(theme, background)) >= 4.5


def test_the_scene_and_the_panels_change_together(page, sim):
    page.resize(1366, 768)
    page.properties_button.click()

    def colours():
        run_frames(page)
        image = page.side_column.grab().toImage()
        return tuple(sim.window.get_at((25, 25)))[:3], QColor(image.pixel(3, 3)).name()

    assert colours() == (LIGHT.scene, LIGHT.panel)
    preferences.dark_mode = True
    assert colours() == (DARK.scene, DARK.panel)
    preferences.dark_mode = False
    assert colours() == (LIGHT.scene, LIGHT.panel)


def test_a_simulator_opened_in_dark_mode_is_dark(make_page, sim):
    preferences.dark_mode = True
    run_frames(make_page(sim))
    assert tuple(sim.window.get_at((25, 25)))[:3] == DARK.scene


def test_arrows_have_a_light_edge_in_dark_mode_only(page, sim):
    ball = sim.add_object(ball_data(position=(400, 300), initial_velocity_x=10), resolved=True)
    preferences.show_grid = False
    try:
        x, y = 400 + round(ball.radius * 50) + 20, 300     # on the arrow, past the edge of the ball
        for dark, above in ((False, LIGHT.scene), (True, DARK.ink)):
            preferences.dark_mode = dark
            run_frames(page)
            assert tuple(sim.window.get_at((x, y)))[:3] == (0, 0, 255)
            assert tuple(sim.window.get_at((x, y - 3)))[:3] == above
    finally:
        preferences.show_grid = True


def test_the_grid_can_be_hidden(page, sim):
    run_frames(page)
    on_a_line = tuple(sim.window.get_at((300, 325)))[:3]
    preferences.show_grid = False
    try:
        run_frames(page)
        assert tuple(sim.window.get_at((300, 325)))[:3] == LIGHT.scene != on_a_line
    finally:
        preferences.show_grid = True
