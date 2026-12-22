"""History: adding, deleting, editing properties and changing forces on an engine Scene, then undoing and redoing.

Records must hold names, numbers and descriptions only, never objects, so that a recreated object (a new Python
object with the old name) can't leave the history pointing at one that has gone."""
import dataclasses
import gc
import itertools
import json
import subprocess
import sys
import weakref
from pathlib import Path

import pytest

from engine import ObjectDescription, Scene
from history import ForceChanged, History, ObjectAdded, ObjectDeleted, PropertiesEdited

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DT = 1 / 60


@pytest.fixture
def scene():
    return Scene(32, 18)


@pytest.fixture
def history(scene):
    return History(scene)


def add_ball(history, **overrides):
    values = dict(position=(4.0, 10.0), radius=0.5, mass=2.0, elasticity=0.5, friction=0.5)
    values.update(overrides)
    return history.add_ball(**values)


def add_block(history, **overrides):
    values = dict(position=(8.0, 10.0), width=1.0, height=0.5, mass=2.0, elasticity=0.5, friction=0.5)
    values.update(overrides)
    return history.add_block(**values)


def run(scene, seconds):
    for _ in range(round(seconds / DT)):
        scene.step(DT)


def state(scene):
    """Every object in the scene, by name, as its description: what undo and redo must get exactly right."""
    return {obj.name: scene.describe(obj) for obj in scene.objects}


def names(scene):
    return [obj.name for obj in scene.objects]


def labels(history):
    return [record.label for _, record in history.records()]


def assert_space_matches_scene(scene):
    """The physics space holds exactly the scene's objects and boundaries: nothing removed is left behind."""
    expected = {thing.body for thing in scene.objects + scene.boundaries}
    assert set(scene.space.bodies) == expected
    assert set(scene.space.shapes) == {thing.shape for thing in scene.objects + scene.boundaries}


# ---- Adding ----------------------------------------------------------------------------------------------------

def test_undo_add_removes_the_ball_and_redo_recreates_it_as_added(scene, history):
    ball = add_ball(history, velocity=(3.0, 4.0))
    as_added = scene.describe(ball)
    run(scene, 0.5)  # it moves, so redo must not put it where it is now

    assert history.undo() == "Undid: add Ball 1"
    assert scene.objects == []
    assert history.redo() == "Redid: add Ball 1"
    assert state(scene) == {"Ball 1": as_added}
    assert_space_matches_scene(scene)


def test_undo_and_redo_add_a_block(scene, history):
    block = add_block(history, width=2.0, height=1.0)
    as_added = scene.describe(block)
    assert history.undo() == "Undid: add Block 1"
    assert scene.objects == []
    assert history.redo() == "Redid: add Block 1"
    assert state(scene) == {"Block 1": as_added}
    assert_space_matches_scene(scene)


def test_a_refused_add_records_nothing(scene, history):
    with pytest.raises(ValueError):
        add_ball(history, mass=0)
    assert scene.objects == []
    assert not history.can_undo()


# ---- Deleting --------------------------------------------------------------------------------------------------

def test_undone_delete_brings_back_position_velocity_force_and_show_flags_exactly(scene, history):
    ball = add_ball(history, velocity=(3.0, 4.0))
    history.apply_force(ball, (10.0, 5.0))
    ball.show_velocity_vectors = False
    ball.show_force_vectors = True
    run(scene, 1.5)  # lands and rolls, so its angle and spin matter too
    before = scene.describe(ball)

    history.delete(ball)
    assert scene.find("Ball 1") is None
    assert history.undo() == "Undid: delete Ball 1"

    restored = scene.find("Ball 1")
    assert scene.describe(restored) == before  # every value exactly, not approximately
    assert restored.position == before.position
    assert restored.velocity == before.velocity
    assert (restored.angle, restored.angular_velocity) == (before.angle, before.angular_velocity)
    assert restored.applied_force == (10.0, 5.0)
    assert (restored.show_velocity_vectors, restored.show_force_vectors) == (False, True)
    assert_space_matches_scene(scene)

    assert history.redo() == "Redid: delete Ball 1"
    assert scene.find("Ball 1") is None
    assert_space_matches_scene(scene)


