"""Plain-data records of a scene's changeable state, for undo/redo, restart and saving.

ObjectDescription describes one movable object, CannonDescription one cannon, and SceneSnapshot a whole scene.
They never change once made, hold only strings, numbers, booleans and tuples (no pymunk objects and no references
to scene objects), and convert to and from JSON-safe dictionaries with to_dict() and from_dict(), in which every
number is a float and every vector a plain [x, y] list.

All values are SI with y up: metres, m/s, kilograms, newtons, and radians anticlockwise for an object's angle.
"""
from dataclasses import dataclass, fields
from typing import Optional, Tuple

from .values import as_non_negative, as_number, as_positive, as_vector

OBJECT_KINDS = ("Ball", "Block", "Projectile")
_ROUND_KINDS = ("Ball", "Projectile")


def _check_name(name, what="name"):
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"{what} must be some text, not {name!r}")
    return name


def _as_bool(value, name):
    # JSON gives True/False; a database may give 1/0
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise ValueError(f"{name} must be True or False, not {value!r}")


def _from_dict(cls, data):
    """Make a cls from a dictionary made by its to_dict(). Missing or unknown keys raise ValueError."""
    if not isinstance(data, dict):
        raise ValueError(f"a {cls.__name__} must be read from a dictionary, not {type(data).__name__}")
    names = {f.name for f in fields(cls)}
    unknown = sorted(set(data) - names)
    if unknown:
        raise ValueError(f"unknown {cls.__name__} keys: {', '.join(map(str, unknown))}")
    try:
        return cls(**data)
    except TypeError as error:  # a required key is missing
        raise ValueError(f"incomplete {cls.__name__}: {error}") from None


def _vector_list(vector):
    return [float(vector[0]), float(vector[1])]


@dataclass(frozen=True)
class ObjectDescription:
    """Everything needed to recreate a movable object exactly.

    kind is "Ball", "Block" or "Projectile". A ball or projectile has a radius; a block has a width and height.
    The values are checked and normalised when it is made: numbers become floats and vectors (x, y) tuples, and a
    value that is missing, of the wrong kind or out of range raises ValueError."""

    kind: str
    name: str
    position: Tuple[float, float]
    mass: float
    elasticity: float
    friction: float
    velocity: Tuple[float, float] = (0.0, 0.0)
    angle: float = 0.0
    angular_velocity: float = 0.0
    radius: Optional[float] = None
    width: Optional[float] = None
    height: Optional[float] = None
    applied_force: Tuple[float, float] = (0.0, 0.0)
    show_velocity_vectors: bool = True
    show_force_vectors: bool = False

    def __post_init__(self):
        if self.kind not in OBJECT_KINDS:
            raise ValueError(f"kind must be one of {', '.join(OBJECT_KINDS)}, not {self.kind!r}")
        _check_name(self.name)
        normalised = {
            "position": as_vector(self.position, "position"),
            "velocity": as_vector(self.velocity, "velocity"),
            "angle": as_number(self.angle, "angle"),
            "angular_velocity": as_number(self.angular_velocity, "angular velocity"),
            "mass": as_positive(self.mass, "mass"),
            "elasticity": as_non_negative(self.elasticity, "elasticity"),
            "friction": as_non_negative(self.friction, "friction"),
            "applied_force": as_vector(self.applied_force, "applied force"),
            "show_velocity_vectors": _as_bool(self.show_velocity_vectors, "show_velocity_vectors"),
            "show_force_vectors": _as_bool(self.show_force_vectors, "show_force_vectors"),
        }
        if self.kind in _ROUND_KINDS:
            if self.radius is None or self.width is not None or self.height is not None:
                raise ValueError(f"a {self.kind} needs a radius, and no width or height")
            normalised["radius"] = as_positive(self.radius, "radius")
        else:
            if self.width is None or self.height is None or self.radius is not None:
                raise ValueError(f"a {self.kind} needs a width and height, and no radius")
            normalised["width"] = as_positive(self.width, "width")
            normalised["height"] = as_positive(self.height, "height")
        for name, value in normalised.items():
            object.__setattr__(self, name, value)  # frozen: set once, here

    @property
    def dimensions(self):
        """The sizes that define the shape, by name: {"radius": r} or {"width": w, "height": h}."""
        if self.kind in _ROUND_KINDS:
            return {"radius": self.radius}
        return {"width": self.width, "height": self.height}

    def to_dict(self):
        """A JSON-safe dictionary: floats, strings, booleans and [x, y] lists. Only the sizes this kind of object
        has are included."""
        data = {
            "kind": self.kind,
            "name": self.name,
            "position": _vector_list(self.position),
            "velocity": _vector_list(self.velocity),
            "angle": float(self.angle),
            "angular_velocity": float(self.angular_velocity),
            "mass": float(self.mass),
            "elasticity": float(self.elasticity),
            "friction": float(self.friction),
        }
        data.update({name: float(value) for name, value in self.dimensions.items()})
        data.update({
            "applied_force": _vector_list(self.applied_force),
            "show_velocity_vectors": self.show_velocity_vectors,
            "show_force_vectors": self.show_force_vectors,
        })
        return data

    @classmethod
    def from_dict(cls, data):
        """The reverse of to_dict. Raises ValueError for missing, unknown or invalid values."""
        return _from_dict(cls, data)


