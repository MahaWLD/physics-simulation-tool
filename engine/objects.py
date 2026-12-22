"""The things a scene holds, in SI units: metres, kilograms, seconds and radians, with x to the right and y up.

SceneObject is the abstract base class of everything with a physics shape. Each kind of object creates its own
shape, which demonstrates polymorphism: a Ball is a circle, a Block a box with rounded corners and a Boundary a
plain box. A Cannon has no physics shape, so it is not a SceneObject.

Objects are made and changed through a Scene, which owns the pymunk space they are added to. Their properties
here are for reading: position, velocity and the rest come back as plain floats and (x, y) tuples.
"""
import math
from abc import ABC, abstractmethod

import pymunk

from .values import as_non_negative, as_number, as_positive, as_vector

# A block's corners are rounded with this radius. The rounding is added outside the width and height given, as
# it always has been, so a block collides as if it were this much bigger on every side: a 1 m block as 1.08 m.
BLOCK_CORNER_RADIUS = 0.04

# the ball each cannon fires
PROJECTILE_RADIUS = 0.7
PROJECTILE_MASS = 50.0
PROJECTILE_ELASTICITY = 0.5
PROJECTILE_FRICTION = 0.5


class SceneObject(ABC):
    """Anything in the scene with a pymunk body and shape.

    Subclasses implement create_shape to say what shape they have; making the body and setting elasticity and
    friction is shared."""

    _BODY_TYPE = pymunk.Body.DYNAMIC

    def __init__(self, name, elasticity, friction):
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"name must be some text, not {name!r}")
        self._name = name
        self.body = None
        self.shape = None
        self._build(elasticity=as_non_negative(elasticity, "elasticity"),
                    friction=as_non_negative(friction, "friction"))

    def _build(self, elasticity, friction):
        """Make a new body and shape. The scene adds them to its space."""
        self.body = pymunk.Body(body_type=self._BODY_TYPE)
        self.shape = self.create_shape(self.body)
        self.shape.elasticity = elasticity
        self.shape.friction = friction

    @abstractmethod
    def create_shape(self, body):
        """Create and return this object's pymunk shape, attached to body, with its size in metres."""

    @property
    def name(self):
        """The object's name, unique in its scene, such as "Ball 1"."""
        return self._name

    @property
    def position(self):
        """The centre, in metres, as a plain (x, y) tuple."""
        return as_vector(self.body.position)

    @property
    def elasticity(self):
        return self.shape.elasticity

    @property
    def friction(self):
        return self.shape.friction

    def __repr__(self):
        return f"<{type(self).__name__} {self._name!r}>"


class Boundary(SceneObject):
    """The ground, the ceiling or a wall: a box that never moves. Its elasticity and friction can be changed.

    Its position and size are those of the box at the scene's edge. Its shape can also carry on past the edge, out of
    sight, so that an object overlapping it is always pushed back into the scene and never out of the far side."""

    # kinematic rather than static, as the app has always made them, so collisions behave exactly as before
    _BODY_TYPE = pymunk.Body.KINEMATIC

    def __init__(self, name, position, size, elasticity, friction, extra=(0.0, 0.0, 0.0, 0.0)):
        """extra: how much further than the box the shape reaches, in metres, to the left, down, right and up."""
        width, height = as_vector(size, "size")
        self._extra = tuple(as_non_negative(distance, "extra") for distance in extra)
        self._size = (as_positive(width, "width"), as_positive(height, "height"))
        position = as_vector(position, "position")
        super().__init__(name, elasticity, friction)
        self.body.position = position

    def create_shape(self, body):
        half_width, half_height = self._size[0] / 2, self._size[1] / 2
        extra_left, extra_down, extra_right, extra_up = self._extra
        left, bottom = -half_width - extra_left, -half_height - extra_down
        right, top = half_width + extra_right, half_height + extra_up
        return pymunk.Poly(body, [(left, bottom), (right, bottom), (right, top), (left, top)])

    @property
    def size(self):
        """(width, height) in metres."""
        return self._size