def test_undone_delete_keeps_a_blocks_size_and_edited_properties(scene, history):
    block = add_block(history, width=2.0, height=1.0)
    history.edit_properties(block, mass=5.0, elasticity=0.9, friction=0.1)
    before = scene.describe(block)
    history.delete(block)
    history.undo()

    restored = scene.find("Block 1")
    assert scene.describe(restored) == before
    assert (restored.width, restored.height, restored.mass) == (2.0, 1.0, 5.0)
    run(scene, 0.1)  # pressing play must not fail


def test_a_recreated_object_is_new_and_the_old_one_is_refused(scene, history):
    ball = add_ball(history)
    history.delete(ball)
    history.undo()
    recreated = scene.find("Ball 1")
    assert recreated is not ball

    # something still holding the old object, such as an open force window, can't change it or record anything
    recorded = history.records()
    for act in (lambda: history.delete(ball), lambda: history.edit_properties(ball, mass=9.0),
                lambda: history.apply_force(ball, (1.0, 0.0)), lambda: history.clear_forces(ball)):
        with pytest.raises(ValueError, match="not in the scene"):
            act()
    assert history.records() == recorded
    assert history.can_redo()  # the refused actions didn't discard the undone delete
    assert (ball.mass, ball.applied_force) == (2.0, (0.0, 0.0))

    # looked up again by name, it works, and undo finds it by name
    history.edit_properties(scene.find("Ball 1"), mass=3.0)
    assert history.undo() == "Undid: edit Ball 1"
    assert scene.find("Ball 1") is recreated
    assert recreated.mass == 2.0


def test_undone_delete_gives_a_cannon_its_own_projectile_back(scene, history):
    cannon = scene.add_cannon(20.0)
    scene.aim(cannon, 30.0)
    projectile = scene.projectile_of(cannon)
    ball = add_ball(history, velocity=(1.0, 2.0))
    block = add_block(history)
    history.apply_force(block, (3.0, 0.0))
    run(scene, 0.5)
    before = state(scene)
    time, gravity = scene.time, scene.gravity

    history.delete(projectile)
    assert history.undo() == "Undid: delete Projectile 1"
    assert scene.find("Projectile 1") is projectile  # the cannon's own, not a copy
    assert scene.projectile_of(cannon) is projectile
    # everything else is the same object, left exactly as it was
    assert state(scene) == before
    assert (scene.find("Ball 1"), scene.find("Block 1"), scene.find("Cannon 1")) == (ball, block, cannon)
    assert (scene.time, scene.gravity, cannon.angle_degrees) == (time, gravity, 30.0)
    assert_space_matches_scene(scene)

    assert history.redo() == "Redid: delete Projectile 1"
    assert scene.find("Projectile 1") is None
    assert scene.projectile_of(cannon) is projectile
    assert_space_matches_scene(scene)


def test_a_refused_delete_records_nothing(scene, history):
    add_ball(history)
    cannon = scene.add_cannon(20.0)
    with pytest.raises(TypeError):
        history.delete(scene.ground)
    with pytest.raises(TypeError):
        history.delete(cannon)
    assert len(history.records()) == 1
    assert len(scene.boundaries) == 4 and scene.models == [cannon]


# ---- Editing properties ----------------------------------------------------------------------------------------

def test_an_edit_records_only_the_values_that_changed(scene, history):
    ball = add_ball(history, mass=2.0, elasticity=0.5, friction=0.5)
    history.edit_properties(ball, mass=5.0, elasticity=0.5, friction=0.1)  # elasticity is unchanged
    action, record = history.records()[-1]
    assert action == "edit properties"
    assert record == PropertiesEdited("Ball 1", old=(("mass", 2.0), ("friction", 0.5)),
                                      new=(("mass", 5.0), ("friction", 0.1)))


