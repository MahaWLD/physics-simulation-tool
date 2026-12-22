"""Saving scenes as users' projects in the database, and opening them again into an engine Scene.

A saved project is a row in SavedProjects, holding its name, the user it belongs to (userID, their username), its
frame rate, its gravity and when it was saved, and a row in Objects for each ball, block and cannon in it. Each
user's project names are their own: saving under a name the user has already used replaces that project, and leaves
other users' projects with the same name as they are.

The rows keep the format the app saved before it used the engine, so those projects open as they always have, and
copies of the app from before the engine can open projects saved now. The engine works in SI units with y up from
the bottom of the scene. This module converts between the two, and no other module needs to:

    position_x, position_y  the centre, in screen pixels: 50 to the metre, y measured down from the top of the
                            900 px (18 m) tall scene. The columns are SMALLINT UNSIGNED, so MySQL rounds them to
                            the nearest pixel (2 cm), and in strict mode refuses a number outside 0 to 65535.
    velocity_x, velocity_y  m/s, up positive
    force_x, force_y        the applied force, in newtons, up positive
    angle                   radians, clockwise positive: pymunk's angle on the screen, where y points down, which is
                            the engine's angle (anticlockwise positive) with its sign changed
    mass                    kg
    friction, elasticity    as the engine has them
    radius, width, height   metres: a ball has a radius, a block a width and height
The columns besides the positions are DECIMAL(10, 2), so MySQL keeps two decimal places of each.

A cannon's row has only position_x, the centre of the cannon in pixels, and angle, the angle it points at in degrees
anticlockwise from the positive horizontal. The app used to store the left edge of the cannon's picture instead,
176 px left of its centre (the picture is 352 px wide), and no angle. It opened that number as the centre, so a
cannon moved 176 px left each time its project was saved and opened, and one less than 176 px from the left edge
couldn't be saved in MySQL's strict mode, as its left edge was negative. Both kinds of row open with position_x as
the centre: an older cannon where it has always opened, pointing level, and one saved now where it was saved.
Copies of the app from before the engine also open position_x as the centre, so they put cannons saved now in the
right place; they ignore a cannon's angle.

A project's gravity is in m/s^2, downwards positive, as the engine has it. A project saved before gravity was has none
stored, and opens with the gravity the scene already has: Earth's, in a new scene.

As before, these aren't saved:
 - a cannon's projectile: opening the project puts a new one, at rest, in each cannon
 - whether velocity and force vectors are shown: objects open with them as a new object has them
 - an object's angular velocity and the simulated time
"""
from dataclasses import replace
from datetime import datetime
from typing import NamedTuple

import database
from engine import ObjectDescription

PIXELS_PER_METRE = 50
SCENE_HEIGHT_PIXELS = 900   # stored y is measured down from the top of a scene this tall (18 m)

# the Settings window's slider goes from 10 to 100 FPS, the only frame rates the app saves; any other saved value
# (from editing the database) is brought within that range, which also avoids dividing by 0
MIN_FPS = 10
MAX_FPS = 100

# the kinds of object saved in rows of their own (a cannon's projectile is put back by its cannon)
_SAVED_KINDS = ("Ball", "Block")

_FIND_PROJECT = "SELECT projectID FROM SavedProjects WHERE project_name = %s AND userID = %s LIMIT 1"
_ADD_PROJECT = ("INSERT INTO SavedProjects (project_name, userID, FPS, gravity, date_created) "
                "VALUES (%s, %s, %s, %s, %s)")
_UPDATE_PROJECT = "UPDATE SavedProjects SET FPS = %s, gravity = %s, date_created = %s WHERE projectID = %s"
_DELETE_OBJECTS = "DELETE FROM Objects WHERE projectID = %s"
_FIND_SETTINGS = "SELECT FPS, gravity FROM SavedProjects WHERE project_name = %s AND userID = %s LIMIT 1"
_OBJECT_COLUMNS = ("object_name", "object_type", "position_x", "position_y", "velocity_x", "velocity_y",
                   "force_x", "force_y", "angle", "mass", "friction", "elasticity", "radius", "width", "height")
_FIND_OBJECTS = (f"SELECT {', '.join('o.' + column for column in _OBJECT_COLUMNS)} "
                 "FROM Objects o JOIN SavedProjects sp ON o.projectID = sp.projectID "
                 "WHERE sp.project_name = %s AND sp.userID = %s "
                 "ORDER BY o.objectID")  # the order they were saved in, so objects are added in the same order


