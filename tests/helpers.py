"""Helpers for building objects and reading results in the units users see."""

PIXELS_PER_METRE = 50  # as in simulation.py


def ball_data(**overrides):
    """Form data for a ball, as the add-object form builds it (SI units, position in pixels)."""
    data = {"object": "ball", "mass": 2.0, "elasticity": 0.5, "friction": 0.5, "position": (400, 300),
            "radius": 0.5, "initial_velocity_x": 0, "initial_velocity_y": 0}
    data.update(overrides)
    return data


def block_data(**overrides):
    data = {"object": "block", "mass": 2.0, "elasticity": 0.5, "friction": 0.5, "position": (800, 300),
            "width": 1.0, "height": 1.0, "initial_velocity_x": 0, "initial_velocity_y": 0}
    data.update(overrides)
    return data


def velocity_m(obj):
    """Velocity in m/s with up as positive, as users see it."""
    vx, vy = obj.body.velocity
    return vx / PIXELS_PER_METRE, -vy / PIXELS_PER_METRE


def step(sim, seconds):
    """Advance the physics as the simulator page does, re-applying each object's forces every step."""
    for _ in range(round(seconds / sim.DT)):
        for obj in sim.objects:
            obj.body.force = (0, 0)
            sim.apply_force(obj, (obj.force_x, obj.force_y))
        sim.space.step(sim.DT)