def test_undoing_an_edit_restores_only_the_changed_values(scene, history):
    ball = add_ball(history, mass=2.0, elasticity=0.5, friction=0.5)
    history.edit_properties(ball, mass=5.0, friction=0.1)
    scene.set_properties(ball, elasticity=0.9)  # changed some other way, which isn't recorded

    assert history.undo() == "Undid: edit Ball 1"
    assert (ball.mass, ball.elasticity, ball.friction) == (2.0, 0.9, 0.5)
    assert history.redo() == "Redid: edit Ball 1"
    assert (ball.mass, ball.elasticity, ball.friction) == (5.0, 0.9, 0.1)


def test_an_edit_that_changes_nothing_is_not_recorded(scene, history):
    ball = add_ball(history, mass=2.0, elasticity=0.5, friction=0.5)
    add_block(history)
    history.undo()
    history.edit_properties(ball, mass=2.0, elasticity=0.5)
    history.edit_properties(ball)
    assert labels(history) == ["add Ball 1", "add Block 1"]
    assert history.redo() == "Redid: add Block 1"  # so the undone action could still be redone


@pytest.mark.parametrize("values", [
    {"mass": 0}, {"mass": -1.0}, {"elasticity": -0.1}, {"friction": "0.3"}, {"mass": 3.0, "friction": -1.0},
])
def test_a_refused_edit_changes_and_records_nothing(scene, history, values):
    ball = add_ball(history)
    before = scene.describe(ball)
    with pytest.raises(ValueError):
        history.edit_properties(ball, **values)
    assert scene.describe(ball) == before
    assert labels(history) == ["add Ball 1"]


def test_a_boundarys_elasticity_and_friction_can_be_edited_and_undone(scene, history):
    ground = scene.ground
    history.edit_properties(ground, elasticity=0.9, friction=0.2)
    assert history.undo() == "Undid: edit Platform"
    assert (ground.elasticity, ground.friction) == (0.5, 0.5)
    assert history.redo() == "Redid: edit Platform"
    assert (ground.elasticity, ground.friction) == (0.9, 0.2)
    with pytest.raises(ValueError):
        history.edit_properties(ground, mass=3.0)  # a boundary has no mass
    assert labels(history) == ["edit Platform"]


# ---- Forces ----------------------------------------------------------------------------------------------------

def test_undoing_a_force_restores_the_previous_applied_force_exactly(scene, history):
    ball = add_ball(history)
    history.apply_force(ball, (0.1, 0.2))
    history.apply_force(ball, (0.2, 0.1))
    after = ball.applied_force  # (0.30000000000000004, 0.30000000000000004): subtracting wouldn't give 0.1 back

    assert history.undo() == "Undid: force on Ball 1"
    assert ball.applied_force == (0.1, 0.2)
    assert history.undo() == "Undid: force on Ball 1"
    assert ball.applied_force == (0.0, 0.0)
    assert history.redo() == "Redid: force on Ball 1"
    assert ball.applied_force == (0.1, 0.2)
    assert history.redo() == "Redid: force on Ball 1"
    assert ball.applied_force == after


def test_undoing_remove_all_forces_brings_the_force_back(scene, history):
    ball = add_ball(history)
    history.apply_force(ball, (10.0, 5.0))
    history.clear_forces(ball)
    assert ball.applied_force == (0.0, 0.0)

    assert history.undo() == "Undid: remove forces from Ball 1"
    assert ball.applied_force == (10.0, 5.0)
    assert history.undo() == "Undid: force on Ball 1"
    assert ball.applied_force == (0.0, 0.0)
    assert history.redo() == "Redid: force on Ball 1"
    assert history.redo() == "Redid: remove forces from Ball 1"
    assert ball.applied_force == (0.0, 0.0)
    assert history.undo() == "Undid: remove forces from Ball 1"
    assert ball.applied_force == (10.0, 5.0)


def test_undoing_remove_all_forces_restores_a_force_set_without_the_history(scene, history):
    ball = add_ball(history)
    scene.apply_force(ball, (4.0, -2.0))  # e.g. loaded with the project
    history.clear_forces(ball)
    assert history.undo() == "Undid: remove forces from Ball 1"
    assert ball.applied_force == (4.0, -2.0)