class ProjectStore:
    """Saves scenes as users' projects, and opens them again.

    It uses the cursor and connection it is given, or by default the app's MySQL connection from database.py, which
    connects the first time it is used. Database errors are raised for the caller to show."""

    def __init__(self, cursor=None, connection=None):
        self._cursor = database.cursor if cursor is None else cursor
        self._connection = database.db if connection is None else connection

    def project_exists(self, username, project_name):
        """Whether this user has a project with this name, which saving under the name would replace."""
        return self._find_project_id(username, project_name) is not None

    def save_project(self, username, project_name, scene, fps):
        """Save the scene, with its frame rate, as this user's project with this name, replacing any project of theirs
        with that name. It is one transaction: either all of it is saved or, on an error, none of it is, and the
        error is raised."""
        snapshot = scene.snapshot()
        rows = _rows_for(snapshot)  # worked out before anything is written
        try:
            project_id = self._find_project_id(username, project_name)
            if project_id is None:
                self._cursor.execute(_ADD_PROJECT, (project_name, username, fps, snapshot.gravity, datetime.now()))
                project_id = self._cursor.lastrowid
            else:
                self._cursor.execute(_UPDATE_PROJECT, (fps, snapshot.gravity, datetime.now(), project_id))
            self._cursor.execute(_DELETE_OBJECTS, (project_id,))
            for row in rows:
                row = {"projectID": project_id, **row}
                placeholders = ", ".join(["%s"] * len(row))
                self._cursor.execute(f"INSERT INTO Objects ({', '.join(row)}) VALUES ({placeholders})",
                                     tuple(row.values()))
            self._connection.commit()
        except Exception:
            try:
                self._connection.rollback()
            except Exception:
                pass    # e.g. the connection has gone, which rolls back anyway; raise the original error
            raise

    def load_project(self, username, project_name, scene):
        """Add this user's project with this name to the scene, give the scene the gravity it was saved with, if it has
        one, and return the frame rate it was saved with, brought within MIN_FPS to MAX_FPS, or None if it has none. A
        project that doesn't exist changes nothing and returns None.

        Objects keep the names they were saved with, unless the scene already uses a name: see _add_to. Every row is
        read and checked before the scene changes, so a project that can't be opened leaves the scene as it was. A
        value that is missing or out of range raises ValueError."""
        self._cursor.execute(_FIND_SETTINGS, (project_name, username))
        fps, gravity = self._cursor.fetchone() or (None, None)
        self._cursor.execute(_FIND_OBJECTS, (project_name, username))
        saved = [_read(dict(zip(_OBJECT_COLUMNS, row))) for row in self._cursor.fetchall()]
        _add_to(scene, [item for item in saved if item is not None])
        if gravity is not None:
            scene.gravity = gravity

        if fps is None:
            return None
        return min(max(int(fps), MIN_FPS), MAX_FPS)

    def _find_project_id(self, username, project_name):
        self._cursor.execute(_FIND_PROJECT, (project_name, username))
        project = self._cursor.fetchone()
        return project[0] if project else None


# ---- Converting between the engine's units and the stored format -------------------------------------------------

def _x_to_pixels(x):
    # metres from the left -> pixels from the left
    return x * PIXELS_PER_METRE


def _x_from_pixels(pixels):
    # pixels from the left -> metres from the left
    return pixels / PIXELS_PER_METRE


def _y_to_pixels(y):
    # metres up from the bottom -> pixels down from the top of the 900 px scene
    return SCENE_HEIGHT_PIXELS - y * PIXELS_PER_METRE


def _y_from_pixels(pixels):
    # pixels down from the top of the 900 px scene -> metres up from the bottom
    return (SCENE_HEIGHT_PIXELS - pixels) / PIXELS_PER_METRE


def _flip_angle(angle):
    # radians anticlockwise (the engine's) <-> radians clockwise (stored), both ways; 0.0 - angle, not -angle, so
    # that 0 is never stored or opened as -0.0
    return 0.0 - angle


def _rows_for(snapshot):
    """The Objects rows, as {column: value} without the projectID, for the balls, blocks and cannons in a snapshot."""
    rows = []
    for description in snapshot.objects:
        if description.kind not in _SAVED_KINDS:
            continue    # a cannon's projectile, which isn't saved
        x, y = description.position
        velocity_x, velocity_y = description.velocity
        force_x, force_y = description.applied_force
        row = {
            "object_name": description.name,
            "object_type": description.kind,
            "position_x": _x_to_pixels(x),
            "position_y": _y_to_pixels(y),
            "velocity_x": velocity_x,   # m/s, up positive, as the engine has it
            "velocity_y": velocity_y,
            "force_x": force_x,         # newtons, up positive, as the engine has it
            "force_y": force_y,
            "angle": _flip_angle(description.angle),
            "mass": description.mass,   # kg, friction and elasticity as the engine has them
            "friction": description.friction,
            "elasticity": description.elasticity,
        }
        row.update(description.dimensions)  # radius, or width and height, in metres as the engine has them
        rows.append(row)

    for cannon in snapshot.cannons:
        rows.append({
            "object_name": cannon.name,
            "object_type": "Cannon",
            "position_x": _x_to_pixels(cannon.x),   # the cannon's centre
            "angle": cannon.angle_degrees,          # degrees anticlockwise, as the engine has it
        })
    return rows


