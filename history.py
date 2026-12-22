"""Undo and redo for a scene: adding and deleting objects, editing their properties and changing their forces.

History does each action on the scene and records it in the same step, so an action can't be done without being
recorded. Each record goes on an UndoRedoList, the doubly linked list that keeps the 5 newest actions.

A record holds only plain data: names, numbers, (x, y) tuples and ObjectDescriptions, which are plain data too.
It never holds an object. Undo and redo look objects up by name when they run. This matters because undoing a
delete makes a new object with the old name: anything else that kept the old object must look it up again, but
the history can't be left pointing at an object that has gone.

If the scene no longer matches a record, the action is skipped and the message says why. For example, the object
left the screen and was removed, which isn't recorded. Either way the history moves past the action.

    history = History(scene)
    ball = history.add_ball(position=(4, 10), radius=0.5, mass=2, elasticity=0.5, friction=0.5)
    history.apply_force(ball, (10, 0))
    history.undo()   # "Undid: force on Ball 1"
    history.redo()   # "Redid: force on Ball 1"
"""
from dataclasses import dataclass, replace
from typing import Tuple

from engine import MovableObject, ObjectDescription, SceneObject
from undo_redo import UndoRedoList


# ---- Finding and changing objects by name ----------------------------------------------------------------------
# Each function that changes the scene returns why it skipped the change, or None if it made it.

def _no_longer_in_scene(name):
    return f"{name} is no longer in the scene"


def _find_movable(scene, name):
    """The ball, block or projectile in the scene with this name, or None."""
    thing = scene.find(name)
    return thing if isinstance(thing, MovableObject) else None


def _take_out(scene, name):
    """Remove the object with this name."""
    obj = _find_movable(scene, name)
    if obj is None:
        return _no_longer_in_scene(name)
    scene.remove(obj)
    return None


def _put_back(scene, description):
    """Recreate an object from its description, with the same name, unless something has that name already."""
    name = description.name
    if scene.find(name) is not None:
        return f"{name} is already in the scene"
    if _cannon_projectile_named(scene, name) is None:
        scene.add_from(description)
    else:
        _return_projectile(scene, description)
    return None


def _cannon_projectile_named(scene, name):
    """The cannon's projectile with this name, or None. A projectile stays its cannon's when it is out of the
    scene, and keeps its name."""
    for projectile in scene.cannon_projectile_mapping.values():
        if projectile.name == name:
            return projectile
    return None


def _return_projectile(scene, description):
    # The scene won't add an object from a description with a name its cannon still has. Restoring the scene as it
    # is now, plus this description, puts the cannon's own projectile back with the description's state, so the
    # cannon still has it. Everything else is matched by name and given the values it already has, so it is left
    # exactly as it was and references to it stay valid.
    now = scene.snapshot()
    scene.restore(replace(now, objects=now.objects + (description,)))


def _set_properties(scene, name, values):
    """Set the (property, value) pairs on the object with this name."""
    obj = scene.find(name)
    if not isinstance(obj, SceneObject):  # a cannon has no properties to set
        return _no_longer_in_scene(name)
    scene.set_properties(obj, **dict(values))
    return None


def _set_force(scene, name, force):
    """Make the applied force of the object with this name exactly force."""
    obj = _find_movable(scene, name)
    if obj is None:
        return _no_longer_in_scene(name)
    scene.clear_force(obj)
    scene.apply_force(obj, force)  # added to no force, so it is exactly force
    return None


# ---- What is recorded: one class for each kind of action -------------------------------------------------------
# A record never changes once made. undo(scene) and redo(scene) return why the action was skipped, or None if it
# was done. label says what the action was, for messages such as "Undid: add Ball 1". ACTION is the name stored
# with the record in the undo/redo list; it has no type annotation, so it isn't one of the record's fields.

@dataclass(frozen=True)
class ObjectAdded:
    """An object was added. Undo removes it; redo recreates it as it was when it was added."""

    description: ObjectDescription
    ACTION = "add object"

    @property
    def label(self):
        return f"add {self.description.name}"

    def undo(self, scene):
        return _take_out(scene, self.description.name)

    def redo(self, scene):
        return _put_back(scene, self.description)


@dataclass(frozen=True)
class ObjectDeleted:
    """An object was deleted. Undo recreates it as it was when it was deleted; redo removes it again."""

    description: ObjectDescription
    ACTION = "delete object"

    @property
    def label(self):
        return f"delete {self.description.name}"

    def undo(self, scene):
        return _put_back(scene, self.description)

    def redo(self, scene):
        return _take_out(scene, self.description.name)


@dataclass(frozen=True)
class PropertiesEdited:
    """Some of an object's mass, elasticity and friction were changed. old and new hold only the ones that
    changed, as (property, value) pairs, so undo and redo leave the others as they are."""

    name: str
    old: Tuple[Tuple[str, float], ...]
    new: Tuple[Tuple[str, float], ...]
    ACTION = "edit properties"

    @property
    def label(self):
        return f"edit {self.name}"

    def undo(self, scene):
        return _set_properties(scene, self.name, self.old)

    def redo(self, scene):
        return _set_properties(scene, self.name, self.new)


@dataclass(frozen=True)
class ForceChanged:
    """An object's applied force was changed, by applying a force or by removing all forces. before and after are
    the whole applied force in newtons, up positive, so undo puts back exactly what it was."""

    name: str
    before: Tuple[float, float]
    after: Tuple[float, float]
    removed_all: bool = False
    ACTION = "change force"

    @property
    def label(self):
        return f"remove forces from {self.name}" if self.removed_all else f"force on {self.name}"

    def undo(self, scene):
        return _set_force(scene, self.name, self.before)

    def redo(self, scene):
        return _set_force(scene, self.name, self.after)


