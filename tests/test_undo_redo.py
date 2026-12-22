"""Undo/redo: any sequence of add, delete, undo and redo keeps the scene and the physics space in step
with the history, and 5 actions can be undone."""
import pytest

from helpers import ball_data, block_data, in_metres, step
from undo_redo import UndoRedoList


def assert_scene_matches_space(sim):
    """Every object in the scene is in the physics space, and nothing removed is left behind in it."""
    space = sim.scene.space
    for obj in sim.objects:
        assert obj.body in space.bodies
        assert obj.shape in space.shapes
    expected = {o.body for o in sim.objects + sim.scene.boundaries}
    assert set(space.bodies) == expected


def add(sim, data):
    return sim.add_object(data, resolved=True)


def names(objects):
    """Undoing a delete or redoing an add makes a new object with the old name, so scenes are compared by name."""
    return [obj.name for obj in objects]


def leave_the_screen(sim, name):
    """Remove the object with this name, as the simulator page removes one that leaves the scene (not recorded)."""
    sim.scene.remove(sim.scene.find(name))


# ---- the linked list on its own --------------------------------------------------------

def test_list_undoes_five_of_seven_actions():
    history = UndoRedoList()
    for i in range(1, 8):
        history.append("add object", i)
    assert history.len() == 5
    assert [history.undo() for _ in range(5)] == [("add object", i) for i in (7, 6, 5, 4, 3)]
    assert history.undo() == (None, None)


def test_list_keeps_null_node_when_full():
    history = UndoRedoList()
    for i in range(20):
        history.append("add object", i)
    assert history.head is history.null_node
    assert history.len() == 5


def test_list_new_action_after_undo_discards_redo_branch():
    history = UndoRedoList()
    for i in range(1, 6):
        history.append("add object", i)
    for _ in range(3):
        history.undo()
    history.append("add object", "x")
    assert history.redo() == (None, None)
    assert history.len() == 3  # the discarded actions don't count, so nothing older was deleted
    assert [history.undo() for _ in range(3)] == [("add object", d) for d in ("x", 2, 1)]
    assert history.undo() == (None, None)


def test_list_can_undo_and_can_redo_follow_the_pointer():
    history = UndoRedoList()
    assert (history.can_undo(), history.can_redo()) == (False, False)
    history.append("add object", 1)
    history.append("add object", 2)
    assert (history.can_undo(), history.can_redo()) == (True, False)
    history.undo()
    assert (history.can_undo(), history.can_redo()) == (True, True)
    history.undo()
    assert (history.can_undo(), history.can_redo()) == (False, True)
    history.append("add object", 3)  # discards the undone actions
    assert (history.can_undo(), history.can_redo()) == (True, False)


def test_list_can_undo_matches_what_undo_does_when_full():
    history = UndoRedoList()
    for i in range(7):
        history.append("add object", i)
    for _ in range(5):
        assert history.can_undo()
        assert history.undo() != (None, None)
    assert not history.can_undo()
    assert history.undo() == (None, None)


# ---- the simulation ----------------------------------------------------------------------

def test_undo_and_redo_say_what_they_did(sim):
    ball = add(sim, ball_data())
    sim.delete_object(ball)
    assert sim.undo_action() == f"Undid: delete {ball.name}"
    assert sim.undo_action() == f"Undid: add {ball.name}"
    assert sim.redo_action() == f"Redid: add {ball.name}"
    assert sim.redo_action() == f"Redid: delete {ball.name}"


def test_nothing_to_undo_or_redo_is_reported(sim):
    assert sim.undo_action() == "Nothing to undo"
    assert sim.redo_action() == "Nothing to redo"
    add(sim, ball_data())
    assert sim.redo_action() == "Nothing to redo"
    sim.undo_action()
    assert sim.undo_action() == "Nothing to undo"


def test_skipped_undo_says_why(sim):
    ball = add(sim, ball_data())
    leave_the_screen(sim, ball.name)
    assert sim.undo_action() == f"Nothing undone: {ball.name} is no longer in the scene"


def test_skipped_redo_says_why(sim):
    ball = add(sim, ball_data())
    sim.delete_object(ball)
    sim.undo_action()
    leave_the_screen(sim, ball.name)  # leaves the screen again
    assert sim.redo_action() == f"Nothing redone: {ball.name} is no longer in the scene"