class MovableObject(SceneObject):
    """An object that moves under gravity, collisions and applied forces: a ball, a block or a projectile.

    Besides its physics body it has an applied force, in newtons, which the scene applies on every step until it
    is changed, and two display settings: whether its velocity and force vectors are shown."""

    kind = None  # "Ball", "Block" or "Projectile", set by each subclass; used in descriptions

    def __init__(self, name, mass, elasticity, friction):
        self._mass = as_positive(mass, "mass")  # read by _build, so set first
        super().__init__(name, elasticity, friction)
        self._applied_force = (0.0, 0.0)
        self.show_velocity_vectors = True
        self.show_force_vectors = False

    def _build(self, elasticity, friction):
        super()._build(elasticity, friction)
        # the body's mass and moment of inertia follow from the shape's mass and size once it is in a space
        self.shape.mass = self._mass

    @property
    @abstractmethod
    def dimensions(self):
        """The sizes that define the shape, in metres, by name: {"radius": r} or {"width": w, "height": h}."""

    @abstractmethod
    def _set_dimensions(self, **dimensions):
        """Store new sizes, named as in dimensions. The scene then rebuilds the shape."""

    @property
    @abstractmethod
    def bottom_offset(self):
        """How far the object's bottom is below its centre when it is level, in metres."""

    @property
    @abstractmethod
    def reach(self):
        """The distance from the object's centre to the furthest part of its shape, in metres."""

    def _resize(self, **dimensions):
        """Give the object new sizes, keeping its mass, elasticity and friction. This makes a new body and shape,
        so the scene must take the old ones out of its space first and set the body's motion afterwards."""
        elasticity, friction = self.shape.elasticity, self.shape.friction
        self._mass = self.shape.mass
        self._set_dimensions(**dimensions)
        self._build(elasticity, friction)

    @property
    def velocity(self):
        """In m/s, up positive, as a plain (x, y) tuple."""
        return as_vector(self.body.velocity)

    @property
    def angle(self):
        """In radians, anticlockwise positive."""
        return float(self.body.angle)

    @property
    def angular_velocity(self):
        """In radians per second, anticlockwise positive."""
        return float(self.body.angular_velocity)

    @property
    def mass(self):
        """In kilograms. Read from the shape: the body's mass is only worked out once it is in a space."""
        return float(self.shape.mass)

    @property
    def applied_force(self):
        """The force applied on every step, in newtons, up positive, as a plain (x, y) tuple."""
        return self._applied_force

    @applied_force.setter
    def applied_force(self, force):
        self._applied_force = as_vector(force, "applied force")


class Ball(MovableObject):
    """A ball: a circle of the given radius."""

    kind = "Ball"

    def __init__(self, name, mass, elasticity, friction, radius):
        self._radius = as_positive(radius, "radius")  # read by create_shape, so set first
        super().__init__(name, mass, elasticity, friction)

    def create_shape(self, body):
        return pymunk.Circle(body, self._radius)

    @property
    def radius(self):
        return self._radius

    @property
    def dimensions(self):
        return {"radius": self._radius}

    def _set_dimensions(self, radius):
        self._radius = as_positive(radius, "radius")

    @property
    def bottom_offset(self):
        return self._radius

    @property
    def reach(self):
        return self._radius


class Projectile(Ball):
    """The ball a cannon fires. It behaves as a ball; it is its own kind so it is named and described as one."""

    kind = "Projectile"


class Block(MovableObject):
    """A block: a box of the given width and height, with rounded corners (see BLOCK_CORNER_RADIUS)."""

    kind = "Block"

    def __init__(self, name, mass, elasticity, friction, width, height):
        self._width = as_positive(width, "width")  # read by create_shape, so set first
        self._height = as_positive(height, "height")
        super().__init__(name, mass, elasticity, friction)

    def create_shape(self, body):
        return pymunk.Poly.create_box(body, (self._width, self._height), radius=BLOCK_CORNER_RADIUS)

    @property
    def width(self):
        return self._width

    @property
    def height(self):
        return self._height

    @property
    def dimensions(self):
        return {"width": self._width, "height": self._height}

    def _set_dimensions(self, width, height):
        self._width = as_positive(width, "width")
        self._height = as_positive(height, "height")

    @property
    def bottom_offset(self):
        # half the height given, not counting the rounded corners, as the app has always measured it
        return self._height / 2

    @property
    def reach(self):
        return math.hypot(self._width, self._height) / 2 + BLOCK_CORNER_RADIUS


class Cannon:
    """A cannon. It has no physics shape: the scene keeps its position and angle, for drawing, and maps it to its
    projectile in Scene.cannon_projectile_mapping. Aim and fire it through the scene."""

    def __init__(self, name, x, angle_degrees=0.0):
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"name must be some text, not {name!r}")
        self._name = name
        self._x = as_number(x, "x")
        self._angle_degrees = as_number(angle_degrees, "angle")

    @property
    def name(self):
        return self._name

    @property
    def x(self):
        """The horizontal position of the cannon's centre, in metres. Its projectile sits here when loaded."""
        return self._x

    @property
    def angle_degrees(self):
        """The angle it points at, in degrees anticlockwise from the positive horizontal, as users enter it."""
        return self._angle_degrees

    def __repr__(self):
        return f"<Cannon {self._name!r}>"
