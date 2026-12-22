"""The engine's Scene: boundaries, names, objects, forces, gravity, properties, cannons and measurements."""
import math

import pymunk
import pytest

from engine import (GROUND_HEIGHT, PLANET_GRAVITY, Ball, Block, Cannon, Projectile, Scene,
                    resolve_vector)

DT = 1 / 60


@pytest.fixture
def scene():
    return Scene(32, 18)


def add_ball(scene, **overrides):
    values = dict(position=(4.0, 10.0), radius=0.5, mass=2.0, elasticity=0.5, friction=0.5)
    values.update(overrides)
    return scene.add_ball(**values)


def add_block(scene, **overrides):
    values = dict(position=(8.0, 10.0), width=1.0, height=0.5, mass=2.0, elasticity=0.5, friction=0.5)
    values.update(overrides)
    return scene.add_block(**values)


def run(scene, seconds):
    for _ in range(round(seconds / DT)):
        scene.step(DT)


# ---- The scene and its boundaries ------------------------------------------------------------------------------

def test_boundaries_surround_the_scene(scene):
    bounds = {b.name: b.shape.cache_bb() for b in scene.boundaries}
    assert list(bounds) == ["Platform", "Ceiling", "Left wall", "Right wall"]
    ground = bounds["Platform"]
    # the sides that face into the scene; out of sight, each carries on well past the scene's edges every other way
    assert ground.top == pytest.approx(5)
    assert bounds["Ceiling"].bottom == pytest.approx(17.95)
    assert bounds["Left wall"].right == pytest.approx(0.05) and bounds["Right wall"].left == pytest.approx(31.95)
    for name, inner_side in (("Platform", "top"), ("Ceiling", "bottom"), ("Left wall", "right"), ("Right wall", "left")):
        outer = {"left": bounds[name].left < -30, "bottom": bounds[name].bottom < -30,
                 "right": bounds[name].right > 62, "top": bounds[name].top > 48}
        del outer[inner_side]
        assert all(outer.values()), name
    # their positions and sizes are those of the parts at the scene's edges
    assert [(b.position, b.size) for b in scene.boundaries] == [((16, 2.5), (32, 5)), ((16, 18), (32, 0.1)),
                                                                ((0, 9), (0.1, 18)), ((32, 9), (0.1, 18))]
    assert scene.ground is scene.boundaries[0]
    assert scene.ground_top == GROUND_HEIGHT == 5.0
    assert all((b.elasticity, b.friction) == (0.5, 0.5) for b in scene.boundaries)


def test_scene_size_is_in_metres(scene):
    assert (scene.width, scene.height) == (32, 18)
    small = Scene(10, 8)
    assert small.ground.shape.cache_bb().top == pytest.approx(5)
    assert small.find("Right wall").position == (10, 4)


@pytest.mark.parametrize("width, height", [(0, 18), (32, 5), (32, -1), (float("nan"), 18)])
def test_scene_must_be_bigger_than_its_ground(width, height):
    with pytest.raises(ValueError):
        Scene(width, height)


def test_the_lists_are_copies(scene):
    ball = add_ball(scene)
    scene.objects.clear()
    scene.models.append("not a cannon")
    scene.boundaries.clear()
    assert scene.objects == [ball]
    assert scene.models == []
    assert len(scene.boundaries) == 4


# ---- Names ---------------------------------------------------------------------------------------------------

def test_names_start_at_1_in_each_new_scene():
    for _ in range(2):
        scene = Scene(32, 18)
        cannon = scene.add_cannon(16)
        assert (add_ball(scene).name, add_block(scene).name) == ("Ball 1", "Block 1")
        assert (cannon.name, scene.projectile_of(cannon).name) == ("Cannon 1", "Projectile 1")


def test_names_count_up_and_are_not_reused(scene):
    first, second = add_ball(scene), add_ball(scene)
    scene.remove(second)
    assert (first.name, second.name, add_ball(scene).name) == ("Ball 1", "Ball 2", "Ball 3")


def test_a_rejected_object_does_not_use_up_a_name(scene):
    with pytest.raises(ValueError):
        add_ball(scene, mass=0)
    assert add_ball(scene).name == "Ball 1"


