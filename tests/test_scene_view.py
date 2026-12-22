"""The scene is drawn at one size and shown at any other: clicks land where they look like they do."""
import pytest
from PyQt5.QtCore import QPoint, QRectF, Qt
from PyQt5.QtGui import QColor
from PyQt5.QtTest import QTest

from scene_view import SceneView, new_scene_surface

SIZES = [(1600, 900), (800, 450), (966, 720), (2400, 1350), (1366, 500)]


@pytest.fixture
def view(qt_app):
    surface = new_scene_surface((1600, 900))
    surface.fill((10, 200, 30))
    view = SceneView(surface)
    yield view
    view.deleteLater()


@pytest.mark.parametrize("size", SIZES)
def test_the_scene_keeps_its_shape_and_is_in_the_middle(view, size):
    view.resize(*size)
    area = view.scene_area()
    assert area.width() / area.height() == pytest.approx(16 / 9)
    assert area.center().x() == pytest.approx(size[0] / 2) and area.center().y() == pytest.approx(size[1] / 2)
    assert QRectF(view.rect()).adjusted(-0.01, -0.01, 0.01, 0.01).contains(area)
    assert area.width() == pytest.approx(size[0]) or area.height() == pytest.approx(size[1])    # as large as fits


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("position", [(5, 5), (400, 300), (1590, 890)])
def test_a_click_gives_the_position_in_the_scene(view, size, position):
    view.resize(*size)
    clicks = []
    view.clicked.connect(lambda x, y: clicks.append((x, y)))
    QTest.mouseClick(view, Qt.LeftButton, pos=view.from_scene(position))
    (click,) = clicks
    # the nearest pixel shown covers more than one of the scene's when it is shown small
    assert click == pytest.approx(position, abs=1 / view.scale)


def test_the_border_beside_the_scene_is_not_part_of_it(view):
    view.resize(1600, 1100)
    assert view.to_scene(QPoint(800, 50)) is None and view.to_scene(QPoint(800, 1050)) is None
    assert view.to_scene(QPoint(800, 550)) == (800, 450)


def test_it_shows_the_surfaces_colours(view):
    view.resize(800, 450)
    assert QColor(view.grab().toImage().pixel(400, 225)).getRgb()[:3] == (10, 200, 30)