# ---- The history -----------------------------------------------------------------------------------------------

class History:
    """Does actions on a scene, records them, and undoes and redoes them. The UndoRedoList keeps the 5 newest.

    Each action method does the action and then records it. If the action is refused, because a value is out of
    range or the object isn't in the scene, the method raises the error and nothing is changed or recorded. An
    action that changes nothing isn't recorded. A new action discards the actions that were undone, so they can no
    longer be redone."""

    def __init__(self, scene):
        self._scene = scene
        self._actions = UndoRedoList()

    # ---- Actions -----------------------------------------------------------------------------------------------

    def add_ball(self, *, position, radius, mass, elasticity, friction, velocity=(0.0, 0.0)):
        """Add a ball as Scene.add_ball does, record it and return it."""
        ball = self._scene.add_ball(position=position, radius=radius, mass=mass, elasticity=elasticity,
                                    friction=friction, velocity=velocity)
        self._record(ObjectAdded(self._scene.describe(ball)))
        return ball

    def add_block(self, *, position, width, height, mass, elasticity, friction, velocity=(0.0, 0.0)):
        """Add a block as Scene.add_block does, record it and return it."""
        block = self._scene.add_block(position=position, width=width, height=height, mass=mass,
                                      elasticity=elasticity, friction=friction, velocity=velocity)
        self._record(ObjectAdded(self._scene.describe(block)))
        return block

    def delete(self, obj):
        """Remove a ball, block or projectile from the scene and record it as it was."""
        self._check_in_scene(obj)
        description = self._scene.describe(obj)  # refuses a cannon or boundary
        self._scene.remove(obj)
        self._record(ObjectDeleted(description))

    def edit_properties(self, obj, *, mass=None, elasticity=None, friction=None):
        """Change any of an object's mass (kg), elasticity and friction as Scene.set_properties does, and record
        the ones that changed."""
        self._check_in_scene(obj)
        given = {name: value for name, value in (("mass", mass), ("elasticity", elasticity), ("friction", friction))
                 if value is not None}
        old = {name: getattr(obj, name, None) for name in given}  # a boundary has no mass: set_properties refuses it
        self._scene.set_properties(obj, **given)  # checks every value before changing any
        changed = [name for name in given if getattr(obj, name) != old[name]]
        if changed:
            self._record(PropertiesEdited(obj.name, old=tuple((name, old[name]) for name in changed),
                                          new=tuple((name, getattr(obj, name)) for name in changed)))

    def apply_force(self, obj, force):
        """Add force, (x, y) in newtons with up positive, to the object's applied force as Scene.apply_force does,
        and record the change."""
        self._check_movable_in_scene(obj)
        before = obj.applied_force
        self._scene.apply_force(obj, force)
        self._record_force(obj, before, removed_all=False)

    def clear_forces(self, obj):
        """Remove the object's applied force, as the "Remove all forces" button does, and record the change."""
        self._check_movable_in_scene(obj)
        before = obj.applied_force
        self._scene.clear_force(obj)
        self._record_force(obj, before, removed_all=True)

    def _record_force(self, obj, before, removed_all):
        after = obj.applied_force
        if after != before:
            self._record(ForceChanged(obj.name, before, after, removed_all))

    def _record(self, record):
        self._actions.append(record.ACTION, record)

    def _check_in_scene(self, obj):
        # Refuse an object deleted or undone since the caller looked it up. A change to it would otherwise be
        # recorded under its name, then undone on whichever object has that name. It is compared by identity,
        # because a recreated object with the same name is a different object.
        scene = self._scene
        if not any(thing is obj for thing in scene.objects + scene.models + scene.boundaries):
            raise ValueError(f"{obj!r} is not in the scene")

    def _check_movable_in_scene(self, obj):
        self._check_in_scene(obj)
        if not isinstance(obj, MovableObject):
            raise TypeError(f"{obj!r} is not a ball, block or projectile")

    # ---- Undo and redo -----------------------------------------------------------------------------------------

    def can_undo(self):
        """Whether there is an action to undo, for fading out the undo button."""
        return self._actions.can_undo()

    def can_redo(self):
        """Whether there is an undone action to redo, for fading out the redo button."""
        return self._actions.can_redo()

    def undo(self):
        """Undo the newest action not yet undone, and return a short message saying what happened, such as
        "Undid: add Ball 1"."""
        action, record = self._actions.undo()
        if action is None:
            return "Nothing to undo"
        skipped_because = record.undo(self._scene)
        if skipped_because:
            return f"Nothing undone: {skipped_because}"
        return f"Undid: {record.label}"

    def redo(self):
        """Redo the oldest undone action, and return a short message saying what happened, such as
        "Redid: add Ball 1"."""
        action, record = self._actions.redo()
        if action is None:
            return "Nothing to redo"
        skipped_because = record.redo(self._scene)
        if skipped_because:
            return f"Nothing redone: {skipped_because}"
        return f"Redid: {record.label}"

    def records(self):
        """The recorded actions as (action, record) pairs, oldest first, including undone ones that can still be
        redone. They are read by walking the linked list forwards from the node after its null node."""
        found = []
        node = self._actions.head.next
        while node is not None:
            found.append((node.action, node.data))
            node = node.next
        return found