def test_find_by_name(scene):
    ball = add_ball(scene)
    cannon = scene.add_cannon(16)
    assert scene.find("Ball 1") is ball
    assert scene.find("Cannon 1") is cannon
    assert scene.find("Left wall") is scene.boundaries[2]
    assert scene.find("Ball 9") is None


# ---- Adding and removing ---------------------------------------------------------------------------------------

def test_add_ball(scene):
    ball = add_ball(scene, position=(4, 10), velocity=(3, -2), radius=0.25, mass=1.5, elasticity=0.8, friction=0.3)
    assert isinstance(ball, Ball) and ball.kind == "Ball"
    assert scene.objects == [ball]
    assert ball.body.space is scene.space
    assert (ball.position, ball.velocity) == ((4, 10), (3, -2))
    assert type(ball.position) is tuple and type(ball.velocity) is tuple
    assert (ball.radius, ball.mass, ball.elasticity, ball.friction) == (0.25, 1.5, 0.8, 0.3)
    assert ball.body.mass == 1.5
    assert ball.body.moment == pytest.approx(1.5 * 0.25 ** 2 / 2)
    assert ball.applied_force == (0, 0)
    assert (ball.show_velocity_vectors, ball.show_force_vectors) == (True, False)


def test_add_block(scene):
    block = add_block(scene, position=(8, 10), width=2, height=0.5, mass=3)
    assert isinstance(block, Block) and block.kind == "Block"
    assert (block.width, block.height, block.mass) == (2, 0.5, 3)
    bb = block.shape.cache_bb()
    assert (bb.right - bb.left, bb.top - bb.bottom) == pytest.approx((2, 0.5))    # just the size it was given


def run_as_the_app_does(scene, seconds):
    for _ in range(round(seconds * 600)):
        scene.step(1 / 600)


@pytest.mark.parametrize("size", [0.1, 1, 3])
def test_a_block_rests_on_the_ground_not_above_it(scene, size):
    block = add_block(scene, position=(8, GROUND_HEIGHT + size), width=size, height=size, elasticity=0)
    run_as_the_app_does(scene, 3)
    assert block.position[1] - GROUND_HEIGHT == pytest.approx(size / 2, abs=0.003)


@pytest.mark.parametrize("size", [0.1, 1])
def test_blocks_put_on_top_of_each_other_make_a_stack(scene, size):
    blocks = [add_block(scene, position=(8, GROUND_HEIGHT + size * (n + 0.5)), width=size, height=size, elasticity=0)
              for n in range(6)]
    run_as_the_app_does(scene, 4)
    for n, block in enumerate(blocks):
        assert block.position == pytest.approx((8, GROUND_HEIGHT + size * (n + 0.5)), abs=0.01)


@pytest.mark.parametrize("size", [0.1, 1])
@pytest.mark.parametrize("push, topples", [(0.9, False), (1.1, True)])
def test_a_block_topples_when_pushed_as_hard_as_it_should_take(scene, size, push, topples):
    # pushed level at its centre and too rough to slide, a square block topples once the push is more than its weight
    scene.boundaries[0].shape.friction = 5
    block = add_block(scene, position=(8, GROUND_HEIGHT + size / 2), width=size, height=size, mass=2, elasticity=0,
                      friction=5)
    run_as_the_app_does(scene, 0.3)
    scene.apply_force(block, (push * 2 * scene.gravity, 0))
    run_as_the_app_does(scene, 0.7)
    assert (abs(block.angle) > 0.1) is topples


@pytest.mark.parametrize("bad", [dict(mass=0), dict(mass=-1), dict(radius=0), dict(elasticity=-0.1),
                                 dict(friction=-1), dict(mass=float("inf")), dict(mass="2"),
                                 dict(position=(1, 2, 3)), dict(velocity=None)])
def test_add_rejects_impossible_values(scene, bad):
    with pytest.raises(ValueError):
        add_ball(scene, **bad)
    assert scene.objects == []


def test_add_takes_keywords_only(scene):
    with pytest.raises(TypeError):
        scene.add_ball((4, 10), 0.5, 2, 0.5, 0.5)