def test_a_force_change_that_changes_nothing_is_not_recorded(scene, history):
    ball = add_ball(history)
    history.clear_forces(ball)  # there's no force to remove
    history.apply_force(ball, (0.0, 0.0))
    assert labels(history) == ["add Ball 1"]


def test_a_refused_force_changes_and_records_nothing(scene, history):
    ball = add_ball(history)
    with pytest.raises(ValueError):
        history.apply_force(ball, (float("nan"), 0.0))
    with pytest.raises(ValueError):
        history.apply_force(ball, "10")
    with pytest.raises(TypeError):
        history.apply_force(scene.ground, (1.0, 0.0))
    with pytest.raises(TypeError):
        history.clear_forces(scene.ground)
    assert ball.applied_force == (0.0, 0.0)
    assert labels(history) == ["add Ball 1"]


# ---- Skipping actions the scene no longer matches --------------------------------------------------------------

def test_undo_skips_an_object_that_left_the_scene_and_moves_on(scene, history):
    add_ball(history)
    second = add_ball(history)
    scene.remove(second)  # it left the screen and was removed automatically, which isn't recorded

    assert history.undo() == "Nothing undone: Ball 2 is no longer in the scene"
    assert (history.can_undo(), history.can_redo()) == (True, True)  # moved past it
    assert history.undo() == "Undid: add Ball 1"
    assert history.undo() == "Nothing to undo"
    assert history.redo() == "Redid: add Ball 1"
    assert history.redo() == "Redid: add Ball 2"
    assert names(scene) == ["Ball 1", "Ball 2"]
    assert_space_matches_scene(scene)


def test_redo_delete_is_skipped_when_the_object_has_gone_again(scene, history):
    ball = add_ball(history)
    history.delete(ball)
    history.undo()
    scene.remove(scene.find("Ball 1"))  # leaves the screen again

    assert history.redo() == "Nothing redone: Ball 1 is no longer in the scene"
    assert scene.objects == []
    assert (history.can_undo(), history.can_redo()) == (True, False)
    assert_space_matches_scene(scene)


@pytest.mark.parametrize("act", ["edit", "force", "remove forces"])
def test_edits_and_forces_are_skipped_when_the_object_has_gone(scene, history, act):
    ball = add_ball(history)
    if act == "edit":
        history.edit_properties(ball, mass=5.0)
    elif act == "force":
        history.apply_force(ball, (1.0, 0.0))
    else:
        scene.apply_force(ball, (1.0, 0.0))
        history.clear_forces(ball)
    scene.remove(ball)

    assert history.undo() == "Nothing undone: Ball 1 is no longer in the scene"
    assert history.redo() == "Nothing redone: Ball 1 is no longer in the scene"
    assert scene.objects == []


def test_undo_delete_is_skipped_when_the_name_is_back_in_the_scene(scene, history):
    ball = add_ball(history)
    saved = scene.snapshot()  # as restart saves the scene
    history.delete(ball)
    scene.restore(saved)  # restart brings Ball 1 back, which isn't recorded

    assert history.undo() == "Nothing undone: Ball 1 is already in the scene"
    assert names(scene) == ["Ball 1"]
    assert (history.can_undo(), history.can_redo()) == (True, True)  # moved past it
    assert history.redo() == "Redid: delete Ball 1"
    assert scene.objects == []


def test_redo_add_is_skipped_when_the_name_is_back_in_the_scene(scene, history):
    add_ball(history)
    saved = scene.snapshot()
    history.undo()
    scene.restore(saved)

    assert history.redo() == "Nothing redone: Ball 1 is already in the scene"
    assert names(scene) == ["Ball 1"]
    assert (history.can_undo(), history.can_redo()) == (True, False)
    assert_space_matches_scene(scene)


# ---- The list: depth, discarding and the buttons ---------------------------------------------------------------

