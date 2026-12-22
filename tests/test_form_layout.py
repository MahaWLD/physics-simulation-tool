"""The simulator forms fit the side column in both themes: nothing is cut off, nothing overlaps, and the column never
needs to scroll sideways.

Each form is shown in a real side column of the simulator's width, with the simulator's style sheet. Offscreen fonts are
close to the Mac's but not identical, so text must fit with a tenth to spare.
"""
import pytest
from PyQt5.QtCore import QPoint, QRect, Qt
from PyQt5.QtGui import QColor, QFontMetrics
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QScrollArea, QWidget

from helpers import ball_data
from theme import DARK, LIGHT, style_sheet

SPARE = 1.1
COLUMN_WIDTH = 400
FORMS = ["add", "ball", "block", "force", "cannon"]


@pytest.fixture
def show_form(no_memory_clean_up, sim):
    """Return a function that shows a form in the side column."""
    from main import use_light_colours
    from SimulationTabs.object_tab import AddObjectWindow, ObjectTab
    from SimulationTabs.panel import SidePanel
    from SimulationTabs.projectile_input_tab import ProjectileInput
    from SimulationTabs.scene_object_properties_tab import ForceInput

    app = QApplication.instance() or QApplication([])
    style, palette, app_style_sheet = app.style().objectName(), app.palette(), app.styleSheet()
    use_light_colours(app)
    sim.add_object(ball_data(), resolved=True)
    make = {"add": lambda: ObjectTab(sim), "ball": lambda: AddObjectWindow("ball", sim),
            "block": lambda: AddObjectWindow("block", sim), "force": lambda: ForceInput(sim, sim.objects[-1].name),
            "cannon": lambda: ProjectileInput(sim, sim.add_cannon(800))}
    columns = []

    def show(name, theme=LIGHT):
        column = SidePanel()
        columns.append(column)
        column.setStyleSheet(style_sheet(theme))
        column.resize(COLUMN_WIDTH, 700)
        form = make[name]()
        column.show_panel(form)
        app.processEvents()
        return column, form

    yield show
    for column in columns:
        column.close_all()
        column.close()
    app.setStyle(style)  # the QApplication is shared with the other tests
    app.setPalette(palette)
    app.setStyleSheet(app_style_sheet)


def tabs_of(form):
    """Show each of the form's tabs in turn, or just the form if it has none."""
    tabs = getattr(form, "tabWidget", None)
    for index in range(tabs.count() if tabs else 1):
        if tabs:
            tabs.setCurrentIndex(index)
            QApplication.processEvents()
        yield index


def visible(form, kind):
    return [widget for widget in form.findChildren(kind) if widget.isVisible()]


def number_boxes(form):
    from SimulationTabs.number_input import NumberInput
    return visible(form, NumberInput)


def longest_text(box):
    # the longest numbers are at the limits and just inside them, e.g. 999.99 when the most is 1000
    smallest_step = 10 ** -box.decimals()
    values = (box.minimum(), box.maximum(), box.minimum() + smallest_step, box.maximum() - smallest_step)
    return max((box.textFromValue(v) for v in values), key=len)


@pytest.mark.parametrize("name", FORMS)
def test_the_form_fits_the_width_of_the_column(show_form, name):
    column, form = show_form(name)
    room = column.findChild(QScrollArea).viewport()
    for _ in tabs_of(form):
        assert form.minimumSizeHint().width() * SPARE <= room.width()
        assert room.rect().left() <= form.mapTo(room, QPoint(0, 0)).x()
        assert form.mapTo(room, form.rect().topRight()).x() <= room.rect().right()


@pytest.mark.parametrize("name", FORMS)
def test_boxes_show_their_longest_number(show_form, name):
    _, form = show_form(name)
    for _ in tabs_of(form):
        for box in number_boxes(form):
            text = longest_text(box)
            room = box.findChild(QLineEdit).contentsRect().width() - 4  # the line edit's own margins
            assert QFontMetrics(box.font()).horizontalAdvance(text) * SPARE <= room, f"{text!r} doesn't fit"


@pytest.mark.parametrize("name", FORMS)
def test_labels_and_buttons_show_their_whole_text(show_form, name):
    _, form = show_form(name)
    for _ in tabs_of(form):
        for widget in visible(form, QLabel) + visible(form, QPushButton):
            if not widget.text():
                continue
            if isinstance(widget, QLabel) and widget.wordWrap():
                assert widget.heightForWidth(widget.width()) <= widget.height(), f"{widget.text()!r} is cut off"
                continue
            assert widget.sizeHint().width() <= widget.width(), f"{widget.text()!r} is cut off"
            assert widget.sizeHint().height() <= widget.height(), f"{widget.text()!r} is cut off"


