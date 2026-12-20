"""Undo/redo: any sequence of add, delete, undo and redo keeps the scene and the physics space in step
with the history, and 5 actions can be undone."""
import pytest

from helpers import ball_data, block_data, step, velocity_m
from undo_redo import UndoRedoList


def assert_scene_matches_space(sim):
    """Every object in the scene is in the physics space, and nothing removed is left behind in it."""
    for obj in sim.objects:
        assert obj.body in sim.space.bodies
        assert obj.shape in sim.space.shapes
    expected = {o.body for o in sim.objects + sim.models if o.body is not None}
    assert set(sim.space.bodies) == expected


def add(sim, data):
    sim.add_object(data, resolved=True)
    return sim.objects[-1]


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
    sim.delete_object(ball, add_to_undo_list=True)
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
    sim.delete_object(ball, add_to_undo_list=False)  # what simulator_page does off-screen
    assert sim.undo_action() == f"Nothing undone: {ball.name} is no longer in the scene"


def test_skipped_redo_says_why(sim):
    ball = add(sim, ball_data())
    sim.delete_object(ball, add_to_undo_list=True)
    sim.undo_action()
    sim.delete_object(ball, add_to_undo_list=False)  # leaves the screen again
    assert sim.redo_action() == f"Nothing redone: {ball.name} is no longer in the scene"


def test_simulation_reports_whether_it_can_undo_or_redo(sim):
    assert (sim.can_undo(), sim.can_redo()) == (False, False)
    ball = add(sim, ball_data())
    assert (sim.can_undo(), sim.can_redo()) == (True, False)
    sim.undo_action()
    assert (sim.can_undo(), sim.can_redo()) == (False, True)
    sim.redo_action()
    sim.delete_object(ball, add_to_undo_list=False)  # not recorded, so it doesn't change the history
    assert (sim.can_undo(), sim.can_redo()) == (True, False)


def test_actions_print_nothing_to_the_terminal(sim, capsys):
    ball = add(sim, ball_data())
    sim.delete_object(ball, add_to_undo_list=True)
    for press in (sim.undo_action, sim.undo_action, sim.undo_action, sim.redo_action, sim.redo_action,
                  sim.redo_action):
        press()
    assert capsys.readouterr().out == ""


def test_mixed_sequence_matches_history(sim):
    a = add(sim, ball_data())
    b = add(sim, block_data())
    sim.delete_object(a, add_to_undo_list=True)
    for press in (sim.undo_action, sim.undo_action, sim.redo_action, sim.redo_action, sim.undo_action):
        press()
        assert_scene_matches_space(sim)
    assert set(sim.objects) == {a, b}


@pytest.mark.parametrize("presses", [
    "uu", "uur", "uurr", "uurru", "uurruu", "ururur", "uuuuu", "rrrr", "uurrrr",
])
def test_any_undo_redo_order_after_add_add_delete(sim, presses):
    a = add(sim, ball_data())
    b = add(sim, block_data())
    sim.delete_object(a, add_to_undo_list=True)
    position = 3  # actions done: add a, add b, delete a
    for p in presses:
        if p == "u":
            sim.undo_action()
            position = max(position - 1, 0)
        else:
            sim.redo_action()
            position = min(position + 1, 3)
        assert_scene_matches_space(sim)
    expected = [set(), {a}, {a, b}, {b}][position]
    assert set(sim.objects) == expected


def test_undone_delete_restores_name_velocity_and_force(sim):
    ball = add(sim, ball_data(initial_velocity_x=3, initial_velocity_y=4))
    sim.apply_force_to_object(ball, {"force_x": 10, "force_y": 5}, resolved=True)
    step(sim, 0.2)
    name, force = ball.name, (ball.force_x, ball.force_y)
    position, velocity, angle = ball.body.position, ball.body.velocity, ball.body.angle

    sim.delete_object(ball, add_to_undo_list=True)
    sim.undo_action()

    restored = sim.objects[-1]
    assert restored.name == name
    assert (restored.force_x, restored.force_y) == force
    assert restored.body.position == pytest.approx(position)
    assert restored.body.velocity == pytest.approx(velocity)
    assert restored.body.angle == pytest.approx(angle)
    assert_scene_matches_space(sim)


def test_redone_add_restores_the_object_as_added(sim):
    ball = add(sim, ball_data(initial_velocity_x=3, initial_velocity_y=4))
    sim.apply_force_to_object(ball, {"force_x": 10, "force_y": 0}, resolved=True)  # after adding
    step(sim, 0.2)
    sim.undo_action()
    sim.redo_action()

    restored = sim.objects[-1]
    assert restored.body.position == pytest.approx((400, 300))
    assert velocity_m(restored) == pytest.approx((3, 4))
    assert (restored.force_x, restored.force_y) == (0, 0)  # the force was applied after the add
    assert_scene_matches_space(sim)


def test_undone_delete_keeps_edited_properties_and_size(sim):
    block = add(sim, block_data(width=2.0, height=1.0))
    sim.edit_object_properties(block, {"mass": 5.0, "elasticity": 0.9, "friction": 0.1})
    sim.delete_object(block, add_to_undo_list=True)
    sim.undo_action()

    restored = sim.objects[-1]
    assert restored.body.mass == pytest.approx(5.0)
    assert restored.shape.elasticity == pytest.approx(0.9)
    assert restored.shape.friction == pytest.approx(0.1)
    assert restored.size == (100, 50)  # pixels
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
    assert sim.objects == balls
    assert_scene_matches_space(sim)


def test_undo_skips_object_removed_off_screen_and_moves_on(sim):
    a = add(sim, ball_data())
    b = add(sim, ball_data())
    sim.delete_object(b, add_to_undo_list=False)  # what simulator_page does off-screen
    sim.undo_action()  # "add b": skipped, b is already gone
    assert sim.objects == [a]
    sim.undo_action()  # "add a"
    assert sim.objects == []
    sim.redo_action()
    sim.redo_action()
    assert sim.objects == [a, b]
    assert_scene_matches_space(sim)


def test_redo_delete_skips_object_removed_off_screen(sim):
    ball = add(sim, ball_data())
    sim.delete_object(ball, add_to_undo_list=True)
    sim.undo_action()
    sim.delete_object(ball, add_to_undo_list=False)  # leaves the screen again
    sim.redo_action()  # "delete ball": skipped, it is already gone
    assert sim.objects == []
    assert_scene_matches_space(sim)


def test_undone_delete_of_cannon_projectile_restores_it(sim):
    sim.add_cannon(400)
    cannon = sim.models[-1]
    projectile = sim.cannon_projectile_mapping[cannon]
    sim.delete_object(projectile, add_to_undo_list=True)
    sim.undo_action()
    assert projectile in sim.objects
    assert sim.cannon_projectile_mapping[cannon] is projectile
    assert_scene_matches_space(sim)
