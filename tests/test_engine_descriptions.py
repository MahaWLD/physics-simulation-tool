"""Describing objects, snapshots of a whole scene, restoring them, and converting both to plain data."""
import dataclasses
import json

import pymunk
import pytest

from engine import CannonDescription, ObjectDescription, Scene, SceneSnapshot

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


def busy_scene():
    """A scene with every kind of object, moving, turning, pushed, edited and with its vectors switched about."""
    scene = Scene(32, 18)
    ball = add_ball(scene, velocity=(3, 4))
    block = add_block(scene, velocity=(-2, 1))
    scene.apply_force(ball, (5, 0))
    scene.set_properties(block, mass=3.5, elasticity=0.2, friction=0.9)
    block.show_velocity_vectors, block.show_force_vectors = False, True
    cannon = scene.add_cannon(16)
    scene.launch(cannon, 60, 12)
    scene.gravity = 3.7
    run(scene, 0.5)
    return scene


def plain_leaves(data):
    """Every value in nested dictionaries and lists that isn't itself a dictionary or list."""
    if isinstance(data, dict):
        return [leaf for value in data.values() for leaf in plain_leaves(value)]
    if isinstance(data, list):
        return [leaf for value in data for leaf in plain_leaves(value)]
    return [data]


# ---- ObjectDescription ---------------------------------------------------------------------------------------

def test_describe_a_ball(scene):
    ball = add_ball(scene, position=(4, 10), velocity=(3, 4), radius=0.25, mass=1.5, elasticity=0.8, friction=0.3)
    ball.body.angle, ball.body.angular_velocity = 0.5, -2.0
    scene.apply_force(ball, (1, 2))
    ball.show_force_vectors = True

    assert scene.describe(ball) == ObjectDescription(
        kind="Ball", name="Ball 1", position=(4, 10), velocity=(3, 4), angle=0.5, angular_velocity=-2.0,
        mass=1.5, elasticity=0.8, friction=0.3, radius=0.25, applied_force=(1, 2),
        show_velocity_vectors=True, show_force_vectors=True)


def test_describe_a_block_and_a_projectile(scene):
    block = add_block(scene, width=2, height=0.5)
    projectile = scene.projectile_of(scene.add_cannon(16))
    described_block, described_projectile = scene.describe(block), scene.describe(projectile)
    assert (described_block.kind, described_block.width, described_block.height, described_block.radius) == \
           ("Block", 2, 0.5, None)
    assert (described_projectile.kind, described_projectile.name, described_projectile.radius) == \
           ("Projectile", "Projectile 1", 0.7)


def test_a_description_is_plain_unchangeable_data(scene):
    description = scene.describe(add_ball(scene))
    for name in ("position", "velocity", "applied_force"):
        assert type(getattr(description, name)) is tuple  # not a pymunk Vec2d
    assert all(not isinstance(getattr(description, f.name), (pymunk.Body, pymunk.Shape, pymunk.Vec2d))
               for f in dataclasses.fields(description))
    with pytest.raises(dataclasses.FrozenInstanceError):
        description.mass = 5


def test_a_description_normalises_its_values():
    description = ObjectDescription(kind="Ball", name="Ball 1", position=pymunk.Vec2d(1, 2), mass=2,
                                    elasticity=1, friction=0, radius=1, velocity=[0, 0])
    assert description.position == (1.0, 2.0) and type(description.position) is tuple
    assert description.velocity == (0.0, 0.0) and type(description.velocity) is tuple
    assert type(description.mass) is float


@pytest.mark.parametrize("bad", [
    dict(kind="Cannon"), dict(name=""), dict(mass=0), dict(elasticity=-1), dict(position=(1,)),
    dict(radius=None), dict(width=1.0), dict(angle=float("nan")), dict(show_force_vectors="yes"),
])
def test_a_description_refuses_impossible_values(bad):
    values = dict(kind="Ball", name="Ball 1", position=(1, 2), mass=2, elasticity=0.5, friction=0.5, radius=0.5)
    values.update(bad)
    with pytest.raises(ValueError):
        ObjectDescription(**values)


