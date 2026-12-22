"""Nothing leaves the scene through its ground, ceiling or walls, whatever the app's forms allow: up to 50 m/s each way
and 10,000 N at a time, on objects from 0.1 m and 0.001 kg, with gravity up to 100 m/s² and perfect bounces."""
import math
from types import SimpleNamespace

import pymunk
import pytest

from engine import BOUNDARY_THICKNESS, GROUND_HEIGHT, Scene

DT = 1 / 600    # the simulator's time step
FACE = BOUNDARY_THICKNESS / 2   # the walls and ceiling reach this far into the scene
DIRECTIONS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)]


@pytest.fixture
def scene():
    """The app's scene, with boundaries that lose no energy."""
    scene = Scene(32, 18)
    for boundary in scene.boundaries:
        scene.set_properties(boundary, elasticity=1)
    return scene


def add(scene, kind, position, *, size=0.1, velocity=(0, 0), mass=1.0, elasticity=1.0):
    values = dict(position=position, velocity=velocity, mass=mass, elasticity=elasticity, friction=0.5)
    if kind == "ball":
        return scene.add_ball(radius=size, **values)
    width, height = size if isinstance(size, tuple) else (size, size)
    return scene.add_block(width=width, height=height, **values)


def run_and_check(scene, seconds):
    """Run the scene, checking after every step that every object is in it and can be measured."""
    objects = scene.objects
    for _ in range(round(seconds / DT)):
        scene.step(DT)
        for obj in objects:
            x, y = obj.position
            assert 0 < x < scene.width and 0 < y < scene.height, f"{obj.name} left the scene at {scene.time:.3f} s"
            assert all(math.isfinite(value) for value in scene.measurements(obj).values())
    assert scene.remove_objects_outside() == []


@pytest.mark.parametrize("kind", ["ball", "block"])
@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("gravity", [9.8, 100])
def test_the_fastest_small_objects_stay_in(scene, kind, direction, gravity):
    scene.gravity = gravity
    for i in range(6):  # spread out, so they reach the walls at different points in a step
        add(scene, kind, (3 + 5.017 * i, 7 + 1.713 * i), velocity=(50 * direction[0], 50 * direction[1]))
    run_and_check(scene, 0.8)


@pytest.mark.parametrize("kind", ["ball", "block"])
@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("times", [1, 20])
def test_the_largest_force_on_the_lightest_object_keeps_it_in(scene, kind, direction, times):
    obj = add(scene, kind, (16.3, 11.2), mass=0.001)
    for _ in range(times):  # each one adds to the last
        scene.apply_force(obj, (10000 * direction[0], 10000 * direction[1]))
    run_and_check(scene, 0.5)


def test_an_object_pushed_hard_into_a_wall_rests_against_it(scene):
    ball = add(scene, "ball", (30, 6), mass=0.001, elasticity=0)
    scene.apply_force(ball, (10000, 0))
    run_and_check(scene, 1)
    assert ball.position[0] == pytest.approx(32 - FACE - ball.radius, abs=0.05)
    assert abs(ball.velocity[0]) < 0.01


@pytest.mark.parametrize("light, heavy, height, speed", [("ball", "block", 5.8, 5), ("ball", "block", 5.8, 50),
                                                         ("block", "block", 5.8, 5), ("block", "block", 5.8, 50)])
def test_a_light_object_is_not_crushed_out_through_a_wall_by_a_heavy_one(light, heavy, height, speed):
    scene = Scene(32, 18)
    add(scene, light, (0.3, height), mass=0.001, elasticity=0)
    pusher = add(scene, heavy, (3.5, 6.1), size=1, velocity=(-speed, 0), mass=10000, elasticity=0)
    scene.apply_force(pusher, (-10000, 0))
    run_and_check(scene, 1)


@pytest.mark.parametrize("kind, size", [("ball", 0.1), ("ball", 5), ("block", 0.1), ("block", 5), ("block", (30, 12))])
@pytest.mark.parametrize("position", [(16, 0.1), (0.3, 1), (31.7, 2.6), (0.02, 10), (31.98, 10), (16, 17.98),
                                      (0.02, 0.1), (31.98, 17.98)])
def test_an_object_placed_in_the_ground_or_a_wall_is_pushed_into_the_scene(kind, size, position):
    scene = Scene(32, 18)
    scene.gravity = 0
    obj = add(scene, kind, position, size=size, elasticity=0)
    run_and_check(scene, 1.5)
    # it has moved most of the way in from where it was clicked
    middle = SimpleNamespace(x=16, y=(GROUND_HEIGHT + 18) / 2)
    half = (size, size) if kind == "ball" else tuple(s / 2 for s in (size if isinstance(size, tuple) else (size, size)))

    def overlap(x, y):
        return max(half[0] + FACE - x, x + half[0] - 32 + FACE, half[1] + GROUND_HEIGHT - y, y + half[1] - 18 + FACE)

    assert overlap(*obj.position) < max(0.15, 0.2 * overlap(*position))
    assert math.dist(obj.position, (middle.x, middle.y)) < math.dist(position, (middle.x, middle.y))


def test_repeated_launches_keep_the_projectile_in(scene):
    cannon = scene.add_cannon(16)
    for angle in range(0, 181, 20):
        scene.launch(cannon, angle, 50)     # each launch adds to the velocity it has
        run_and_check(scene, 0.2)


def test_objects_put_back_by_a_restart_or_undo_stay_in_too(scene):
    ball = add(scene, "ball", (16, 11), mass=0.001)
    scene.apply_force(ball, (10000, 3000))
    start, description = scene.snapshot(), scene.describe(ball)
    run_and_check(scene, 0.2)
    scene.restore(start)
    run_and_check(scene, 0.2)
    scene.remove(ball)
    scene.add_from(description)     # as undoing a delete does
    run_and_check(scene, 0.2)
    scene.remove(scene.find("Ball 1"))
    scene.restore(start)            # a new object, made from the snapshot
    run_and_check(scene, 0.2)


def test_the_boundaries_look_as_thick_as_they_are_in_the_scene(window, monkeypatch):
    """They reach further out than the edge of the screen, which mustn't change how they are drawn."""
    import pygame
    from conftest import PROJECT_ROOT
    from scene_drawing import SceneDrawer, ScreenTransform

    monkeypatch.chdir(PROJECT_ROOT)     # the cannon's image is loaded from there
    pictures = []
    for plain in (False, True):
        scene = Scene(32, 18)
        if plain:   # boxes that stop at their size
            for boundary in scene.boundaries:
                scene.space.remove(boundary.shape)
                scene.space.add(pymunk.Poly.create_box(boundary.body, boundary.size))
        surface = pygame.Surface((1600, 900))
        surface.fill((180, 206, 222))
        SceneDrawer(ScreenTransform.for_scene(scene)).draw_scene(surface, scene)
        pictures.append(pygame.image.tostring(surface, "RGB"))
    assert pictures[0] == pictures[1]
