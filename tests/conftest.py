"""Shared test set-up: no window, no MySQL.

pygame runs with a dummy display, and any attempt to reach MySQL fails the test,
so the suite runs on any machine without the database.
"""
import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(PROJECT_ROOT))

import pygame  # noqa: E402  (after the SDL settings above)


@pytest.fixture(autouse=True)
def no_real_database(monkeypatch):
    """Fail loudly if a test tries to reach MySQL. Database tests replace this with their own fake."""
    import mysql.connector

    def refuse(**kwargs):
        raise AssertionError("test tried to connect to MySQL")

    monkeypatch.setattr(mysql.connector, "connect", refuse)


@pytest.fixture(scope="session")
def window():
    pygame.init()
    return pygame.display.set_mode((1600, 900))


@pytest.fixture
def make_sim(window, monkeypatch):
    """Return a function that creates a fresh Simulation, as the app does when a project opens."""
    # Images are loaded with paths relative to the project folder. The simulation also
    # writes simulation_state.json here, which git ignores.
    monkeypatch.chdir(PROJECT_ROOT)
    from simulation import Simulation

    return lambda: Simulation(1600, 900, window, "tester")


@pytest.fixture
def sim(make_sim):
    return make_sim()


class FakeCursor:
    """Stands in for the MySQL cursor used by save/load. Stores saved objects and returns them on load."""

    LOAD_COLUMNS = ["object_name", "object_type", "position_x", "position_y", "velocity_x", "velocity_y",
                    "force_x", "force_y", "angle", "mass", "friction", "elasticity", "radius", "width", "height"]

    def __init__(self):
        self.objects, self._result, self.lastrowid = [], [], 1

    def execute(self, query, params=()):
        q = " ".join(query.split()).upper()
        if q.startswith("DELETE FROM OBJECTS"):
            self.objects = []
        elif q.startswith("INSERT INTO OBJECTS"):
            columns = [c.strip() for c in query[query.index("(") + 1:query.index(")")].split(",")]
            self.objects.append(dict(zip(columns, params)))
        elif "FROM OBJECTS O" in q:
            self._result = [tuple(row.get(c) for c in self.LOAD_COLUMNS) for row in self.objects]
        else:
            self._result = []

    def fetchone(self):
        return self._result[0] if self._result else None

    def fetchall(self):
        return self._result


class FakeConnection:
    def commit(self):
        pass

    def rollback(self):
        pass


@pytest.fixture
def fake_db(monkeypatch):
    """Point the simulation's save/load code at an in-memory stand-in for MySQL."""
    import simulation

    cursor = FakeCursor()
    monkeypatch.setattr(simulation, "cursor", cursor)
    monkeypatch.setattr(simulation, "db", FakeConnection())
    return cursor