def test_remove(scene):
    ball, other = add_ball(scene), add_ball(scene)
    scene.remove(ball)
    assert scene.objects == [other]
    assert ball.body.space is None and ball.shape.space is None
    with pytest.raises(ValueError):
        scene.remove(ball)


# ---- Forces and motion -----------------------------------------------------------------------------------------

def test_applied_force_accelerates_the_object(scene):
    scene.gravity = 0
    ball = add_ball(scene, mass=2)
    scene.apply_force(ball, (4, -6))
    run(scene, 1.0)
    assert ball.velocity == pytest.approx((2, -3))  # a = F/m for 1 s
    assert ball.applied_force == (4, -6)            # it stays applied


def test_applying_a_force_adds_to_the_applied_force(scene):
    ball = add_ball(scene)
    scene.apply_force(ball, (3, 4))
    scene.apply_force(ball, (1, -10))
    assert ball.applied_force == (4, -6)
    scene.clear_force(ball)
    assert ball.applied_force == (0, 0)


def test_cleared_force_stops_acting(scene):
    scene.gravity = 0
    ball = add_ball(scene)
    scene.apply_force(ball, (10, 0))
    run(scene, 0.5)
    scene.clear_force(ball)
    speed = ball.velocity[0]
    run(scene, 0.5)
    assert ball.velocity[0] == pytest.approx(speed)


def test_forces_are_only_for_movable_objects(scene):
    with pytest.raises(TypeError):
        scene.apply_force(scene.ground, (1, 0))


def test_step_advances_the_time(scene):
    assert scene.time == 0
    scene.step(0.25)
    scene.step(0.5)
    assert scene.time == pytest.approx(0.75)
    for bad in (0, -1 / 60, float("nan")):
        with pytest.raises(ValueError):
            scene.step(bad)


def test_a_ball_comes_to_rest_on_the_ground(scene):
    ball = add_ball(scene, position=(4, 7), elasticity=0)
    run(scene, 3)
    assert ball.velocity == pytest.approx((0, 0), abs=1e-6)
    assert scene.height_above_ground(ball) == pytest.approx(0, abs=0.0021)  # within pymunk's collision slop


# ---- Gravity -------------------------------------------------------------------------------------------------

def test_gravity_is_earths_by_default_and_positive_downwards(scene):
    assert scene.gravity == 9.8
    assert tuple(scene.space.gravity) == (0, -9.8)


def test_set_gravity(scene):
    scene.gravity = PLANET_GRAVITY["Moon"]
    assert scene.gravity == 1.6
    assert tuple(scene.space.gravity) == (0, -1.6)
    ball = add_ball(scene)
    run(scene, 1)
    assert ball.velocity[1] == pytest.approx(-1.6)
    with pytest.raises(ValueError):
        scene.gravity = "Mars"


def test_planets():
    assert dict(PLANET_GRAVITY) == {"Earth": 9.8, "Moon": 1.6, "Mars": 3.7, "Jupiter": 23.1}
    with pytest.raises(TypeError):
        PLANET_GRAVITY["Pluto"] = 0.6


# ---- Editing properties --------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", [dict(mass=4.0), dict(elasticity=0.9), dict(friction=0.1),
                                    dict(mass=3.0, friction=0.0)])
def test_set_properties_changes_only_those_given(scene, change):
    ball = add_ball(scene, mass=2, elasticity=0.5, friction=0.5)
    scene.set_properties(ball, **change)
    expected = dict(mass=2.0, elasticity=0.5, friction=0.5)
    expected.update(change)
    assert (ball.mass, ball.elasticity, ball.friction) == (expected["mass"], expected["elasticity"],
                                                           expected["friction"])
    assert ball.body.mass == expected["mass"]


def test_set_properties_keeps_the_motion(scene):
    ball = add_ball(scene, velocity=(3, 4))
    scene.set_properties(ball, mass=10)
    assert ball.velocity == (3, 4)


def test_set_properties_checks_everything_before_changing_anything(scene):
    ball = add_ball(scene, mass=2, friction=0.5)
    with pytest.raises(ValueError):
        scene.set_properties(ball, mass=3, friction=-1)
    assert (ball.mass, ball.friction) == (2, 0.5)