@pytest.mark.parametrize("name", FORMS)
def test_nothing_overlaps_or_sticks_out(show_form, name):
    _, form = show_form(name)
    for _ in tabs_of(form):
        for page in [form] + ([form.tabWidget.currentWidget()] if hasattr(form, "tabWidget") else []):
            widgets = [w for w in page.findChildren(QWidget, options=Qt.FindDirectChildrenOnly) if w.isVisible()]
            assert widgets
            for i, widget in enumerate(widgets):
                assert page.rect().contains(widget.geometry()), f"{widget} sticks out"
                for other in widgets[i + 1:]:
                    assert not widget.geometry().intersects(other.geometry()), f"{widget} overlaps {other}"


@pytest.mark.parametrize("name", ["ball", "block", "force", "cannon"])
def test_a_long_message_wraps_and_is_shown_whole(show_form, name):
    _, form = show_form(name)
    label = form.invalid_label
    label.setText("Could not add the ball: a long reason from the physics engine that needs more than a single line")
    QTest.qWait(20)     # the column makes room for it
    assert label.height() > QFontMetrics(label.font()).height() * 1.5
    assert label.heightForWidth(label.width()) <= label.height()


def test_labels_show_units(show_form):
    ball, block, cannon = (show_form(name)[1] for name in ("ball", "block", "cannon"))
    labels = {
        ball.mass_label: "Mass (kg)", ball.radius_label: "Radius (m)",
        block.width_label: "Width (m)", block.height_label: "Height (m)",
        ball.x_label: "Horizontal (m/s)", ball.y_label: "Vertical (m/s)",
        ball.velocity_label_2: "Velocity (m/s)", ball.angle_label: "Angle (°)",
        cannon.angle_label: "Angle (°)", cannon.initial_velocity_label: "Initial velocity (m/s)",
        ball.elasticity_label: "Elasticity", ball.friction_label: "Friction",  # ratios, so no unit
    }
    for label, text in labels.items():
        assert label.text() == text


@pytest.mark.parametrize("name", ["ball", "block", "cannon"])
def test_every_box_has_a_name_for_screen_readers_and_a_label(show_form, name):
    _, form = show_form(name)
    for _ in tabs_of(form):
        buddies = [label.buddy() for label in visible(form, QLabel)]
        for box in number_boxes(form):
            assert box.accessibleName()
            assert box in buddies


def test_boxes_say_their_limits_when_pointed_at(show_form):
    _, form = show_form("force")
    assert form.x_spinbox.toolTip() == "Between -10000 and 10000 N"


@pytest.mark.parametrize("name, tab, boxes", [
    ("ball", 0, ["mass", "radius", "elasticity", "friction", "x", "y"]),
    ("block", 0, ["mass", "width", "height", "elasticity", "friction", "x", "y"]),
    ("ball", 1, ["mass", "radius", "elasticity", "friction", "velocity", "angle"]),
    ("cannon", None, ["angle", "initial_velocity"]),
])
def test_tab_key_follows_the_reading_order(show_form, name, tab, boxes):
    column, form = show_form(name)
    expected = [getattr(form, f"{box}_spinbox") for box in boxes]
    if tab is None:
        expected += [form.fire_button, form.aim_button]
    else:
        form.tabWidget.setCurrentIndex(tab)
        expected.insert(-2, form.tabWidget.tabBar())
        expected.append(form.done_button)
    QApplication.setActiveWindow(column)
    expected[0].setFocus()
    reached = [QApplication.focusWidget()]
    for _ in expected[1:]:
        QTest.keyClick(QApplication.focusWidget(), Qt.Key_Tab)
        reached.append(QApplication.focusWidget())
    assert reached == expected


@pytest.mark.parametrize("name", ["ball", "cannon"])
def test_pictures_are_drawn_in_the_text_colour_and_follow_the_theme(show_form, name):
    from SimulationTabs.diagram import Diagram

    column, form = show_form(name)
    for theme in (LIGHT, DARK, LIGHT):  # the theme can change while the form is open
        column.setStyleSheet(style_sheet(theme))
        for _ in tabs_of(form):
            picture, = visible(form, Diagram)
            image = column.grab(QRect(picture.mapTo(column, QPoint(0, 0)), picture.size())).toImage()
            colours = {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}
            assert QColor(theme.text).name() in colours