def test_simulation_reports_whether_it_can_undo_or_redo(sim):
    assert (sim.can_undo(), sim.can_redo()) == (False, False)
    ball = add(sim, ball_data())
    assert (sim.can_undo(), sim.can_redo()) == (True, False)
    sim.undo_action()
    assert (sim.can_undo(), sim.can_redo()) == (False, True)
    sim.redo_action()
    leave_the_screen(sim, ball.name)  # not recorded, so it doesn't change the history
    assert (sim.can_undo(), sim.can_redo()) == (True, False)


def test_actions_print_nothing_to_the_terminal(sim, capsys):
    ball = add(sim, ball_data())
    sim.delete_object(ball)
    for press in (sim.undo_action, sim.undo_action, sim.undo_action, sim.redo_action, sim.redo_action,
                  sim.redo_action):
        press()
    assert capsys.readouterr().out == ""


def test_mixed_sequence_matches_history(sim):
    a = add(sim, ball_data())
    b = add(sim, block_data())
    sim.delete_object(a)
    for press in (sim.undo_action, sim.undo_action, sim.redo_action, sim.redo_action, sim.undo_action):
        press()
        assert_scene_matches_space(sim)
    assert sorted(names(sim.objects)) == sorted([a.name, b.name])


@pytest.mark.parametrize("presses", [
    "uu", "uur", "uurr", "uurru", "uurruu", "ururur", "uuuuu", "rrrr", "uurrrr",
])
def test_any_undo_redo_order_after_add_add_delete(sim, presses):
    a = add(sim, ball_data())
    b = add(sim, block_data())
    sim.delete_object(a)
    position = 3  # actions done: add a, add b, delete a
    for p in presses:
        if p == "u":
            sim.undo_action()
            position = max(position - 1, 0)
        else:
            sim.redo_action()
            position = min(position + 1, 3)
        assert_scene_matches_space(sim)
    expected = [set(), {a.name}, {a.name, b.name}, {b.name}][position]
    assert set(names(sim.objects)) == expected


def test_undone_delete_restores_name_velocity_and_force(sim):
    ball = add(sim, ball_data(initial_velocity_x=3, initial_velocity_y=4))
    sim.apply_force_to_object(ball, {"force_x": 10, "force_y": 5}, resolved=True)
    step(sim, 0.2)
    name, force = ball.name, ball.applied_force
    position, velocity, angle = ball.position, ball.velocity, ball.angle

    sim.delete_object(ball)
    sim.undo_action()

    restored = sim.objects[-1]
    assert restored.name == name
    assert restored.applied_force == force
    assert restored.position == pytest.approx(position)
    assert restored.velocity == pytest.approx(velocity)
    assert restored.angle == pytest.approx(angle)
    assert_scene_matches_space(sim)


def test_redone_add_restores_the_object_as_added(sim):
    ball = add(sim, ball_data(position=(400, 300), initial_velocity_x=3, initial_velocity_y=4))
    sim.apply_force_to_object(ball, {"force_x": 10, "force_y": 0}, resolved=True)  # after adding
    step(sim, 0.2)
    assert sim.undo_action() == f"Undid: force on {ball.name}"
    assert sim.undo_action() == f"Undid: add {ball.name}"
    assert sim.redo_action() == f"Redid: add {ball.name}"

    restored = sim.objects[-1]
    assert restored.position == pytest.approx(in_metres((400, 300)))  # where it was placed
    assert restored.velocity == pytest.approx((3, 4))
    assert restored.applied_force == (0, 0)  # the force was applied after the add
    assert_scene_matches_space(sim)


def test_undone_delete_keeps_edited_properties_and_size(sim):
    block = add(sim, block_data(width=2.0, height=1.0))
    sim.edit_object_properties(block, {"mass": 5.0, "elasticity": 0.9, "friction": 0.1})
    sim.delete_object(block)
    sim.undo_action()

    restored = sim.objects[-1]
    assert restored.mass == pytest.approx(5.0)
    assert restored.elasticity == pytest.approx(0.9)
    assert restored.friction == pytest.approx(0.1)
    assert (restored.width, restored.height) == (2.0, 1.0)  # metres
    step(sim, 0.1)  # pressing play must not crash