def test_a_block_description_needs_a_width_and_height_and_no_radius():
    values = dict(kind="Block", name="Block 1", position=(1, 2), mass=2, elasticity=0.5, friction=0.5)
    with pytest.raises(ValueError):
        ObjectDescription(**values, width=1)
    with pytest.raises(ValueError):
        ObjectDescription(**values, width=1, height=1, radius=1)
    assert ObjectDescription(**values, width=1, height=1).dimensions == {"width": 1, "height": 1}


# ---- add_from ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("make", [add_ball, add_block, lambda s: s.projectile_of(s.add_cannon(16))],
                         ids=["ball", "block", "projectile"])
def test_describe_then_add_from_recreates_the_object_exactly(scene, make):
    original = make(scene)
    scene.apply_force(original, (3, -1))
    original.body.angular_velocity = 1.5
    scene.set_properties(original, mass=4, elasticity=0.7, friction=0.2)
    original.show_velocity_vectors = False
    run(scene, 0.3)
    description = scene.describe(original)

    other = Scene(32, 18)
    copy = other.add_from(description)

    assert type(copy) is type(original) and copy is not original
    assert other.describe(copy) == description
    assert copy.body.mass == original.body.mass and copy.body.moment == pytest.approx(original.body.moment)
    assert other.objects == [copy] and copy.body.space is other.space


def test_a_recreated_object_moves_exactly_as_the_original(scene):
    original = add_ball(scene, velocity=(3, 8))
    scene.apply_force(original, (2, 1))
    run(scene, 0.25)
    other = Scene(32, 18)
    copy = other.add_from(scene.describe(original))

    run(scene, 1)
    run(other, 1)

    assert copy.position == original.position and copy.velocity == original.velocity


def test_add_from_keeps_the_name_and_moves_the_count_past_it(scene):
    description = scene.describe(add_ball(scene))
    other = Scene(32, 18)
    assert other.add_from(dataclasses.replace(description, name="Ball 7")).name == "Ball 7"
    assert add_ball(other).name == "Ball 8"

    projectile = dataclasses.replace(description, kind="Projectile", name="Projectile 3")
    other.add_from(projectile)
    assert other.projectile_of(other.add_cannon(16)).name == "Projectile 4"


def test_add_from_with_a_name_of_your_own_leaves_the_count_alone(scene):
    description = scene.describe(add_ball(scene))
    other = Scene(32, 18)
    assert other.add_from(dataclasses.replace(description, name="Red ball")).name == "Red ball"
    assert add_ball(other).name == "Ball 1"


def test_add_from_refuses_a_name_already_in_use(scene):
    ball = add_ball(scene)
    for name in ("Ball 1", "Platform"):
        with pytest.raises(ValueError):
            scene.add_from(dataclasses.replace(scene.describe(ball), name=name))
    assert scene.objects == [ball]


# ---- Snapshot and restore ------------------------------------------------------------------------------------

def test_snapshot_holds_everything_that_changes():
    scene = busy_scene()
    snapshot = scene.snapshot()
    assert [d.name for d in snapshot.objects] == ["Ball 1", "Block 1", "Projectile 1"]
    assert snapshot.cannons == (CannonDescription(name="Cannon 1", x=16, angle_degrees=60,
                                                  projectile_name="Projectile 1"),)
    assert snapshot.gravity == 3.7
    assert snapshot.time == pytest.approx(0.5)
    assert snapshot.objects[0] == scene.describe(scene.find("Ball 1"))


def test_restore_updates_objects_in_place():
    scene = busy_scene()
    snapshot = scene.snapshot()
    ball, block, projectile = scene.objects
    cannon = scene.models[0]

    run(scene, 1)
    scene.set_properties(block, mass=9, friction=0.1)
    scene.clear_force(ball)
    block.show_force_vectors = False
    scene.aim(cannon, 10)
    scene.gravity = 23.1
    assert scene.snapshot() != snapshot

    scene.restore(snapshot)

    assert scene.objects == [ball, block, projectile]
    assert all(a is b for a, b in zip(scene.objects, (ball, block, projectile)))  # the same objects
    assert scene.models[0] is cannon and scene.projectile_of(cannon) is projectile
    assert scene.snapshot() == snapshot
    assert (scene.gravity, scene.time) == (3.7, snapshot.time)


