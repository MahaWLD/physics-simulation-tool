"""The MySQL connection opens on first use and takes its details from environment variables."""
import subprocess
import sys

import mysql.connector
import pytest

import database
from conftest import PROJECT_ROOT


class FakeCursor:
    def execute(self, query, params=()):
        pass

    def fetchone(self):
        return None  # e.g. no row from the password column check, so nothing is altered


class FakeConnection:
    def cursor(self):
        return FakeCursor()

    def commit(self):
        pass


@pytest.fixture
def fresh_database(monkeypatch):
    """Forget any connection, and clear SIM_DB_* variables, so each test starts from scratch."""
    monkeypatch.setattr(database, "_connection", None)
    monkeypatch.setattr(database, "_cursor", None)
    for name in ("SIM_DB_HOST", "SIM_DB_PORT", "SIM_DB_USER", "SIM_DB_PASSWORD", "SIM_DB_NAME"):
        monkeypatch.delenv(name, raising=False)


def test_importing_the_app_does_not_connect():
    # a fresh interpreter, so earlier tests can't have imported anything already
    code = (
        "import mysql.connector\n"
        "def refuse(**kw): raise SystemExit('connected during import')\n"
        "mysql.connector.connect = refuse\n"
        "import database, simulation, main\n"
        "import Pages.main_menu, Pages.settings, Pages.add_user_window, Pages.student_results_page\n"
        "import Pages.question_editor_page, Pages.saved_projects_page\n"
        "import SimulationTabs.InteractiveMode.interactive_mode_tab\n"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=PROJECT_ROOT, capture_output=True, text=True,
                            env={**__import__("os").environ, "SDL_VIDEODRIVER": "dummy",
                                 "SDL_AUDIODRIVER": "dummy", "QT_QPA_PLATFORM": "offscreen"})
    assert result.returncode == 0, result.stdout + result.stderr


def test_defaults_match_the_local_setup(fresh_database, monkeypatch):
    seen = []
    monkeypatch.setattr(mysql.connector, "connect", lambda **kw: (seen.append(kw), FakeConnection())[1])
    database.get_connection()
    assert seen == [{"host": "localhost", "port": 3306, "user": "root", "password": "root",
                     "database": "simulation_db"}]


def test_environment_variables_override_the_defaults(fresh_database, monkeypatch):
    for name, value in {"SIM_DB_HOST": "db.example", "SIM_DB_PORT": "3307", "SIM_DB_USER": "alice",
                        "SIM_DB_PASSWORD": "secret", "SIM_DB_NAME": "other_db"}.items():
        monkeypatch.setenv(name, value)
    seen = []
    monkeypatch.setattr(mysql.connector, "connect", lambda **kw: (seen.append(kw), FakeConnection())[1])
    database.get_connection()
    assert seen == [{"host": "db.example", "port": 3307, "user": "alice", "password": "secret",
                     "database": "other_db"}]


def test_connection_settings_never_include_the_password(fresh_database, monkeypatch):
    monkeypatch.setenv("SIM_DB_PASSWORD", "secret")
    assert "password" not in database.connection_settings()
    assert "secret" not in str(database.connection_settings())


def test_failed_connection_is_retried(fresh_database, monkeypatch):
    attempts = []

    def flaky(**kw):
        attempts.append(kw)
        if len(attempts) == 1:
            raise mysql.connector.InterfaceError("MySQL not running")
        return FakeConnection()

    monkeypatch.setattr(mysql.connector, "connect", flaky)
    with pytest.raises(mysql.connector.Error):
        database.cursor.execute("SELECT 1")
    database.cursor.execute("SELECT 1")
    assert len(attempts) == 2


def test_connection_is_reused(fresh_database, monkeypatch):
    attempts = []
    monkeypatch.setattr(mysql.connector, "connect", lambda **kw: (attempts.append(kw), FakeConnection())[1])
    database.cursor.execute("SELECT 1")
    database.db.commit()
    database.cursor.execute("SELECT 2")
    assert len(attempts) == 1