def test_new_action_after_undo_discards_redo(sim):
    a = add(sim, ball_data())
    add(sim, ball_data())
    sim.undo_action()
    c = add(sim, block_data())
    sim.redo_action()  # nothing to redo
    assert sim.objects == [a, c]
    assert_scene_matches_space(sim)


def test_undo_stops_after_five_and_redo_brings_them_back(sim):
    balls = [add(sim, ball_data()) for _ in range(8)]
    for _ in range(10):
        sim.undo_action()
    assert sim.objects == balls[:3]
    for _ in range(10):
        sim.redo_action()
    assert names(sim.objects) == names(balls)
    assert_scene_matches_space(sim)


def test_undo_skips_object_removed_off_screen_and_moves_on(sim):
    a = add(sim, ball_data())
    b = add(sim, ball_data())
    leave_the_screen(sim, b.name)
    sim.undo_action()  # "add b": skipped, b is already gone
    assert sim.objects == [a]
    sim.undo_action()  # "add a"
    assert sim.objects == []
    sim.redo_action()
    sim.redo_action()
    assert names(sim.objects) == [a.name, b.name]
    assert_scene_matches_space(sim)


def test_redo_delete_skips_object_removed_off_screen(sim):
    ball = add(sim, ball_data())
    sim.delete_object(ball)
    sim.undo_action()
    leave_the_screen(sim, ball.name)  # leaves the screen again
    sim.redo_action()  # "delete ball": skipped, it is already gone
    assert sim.objects == []
    assert_scene_matches_space(sim)


def test_undone_delete_of_cannon_projectile_restores_it(sim):
    cannon = sim.add_cannon(400)
    projectile = sim.scene.projectile_of(cannon)
    sim.delete_object(projectile)
    sim.undo_action()
    assert projectile in sim.objects
    assert sim.scene.cannon_projectile_mapping[cannon] is projectile
    assert_scene_matches_space(sim)


# ---- edits and forces are undone too -------------------------------------------------------

def test_undoing_a_property_edit_puts_the_old_values_back(sim):
    ball = add(sim, ball_data(mass=2.0, elasticity=0.5, friction=0.5))
    sim.edit_object_properties(ball, {"mass": 5.0, "friction": 0.1})

    assert sim.undo_action() == f"Undid: edit {ball.name}"
    assert (ball.mass, ball.elasticity, ball.friction) == (2.0, 0.5, 0.5)
    assert sim.redo_action() == f"Redid: edit {ball.name}"
    assert (ball.mass, ball.elasticity, ball.friction) == (5.0, 0.5, 0.1)


def test_undoing_an_applied_force_puts_the_force_back_as_it_was(sim):
    ball = add(sim, ball_data())
    sim.apply_force_to_object(ball, {"force_x": 10, "force_y": 5}, resolved=True)
    sim.apply_force_to_object(ball, {"force": 4, "angle": 90}, resolved=False)
    assert ball.applied_force == pytest.approx((10, 9))

    assert sim.undo_action() == f"Undid: force on {ball.name}"
    assert ball.applied_force == pytest.approx((10, 5))
    assert sim.redo_action() == f"Redid: force on {ball.name}"
    assert ball.applied_force == pytest.approx((10, 9))


def test_removing_all_forces_can_be_undone(sim):
    ball = add(sim, ball_data())
    sim.apply_force_to_object(ball, {"force_x": 10, "force_y": 5}, resolved=True)
    sim.remove_all_forces(ball)
    assert ball.applied_force == (0, 0)

    assert sim.undo_action() == f"Undid: remove forces from {ball.name}"
    assert ball.applied_force == (10, 5)


def test_changes_that_change_nothing_are_not_recorded(sim):
    ball = add(sim, ball_data(mass=2.0))
    sim.remove_all_forces(ball)  # it has no force to remove
    sim.edit_object_properties(ball, {"mass": 2.0})
    assert sim.undo_action() == f"Undid: add {ball.name}"
    assert not sim.can_undo()


def test_an_edit_to_the_platform_can_be_undone(sim):
    platform = sim.scene.find("Platform")
    before = platform.friction
    sim.edit_object_properties(platform, {"friction": 0.9})
    assert sim.undo_action() == "Undid: edit Platform"
    assert platform.friction == before