def test_restore_recreates_removed_objects():
    scene = busy_scene()
    snapshot = scene.snapshot()
    ball = scene.find("Ball 1")
    scene.remove(ball)

    scene.restore(snapshot)

    recreated = scene.find("Ball 1")
    assert recreated is not None and recreated is not ball
    assert [obj.name for obj in scene.objects] == ["Ball 1", "Block 1", "Projectile 1"]  # in the same order
    assert recreated.body.space is scene.space
    assert scene.snapshot() == snapshot


def test_restore_removes_objects_added_since():
    scene = busy_scene()
    snapshot = scene.snapshot()
    added = add_ball(scene)
    cannon = scene.add_cannon(4)
    projectile = scene.projectile_of(cannon)

    scene.restore(snapshot)

    assert added not in scene.objects and added.body.space is None
    assert cannon not in scene.models and cannon not in scene.cannon_projectile_mapping
    assert projectile.body.space is None
    assert scene.snapshot() == snapshot
    assert add_ball(scene).name == "Ball 3"  # names are not reused


def test_restore_puts_back_gravity_and_time(scene):
    snapshot = scene.snapshot()
    scene.gravity = 1.6
    run(scene, 2)
    scene.restore(snapshot)
    assert (scene.gravity, scene.time) == (9.8, 0)


def test_restore_resizes_an_object_in_place(scene):
    ball = add_ball(scene, radius=0.5)
    description = dataclasses.replace(scene.describe(ball), radius=1.25)
    snapshot = dataclasses.replace(scene.snapshot(), objects=(description,))

    scene.restore(snapshot)

    assert scene.objects == [ball] and ball.radius == 1.25
    assert ball.shape.radius == 1.25 and ball.shape.space is scene.space
    assert len(scene.space.shapes) == len(scene.boundaries) + 1  # the old shape was taken out
    assert scene.describe(ball) == description


def test_restore_replaces_an_object_whose_kind_has_changed(scene):
    ball = add_ball(scene)
    block = dataclasses.replace(scene.describe(ball), kind="Block", radius=None, width=1, height=1)
    scene.restore(dataclasses.replace(scene.snapshot(), objects=(block,)))
    replacement = scene.find("Ball 1")
    assert replacement.kind == "Block" and ball.body.space is None


def test_restore_into_a_new_scene():
    scene = busy_scene()
    snapshot = scene.snapshot()
    other = Scene(32, 18)

    other.restore(snapshot)

    assert other.snapshot() == snapshot
    cannon = other.find("Cannon 1")
    assert other.projectile_of(cannon) is other.find("Projectile 1")
    assert (add_ball(other).name, add_block(other).name) == ("Ball 2", "Block 2")
    other_cannon = other.add_cannon(4)
    assert (other_cannon.name, other.projectile_of(other_cannon).name) == ("Cannon 2", "Projectile 2")


def test_restore_puts_back_the_same_projectile_after_it_left_the_scene(scene):
    cannon = scene.add_cannon(16)
    projectile = scene.projectile_of(cannon)
    snapshot = scene.snapshot()
    scene.remove(projectile)   # as if it had flown out through a wall

    scene.restore(snapshot)

    assert scene.objects == [projectile] and projectile.body.space is scene.space
    assert scene.projectile_of(cannon) is projectile


def test_a_snapshot_taken_while_the_projectile_is_out_keeps_it_out(scene):
    cannon = scene.add_cannon(16)
    projectile = scene.projectile_of(cannon)
    scene.remove(projectile)
    snapshot = scene.snapshot()
    assert snapshot.objects == () and snapshot.cannons[0].projectile_name == "Projectile 1"
    scene.reload(cannon)

    scene.restore(snapshot)
    assert scene.objects == [] and scene.projectile_of(cannon) is projectile

    other = Scene(32, 18)
    other.restore(snapshot)
    new_cannon = other.find("Cannon 1")
    assert other.objects == [] and other.projectile_of(new_cannon).name == "Projectile 1"
    assert other.add_cannon(4).name == "Cannon 2" and other.find("Projectile 2") is not None


