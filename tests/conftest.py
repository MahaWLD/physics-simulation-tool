"""Shared test set-up: no window, no MySQL.

pygame runs with a dummy display, and any attempt to reach MySQL fails the test,
so the suite runs on any machine without the database.
"""
import gc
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
    # Images are loaded with paths relative to the project folder.
    monkeypatch.chdir(PROJECT_ROOT)
    from simulation import Simulation

    return lambda: Simulation(1600, 900, window, "tester")


@pytest.fixture
def sim(make_sim):
    return make_sim()


@pytest.fixture(scope="session")
def qt_app():
    """The Qt application, kept until every test has run: Qt stops Python if a widget is used after it has gone."""
    from PyQt5.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def no_memory_clean_up():
    """Hold off Python's automatic memory clean-up until the test is over, for tests that change the whole app's colours.

    Qt then goes round every widget there is, including any that earlier tests have finished with. If the clean-up
    deletes one of those on the way round, Qt visits it anyway, which stops Python. The app itself is safe: it sets its
    colours once, before it makes any widgets."""
    gc.disable()
    yield
    gc.enable()


@pytest.fixture
def make_page(make_sim, qt_app):
    """Return a function that opens the simulator page for a simulation, without showing it, so only the test runs its
    frames. The scene is shown at its own size."""
    pages = []

    def make(simulation=None, leave=None):
        from Pages.simulator_page import SimulatorPage

        page = SimulatorPage(simulation or make_sim(), leave)
        page.view.resize(1600, 900)
        pages.append(page)
        return page

    yield make
    for page in pages:
        page.close()
        page.deleteLater()


@pytest.fixture
def page(make_page, sim):
    """The simulator page for the sim fixture."""
    return make_page(sim)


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
