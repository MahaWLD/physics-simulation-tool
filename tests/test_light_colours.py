"""The app always uses its own light colours, even when the system (e.g. macOS dark mode) is dark.

The windows were designed light, and many set only some colours (a white input box but not its text
colour), so a dark system palette made typed text white on white.
"""
import pytest
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtWidgets import QApplication


@pytest.fixture
def app():
    app = QApplication.instance() or QApplication([])
    style, palette, style_sheet = app.style().objectName(), QPalette(app.palette()), app.styleSheet()
    yield app
    app.setStyle(style)  # the QApplication is shared with the other tests
    app.setPalette(palette)
    app.setStyleSheet(style_sheet)


def dark_palette():
    palette = QPalette()
    for role, colour in [(QPalette.Window, "#1e1e1e"), (QPalette.WindowText, "white"), (QPalette.Base, "#2d2d2d"),
                         (QPalette.Text, "white"), (QPalette.Button, "#3c3c3c"), (QPalette.ButtonText, "white")]:
        palette.setColor(role, QColor(colour))
    return palette


def is_light(colour):
    return colour.lightness() > 200


def is_dark(colour):
    return colour.lightness() < 60


def test_light_colours_replace_a_dark_system_palette(app):
    from main import use_light_colours

    app.setPalette(dark_palette())  # what macOS dark mode gives the app
    use_light_colours(app)

    palette = app.palette()
    for background in (QPalette.Window, QPalette.Base, QPalette.Button):
        assert is_light(palette.color(background))
    for text in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        assert is_dark(palette.color(text))


def test_typed_text_is_dark_in_the_white_input_boxes(app, sim):
    from main import use_light_colours
    from SimulationTabs.object_tab import AddObjectWindow

    app.setPalette(dark_palette())
    use_light_colours(app)

    form = AddObjectWindow("ball", sim)
    box = form.mass_text_edit
    assert is_dark(box.palette().color(QPalette.Text))
    form.close()


def test_input_boxes_show_no_scrollbar(app, sim):
    # Fusion shows scrollbars that macOS hides; in these one-line boxes they took up most of the width
    from main import use_light_colours
    from SimulationTabs.object_tab import AddObjectWindow

    use_light_colours(app)
    form = AddObjectWindow("ball", sim)
    form.show()
    app.processEvents()
    for box in (form.mass_text_edit, form.elasticity_text_edit, form.x_text_edit):
        assert box.viewport().width() >= box.width() - 4  # only the frame, no scrollbar
    form.close()
