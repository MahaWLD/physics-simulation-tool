"""The simulator forms fit their labels, units and numbers: nothing is cut off and nothing overlaps.

The forms place their widgets at fixed positions, so these tests check those positions against the size of the
text, using the app's own style and light colours (main.use_light_colours). Offscreen fonts are close to the
Mac's but not identical, so text must fit with a tenth to spare.
"""
import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFontMetrics, QPalette
from PyQt5.QtWidgets import QApplication, QLabel, QLineEdit, QWidget

SPARE = 1.1


@pytest.fixture
def app():
    from main import use_light_colours

    app = QApplication.instance() or QApplication([])
    style, palette, style_sheet = app.style().objectName(), QPalette(app.palette()), app.styleSheet()
    use_light_colours(app)
    yield app
    app.setStyle(style)  # the QApplication is shared with the other tests
    app.setPalette(palette)
    app.setStyleSheet(style_sheet)


class FakeCannon:
    angle = 0


@pytest.fixture
def forms(app, sim):
    """Every number form, shown as in the app."""
    from SimulationTabs.object_tab import AddObjectWindow
    from SimulationTabs.projectile_input_tab import ProjectileInput
    from SimulationTabs.scene_object_properties_tab import ForceInput
    from helpers import ball_data

    sim.add_object(ball_data(), resolved=True)
    shown = {"ball": AddObjectWindow("ball", sim), "block": AddObjectWindow("block", sim),
             "force": ForceInput(sim, sim.objects[-1]), "projectile": ProjectileInput(sim, FakeCannon(), "projectile")}
    for form in shown.values():
        form.show()
    app.processEvents()
    yield shown
    for form in shown.values():
        form.close()


def pages(form):
    """The form and each page of its tabs: the widgets that hold labels and boxes at fixed positions."""
    tabs = getattr(form, "tabWidget", None)
    return [form] + ([tabs.widget(i) for i in range(tabs.count())] if tabs else [])


def number_boxes(form):
    from SimulationTabs.number_input import NumberInput
    return form.findChildren(NumberInput)


def longest_text(box):
    # the longest numbers are at the limits and just inside them, e.g. 999.99 when the most is 1000
    smallest_step = 10 ** -box.decimals()
    values = (box.minimum(), box.maximum(), box.minimum() + smallest_step, box.maximum() - smallest_step)
    return max((box.textFromValue(v) for v in values), key=len)


def test_boxes_show_their_longest_number(forms):
    for name, form in forms.items():
        for box in number_boxes(form):
            text = longest_text(box)
            text_width = QFontMetrics(box.font()).horizontalAdvance(text)
            room = box.findChild(QLineEdit).contentsRect().width() - 4  # the line edit's own margins
            assert text_width * SPARE <= room, f"{name}: {text!r} doesn't fit in a {box.width()} px box"


def test_labels_show_their_whole_text(forms):
    for name, form in forms.items():
        for label in form.findChildren(QLabel):
            if not label.text() or label.wordWrap():  # pictures, and the message under the form, which wraps
                continue
            hint = label.sizeHint()
            assert hint.width() * SPARE <= label.width(), f"{name}: {label.text()!r} is cut off"
            assert hint.height() <= label.height(), f"{name}: {label.text()!r} is cut off"


def test_nothing_overlaps_or_sticks_out(forms):
    for name, form in forms.items():
        for page in pages(form):
            widgets = [w for w in page.findChildren(QWidget, options=Qt.FindDirectChildrenOnly) if w.isVisibleTo(page)]
            for i, widget in enumerate(widgets):
                assert page.rect().contains(widget.geometry()), f"{name}: {widget.objectName() or widget} sticks out"
                for other in widgets[i + 1:]:
                    assert not widget.geometry().intersects(other.geometry()), \
                        f"{name}: {getattr(widget, 'text', str)()!r} overlaps {getattr(other, 'text', str)()!r}"


def test_message_under_the_form_has_room_for_two_lines(forms):
    for name, form in forms.items():
        label = form.invalid_label
        label.setText("Could not add the ball: a long reason from the physics engine that needs a second line")
        assert label.wordWrap()
        assert label.heightForWidth(label.width()) <= label.height(), f"{name}: the message is cut off"


def test_labels_show_units(forms):
    ball, block, force, projectile = forms["ball"], forms["block"], forms["force"], forms["projectile"]
    labels = {
        ball.mass_label: "Mass (kg):", ball.radius_label: "Radius (m):",
        block.width_label: "Width (m):", block.height_label: "Height (m):",
        ball.x_label: "Horizontal (m/s):", ball.y_label: "Vertical (m/s):",
        ball.velocity_label_2: "Velocity (m/s):", ball.angle_label: "Angle (°):",
        force.x_label: "Horizontal (N):", force.y_label: "Vertical (N):",
        force.force_label: "Force (N):", force.angle_label: "Angle (°):",
        projectile.angle_label: "Angle (°):", projectile.initial_velocity_label: "Initial velocity (m/s):",
        ball.elasticity_label: "Elasticity:", ball.friction_label: "Friction:",  # ratios, so no unit
    }
    for label, text in labels.items():
        assert label.text() == text


def test_typed_numbers_are_dark_when_the_system_is_dark(app, sim):
    # macOS dark mode gives the app a dark palette; the boxes are white, so their text must stay dark
    from main import use_light_colours
    from SimulationTabs.object_tab import AddObjectWindow

    dark = QPalette()
    for role in (QPalette.Window, QPalette.Base, QPalette.Button):
        dark.setColor(role, QColor("#2d2d2d"))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        dark.setColor(role, QColor("white"))
    app.setPalette(dark)
    use_light_colours(app)

    form = AddObjectWindow("ball", sim)
    for box in number_boxes(form):
        assert box.palette().color(QPalette.Text).lightness() < 60
    form.close()
