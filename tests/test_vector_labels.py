"""Velocity and force labels stay clear of each other, the object and the arrows, and are readable on the grid.

The simulation's drawer draws onto a recording surface, so every label blitted is captured with its rectangle; the
arrows are captured by wrapping pygame.draw.line and pygame.draw.polygon. Each draw call still really draws.
"""
from dataclasses import replace
from itertools import combinations

import pygame
import pytest

from helpers import ball_data, block_data

SCREEN = pygame.Rect(0, 0, 1600, 900)
GRID_BLUE = (43, 90, 179)


class RecordingSurface(pygame.Surface):
    """A drawing surface that remembers the rectangle of everything blitted onto it."""

    def __init__(self, size):
        super().__init__(size)
        self.blitted = []

    def blit(self, source, dest, *args, **kwargs):
        topleft = dest.topleft if isinstance(dest, pygame.Rect) else dest
        self.blitted.append(pygame.Rect(topleft, source.get_size()))
        return super().blit(source, dest, *args, **kwargs)


@pytest.fixture
def arrows(monkeypatch):
    """Rectangles covering every arrow line and arrowhead drawn."""
    drawn = []
    original_line, original_polygon = pygame.draw.line, pygame.draw.polygon

    def record_line(surface, colour, start, end, width=1):
        (x1, y1), (x2, y2) = start, end
        half = width // 2
        drawn.append(pygame.Rect(round(min(x1, x2)) - half, round(min(y1, y2)) - half,
                                 round(abs(x2 - x1)) + 2 * half + 1, round(abs(y2 - y1)) + 2 * half + 1))
        return original_line(surface, colour, start, end, width)

    def record_polygon(surface, colour, points, *args, **kwargs):
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        drawn.append(pygame.Rect(round(min(xs)), round(min(ys)), round(max(xs) - min(xs)), round(max(ys) - min(ys))))
        return original_polygon(surface, colour, points, *args, **kwargs)

    monkeypatch.setattr(pygame.draw, "line", record_line)
    monkeypatch.setattr(pygame.draw, "polygon", record_polygon)
    return drawn


def object_rect(sim, obj):
    """The screen rectangle the object covers, from pymunk's own bounding box in metres."""
    bb = obj.shape.cache_bb()
    left, top = sim.transform.world_to_screen((bb.left, bb.top))
    right, bottom = sim.transform.world_to_screen((bb.right, bb.bottom))
    return pygame.Rect(left, top, right - left, bottom - top)


def draw_labels(sim, data, force=None, angle=0.0, surface=None):
    """Add an object turned to angle (radians, anticlockwise) and draw its velocity arrows, and its force arrows
    if a force (N, up positive) is given, onto surface or a new recording surface.

    Returns the object and the rectangles of the labels drawn, in drawing order."""
    obj = sim.add_object(data, resolved=True)
    if angle:
        now = sim.scene.snapshot()
        sim.scene.restore(replace(now, objects=tuple(replace(d, angle=angle) for d in now.objects)))
    obj.show_force_vectors = force is not None
    if force:
        sim.apply_force_to_object(obj, {"force_x": force[0], "force_y": force[1]}, resolved=True)
    surface = surface if surface is not None else RecordingSurface(SCREEN.size)
    surface.fill(GRID_BLUE)
    sim.drawer.draw_vectors(surface, sim.scene)
    return obj, list(surface.blitted)


def expected_label_count(data, force):
    velocity = (data["initial_velocity_x"], data["initial_velocity_y"])
    count = sum(1 for v in velocity if abs(v) > 0.0001)
    if force is not None:
        count += sum(1 for f in force if abs(f) > 0.0001) + 1  # plus the weight, which always has a label
    return count


OBJECTS = {
    "ball moving right and up": (ball_data(initial_velocity_x=3, initial_velocity_y=4), 0.0),
    "ball moving left and down": (ball_data(initial_velocity_x=-3, initial_velocity_y=-4), 0.0),
    "ball moving right and down": (ball_data(initial_velocity_x=3, initial_velocity_y=-4), 0.0),
    "ball moving left and up": (ball_data(initial_velocity_x=-3, initial_velocity_y=4), 0.0),
    "slow ball": (ball_data(initial_velocity_x=0.2, initial_velocity_y=-0.1), 0.0),
    "fast ball": (ball_data(position=(500, 300), initial_velocity_x=20, initial_velocity_y=-15), 0.0),
    "tiny ball": (ball_data(radius=0.1, initial_velocity_x=2, initial_velocity_y=1), 0.0),
    "large ball": (ball_data(radius=1.5, initial_velocity_x=-4, initial_velocity_y=3), 0.0),
    "ball moving straight down": (ball_data(initial_velocity_x=0, initial_velocity_y=-5), 0.0),
    "block": (block_data(initial_velocity_x=5, initial_velocity_y=-2), 0.0),
    "rotated block": (block_data(initial_velocity_x=-2, initial_velocity_y=3), 0.6),
    "wide flat block": (block_data(width=3.0, height=0.3, initial_velocity_x=-1.5, initial_velocity_y=6), 0.0),
    "small block": (block_data(width=0.3, height=0.3, initial_velocity_x=8, initial_velocity_y=0), 0.0),
}

