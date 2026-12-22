"""A physics scene in SI units, with no drawing, saving or windows.

World coordinates are in metres with x to the right and y up; the origin is the scene's bottom-left corner.
Time is in seconds, mass in kilograms, force in newtons and angles in radians (anticlockwise positive), except
where a name says degrees: a cannon's angle and the launch angle, which are entered by users in degrees.
"""
import math
import re
from types import MappingProxyType

import pymunk

from .descriptions import CannonDescription, ObjectDescription, SceneSnapshot
from .objects import (PROJECTILE_ELASTICITY, PROJECTILE_FRICTION, PROJECTILE_MASS, PROJECTILE_RADIUS, Ball, Block,
                      Boundary, Cannon, MovableObject, Projectile, SceneObject)
from .values import as_non_negative, as_number, as_positive, as_vector, resolve_vector

# gravitational acceleration on each planet, in m/s² downwards
PLANET_GRAVITY = MappingProxyType({"Earth": 9.8, "Moon": 1.6, "Mars": 3.7, "Jupiter": 23.1})

# the ground fills the bottom of the scene to this height, so its top surface is at y = GROUND_HEIGHT
GROUND_HEIGHT = 5.0
# the ceiling and walls are thin boxes centred on the scene's edges
BOUNDARY_THICKNESS = 0.1
# Out of sight, the shapes of the ground, ceiling and walls carry on this much further past the scene's edges. It is
# more than the size of any object the app can make, so the shortest way out of a boundary is always into the scene.
BOUNDARY_EXTRA = 40.0
# How far a step can carry an object into the ground, the ceiling or a wall. However fast it is, it stops there,
# touching the boundary, and bounces. It is less than the 0.05 m of the ceiling and walls inside the scene, so nothing
# can pass through them, and a step only gets this far at more than 24 m/s (at 600 steps a second).
DEEPEST_OVERLAP = 0.04
BOUNDARY_ELASTICITY = 0.5
BOUNDARY_FRICTION = 0.5

# pymunk's settings that are distances are in world units. Its default collision slop, the overlap allowed between
# touching shapes before they are pushed apart, is 0.1. The app used to simulate in screen pixels, 50 to the metre,
# so the overlap allowed was 0.1 px = 0.002 m; in metres the default would allow 50 times as much (10 cm).
COLLISION_SLOP = 0.002

# objects are made from descriptions of these kinds
_OBJECT_CLASSES = {cls.kind: cls for cls in (Ball, Block, Projectile)}
# new things are numbered per scene: "Ball 1", "Block 1", "Cannon 1", "Projectile 1"
_NUMBERED_NAME = re.compile(r"(Ball|Block|Projectile|Cannon) ([0-9]+)", re.ASCII)