def test_a_boundary_has_elasticity_and_friction_but_no_mass(scene):
    scene.set_properties(scene.ground, elasticity=0.9, friction=0.1)
    assert (scene.ground.elasticity, scene.ground.friction) == (0.9, 0.1)
    with pytest.raises(ValueError):
        scene.set_properties(scene.ground, mass=10)


def test_a_cannon_has_no_properties(scene):
    with pytest.raises(TypeError):
        scene.set_properties(scene.add_cannon(16), friction=0.2)


# ---- Cannons -------------------------------------------------------------------------------------------------

def test_add_cannon_with_its_projectile_in_it(scene):
    cannon = scene.add_cannon(16)
    projectile = scene.projectile_of(cannon)
    assert isinstance(cannon, Cannon) and isinstance(projectile, Projectile)
    assert (cannon.x, cannon.angle_degrees) == (16, 0)
    assert scene.models == [cannon]
    assert scene.objects == [projectile]
    assert scene.cannon_projectile_mapping[cannon] is projectile
    assert projectile.position == (16, GROUND_HEIGHT + 0.7)  # resting on the ground at the cannon's centre
    assert (projectile.radius, projectile.mass, projectile.elasticity, projectile.friction) == (0.7, 50, 0.5, 0.5)
    assert projectile.velocity == (0, 0)


def test_a_cannon_has_no_physics_shape(scene):
    cannon = scene.add_cannon(16)
    assert not hasattr(cannon, "body") and not hasattr(cannon, "shape")
    assert len(scene.space.shapes) == len(scene.boundaries) + 1  # only its projectile was added


def test_the_cannon_to_projectile_mapping_is_a_dictionary_you_can_only_read(scene):
    first, second = scene.add_cannon(8), scene.add_cannon(24)
    mapping = scene.cannon_projectile_mapping
    assert dict(mapping) == {first: scene.find("Projectile 1"), second: scene.find("Projectile 2")}
    with pytest.raises(TypeError):
        mapping[first] = None


def test_launch_changes_the_projectiles_velocity_by_the_launch_speed(scene):
    cannon = scene.add_cannon(16)
    projectile = scene.projectile_of(cannon)
    scene.launch(cannon, 30, 10)
    assert projectile.velocity == pytest.approx((10 * math.cos(math.radians(30)), 5))
    assert cannon.angle_degrees == 30
    scene.launch(cannon, 90, 2)  # adds to the velocity it has
    assert projectile.velocity == pytest.approx((10 * math.cos(math.radians(30)), 7))


def test_launch_speed_does_not_depend_on_the_projectiles_mass(scene):
    cannon = scene.add_cannon(16)
    projectile = scene.projectile_of(cannon)
    scene.set_properties(projectile, mass=200)
    scene.launch(cannon, 0, 10)
    assert projectile.velocity == pytest.approx((10, 0))


def test_aim_turns_the_cannon_without_firing(scene):
    cannon = scene.add_cannon(16)
    scene.aim(cannon, 60)
    assert cannon.angle_degrees == 60
    assert scene.projectile_of(cannon).velocity == (0, 0)


def test_reload_puts_the_projectile_back_at_rest_and_level(scene):
    cannon = scene.add_cannon(16)
    projectile = scene.projectile_of(cannon)
    loaded = projectile.position
    scene.launch(cannon, 45, 10)
    run(scene, 2)
    assert projectile.position != pytest.approx(loaded)

    scene.reload(cannon)

    assert projectile.position == loaded
    assert projectile.velocity == (0, 0)
    assert (projectile.angle, projectile.angular_velocity) == (0, 0)
    assert scene.objects == [projectile]


def test_reload_does_not_bring_back_a_projectile_that_left_the_scene(scene):
    cannon = scene.add_cannon(16)
    projectile = scene.projectile_of(cannon)
    scene.remove(projectile)
    scene.reload(cannon)
    assert projectile not in scene.objects and projectile.body.space is None
    assert scene.projectile_of(cannon) is projectile