@dataclass(frozen=True)
class CannonDescription:
    """A cannon: its name, the x position of its centre in metres, its angle in degrees anticlockwise from the
    positive horizontal, and the name of its projectile."""

    name: str
    x: float
    angle_degrees: float
    projectile_name: str

    def __post_init__(self):
        _check_name(self.name)
        _check_name(self.projectile_name, "projectile_name")
        object.__setattr__(self, "x", as_number(self.x, "x"))
        object.__setattr__(self, "angle_degrees", as_number(self.angle_degrees, "angle"))

    def to_dict(self):
        return {"name": self.name, "x": float(self.x), "angle_degrees": float(self.angle_degrees),
                "projectile_name": self.projectile_name}

    @classmethod
    def from_dict(cls, data):
        return _from_dict(cls, data)


@dataclass(frozen=True)
class SceneSnapshot:
    """The whole changeable state of a scene: its movable objects, in order, its cannons, gravity (m/s², positive
    downwards) and simulated time (seconds).

    A cannon's projectile is described among the objects while it is in the scene. If it has left the scene, only
    the cannon records its name.

    Names must be unique, and each cannon's projectile name must belong to it alone; if an object has that name
    it must be a projectile. Breaking these rules raises ValueError."""

    objects: Tuple[ObjectDescription, ...]
    cannons: Tuple[CannonDescription, ...]
    gravity: float
    time: float

    def __post_init__(self):
        objects = tuple(self.objects)
        cannons = tuple(self.cannons)
        for description in objects:
            if not isinstance(description, ObjectDescription):
                raise ValueError(f"objects must be ObjectDescriptions, not {type(description).__name__}")
        for description in cannons:
            if not isinstance(description, CannonDescription):
                raise ValueError(f"cannons must be CannonDescriptions, not {type(description).__name__}")
        object.__setattr__(self, "objects", objects)
        object.__setattr__(self, "cannons", cannons)
        object.__setattr__(self, "gravity", as_number(self.gravity, "gravity"))
        object.__setattr__(self, "time", as_non_negative(self.time, "time"))
        self._check_names()

    def _check_names(self):
        kinds = {}
        for description in self.objects:
            if description.name in kinds:
                raise ValueError(f"two objects are named {description.name!r}")
            kinds[description.name] = description.kind
        projectile_names = set()
        for cannon in self.cannons:
            if cannon.name in kinds:
                raise ValueError(f"{cannon.name!r} is the name of more than one thing")
            kinds[cannon.name] = "Cannon"
            if cannon.projectile_name in projectile_names:
                raise ValueError(f"two cannons have the projectile {cannon.projectile_name!r}")
            projectile_names.add(cannon.projectile_name)
        for cannon in self.cannons:
            kind = kinds.get(cannon.projectile_name, "Projectile")
            if kind != "Projectile":
                raise ValueError(f"{cannon.name}'s projectile {cannon.projectile_name!r} is a {kind}")

    def to_dict(self):
        """A JSON-safe dictionary: floats, strings, booleans, lists and dictionaries."""
        return {
            "objects": [description.to_dict() for description in self.objects],
            "cannons": [description.to_dict() for description in self.cannons],
            "gravity": float(self.gravity),
            "time": float(self.time),
        }

    @classmethod
    def from_dict(cls, data):
        """The reverse of to_dict. Raises ValueError for missing, unknown or invalid values."""
        if not isinstance(data, dict):
            raise ValueError(f"a SceneSnapshot must be read from a dictionary, not {type(data).__name__}")
        unknown = sorted(set(data) - {"objects", "cannons", "gravity", "time"})
        if unknown:
            raise ValueError(f"unknown SceneSnapshot keys: {', '.join(map(str, unknown))}")
        try:
            objects, cannons = data["objects"], data["cannons"]
            gravity, time = data["gravity"], data["time"]
        except KeyError as error:
            raise ValueError(f"incomplete SceneSnapshot: missing {error}") from None
        if not isinstance(objects, list) or not isinstance(cannons, list):
            raise ValueError("a SceneSnapshot's objects and cannons must be lists")
        return cls(objects=tuple(ObjectDescription.from_dict(item) for item in objects),
                   cannons=tuple(CannonDescription.from_dict(item) for item in cannons),
                   gravity=gravity, time=time)