class Scene:
    """Owns a pymunk space and everything in it: the fixed boundaries, movable objects (balls, blocks and
    projectiles) and cannons, with gravity and the simulated time.

    Objects are made and changed through the scene, so that it can keep its lists, names and cannons consistent.
    Their body and shape are there to draw them; change them only through the scene."""

    def __init__(self, width, height):
        """A scene width by height metres (the app's is 32 by 18), with the ground, ceiling and two walls."""
        width = as_positive(width, "width")
        height = as_number(height, "height")
        if height <= GROUND_HEIGHT:
            raise ValueError(f"height must be more than the ground's {GROUND_HEIGHT} m, not {height}")
        self._width, self._height = width, height

        self._space = pymunk.Space()
        self._space.collision_slop = COLLISION_SLOP
        # Every other pymunk setting is kept at its default, because none of them is a distance:
        #  - iterations (10) is a count, and damping (1), collision_bias (the fraction of an overlap left after a
        #    second) and collision_persistence (3 steps) have no length in them.
        #  - idle_speed_threshold is a speed, but at its default of 0 pymunk works it out from gravity, which is in
        #    metres now too. It only matters for sleeping, which stays off (sleep_time_threshold is infinite).
        #  - The one other distance, the rounded corners of a block, is set in metres where blocks are made.

        self._time = 0.0
        self._objects = []      # movable objects, in the order they were added
        self._models = []       # cannons
        self._boundaries = []   # the ground, ceiling and walls
        self._cannon_projectiles = {}  # hash table: each cannon -> its projectile
        self._name_counts = {"Ball": 0, "Block": 0, "Projectile": 0, "Cannon": 0}

        self.gravity = PLANET_GRAVITY["Earth"]
        self._create_boundaries()

    def _create_boundaries(self):
        width, height, thickness, far = self._width, self._height, BOUNDARY_THICKNESS, BOUNDARY_EXTRA
        # name, centre, size: where the app has always put them, in the same order. Then how much further each reaches
        # to the left, down, right and up: every way but into the scene
        for name, centre, size, extra in (
                ("Platform", (width / 2, GROUND_HEIGHT / 2), (width, GROUND_HEIGHT), (far, far, far, 0.0)),
                ("Ceiling", (width / 2, height), (width, thickness), (far, 0.0, far, far)),
                ("Left wall", (0.0, height / 2), (thickness, height), (far, far, 0.0, far)),
                ("Right wall", (width, height / 2), (thickness, height), (0.0, far, far, far))):
            boundary = Boundary(name, centre, size, BOUNDARY_ELASTICITY, BOUNDARY_FRICTION, extra)
            self._space.add(boundary.body, boundary.shape)
            self._boundaries.append(boundary)

    # ---- The scene ---------------------------------------------------------------------------------------------

    @property
    def width(self):
        """In metres."""
        return self._width

    @property
    def height(self):
        """In metres."""
        return self._height

    @property
    def ground_top(self):
        """The height of the ground's top surface, in metres."""
        return GROUND_HEIGHT

    @property
    def ground(self):
        """The ground: the Boundary named "Platform"."""
        return self._boundaries[0]

    @property
    def space(self):
        """The pymunk space, for drawing and queries. Change what is in it only through the scene."""
        return self._space

    @property
    def objects(self):
        """A new list of the movable objects, in the order they were added; changing it doesn't change the scene."""
        return list(self._objects)

    @property
    def models(self):
        """A new list of the cannons."""
        return list(self._models)

    @property
    def boundaries(self):
        """A new list of the ground, ceiling, left wall and right wall."""
        return list(self._boundaries)

    @property
    def cannon_projectile_mapping(self):
        """A read-only view of the dictionary (hash table) mapping each cannon to its projectile. A projectile
        stays mapped to its cannon after it leaves the scene."""
        return MappingProxyType(self._cannon_projectiles)

    @property
    def time(self):
        """The simulated time, in seconds. step(dt) advances it by dt."""
        return self._time

    @time.setter
    def time(self, seconds):
        self._time = as_non_negative(seconds, "time")

    @property
    def gravity(self):
        """The gravitational acceleration in m/s², positive downwards, as the properties panel shows it."""
        return -float(self._space.gravity.y)

    @gravity.setter
    def gravity(self, acceleration):
        self._space.gravity = (0.0, -as_number(acceleration, "gravity"))

    def find(self, name):
        """The object, cannon or boundary with this name, or None."""
        for thing in self._objects + self._models + self._boundaries:
            if thing.name == name:
                return thing
        return None

    # ---- Names -------------------------------------------------------------------------------------------------

    def _names_in_use(self):
        # a cannon's projectile keeps its name while it is out of the scene, so it can be put back
        return {thing.name for thing in self._objects + self._models + self._boundaries} | \
               {projectile.name for projectile in self._cannon_projectiles.values()}

    def _next_name(self, kind):
        """The next free name for a new thing of this kind. It is only taken once _note_name is called."""
        in_use = self._names_in_use()
        number = self._name_counts[kind] + 1
        while f"{kind} {number}" in in_use:
            number += 1
        return f"{kind} {number}"

    def _note_name(self, name):
        """Move the counter for a numbered name past it, so a new thing can't be given the same name."""
        match = _NUMBERED_NAME.fullmatch(name)
        if match:
            kind, number = match.group(1), int(match.group(2))
            self._name_counts[kind] = max(self._name_counts[kind], number)

    # ---- Adding and removing objects ---------------------------------------------------------------------------

    def add_ball(self, *, position, radius, mass, elasticity, friction, velocity=(0.0, 0.0)):
        """Add a ball, named "Ball n", and return it. position (its centre) in metres, radius in metres, mass in
        kilograms, velocity in m/s, up positive."""
        ball = Ball(self._next_name("Ball"), mass, elasticity, friction, radius)
        return self._place_new(ball, position, velocity)

    def add_block(self, *, position, width, height, mass, elasticity, friction, velocity=(0.0, 0.0)):
        """Add a block, named "Block n", and return it. position (its centre), width and height in metres, mass in
        kilograms, velocity in m/s, up positive."""
        block = Block(self._next_name("Block"), mass, elasticity, friction, width, height)
        return self._place_new(block, position, velocity)

    def _place_new(self, obj, position, velocity):
        position, velocity = as_vector(position, "position"), as_vector(velocity, "velocity")
        obj.body.position = position
        obj.body.velocity = velocity
        self._add_to_space(obj)
        self._objects.append(obj)
        self._note_name(obj.name)
        return obj

    def _add_to_space(self, obj):
        """Put a movable object's body and shape in the space, kept from passing through the boundaries."""
        obj.body.position_func = self._movement_within_boundaries(obj)
        self._space.add(obj.body, obj.shape)

    def _movement_within_boundaries(self, obj):
        """The function pymunk calls to move the object on each step, before it looks for shapes that touch.

        On its own pymunk moves an object by its velocity, then sees what it overlaps, so a fast enough object is past a
        wall before the wall is noticed. Pushing overlapping objects apart can also force one slowly through a wall.
        Here, a move that would take the object more than DEEPEST_OVERLAP into a boundary stops there instead. pymunk
        then finds them touching and works out the bounce as usual. An object that is already deeper, because it was
        placed there, isn't moved any deeper. So an object whose centre is in the scene stays in it."""
        move = pymunk.Body.update_position
        shape, reach = obj.shape, obj.reach
        face = BOUNDARY_THICKNESS / 2
        # the furthest that the left, right, bottom and top of the object can go
        furthest_left, furthest_right = face - DEEPEST_OVERLAP, self._width - face + DEEPEST_OVERLAP
        lowest, highest = GROUND_HEIGHT - DEEPEST_OVERLAP, self._height - face + DEEPEST_OVERLAP
        # a centre between these can't be too deep whichever way the object is turned, which is quick to check
        clear_left, clear_right = furthest_left + reach, furthest_right - reach
        clear_bottom, clear_top = lowest + reach, highest - reach

        def move_within_boundaries(body, dt):
            old_x, old_y = body.position
            move(body, dt)
            x, y = body.position
            if clear_left <= x <= clear_right and clear_bottom <= y <= clear_top:
                return
            box = shape.cache_bb()  # around the object where it is now
            new_x = max(x, min(old_x, furthest_left + x - box.left))
            new_x = min(new_x, max(old_x, furthest_right + x - box.right))
            new_y = max(y, min(old_y, lowest + y - box.bottom))
            new_y = min(new_y, max(old_y, highest + y - box.top))
            if new_x != x or new_y != y:
                body.position = (new_x, new_y)

        return move_within_boundaries

    def remove(self, obj):
        """Take a movable object out of the scene. A cannon's projectile stays mapped to its cannon."""
        if obj not in self._objects:
            raise ValueError(f"{obj!r} is not in the scene")
        self._space.remove(obj.body, obj.shape)
        self._objects.remove(obj)

    def remove_objects_outside(self):
        """Remove every movable object whose centre is outside the scene, and return them in a list. Objects can't pass
        through the boundaries, so this is a safety net: for one that was placed outside, say."""
        outside = [obj for obj in self._objects if not self._contains(obj.body.position)]
        for obj in outside:
            self.remove(obj)
        return outside

    def _contains(self, position):
        x, y = position
        return 0 <= x <= self._width and 0 <= y <= self._height

    # ---- Forces, motion and properties -------------------------------------------------------------------------

    @staticmethod
    def _check_movable(obj):
        if not isinstance(obj, MovableObject):
            raise TypeError(f"{obj!r} is not a ball, block or projectile")

    def apply_force(self, obj, force):
        """Add force, (x, y) in newtons with up positive, to the object's applied force. The applied force acts on
        every step until it is changed or cleared."""
        self._check_movable(obj)
        force_x, force_y = as_vector(force, "force")
        applied_x, applied_y = obj.applied_force
        obj.applied_force = (applied_x + force_x, applied_y + force_y)

    def clear_force(self, obj):
        """Remove the object's applied force."""
        self._check_movable(obj)
        obj.applied_force = (0.0, 0.0)

    def step(self, dt):
        """Apply every object's applied force, advance the physics by dt seconds, then advance the time by dt."""
        dt = as_positive(dt, "dt")
        for obj in self._objects:
            obj.body.force = obj.applied_force  # it acts at the centre, so it has no turning effect
        self._space.step(dt)
        self._time += dt

    def set_properties(self, obj, *, mass=None, elasticity=None, friction=None):
        """Change any of an object's mass (kg), elasticity and friction, leaving the rest as they are. A boundary's
        elasticity and friction can be changed too, but it has no mass."""
        if not isinstance(obj, SceneObject):
            raise TypeError(f"{obj!r} has no mass, elasticity or friction")
        if mass is not None:
            if not isinstance(obj, MovableObject):
                raise ValueError(f"{obj.name} has no mass to change")
            mass = as_positive(mass, "mass")
        if elasticity is not None:
            elasticity = as_non_negative(elasticity, "elasticity")
        if friction is not None:
            friction = as_non_negative(friction, "friction")
        # all checked: now change them
        if mass is not None:
            obj.shape.mass = mass
        if elasticity is not None:
            obj.shape.elasticity = elasticity
        if friction is not None:
            obj.shape.friction = friction

    # ---- Cannons -----------------------------------------------------------------------------------------------

    def add_cannon(self, x):
        """Add a cannon centred at x metres, named "Cannon n", with its projectile ("Projectile n") at rest in it,
        on the ground, and return the cannon."""
        cannon = Cannon(self._next_name("Cannon"), as_number(x, "x"))
        projectile = Projectile(self._next_name("Projectile"), PROJECTILE_MASS, PROJECTILE_ELASTICITY,
                                PROJECTILE_FRICTION, PROJECTILE_RADIUS)
        self._place_new(projectile, self._loaded_position(cannon, projectile), (0.0, 0.0))
        self._models.append(cannon)
        self._cannon_projectiles[cannon] = projectile  # hash table
        self._note_name(cannon.name)
        return cannon

    def projectile_of(self, cannon):
        """The cannon's projectile, whether or not it is in the scene."""
        self._check_cannon(cannon)
        return self._cannon_projectiles[cannon]

    def aim(self, cannon, angle_degrees):
        """Point the cannon at an angle in degrees, anticlockwise from the positive horizontal."""
        self._check_cannon(cannon)
        cannon._angle_degrees = as_number(angle_degrees, "angle")

    def launch(self, cannon, angle_degrees, speed):
        """Aim the cannon at angle_degrees and fire: its projectile's velocity changes by speed (m/s) in that
        direction. A projectile that has left the scene is not put back."""
        self._check_cannon(cannon)
        velocity_x, velocity_y = resolve_vector(as_number(speed, "speed"), angle_degrees)
        self.aim(cannon, angle_degrees)
        body = self._cannon_projectiles[cannon].body
        body.velocity = (body.velocity.x + velocity_x, body.velocity.y + velocity_y)

    def reload(self, cannon):
        """Put the cannon's projectile back in it, at rest and level. A projectile that has left the scene is moved
        but not put back in the scene."""
        self._check_cannon(cannon)
        projectile = self._cannon_projectiles[cannon]
        body = projectile.body
        body.position = self._loaded_position(cannon, projectile)
        body.velocity = (0.0, 0.0)
        body.angular_velocity = 0.0
        body.angle = 0.0
        if body.space is not None:
            self._space.reindex_shapes_for_body(body)

    def _check_cannon(self, cannon):
        if cannon not in self._cannon_projectiles:
            raise ValueError(f"{cannon!r} is not a cannon in this scene")

    @staticmethod
    def _loaded_position(cannon, projectile):
        # at the cannon's centre, resting on the ground
        return cannon.x, GROUND_HEIGHT + projectile.radius

    # ---- Measurements (unrounded: rounding is for displays) ----------------------------------------------------

    def height_above_ground(self, obj):
        """The height of the object's bottom above the ground's top, in metres. The bottom is the centre less the
        radius of a ball or projectile, or half the height of a block, as if the object were level."""
        self._check_movable(obj)
        return float(obj.body.position.y) - obj.bottom_offset - GROUND_HEIGHT

    def horizontal_velocity(self, obj):
        """In m/s, right positive."""
        self._check_movable(obj)
        return float(obj.body.velocity.x)

    def vertical_velocity(self, obj):
        """In m/s, up positive."""
        self._check_movable(obj)
        return float(obj.body.velocity.y)

    def speed(self, obj):
        """The size of the velocity, in m/s."""
        self._check_movable(obj)
        return math.hypot(*obj.body.velocity)

    def kinetic_energy(self, obj):
        """½mv², in joules."""
        return 0.5 * obj.mass * self.speed(obj) ** 2

    def gravitational_potential_energy(self, obj):
        """mgh, in joules, with h the height above the ground and g the scene's gravity."""
        return obj.mass * self.gravity * self.height_above_ground(obj)

    def measurements(self, obj):
        """Every measurement above, keyed as the graph and its CSV file name them."""
        return {
            "Height": self.height_above_ground(obj),
            "Velocity": self.speed(obj),
            "Vertical velocity": self.vertical_velocity(obj),
            "Horizontal velocity": self.horizontal_velocity(obj),
            "Kinetic energy": self.kinetic_energy(obj),
            "Gravitational potential energy": self.gravitational_potential_energy(obj),
        }

    # ---- Descriptions and snapshots ----------------------------------------------------------------------------

    def describe(self, obj):
        """An ObjectDescription of a movable object, from which add_from can recreate it exactly."""
        self._check_movable(obj)
        return ObjectDescription(
            kind=obj.kind, name=obj.name, position=obj.position, velocity=obj.velocity,
            angle=obj.angle, angular_velocity=obj.angular_velocity,
            mass=obj.mass, elasticity=obj.elasticity, friction=obj.friction,
            applied_force=obj.applied_force,
            show_velocity_vectors=obj.show_velocity_vectors, show_force_vectors=obj.show_force_vectors,
            **obj.dimensions)

    def add_from(self, description):
        """Recreate an object from its description, with the description's name, and return it. The name must not
        already be in use in this scene."""
        if not isinstance(description, ObjectDescription):
            raise TypeError(f"expected an ObjectDescription, not {type(description).__name__}")
        if description.name in self._names_in_use():
            raise ValueError(f"the name {description.name!r} is already in use in this scene")
        obj = self._make(description)
        self._add_to_space(obj)
        self._objects.append(obj)
        self._note_name(obj.name)
        return obj

    @staticmethod
    def _make(description):
        """A new object matching the description, not yet in the space."""
        cls = _OBJECT_CLASSES[description.kind]
        obj = cls(description.name, description.mass, description.elasticity, description.friction,
                  **description.dimensions)
        Scene._set_motion(obj, description)
        return obj

    @staticmethod
    def _set_motion(obj, description):
        """Set everything a description holds besides the kind, name, sizes and properties."""
        body = obj.body
        body.position = description.position
        body.velocity = description.velocity
        body.angle = description.angle
        body.angular_velocity = description.angular_velocity
        body.force = (0.0, 0.0)
        body.torque = 0.0
        obj.applied_force = description.applied_force
        obj.show_velocity_vectors = description.show_velocity_vectors
        obj.show_force_vectors = description.show_force_vectors

    def snapshot(self):
        """A SceneSnapshot of everything that can change: the objects, cannons, gravity and time."""
        return SceneSnapshot(
            objects=tuple(self.describe(obj) for obj in self._objects),
            cannons=tuple(CannonDescription(name=cannon.name, x=cannon.x, angle_degrees=cannon.angle_degrees,
                                            projectile_name=self._cannon_projectiles[cannon].name)
                          for cannon in self._models),
            gravity=self.gravity, time=self._time)

    def restore(self, snapshot):
        """Make the scene match the snapshot exactly.

        Objects and cannons that are still here, matched by name, are updated in place, so references to them stay
        valid. A cannon's projectile that has left the scene counts as still here. Missing ones are recreated, and
        ones not in the snapshot are removed. An object whose kind differs from its description is replaced."""
        if not isinstance(snapshot, SceneSnapshot):
            raise TypeError(f"expected a SceneSnapshot, not {type(snapshot).__name__}")
        boundary_names = {boundary.name for boundary in self._boundaries}
        for name in [d.name for d in snapshot.objects] + [d.name for d in snapshot.cannons] + \
                    [d.projectile_name for d in snapshot.cannons]:
            if name in boundary_names:
                raise ValueError(f"{name!r} is the name of one of the scene's boundaries")
        # the snapshot has been checked, when it was made and above, so nothing below should fail part way

        self._restore_objects(snapshot.objects)
        self._restore_cannons(snapshot.cannons)
        self.gravity = snapshot.gravity
        self._time = snapshot.time
        for name in self._names_in_use():
            self._note_name(name)

    def _restore_objects(self, descriptions):
        candidates = {obj.name: obj for obj in self._objects}
        for projectile in self._cannon_projectiles.values():
            candidates.setdefault(projectile.name, projectile)

        restored = []
        for description in descriptions:
            obj = candidates.get(description.name)
            if obj is None or obj.kind != description.kind:
                obj = self._make(description)
            else:
                self._update(obj, description)
            restored.append(obj)

        # every object is taken out of the space and the restored ones put back, in the snapshot's order: pymunk
        # then forgets the contacts it remembered from where they were, which would otherwise be drawn and used in
        # the next step as if they still touched
        for obj in self._objects + restored:
            if obj.body.space is not None:
                self._space.remove(obj.body, obj.shape)
        for obj in restored:
            self._add_to_space(obj)
        self._objects = restored

    def _update(self, obj, description):
        """Make an existing object match its description, keeping the object itself."""
        if obj.dimensions != description.dimensions:
            if obj.body.space is not None:
                self._space.remove(obj.body, obj.shape)
            obj._resize(**description.dimensions)  # a new body and shape, added back by _restore_objects
        obj.shape.mass = description.mass
        obj.shape.elasticity = description.elasticity
        obj.shape.friction = description.friction
        self._set_motion(obj, description)

    def _restore_cannons(self, descriptions):
        candidates = {cannon.name: cannon for cannon in self._models}
        objects_by_name = {obj.name: obj for obj in self._objects}
        models, mapping = [], {}
        for description in descriptions:
            cannon = candidates.get(description.name)
            if cannon is None:
                cannon = Cannon(description.name, description.x, description.angle_degrees)
            else:
                cannon._x, cannon._angle_degrees = description.x, description.angle_degrees

            projectile = objects_by_name.get(description.projectile_name)
            if projectile is None:
                # its projectile had left the scene: keep the one it has if the name matches, or make one in it
                projectile = self._cannon_projectiles.get(cannon)
                if projectile is None or projectile.name != description.projectile_name:
                    projectile = Projectile(description.projectile_name, PROJECTILE_MASS, PROJECTILE_ELASTICITY,
                                            PROJECTILE_FRICTION, PROJECTILE_RADIUS)
                    projectile.body.position = self._loaded_position(cannon, projectile)
            models.append(cannon)
            mapping[cannon] = projectile  # hash table
        self._models = models
        self._cannon_projectiles = mapping