class _SavedObject(NamedTuple):
    description: ObjectDescription  # named as saved, or after its kind if the saved name can't be used
    keep_name: bool                 # whether the saved name can be used: some text


class _SavedCannon(NamedTuple):
    x: float                # metres
    angle_degrees: float


def _read(values):
    """A _SavedObject or _SavedCannon for a row, by column, or None for a kind of row the app doesn't open."""
    kind, name = values["object_type"], values["object_name"]
    try:
        if kind in _SAVED_KINDS:
            return _read_object(values)
        if kind == "Cannon":
            return _SavedCannon(x=_x_from_pixels(_number(values, "position_x")),  # the centre (see the docstring)
                                angle_degrees=_number_or_0(values, "angle"))       # none saved: level, as it was
    except ValueError as error:
        raise ValueError(f"Saved {kind} {name!r} can't be opened: {error}") from error
    return None


def _read_object(values):
    kind, name = values["object_type"], values["object_name"]
    keep_name = isinstance(name, str) and name.strip() != ""
    if kind == "Ball":
        dimensions = {"radius": _number(values, "radius")}  # metres, as the engine has it
    else:
        dimensions = {"width": _number(values, "width"), "height": _number(values, "height")}
    description = ObjectDescription(
        kind=kind,
        name=name if keep_name else kind,
        position=(_x_from_pixels(_number(values, "position_x")), _y_from_pixels(_number(values, "position_y"))),
        velocity=(_number(values, "velocity_x"), _number(values, "velocity_y")),  # m/s, up positive, as stored
        # newtons, up positive, as stored; none stored is none applied, and none stored is level, as they always were
        applied_force=(_number_or_0(values, "force_x"), _number_or_0(values, "force_y")),
        angle=_flip_angle(_number_or_0(values, "angle")),
        mass=_number(values, "mass"),   # kg, friction and elasticity as stored
        friction=_number(values, "friction"),
        elasticity=_number(values, "elasticity"),
        **dimensions)
    return _SavedObject(description, keep_name)


def _number(values, column):
    """A stored number as a float. MySQL gives DECIMAL columns as Decimal and SMALLINT ones as int."""
    if values[column] is None:
        raise ValueError(f"it has no {column}")
    return float(values[column])


def _number_or_0(values, column):
    return 0.0 if values[column] is None else float(values[column])


# ---- Adding a project to a scene -----------------------------------------------------------------------------------

def _add_to(scene, saved):
    """Add saved objects and cannons to the scene, in order.

    An object keeps its saved name if no object, cannon, projectile or boundary in the scene has it, and it is the
    first in the project with it. That is every object when a project opens in a new scene, as the app opens them.
    Otherwise the object is named as the scene names a new one. Saved names that are kept are skipped, so no object
    takes the name of one opened after it.

    A cannon and its projectile are named as the scene names new ones, as the app has always named them on opening."""
    in_use = _names_in_use(scene)
    kept, kept_names = set(), set()     # the positions in saved of the objects that keep their names, and the names
    for index, item in enumerate(saved):
        if isinstance(item, _SavedObject) and item.keep_name:
            name = item.description.name
            if name not in in_use and name not in kept_names:
                kept.add(index)
                kept_names.add(name)

    for index, item in enumerate(saved):
        if isinstance(item, _SavedCannon):
            cannon = scene.add_cannon(item.x)
            scene.aim(cannon, item.angle_degrees)
            continue
        description = item.description
        if index not in kept or description.name in _names_in_use(scene):
            # the second check: a cannon's projectile opened before it may have been given the name
            description = replace(description, name=_new_name(scene, description.kind, avoiding=kept_names))
        scene.add_from(description)


def _names_in_use(scene):
    # as the scene counts them: a cannon's projectile keeps its name while it is out of the scene
    things = scene.objects + scene.models + scene.boundaries + list(scene.cannon_projectile_mapping.values())
    return {thing.name for thing in things}


def _new_name(scene, kind, avoiding):
    """The name the scene would give a new ball or block, skipping any in avoiding.

    The scene numbers new objects itself, and never gives one the name of an object it has had, even one since
    removed, so that undo can put that object back. It has no way to ask for that name without adding an object, so
    a stand-in object is added and removed at once, before the scene next steps; its name is then taken."""
    while True:
        if kind == "Ball":
            stand_in = scene.add_ball(position=(0.0, 0.0), radius=1.0, mass=1.0, elasticity=0.0, friction=0.0)
        else:
            stand_in = scene.add_block(position=(0.0, 0.0), width=1.0, height=1.0, mass=1.0, elasticity=0.0,
                                       friction=0.0)
        scene.remove(stand_in)
        if stand_in.name not in avoiding:
            return stand_in.name