def test_five_actions_can_be_undone(scene, history):
    for _ in range(6):
        add_ball(history)
    assert [history.undo() for _ in range(6)] == \
        [f"Undid: add Ball {n}" for n in (6, 5, 4, 3, 2)] + ["Nothing to undo"]
    assert names(scene) == ["Ball 1"]
    assert [history.redo() for _ in range(6)] == \
        [f"Redid: add Ball {n}" for n in (2, 3, 4, 5, 6)] + ["Nothing to redo"]
    assert names(scene) == [f"Ball {n}" for n in range(1, 7)]


def test_a_new_action_after_undo_discards_the_undone_actions(scene, history):
    ball = add_ball(history)
    add_ball(history)
    history.apply_force(ball, (1.0, 0.0))
    history.undo()
    history.undo()
    add_block(history)

    assert history.redo() == "Nothing to redo"
    assert labels(history) == ["add Ball 1", "add Block 1"]
    assert names(scene) == ["Ball 1", "Block 1"]
    assert ball.applied_force == (0.0, 0.0)


def test_can_undo_and_can_redo_follow_the_history(scene, history):
    assert (history.can_undo(), history.can_redo()) == (False, False)
    add_ball(history)
    assert (history.can_undo(), history.can_redo()) == (True, False)
    history.undo()
    assert (history.can_undo(), history.can_redo()) == (False, True)
    history.redo()
    assert (history.can_undo(), history.can_redo()) == (True, False)
    scene.remove(scene.find("Ball 1"))  # not recorded, so the history doesn't change
    assert (history.can_undo(), history.can_redo()) == (True, False)


# ---- Any order of undo and redo --------------------------------------------------------------------------------

ACTIONS = [
    lambda history, scene: add_ball(history, velocity=(1.0, 0.0)),
    lambda history, scene: add_block(history),
    lambda history, scene: history.edit_properties(scene.find("Ball 1"), mass=4.0, friction=0.2),
    lambda history, scene: history.apply_force(scene.find("Block 1"), (5.0, 1.0)),
    lambda history, scene: history.delete(scene.find("Ball 1")),
]
PRESS_ORDERS = ["".join(presses) for count in range(1, 8) for presses in itertools.product("ur", repeat=count)]


def history_after_every_action():
    """A scene and history after ACTIONS, and the scene's state before any action and after each one."""
    scene = Scene(32, 18)
    history = History(scene)
    states = [state(scene)]
    for act in ACTIONS:
        act(history, scene)
        states.append(state(scene))
    return scene, history, states


def test_any_order_of_undo_and_redo_matches_the_history():
    for presses in PRESS_ORDERS:
        scene, history, states = history_after_every_action()
        done = len(ACTIONS)
        for press in presses:
            if press == "u":
                message = history.undo()
                assert (message == "Nothing to undo") == (done == 0), presses
                done = max(done - 1, 0)
            else:
                message = history.redo()
                assert (message == "Nothing to redo") == (done == len(ACTIONS)), presses
                done = min(done + 1, len(ACTIONS))
            assert not message.startswith(("Nothing undone", "Nothing redone")), (presses, message)
            assert state(scene) == states[done], (presses, message)
            assert (history.can_undo(), history.can_redo()) == (done > 0, done < len(ACTIONS)), presses
            assert_space_matches_scene(scene)


# ---- What is stored --------------------------------------------------------------------------------------------

RECORD_TYPES = (ObjectAdded, ObjectDeleted, PropertiesEdited, ForceChanged)