def test_restore_refuses_a_snapshot_using_a_boundarys_name(scene):
    ball = add_ball(scene)
    clash = dataclasses.replace(scene.describe(ball), name="Left wall")
    with pytest.raises(ValueError):
        scene.restore(dataclasses.replace(scene.snapshot(), objects=(clash,)))
    assert scene.objects == [ball]
    with pytest.raises(TypeError):
        scene.restore(scene.snapshot().to_dict())


@pytest.mark.parametrize("problem", ["two objects with one name", "a cannon firing a ball", "a shared projectile"])
def test_a_snapshot_refuses_names_that_dont_fit_together(problem):
    ball = ObjectDescription(kind="Ball", name="Ball 1", position=(1, 6), mass=1, elasticity=0, friction=0,
                             radius=0.5)
    objects, cannons = [ball], []
    if problem == "two objects with one name":
        objects.append(ball)
    elif problem == "a cannon firing a ball":
        cannons.append(CannonDescription(name="Cannon 1", x=4, angle_degrees=0, projectile_name="Ball 1"))
    else:
        cannons += [CannonDescription(name=f"Cannon {n}", x=4, angle_degrees=0, projectile_name="Projectile 1")
                    for n in (1, 2)]
    with pytest.raises(ValueError):
        SceneSnapshot(objects=objects, cannons=cannons, gravity=9.8, time=0)


# ---- Converting to and from plain data -----------------------------------------------------------------------

def test_object_description_to_dict_and_back(scene):
    for obj in (add_ball(scene, velocity=(1.5, -2)), add_block(scene)):
        description = scene.describe(obj)
        data = description.to_dict()
        assert ObjectDescription.from_dict(json.loads(json.dumps(data))) == description
        assert all(type(leaf) in (str, float, bool) for leaf in plain_leaves(data))


def test_only_the_sizes_an_object_has_are_written(scene):
    assert "radius" in scene.describe(add_ball(scene)).to_dict()
    block = scene.describe(add_block(scene)).to_dict()
    assert (block["width"], block["height"]) == (1.0, 0.5) and "radius" not in block


def test_zero_vectors_are_written_as_two_numbers(scene):
    ball = add_ball(scene)   # at rest: its velocity is a zero Vec2d, which counts as false
    data = scene.describe(ball).to_dict()
    assert data["velocity"] == [0.0, 0.0] and data["applied_force"] == [0.0, 0.0]
    assert json.loads(json.dumps(data))["velocity"] == [0.0, 0.0]
    assert all(type(data[name]) is list for name in ("position", "velocity", "applied_force"))


def test_snapshot_to_dict_and_back():
    scene = busy_scene()
    snapshot = scene.snapshot()
    data = snapshot.to_dict()

    text = json.dumps(data, allow_nan=False)
    assert SceneSnapshot.from_dict(json.loads(text)) == snapshot
    assert all(type(leaf) in (str, float, bool) for leaf in plain_leaves(data))

    other = Scene(32, 18)
    other.restore(SceneSnapshot.from_dict(json.loads(text)))
    assert other.snapshot() == snapshot


def test_an_empty_scene_converts_too(scene):
    data = scene.snapshot().to_dict()
    assert data == {"objects": [], "cannons": [], "gravity": 9.8, "time": 0.0}
    assert SceneSnapshot.from_dict(data) == scene.snapshot()


@pytest.mark.parametrize("change", [
    lambda d: d["objects"][0].update(colour="red"),
    lambda d: d["objects"][0].pop("mass"),
    lambda d: d["objects"][0].update(velocity=[1.0]),
    lambda d: d["objects"][0].update(position={"x": 1, "y": 2}),
    lambda d: d.pop("gravity"),
    lambda d: d.update(cannons="Cannon 1"),
    lambda d: d["cannons"][0].pop("projectile_name"),
], ids=["unknown key", "missing mass", "short vector", "vector as a dictionary", "no gravity", "cannons not a list",
        "cannon without projectile"])
def test_from_dict_refuses_data_it_cannot_trust(change):
    data = busy_scene().snapshot().to_dict()
    change(data)
    with pytest.raises(ValueError):
        SceneSnapshot.from_dict(data)
