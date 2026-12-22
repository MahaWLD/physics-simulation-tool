"""Checking numbers and vectors given to the engine, and resolving a vector from its size and angle.

Vectors are always plain (x, y) tuples of floats. A pymunk Vec2d is itself a tuple, and a zero one counts as
false, so it is always converted to a plain tuple rather than stored as it is or tested for truth.
"""
import math


def as_number(value, name="value"):
    """Return value as a finite float, or raise ValueError. Text and booleans are refused, so a mistake such as
    passing a form's text or a checkbox's state is caught rather than converted."""
    if isinstance(value, (bool, str, bytes)):
        raise ValueError(f"{name} must be a number, not {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, not {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number, not {value!r}")
    return number


def as_positive(value, name="value"):
    """Return value as a float greater than 0, or raise ValueError."""
    number = as_number(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be more than 0, not {value!r}")
    return number


def as_non_negative(value, name="value"):
    """Return value as a float of 0 or more, or raise ValueError."""
    number = as_number(value, name)
    if number < 0:
        raise ValueError(f"{name} must be 0 or more, not {value!r}")
    return number


def as_vector(value, name="vector"):
    """Return value, any pair of numbers (a tuple, a list or a pymunk Vec2d), as a plain (x, y) tuple of floats."""
    if isinstance(value, (str, bytes)):
        raise ValueError(f"{name} must be a pair of numbers (x, y), not {value!r}")
    try:
        x, y = value
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a pair of numbers (x, y), not {value!r}") from None
    return as_number(x, f"{name} x"), as_number(y, f"{name} y")


def resolve_vector(magnitude, angle_degrees):
    """The (x, y) components of a vector of the given size at an angle in degrees, measured anticlockwise from the
    positive horizontal, with up as positive. For example, 10 at 90 degrees is (0, 10)."""
    magnitude = as_number(magnitude, "magnitude")
    angle = math.radians(as_number(angle_degrees, "angle"))
    return magnitude * math.cos(angle), magnitude * math.sin(angle)
