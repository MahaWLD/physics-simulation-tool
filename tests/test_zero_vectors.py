"""Vector components smaller than 0.0001 get no arrowhead and no label.

Drawing is intercepted headlessly: pygame.draw.polygon (arrowheads) and the font's
render (labels) are replaced with recorders, then the arrows are drawn as the simulator draws them.
"""
import pygame
import pytest

from helpers import ball_data
from scene_drawing import SceneDrawer


class _RecordingFont:
    """Stands in for a pygame font, recording every label rendered."""

    def __init__(self, labels):
        self._labels = labels

    def render(self, text, antialias, colour):
        self._labels.append(text)
        return pygame.Surface((10, 10))

    def size(self, text):  # labels are measured, to place them, before they are rendered
        return 10 * len(text), 10


@pytest.fixture
def drawn(monkeypatch):
    """Record arrowheads and labels drawn by the simulation."""
    record = {"arrowheads": [], "labels": []}
    monkeypatch.setattr(pygame.draw, "polygon",
                        lambda surface, colour, points, *args: record["arrowheads"].append(points))
    monkeypatch.setattr(pygame.font, "SysFont", lambda *args, **kwargs: _RecordingFont(record["labels"]))
    return record


def _add_ball(sim, vx, vy):
    return sim.add_object(ball_data(initial_velocity_x=vx, initial_velocity_y=vy), resolved=True)


def _draw(sim, ball, shown):
    """Draw the ball's velocity or force arrows, with a drawer made after the font was replaced, so that its labels
    are recorded."""
    ball.show_velocity_vectors, ball.show_force_vectors = shown == "velocity", shown == "force"
    SceneDrawer(sim.transform).draw_vectors(pygame.Surface((1600, 900)), sim.scene)


def test_ball_at_rest_has_no_velocity_arrowheads_or_labels(sim, drawn):
    ball = _add_ball(sim, 0, 0)
    _draw(sim, ball, "velocity")
    assert drawn["arrowheads"] == []
    assert drawn["labels"] == []


@pytest.mark.parametrize("vx, vy", [(3, 0), (-3, 0), (0, 4), (0, -4)],
                         ids=["right", "left", "up", "down"])
def test_single_component_draws_one_arrowhead_and_one_label(sim, drawn, vx, vy):
    ball = _add_ball(sim, vx, vy)
    _draw(sim, ball, "velocity")
    assert len(drawn["arrowheads"]) == 1
    assert len(drawn["labels"]) == 1
    assert drawn["labels"][0] == f"{abs(vx or vy):.2f} m/s"


def test_both_components_draw_two_arrowheads_and_two_labels(sim, drawn):
    ball = _add_ball(sim, 3, 4)
    _draw(sim, ball, "velocity")
    assert len(drawn["arrowheads"]) == 2
    assert drawn["labels"] == ["3.00 m/s", "4.00 m/s"]


def test_tiny_component_below_threshold_is_not_drawn(sim, drawn):
    # 0.00005 m/s is below the 0.0001 threshold; the 3 m/s component is drawn as normal
    ball = _add_ball(sim, 3, 0.00005)
    _draw(sim, ball, "velocity")
    assert len(drawn["arrowheads"]) == 1
    assert drawn["labels"] == ["3.00 m/s"]


def test_no_applied_force_draws_only_the_weight(sim, drawn):
    ball = _add_ball(sim, 0, 0)
    _draw(sim, ball, "force")
    # the applied force is zero, so only the (vertical) weight gets an arrowhead and a label
    assert len(drawn["arrowheads"]) == 1
    assert len(drawn["labels"]) == 1
    assert drawn["labels"][0].endswith(" N")
    assert drawn["labels"][0] != "0.00 N"
