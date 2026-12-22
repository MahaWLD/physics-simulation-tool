"""Helpers for building objects as the forms do, and running the simulation as the simulator page does."""

PIXELS_PER_METRE = 50  # as the simulator draws its 32 m by 18 m scene in a 1600 by 900 pixel window


def ball_data(**overrides):
    """Form data for a ball, as the add-object form builds it: SI units, with the position where the user clicked,
    in screen pixels."""
    data = {"object": "ball", "mass": 2.0, "elasticity": 0.5, "friction": 0.5, "position": (400, 300),
            "radius": 0.5, "initial_velocity_x": 0, "initial_velocity_y": 0}
    data.update(overrides)
    return data


def block_data(**overrides):
    data = {"object": "block", "mass": 2.0, "elasticity": 0.5, "friction": 0.5, "position": (800, 300),
            "width": 1.0, "height": 1.0, "initial_velocity_x": 0, "initial_velocity_y": 0}
    data.update(overrides)
    return data


def in_metres(screen_position):
    """A position on the screen, in pixels with y down, as the scene's metres with y up from its bottom."""
    x, y = screen_position
    return x / PIXELS_PER_METRE, (900 - y) / PIXELS_PER_METRE


def step(sim, seconds):
    """Run the simulation for this long, a time step at a time."""
    for _ in range(round(seconds / sim.DT)):
        sim.step()


def run_frames(page, count=1):
    """Run the simulator page for this many frames, as its timer does while it is showing."""
    for _ in range(count):
        page.frame()


def click_scene(page, x, y, button=None):
    """Click the scene at a position in its own pixels, whatever size it is shown at."""
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest

    QTest.mouseClick(page.view, button or Qt.LeftButton, pos=page.view.from_scene((x, y)))