def test_cannon_methods_refuse_another_scenes_cannon(scene):
    other = Scene(32, 18).add_cannon(16)
    for call in (lambda: scene.launch(other, 45, 10), lambda: scene.reload(other),
                 lambda: scene.aim(other, 10), lambda: scene.projectile_of(other)):
        with pytest.raises(ValueError):
            call()


# ---- Objects leaving the scene ---------------------------------------------------------------------------------

def test_objects_outside_the_scene_are_removed_and_returned(scene):
    inside = add_ball(scene, position=(16, 10))
    outside = [add_ball(scene, position=position) for position in ((-0.1, 10), (32.1, 10), (16, -0.1), (16, 18.1))]
    on_the_edge = add_ball(scene, position=(32, 18))

    assert scene.remove_objects_outside() == outside
    assert scene.objects == [inside, on_the_edge]
    assert all(obj.body.space is None for obj in outside)
    assert scene.remove_objects_outside() == []


def test_a_projectile_that_leaves_the_scene_stays_mapped_to_its_cannon(scene):
    cannon = scene.add_cannon(16)
    projectile = scene.projectile_of(cannon)
    projectile.body.position = (40, 10)
    assert scene.remove_objects_outside() == [projectile]
    assert scene.cannon_projectile_mapping[cannon] is projectile


# ---- Measurements --------------------------------------------------------------------------------------------

def test_measurements_of_a_ball(scene):
    ball = add_ball(scene, position=(4, 10), radius=0.5, mass=2, velocity=(3, 4))
    assert scene.height_above_ground(ball) == 10 - 0.5 - 5     # from its bottom
    assert scene.speed(ball) == pytest.approx(5)
    assert (scene.horizontal_velocity(ball), scene.vertical_velocity(ball)) == (3, 4)  # up positive
    assert scene.kinetic_energy(ball) == pytest.approx(0.5 * 2 * 25)
    assert scene.gravitational_potential_energy(ball) == pytest.approx(2 * 9.8 * 4.5)


def test_height_of_a_block_and_a_projectile_is_from_their_bottom(scene):
    block = add_block(scene, position=(8, 10), height=0.5)
    projectile = scene.projectile_of(scene.add_cannon(16))
    assert scene.height_above_ground(block) == 10 - 0.25 - 5
    assert scene.height_above_ground(projectile) == pytest.approx(0)  # resting in its cannon


def test_potential_energy_uses_the_scenes_gravity(scene):
    ball = add_ball(scene, position=(4, 10), radius=0.5, mass=2)
    scene.gravity = PLANET_GRAVITY["Jupiter"]
    assert scene.gravitational_potential_energy(ball) == pytest.approx(2 * 23.1 * 4.5)


def test_measurements_are_keyed_as_the_graph_names_them_and_not_rounded(scene):
    ball = add_ball(scene, position=(4, 10 + 1 / 3), velocity=(1 / 3, 0))
    measured = scene.measurements(ball)
    assert list(measured) == ["Height", "Velocity", "Vertical velocity", "Horizontal velocity", "Kinetic energy",
                              "Gravitational potential energy"]
    assert measured["Height"] == pytest.approx(4.5 + 1 / 3, abs=1e-12)
    assert measured["Horizontal velocity"] == 1 / 3
    assert all(type(value) is float for value in measured.values())


def test_measurements_are_only_for_movable_objects(scene):
    with pytest.raises(TypeError):
        scene.measurements(scene.ground)


# ---- Vectors -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("angle, expected", [(0, (10, 0)), (90, (0, 10)), (180, (-10, 0)), (-90, (0, -10)),
                                             (45, (10 / math.sqrt(2), 10 / math.sqrt(2)))])
def test_resolve_vector_measures_angles_anticlockwise_from_the_right(angle, expected):
    assert resolve_vector(10, angle) == pytest.approx(expected, abs=1e-12)


def test_vectors_come_back_as_plain_tuples_even_when_zero(scene):
    ball = add_ball(scene)
    assert isinstance(ball.body.velocity, pymunk.Vec2d) and not ball.body.velocity  # the trap: zero is false
    assert type(ball.velocity) is tuple and ball.velocity == (0.0, 0.0)