FORCES = {
    "velocity only": None,
    "weight only": (0, 0),
    "force up and right": (150, 100),
    "force down and left": (-150, -300),
    "force right": (400, 0),
}


@pytest.mark.parametrize("force", FORCES.values(), ids=FORCES.keys())
@pytest.mark.parametrize("data, angle", OBJECTS.values(), ids=OBJECTS.keys())
def test_labels_clear_of_each_other_the_object_and_the_arrows(sim, arrows, data, angle, force):
    obj, labels = draw_labels(sim, data, force, angle)

    assert len(labels) == expected_label_count(data, force)
    for first, second in combinations(labels, 2):
        assert not first.colliderect(second), f"labels overlap: {first} and {second}"
    for label in labels:
        assert not label.colliderect(object_rect(sim, obj)), f"label {label} covers the object"
        for arrow in arrows:
            assert not label.colliderect(arrow), f"label {label} covers an arrow {arrow}"


def test_labels_sit_near_the_tips_of_their_arrows(sim):
    # a ball moving right at 3 m/s and up at 4 m/s: arrows 30 px right and 40 px up from the centre (400, 300)
    obj, (horizontal, vertical) = draw_labels(sim, ball_data(initial_velocity_x=3, initial_velocity_y=4))
    assert horizontal.left > 400 + 25 and horizontal.left < 400 + 60 and horizontal.top < 300 < horizontal.bottom
    assert vertical.bottom < 300 - 40 and vertical.bottom > 300 - 70 and vertical.left < 400 < vertical.right


@pytest.mark.parametrize("position, velocity", [((1450, 300), (30, 0)), ((150, 300), (-30, 0)),
                                                ((400, 80), (0, 10)), ((400, 600), (0, -40))],
                         ids=["right edge", "left edge", "top edge", "bottom edge"])
def test_labels_stay_on_screen_when_the_arrow_runs_off_it(sim, position, velocity):
    data = ball_data(position=position, initial_velocity_x=velocity[0], initial_velocity_y=velocity[1])
    obj, labels = draw_labels(sim, data)
    assert len(labels) == 1
    assert SCREEN.contains(labels[0])
    assert not labels[0].colliderect(object_rect(sim, obj))


@pytest.mark.parametrize("data, force", [
    (block_data(position=(1570, 400)), (200, 0)),
    (block_data(position=(30, 400)), (-200, 0)),
    (ball_data(position=(40, 450), initial_velocity_x=-12, initial_velocity_y=2), (-200, 0)),
    (ball_data(position=(1560, 40), radius=0.3, initial_velocity_x=10, initial_velocity_y=10), (100, 100)),
], ids=["block pushed against the right wall", "block pushed against the left wall",
        "ball moving off the left edge", "ball moving off the top right corner"])
def test_labels_stay_on_screen_near_the_edges(sim, arrows, data, force):
    obj, labels = draw_labels(sim, data, force)
    assert len(labels) == expected_label_count(data, force)
    for first, second in combinations(labels, 2):
        assert not first.colliderect(second)
    for label in labels:
        assert SCREEN.contains(label), f"label {label} is off screen"
        assert not label.colliderect(object_rect(sim, obj))
        assert label.collidelist(arrows) == -1


def test_labels_have_a_light_background_on_the_grid(sim):
    surface = RecordingSurface(SCREEN.size)
    obj, labels = draw_labels(sim, ball_data(initial_velocity_x=3, initial_velocity_y=4), force=(150, 100),
                              surface=surface)
    for label in labels:
        # just inside the label's left edge, in the padding beside the text
        r, g, b, *_ = surface.get_at((label.left + 3, label.centery))
        assert min(r, g, b) > 190, f"label background at {label} is {(r, g, b)}, not light"