def assert_plain(value, where):
    """value is plain data all the way down: text, numbers, booleans, None, tuples of them, or the frozen records
    and descriptions made of them."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return
    if isinstance(value, tuple):
        for index, item in enumerate(value):
            assert_plain(item, f"{where}[{index}]")
        return
    assert isinstance(value, RECORD_TYPES + (ObjectDescription,)), f"{where} is a {type(value).__name__}"
    assert dataclasses.is_dataclass(value) and value.__dataclass_params__.frozen, where
    for field in dataclasses.fields(value):
        assert_plain(getattr(value, field.name), f"{where}.{field.name}")


def test_the_linked_list_holds_only_plain_data(scene, history):
    cannon = scene.add_cannon(20.0)
    ball = add_ball(history)
    history.edit_properties(ball, mass=3.0)
    history.apply_force(ball, (2.0, 0.0))
    history.clear_forces(ball)
    history.delete(scene.projectile_of(cannon))
    for press in (history.undo, history.undo, history.undo, history.redo, history.undo, history.undo,
                  history.redo, history.redo):
        press()  # recreates objects along the way

    # walk every node, from the null node to the newest, as UndoRedoList.display() does
    node, kinds = history._actions.head, []
    assert (node.action, node.data) == (None, None)
    node = node.next
    while node is not None:
        assert isinstance(node.action, str)
        assert_plain(node.data, node.action)
        kinds.append(type(node.data))
        node = node.next
    assert kinds == [ObjectAdded, PropertiesEdited, ForceChanged, ForceChanged, ObjectDeleted]
    assert [type(record) for _, record in history.records()] == kinds


def test_the_history_keeps_no_deleted_object_alive(scene, history):
    ball = add_ball(history)
    history.apply_force(ball, (1.0, 0.0))
    history.delete(ball)
    gone = weakref.ref(ball)
    del ball
    gc.collect()
    assert gone() is None  # nothing, the history included, still refers to it

    assert history.undo() == "Undid: delete Ball 1"
    assert scene.find("Ball 1").applied_force == (1.0, 0.0)


# ---- Messages --------------------------------------------------------------------------------------------------

def test_every_message(scene, history):
    ball = add_ball(history)
    add_block(history)
    history.edit_properties(ball, mass=3.0)
    history.apply_force(ball, (1.0, 0.0))
    history.clear_forces(ball)
    assert [history.undo() for _ in range(6)] == [
        "Undid: remove forces from Ball 1", "Undid: force on Ball 1", "Undid: edit Ball 1", "Undid: add Block 1",
        "Undid: add Ball 1", "Nothing to undo"]
    assert [history.redo() for _ in range(6)] == [
        "Redid: add Ball 1", "Redid: add Block 1", "Redid: edit Ball 1", "Redid: force on Ball 1",
        "Redid: remove forces from Ball 1", "Nothing to redo"]

    history.delete(scene.find("Block 1"))
    assert history.undo() == "Undid: delete Block 1"
    assert history.redo() == "Redid: delete Block 1"

    history.undo()  # Block 1 is back
    block_description = scene.describe(scene.find("Block 1"))
    scene.remove(scene.find("Block 1"))
    assert history.redo() == "Nothing redone: Block 1 is no longer in the scene"
    scene.add_from(block_description)  # a Block 1 is in the scene again
    assert history.undo() == "Nothing undone: Block 1 is already in the scene"
    history.undo()  # the "remove forces" action
    scene.remove(scene.find("Ball 1"))
    assert history.undo() == "Nothing undone: Ball 1 is no longer in the scene"


def test_undo_and_redo_print_nothing(scene, history, capsys):
    ball = add_ball(history)
    history.delete(ball)
    for press in (history.undo, history.undo, history.undo, history.redo, history.redo, history.redo):
        press()
    assert capsys.readouterr().out == ""


# ---- Imports ---------------------------------------------------------------------------------------------------

NOT_ALLOWED = {
    "pygame", "PyQt5", "mysql", "database",  # drawing, windows and storage
    "simulation", "pygameUI", "passwords", "main", "Pages", "SimulationTabs", "UI",
}


def test_importing_the_history_loads_no_drawing_window_database_or_app_modules():
    # a fresh interpreter, so modules other tests have loaded don't count
    code = "import json, sys; import history; print(json.dumps(sorted(sys.modules)))"
    result = subprocess.run([sys.executable, "-c", code], cwd=PROJECT_ROOT, capture_output=True, text=True,
                            timeout=60)
    assert result.returncode == 0, result.stderr

    loaded = json.loads(result.stdout.strip().splitlines()[-1])
    top_level = {name.split(".")[0] for name in loaded}
    assert {"history", "engine", "undo_redo"} <= top_level
    assert not top_level & NOT_ALLOWED, sorted(top_level & NOT_ALLOWED)
