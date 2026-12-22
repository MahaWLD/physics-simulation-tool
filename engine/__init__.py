"""The simulator's physics engine, in SI units, with no drawing, saving or windows.

Everything is in metres, seconds, kilograms, newtons and radians, with x to the right, y up and the origin at
the scene's bottom-left corner. It imports only the standard library and pymunk.

    scene = Scene(32, 18)
    ball = scene.add_ball(position=(4, 10), radius=0.5, mass=2, elasticity=0.5, friction=0.5, velocity=(3, 4))
    scene.step(1 / 60)
    saved = scene.snapshot().to_dict()          # plain, JSON-safe data
    scene.restore(SceneSnapshot.from_dict(saved))
"""
from .descriptions import OBJECT_KINDS, CannonDescription, ObjectDescription, SceneSnapshot
from .objects import (BLOCK_CORNER_RADIUS, PROJECTILE_ELASTICITY, PROJECTILE_FRICTION, PROJECTILE_MASS,
                      PROJECTILE_RADIUS, Ball, Block, Boundary, Cannon, MovableObject, Projectile, SceneObject)
from .scene import (BOUNDARY_ELASTICITY, BOUNDARY_FRICTION, BOUNDARY_THICKNESS, COLLISION_SLOP, GROUND_HEIGHT,
                    PLANET_GRAVITY, Scene)
from .values import resolve_vector

__all__ = [
    "Scene", "PLANET_GRAVITY", "GROUND_HEIGHT", "BOUNDARY_THICKNESS", "BOUNDARY_ELASTICITY", "BOUNDARY_FRICTION",
    "COLLISION_SLOP",
    "SceneObject", "MovableObject", "Ball", "Block", "Projectile", "Boundary", "Cannon", "BLOCK_CORNER_RADIUS",
    "PROJECTILE_RADIUS", "PROJECTILE_MASS", "PROJECTILE_ELASTICITY", "PROJECTILE_FRICTION",
    "ObjectDescription", "CannonDescription", "SceneSnapshot", "OBJECT_KINDS",
    "resolve_vector",
]
