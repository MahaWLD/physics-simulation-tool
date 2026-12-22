"""The app always uses its own colours, even when the system (e.g. macOS dark mode) is dark.

Pages outside the simulator were designed light, and many set only some colours (a white input box but not its text
colour), so a dark system palette made typed text white on white. The simulator has a light and a dark theme of its own.
"""
import pytest
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtWidgets import QApplication, QVBoxLayout, QWidget

from theme import DARK, LIGHT, style_sheet


@pytest.fixture
def app(no_memory_clean_up):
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


@pytest.mark.parametrize("theme", [LIGHT, DARK], ids=["light", "dark"])
def test_typed_text_stands_out_from_its_box_in_both_themes(app, sim, theme):
    from main import use_light_colours
    from SimulationTabs.object_tab import AddObjectWindow

    app.setPalette(dark_palette())
    use_light_colours(app)

    page = QWidget()
    page.setStyleSheet(style_sheet(theme))
    form = AddObjectWindow("ball", sim)
    QVBoxLayout(page).addWidget(form)
    page.show()
    app.processEvents()
    for box in (form.mass_spinbox, form.x_spinbox):
        text = box.palette().color(QPalette.Text)
        # beside the number, away from the text, the border and the arrows
        background = box.grab().toImage().pixelColor(box.width() // 2, box.height() // 2)
        assert text.name() == theme.text and background.name() == theme.field
        assert abs(text.lightness() - background.lightness()) > 120
    page.close()
