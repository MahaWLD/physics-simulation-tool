"""Saving an engine Scene as a project, and opening a project into one (projects.py).

The queries run on an in-memory SQLite database standing in for MySQL, as in test_saving.py. Like MySQL's SMALLINT
UNSIGNED columns in strict mode, its positions refuse numbers outside 0 to 65535, and it can round what it stores
as MySQL does (SqliteCursor.round_like_mysql).

The Simulation saves and opens the same format, in pixels with y down. Several tests compare the two: a project
either one saves must open the same in both, after converting the Simulation's values to the engine's units.
"""
import sqlite3
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from types import SimpleNamespace

import mysql.connector
import pytest

from engine import GROUND_HEIGHT, PLANET_GRAVITY, PROJECTILE_RADIUS, ObjectDescription, Scene
from helpers import PIXELS_PER_METRE as PPM
from helpers import ball_data, block_data
from projects import MAX_FPS, MIN_FPS, ProjectStore

USER = "tester"             # the user of conftest's make_sim Simulations
SCENE_HEIGHT_PX = 900
CANNON_HALF_WIDTH_PX = 176  # the Simulation's cannon.position_x is the left edge of its 352 px picture
TIGHT = 1e-9

SCHEMA = """
CREATE TABLE SavedProjects(
    projectID INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name TEXT NOT NULL,
    userID TEXT NOT NULL,
    FPS INT DEFAULT 60,
    date_created TEXT,
    gravity REAL);
CREATE TABLE Objects(
    objectID INTEGER PRIMARY KEY AUTOINCREMENT,
    object_name TEXT NOT NULL,
    projectID INT NOT NULL,
    object_type TEXT NOT NULL,
    position_x REAL NOT NULL CHECK (position_x > -0.5 AND position_x < 65535.5),
    position_y REAL CHECK (position_y > -0.5 AND position_y < 65535.5),
    velocity_x REAL, velocity_y REAL, force_x REAL, force_y REAL,
    angle REAL, mass REAL, friction REAL, elasticity REAL,
    radius REAL, width REAL, height REAL,
    UNIQUE(object_name, projectID));
"""
COLUMNS = ("object_name", "object_type", "position_x", "position_y", "velocity_x", "velocity_y", "force_x",
           "force_y", "angle", "mass", "friction", "elasticity", "radius", "width", "height")
POSITION_COLUMNS = ("position_x", "position_y")     # SMALLINT UNSIGNED in MySQL
DECIMAL_COLUMNS = COLUMNS[4:]                       # DECIMAL(10, 2), except mass: DECIMAL(11, 3)


def lost_connection():
    return mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server", errno=2013)


def round_half_away_from_zero(value, places):
    # mysql.connector sends a float as its repr, which MySQL reads as an exact decimal and rounds half away from 0
    return float(Decimal(repr(float(value))).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


class SqliteCursor:
    """Runs MySQL queries on SQLite. Set fail_on to make matching queries fail as MySQL would, after fail_after of
    them have succeeded, and round_like_mysql to store objects' numbers as MySQL's columns would."""

    def __init__(self, connection):
        self._cursor = connection.cursor()
        self.fail_on = None     # e.g. "INSERT INTO OBJECTS"
        self.fail_after = 0
        self.round_like_mysql = False
        self.executed = []      # (query, params) as given

    def execute(self, query, params=()):
        self.executed.append((query, tuple(params)))
        flat = " ".join(query.split()).upper()
        if self.fail_on and self.fail_on in flat:
            if self.fail_after == 0:
                raise lost_connection()
            self.fail_after -= 1
        params = [str(p) if hasattr(p, "isoformat") else p for p in params]
        if self.round_like_mysql and flat.startswith("INSERT INTO OBJECTS"):
            columns = [c.strip() for c in query[query.index("(") + 1:query.index(")")].split(",")]
            params = [self._rounded(column, value) for column, value in zip(columns, params)]
        self._cursor.execute(query.replace("%s", "?"), params)

    @staticmethod
    def _rounded(column, value):
        if value is None:
            return None
        if column in POSITION_COLUMNS:
            return int(round_half_away_from_zero(value, 0))
        if column == "mass":
            return round_half_away_from_zero(value, 3)
        if column in DECIMAL_COLUMNS:
            return round_half_away_from_zero(value, 2)
        return value

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    @property
    def lastrowid(self):
        return self._cursor.lastrowid


class Connection:
    """The SQLite connection, whose commit or rollback can be made to fail as a lost MySQL connection would."""

    def __init__(self, connection):
        self._connection = connection
        self.fail_commit = self.fail_rollback = False

    def commit(self):
        if self.fail_commit:
            raise lost_connection()
        self._connection.commit()

    def rollback(self):
        if self.fail_rollback:
            raise RuntimeError("rollback failed")
        self._connection.rollback()


@pytest.fixture
def database():
    sqlite = sqlite3.connect(":memory:")
    sqlite.executescript(SCHEMA)
    cursor, connection = SqliteCursor(sqlite), Connection(sqlite)
    yield SimpleNamespace(cursor=cursor, connection=connection, store=ProjectStore(cursor, connection))
    sqlite.close()


# ---- Helpers -------------------------------------------------------------------------------------------------------

def stored_rows(database, project_name, user=USER):
    """The project's Objects rows in the order saved, each as {column: value}."""
    database.cursor.execute(f"SELECT {', '.join('o.' + c for c in COLUMNS)} FROM Objects o "
                            "JOIN SavedProjects sp ON o.projectID = sp.projectID "
                            "WHERE sp.project_name = %s AND sp.userID = %s ORDER BY o.objectID", (project_name, user))
    return [dict(zip(COLUMNS, row)) for row in database.cursor.fetchall()]


def stored_projects(database):
    database.cursor.execute("SELECT projectID, project_name, userID, FPS FROM SavedProjects ORDER BY projectID")
    return database.cursor.fetchall()


def add_row(database, project_name, user=USER, fps=60, **values):
    """Add a row to Objects as an earlier copy of the app, or someone editing the database, might have."""
    database.cursor.execute("SELECT projectID FROM SavedProjects WHERE project_name = %s AND userID = %s",
                            (project_name, user))
    found = database.cursor.fetchone()
    if found is None:
        database.cursor.execute("INSERT INTO SavedProjects (project_name, userID, FPS) VALUES (%s, %s, %s)",
                                (project_name, user, fps))
        project_id = database.cursor.lastrowid
    else:
        project_id = found[0]
    columns = ["projectID"] + list(values)
    database.cursor.execute(f"INSERT INTO Objects ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(columns))})",
                            [project_id] + list(values.values()))
    database.connection.commit()


def ball_row(name="Ball 1", **values):
    row = dict(object_name=name, object_type="Ball", position_x=300, position_y=400, velocity_x=3.0,
               velocity_y=4.0, force_x=10.0, force_y=-5.0, angle=0.3, mass=2.5, friction=0.25, elasticity=0.75,
               radius=0.5)
    row.update(values)
    return row


def saved_objects(scene):
    """A scene's balls and blocks, described."""
    return [d for d in scene.snapshot().objects if d.kind in ("Ball", "Block")]


def new_in_si(description):
    """The same values from an ObjectDescription."""
    return {"x": description.position[0], "y": description.position[1],
            "velocity_x": description.velocity[0], "velocity_y": description.velocity[1],
            "force_x": description.applied_force[0], "force_y": description.applied_force[1],
            "angle": description.angle, "angular_velocity": description.angular_velocity,
            "mass": description.mass, "friction": description.friction, "elasticity": description.elasticity,
            **description.dimensions}


def assert_rows_match(actual, expected, ignore=()):
    assert len(actual) == len(expected)
    for got, want in zip(actual, expected):
        got = {k: v for k, v in got.items() if k not in ignore}
        want = {k: v for k, v in want.items() if k not in ignore}
        assert {k: v for k, v in got.items() if not isinstance(v, (int, float))} == \
               {k: v for k, v in want.items() if not isinstance(v, (int, float))}
        assert {k: v for k, v in got.items() if isinstance(v, (int, float))} == \
               pytest.approx({k: v for k, v in want.items() if isinstance(v, (int, float))}, abs=TIGHT)


def build_engine(scene):
    """The same objects as build_today, in a scene in SI units."""
    scene.add_from(ObjectDescription(kind="Ball", name="Ball 1", position=(6.0, 10.0), velocity=(3.0, 4.0),
                                     applied_force=(10.0, -5.0), angle=-0.3, mass=2.5, elasticity=0.75,
                                     friction=0.25, radius=0.5))
    scene.add_from(ObjectDescription(kind="Block", name="Block 1", position=(20.24, 11.34), velocity=(-2.5, 1.25),
                                     applied_force=(-3.5, 20.0), angle=1.2, mass=7.25, elasticity=0.2,
                                     friction=1.5, width=1.5, height=0.75))
    scene.add_from(ObjectDescription(kind="Ball", name="Ball 2", position=(1.0, 5.2), mass=0.75, elasticity=0.5,
                                     friction=0.5, radius=0.2))


def make_scene():
    """A scene with every saved value set to something other than its default, and a cannon."""
    scene = Scene(32, 18)
    build_engine(scene)
    cannon = scene.add_cannon(20.0)
    scene.aim(cannon, 35.0)
    return scene


# ---- The stored format ---------------------------------------------------------------------------------------------

def test_scene_is_stored_in_pixels_with_y_down_and_the_screen_angle(database):
    database.store.save_project(USER, "Lab 1", make_scene(), 60)

    ball, block, still, cannon = stored_rows(database, "Lab 1")
    assert_rows_match([ball, block, still, cannon], [
        dict(object_name="Ball 1", object_type="Ball", position_x=300, position_y=400, velocity_x=3, velocity_y=4,
             force_x=10, force_y=-5, angle=0.3, mass=2.5, friction=0.25, elasticity=0.75, radius=0.5, width=None,
             height=None),
        dict(object_name="Block 1", object_type="Block", position_x=1012, position_y=333, velocity_x=-2.5,
             velocity_y=1.25, force_x=-3.5, force_y=20, angle=-1.2, mass=7.25, friction=1.5, elasticity=0.2,
             radius=None, width=1.5, height=0.75),
        dict(object_name="Ball 2", object_type="Ball", position_x=50, position_y=640, velocity_x=0, velocity_y=0,
             force_x=0, force_y=0, angle=0, mass=0.75, friction=0.5, elasticity=0.5, radius=0.2, width=None,
             height=None),
        # a cannon: its centre and its angle in degrees, nothing else
        dict(object_name="Cannon 1", object_type="Cannon", position_x=1000, position_y=None, velocity_x=None,
             velocity_y=None, force_x=None, force_y=None, angle=35, mass=None, friction=None, elasticity=None,
             radius=None, width=None, height=None),
    ])


def test_level_object_has_an_angle_of_zero_not_minus_zero_saved_and_opened(database):
    scene = Scene(32, 18)
    scene.add_ball(position=(4, 10), radius=0.5, mass=1, elasticity=0.5, friction=0.5)
    database.store.save_project(USER, "Lab 1", scene, 60)
    ((query, params),) = [(q, p) for q, p in database.cursor.executed if q.startswith("INSERT INTO Objects")]
    columns = [c.strip() for c in query[query.index("(") + 1:query.index(")")].split(",")]
    assert repr(params[columns.index("angle")]) == "0.0"     # as given to MySQL, which reads its text

    opened = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", opened)
    assert repr(saved_objects(opened)[0].angle) == "0.0"


def test_rows_as_mysql_gives_them_open_in_the_engines_units(database):
    class MySQLCursor:
        """Gives rows as mysql.connector does: DECIMAL columns as Decimal, SMALLINT and INT ones as int."""
        def execute(self, query, params=()):
            self.query = query

        def fetchone(self):
            return (30, Decimal("1.60"))

        def fetchall(self):
            return [("Ball 7", "Ball", 300, 400, Decimal("3.00"), Decimal("4.00"), Decimal("10.00"), Decimal("-5.00"),
                     Decimal("0.30"), Decimal("2.50"), Decimal("0.25"), Decimal("0.75"), Decimal("0.50"), None, None),
                    ("Cannon 2", "Cannon", 400) + (None,) * 12]

    scene = Scene(32, 18)
    assert ProjectStore(MySQLCursor(), database.connection).load_project(USER, "Lab 1", scene) == 30

    assert scene.gravity == 1.6 and type(scene.gravity) is float
    (ball,) = saved_objects(scene)
    assert ball == ObjectDescription(kind="Ball", name="Ball 7", position=(6.0, 10.0), velocity=(3.0, 4.0),
                                     applied_force=(10.0, -5.0), angle=-0.3, mass=2.5, friction=0.25,
                                     elasticity=0.75, radius=0.5)
    assert all(type(value) is float for value in new_in_si(ball).values())
    (cannon,) = scene.models
    assert (cannon.x, cannon.angle_degrees) == (8.0, 0.0)


def test_missing_force_and_angle_open_as_none_and_level(database):
    add_row(database, "Lab 1", **ball_row(force_x=None, force_y=None, angle=None))
    scene = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", scene)
    (ball,) = saved_objects(scene)
    assert (ball.applied_force, ball.angle) == ((0, 0), 0)


def test_store_uses_the_apps_database_by_default():
    store = ProjectStore()      # connects the first time it is used, not when made
    with pytest.raises(AssertionError, match="tried to connect to MySQL"):
        store.project_exists(USER, "Lab 1")


# ---- Opening rows saved by earlier copies of the app ----------------------------------------------------------------

def test_old_cannon_row_opens_with_the_stored_number_as_its_centre_pointing_level(database):
    # earlier copies of the app stored the left edge of the cannon's picture, and no angle, but opened the stored
    # number as the cannon's centre
    add_row(database, "Lab 1", object_name="Cannon 3", object_type="Cannon", position_x=400)

    scene = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", scene)

    (cannon,) = scene.models
    assert cannon.x == 400 / PPM
    assert cannon.angle_degrees == 0.0
    assert scene.projectile_of(cannon).position == pytest.approx((400 / PPM, GROUND_HEIGHT + PROJECTILE_RADIUS))


# ---- Round trips ---------------------------------------------------------------------------------------------------

def test_round_trip_keeps_every_saved_value(database):
    scene = make_scene()
    database.store.save_project(USER, "Lab 1", scene, 45)
    opened = Scene(32, 18)
    assert database.store.load_project(USER, "Lab 1", opened) == 45

    expected, actual = saved_objects(scene), saved_objects(opened)
    assert [(d.kind, d.name) for d in actual] == [(d.kind, d.name) for d in expected]
    for got, want in zip(actual, expected):
        assert new_in_si(got) == pytest.approx(new_in_si(want), abs=TIGHT)   # positions differ by rounding only
        assert replace(got, position=want.position) == want     # everything else is exact
    (cannon,) = opened.models
    assert cannon.x == pytest.approx(20.0, abs=TIGHT) and cannon.angle_degrees == 35.0


def test_saving_an_opened_project_again_stores_the_same_rows(database):
    database.store.save_project(USER, "Lab 1", make_scene(), 60)
    first = stored_rows(database, "Lab 1")

    opened = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", opened)
    database.store.save_project(USER, "Lab 1", opened, 60)
    assert_rows_match(stored_rows(database, "Lab 1"), first)



@pytest.mark.parametrize("mass", [0.001, 0.004, 0.057, 9999.999])
def test_masses_keep_3_decimal_places_once_stored_as_mysql_rounds(database, mass):
    # the forms take masses from 0.001 kg to 3 decimal places, so a light object reopens as it was saved
    database.cursor.round_like_mysql = True
    scene = Scene(32, 18)
    scene.add_ball(position=(10, 9), radius=0.1, mass=mass, elasticity=0.5, friction=0.5)
    database.store.save_project(USER, "Light", scene, 60)

    opened = Scene(32, 18)
    database.store.load_project(USER, "Light", opened)
    assert opened.objects[0].mass == mass

def test_round_trip_is_exact_once_stored_as_mysql_rounds(database):
    database.cursor.round_like_mysql = True
    scene = Scene(32, 18)
    scene.add_from(ObjectDescription(kind="Ball", name="Ball 1", position=(6.123456, 10.987654),
                                     velocity=(3.14159, -2.71828), applied_force=(1.005, -12.3456), angle=0.123456,
                                     mass=2.345, elasticity=0.755, friction=0.125, radius=0.3333))
    scene.add_from(ObjectDescription(kind="Block", name="Block 1", position=(17.777, 5.5101), velocity=(0.004, 0),
                                     angle=-2.468, mass=0.057, elasticity=0.1, friction=0.0, width=1.111,
                                     height=2.226))
    scene.aim(scene.add_cannon(3.0101), 47.125)
    database.store.save_project(USER, "Lab 1", scene, 60)
    first = stored_rows(database, "Lab 1")
    assert first[0]["position_x"] == 306 and first[0]["velocity_x"] == 3.14

    for _ in range(2):
        opened = Scene(32, 18)
        database.store.load_project(USER, "Lab 1", opened)
        database.store.save_project(USER, "Lab 1", opened, 60)
        assert stored_rows(database, "Lab 1") == first     # exactly


def test_vector_display_settings_open_as_a_new_objects(database):
    scene = Scene(32, 18)
    ball = scene.add_ball(position=(4, 10), radius=0.5, mass=1, elasticity=0.5, friction=0.5)
    ball.show_velocity_vectors, ball.show_force_vectors = False, True
    database.store.save_project(USER, "Lab 1", scene, 60)

    opened = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", opened)
    (description,) = saved_objects(opened)
    new = ObjectDescription(kind="Ball", name="new", position=(0, 0), mass=1, elasticity=0, friction=0, radius=1)
    assert (description.show_velocity_vectors, description.show_force_vectors) == \
           (new.show_velocity_vectors, new.show_force_vectors) == (True, False)


# ---- Cannons -------------------------------------------------------------------------------------------------------

def test_cannon_round_trip_keeps_its_centre_and_angle_with_its_projectile_in_it(database):
    scene = Scene(32, 18)
    scene.aim(scene.add_cannon(16), 35)
    database.store.save_project(USER, "Lab 1", scene, 60)
    (row,) = stored_rows(database, "Lab 1")
    assert (row["position_x"], row["angle"]) == (800, 35)

    opened = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", opened)
    (cannon,) = opened.models
    assert (cannon.x, cannon.angle_degrees) == (16, 35)
    projectile = opened.projectile_of(cannon)
    assert projectile in opened.objects
    assert projectile.position == (16, GROUND_HEIGHT + PROJECTILE_RADIUS) and projectile.velocity == (0, 0)


@pytest.mark.parametrize("centre", [3.0, 0.0])    # the "Projectile Motion" model's cannon is at 3 m (150 px)
def test_cannon_near_the_left_edge_is_saved_without_a_negative_position(database, centre):
    scene = Scene(32, 18)
    scene.add_cannon(centre)
    database.store.save_project(USER, "Projectile Motion", scene, 60)   # the stand-in refuses a negative number
    assert stored_rows(database, "Projectile Motion")[0]["position_x"] == centre * PPM


def test_fired_projectile_is_not_saved_and_opens_at_rest_in_its_cannon(database):
    scene = Scene(32, 18)
    cannon = scene.add_cannon(8)
    scene.launch(cannon, 45, 20)
    for _ in range(30):
        scene.step(1 / 60)
    database.store.save_project(USER, "Lab 1", scene, 60)

    assert [row["object_type"] for row in stored_rows(database, "Lab 1")] == ["Cannon"]
    opened = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", opened)
    projectile = opened.projectile_of(opened.models[0])
    assert projectile.position == (8, GROUND_HEIGHT + PROJECTILE_RADIUS) and projectile.velocity == (0, 0)


# ---- Projects belong to users --------------------------------------------------------------------------------------

def test_project_exists_only_for_the_same_name_and_user(database):
    store = database.store
    assert not store.project_exists(USER, "Lab 1")
    store.save_project(USER, "Lab 1", Scene(32, 18), 60)
    assert store.project_exists(USER, "Lab 1")
    assert not store.project_exists(USER, "Lab 2")
    assert not store.project_exists("someone else", "Lab 1")


def test_saving_under_an_existing_name_replaces_that_project(database):
    store = database.store
    store.save_project(USER, "Lab 1", make_scene(), 30)
    [(project_id, *_)] = stored_projects(database)

    replacement = Scene(32, 18)
    replacement.add_block(position=(10, 8), width=1, height=1, mass=2, elasticity=0.5, friction=0.5)
    store.save_project(USER, "Lab 1", replacement, 50)

    assert stored_projects(database) == [(project_id, "Lab 1", USER, 50)]   # replaced, not saved twice
    assert [row["object_name"] for row in stored_rows(database, "Lab 1")] == ["Block 1"]


def test_another_users_project_with_the_same_name_is_left_as_it_was(database):
    store = database.store
    store.save_project("someone else", "Lab 1", make_scene(), 30)
    theirs = stored_rows(database, "Lab 1", user="someone else")

    mine = Scene(32, 18)
    mine.add_ball(position=(4, 10), radius=0.5, mass=1, elasticity=0.5, friction=0.5)
    store.save_project(USER, "Lab 1", mine, 60)
    store.save_project(USER, "Lab 1", mine, 70)     # and replaced

    assert stored_rows(database, "Lab 1", user="someone else") == theirs
    opened = Scene(32, 18)
    assert store.load_project(USER, "Lab 1", opened) == 70
    assert [d.name for d in saved_objects(opened)] == ["Ball 1"]
    opened = Scene(32, 18)
    assert store.load_project("someone else", "Lab 1", opened) == 30
    assert [d.name for d in saved_objects(opened)] == ["Ball 1", "Block 1", "Ball 2"]


# ---- Frame rate ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("fps", [MIN_FPS, 30, MAX_FPS])
def test_frame_rate_is_saved_and_opened(database, fps):
    database.store.save_project(USER, "Lab 1", Scene(32, 18), fps)
    assert database.store.load_project(USER, "Lab 1", Scene(32, 18)) == fps


@pytest.mark.parametrize("stored, opened", [(500, MAX_FPS), (101, MAX_FPS), (9, MIN_FPS), (0, MIN_FPS),
                                            (-30, MIN_FPS), (None, None)])
def test_frame_rate_outside_the_slider_is_brought_within_it(database, stored, opened):
    database.store.save_project(USER, "Lab 1", Scene(32, 18), 60)
    database.cursor.execute("UPDATE SavedProjects SET FPS = %s", (stored,))     # as editing the database would
    assert database.store.load_project(USER, "Lab 1", Scene(32, 18)) == opened


# ---- Gravity -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("gravity", [1.6, 3.7, 9.8, 23.1, 0, 9.81])
def test_gravity_is_saved_and_opened(database, gravity):
    scene = make_scene()
    scene.gravity = gravity
    database.store.save_project(USER, "Lab 1", scene, 60)
    opened = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", opened)
    assert opened.gravity == gravity


def test_saving_again_replaces_the_gravity(database):
    scene = Scene(32, 18)
    for gravity in (1.6, 3.7):
        scene.gravity = gravity
        database.store.save_project(USER, "Lab 1", scene, 60)
    opened = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", opened)
    assert opened.gravity == 3.7


def test_a_project_saved_before_gravity_was_opens_with_earths(database):
    add_row(database, "Lab 1", **ball_row("Ball 1"))    # its project has no gravity
    opened = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", opened)
    assert len(opened.objects) == 1 and opened.gravity == PLANET_GRAVITY["Earth"]


def test_a_project_that_cant_be_opened_leaves_the_gravity_as_it_was(database):
    scene = make_scene()
    scene.gravity = 1.6
    database.store.save_project(USER, "Lab 1", scene, 60)
    database.cursor.execute("UPDATE Objects SET mass = 0 WHERE object_type = 'Ball'")
    opened = Scene(32, 18)
    with pytest.raises(ValueError):
        database.store.load_project(USER, "Lab 1", opened)
    assert opened.gravity == PLANET_GRAVITY["Earth"]


def test_opening_a_project_that_doesnt_exist_adds_nothing(database):
    scene = make_scene()
    before = scene.snapshot()
    assert database.store.load_project(USER, "Missing", scene) is None
    assert scene.snapshot() == before


# ---- Transactions --------------------------------------------------------------------------------------------------

def test_failed_save_leaves_the_saved_project_as_it_was(database):
    store = database.store
    store.save_project(USER, "Lab 1", make_scene(), 30)
    rows, projects = stored_rows(database, "Lab 1"), stored_projects(database)

    replacement = make_scene()
    replacement.add_ball(position=(4, 10), radius=0.5, mass=1, elasticity=0.5, friction=0.5)
    database.cursor.fail_on, database.cursor.fail_after = "INSERT INTO OBJECTS", 2     # the third object fails
    with pytest.raises(mysql.connector.Error, match="Lost connection"):
        store.save_project(USER, "Lab 1", replacement, 50)

    database.cursor.fail_on = None
    assert stored_rows(database, "Lab 1") == rows and stored_projects(database) == projects


def test_failed_save_of_a_new_project_saves_nothing(database):
    database.cursor.fail_on = "INSERT INTO OBJECTS"
    with pytest.raises(mysql.connector.Error):
        database.store.save_project(USER, "Lab 1", make_scene(), 60)

    database.cursor.fail_on = None
    assert stored_projects(database) == []
    assert not database.store.project_exists(USER, "Lab 1")


def test_failed_commit_leaves_the_database_as_it_was(database):
    database.store.save_project(USER, "Lab 1", Scene(32, 18), 30)
    projects = stored_projects(database)

    database.connection.fail_commit = True
    with pytest.raises(mysql.connector.Error):
        database.store.save_project(USER, "Lab 1", make_scene(), 50)

    assert stored_rows(database, "Lab 1") == [] and stored_projects(database) == projects


def test_failed_rollback_raises_the_original_error(database):
    database.connection.fail_commit = database.connection.fail_rollback = True
    with pytest.raises(mysql.connector.Error, match="Lost connection"):
        database.store.save_project(USER, "Lab 1", make_scene(), 60)


def test_failed_open_raises_and_leaves_the_scene_as_it_was(database):
    database.store.save_project(USER, "Lab 1", make_scene(), 60)
    scene = Scene(32, 18)
    database.cursor.fail_on = "FROM OBJECTS"
    with pytest.raises(mysql.connector.Error):
        database.store.load_project(USER, "Lab 1", scene)
    assert scene.objects == [] and scene.models == []


@pytest.mark.parametrize("values, message", [(dict(mass=0), "mass must be more than 0"),   # e.g. edited by hand
                                             (dict(mass=None), "it has no mass"),
                                             (dict(position_y=None), "it has no position_y"),
                                             (dict(object_type="Block"), "it has no width")])
def test_row_that_cant_be_opened_is_explained_and_nothing_is_added(database, values, message):
    add_row(database, "Lab 1", **ball_row("Ball 1"))
    add_row(database, "Lab 1", **ball_row("Ball 2", **values))
    scene = Scene(32, 18)
    with pytest.raises(ValueError, match=message) as error:
        database.store.load_project(USER, "Lab 1", scene)
    assert "'Ball 2'" in str(error.value)
    assert scene.objects == []


# ---- Names ---------------------------------------------------------------------------------------------------------

def test_saved_names_are_kept_and_new_objects_are_numbered_after_them(database):
    add_row(database, "Lab 1", **ball_row("Ball 7"))
    add_row(database, "Lab 1", **ball_row("Block 3", object_type="Block", radius=None, width=1, height=2))
    add_row(database, "Lab 1", object_name="Cannon 5", object_type="Cannon", position_x=800, angle=20)
    scene = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", scene)

    assert [d.name for d in saved_objects(scene)] == ["Ball 7", "Block 3"]
    # a cannon and its projectile are named as the scene names new ones, as the app has always named them
    assert [c.name for c in scene.models] == ["Cannon 1"] and scene.projectile_of(scene.models[0]).name == \
           "Projectile 1"
    assert scene.add_ball(position=(4, 10), radius=0.5, mass=1, elasticity=0.5, friction=0.5).name == "Ball 8"


def test_opening_into_a_scene_with_objects_leaves_them_and_renames_clashes(database):
    saved = Scene(32, 18)
    build_engine(saved)                                         # Ball 1, Block 1, Ball 2
    saved.add_cannon(24)
    database.store.save_project(USER, "Lab 1", saved, 60)

    scene = Scene(32, 18)
    ball = scene.add_ball(position=(4, 10), radius=0.5, mass=1, elasticity=0.5, friction=0.5, velocity=(1, 2))
    cannon = scene.add_cannon(8)
    before = scene.snapshot()
    database.store.load_project(USER, "Lab 1", scene)

    after = scene.snapshot()
    assert after.objects[:2] == before.objects and after.cannons[:1] == before.cannons     # left as they were
    assert scene.find("Ball 1") is ball and scene.models[0] is cannon
    # the saved Ball 1 is renamed; Ball 2 keeps its name, so the renamed one skips it
    assert [d.name for d in after.objects[2:]] == ["Ball 3", "Block 1", "Ball 2", "Projectile 2"]
    for got, want in zip(after.objects[2:5], saved_objects(saved)):
        assert new_in_si(got) == pytest.approx(new_in_si(want), abs=TIGHT)
    assert [c.name for c in after.cannons] == ["Cannon 1", "Cannon 2"]


def test_renamed_object_doesnt_take_the_name_of_one_removed_from_the_scene(database):
    add_row(database, "Lab 1", **ball_row("Ball 1"))
    scene = Scene(32, 18)
    scene.add_ball(position=(4, 10), radius=0.5, mass=1, elasticity=0.5, friction=0.5)
    removed = scene.add_ball(position=(8, 10), radius=0.5, mass=1, elasticity=0.5, friction=0.5)
    removed_description = scene.describe(removed)
    scene.remove(removed)

    database.store.load_project(USER, "Lab 1", scene)
    assert [obj.name for obj in scene.objects] == ["Ball 1", "Ball 3"]
    scene.add_from(removed_description)     # as undo would put it back
    assert scene.find("Ball 2") is not None


def test_names_that_cant_be_kept_are_replaced(database):
    add_row(database, "Lab 1", object_name="Cannon 1", object_type="Cannon", position_x=800)
    for name in ["Projectile 1", "Platform", "  ", "Cannon 1 copy"]:
        add_row(database, "Lab 1", **ball_row(name))
    scene = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", scene)

    # the cannon's projectile and the ground already have the first two; the third isn't a name
    assert [d.name for d in saved_objects(scene)] == ["Ball 1", "Ball 2", "Ball 3", "Cannon 1 copy"]


def test_two_projects_with_the_same_name_and_user_open_together_as_today(database):
    # the database doesn't prevent it, and the app has always opened every object of both
    add_row(database, "Lab 1", **ball_row("Ball 1"))
    database.cursor.execute("INSERT INTO SavedProjects (project_name, userID, FPS) VALUES ('Lab 1', %s, 60)", (USER,))
    database.cursor.execute("INSERT INTO Objects (projectID, object_name, object_type, position_x, position_y, "
                            "velocity_x, velocity_y, mass, friction, elasticity, radius) "
                            "VALUES (%s, 'Ball 1', 'Ball', 500, 400, 0, 0, 1, 0.5, 0.5, 0.5)",
                            (database.cursor.lastrowid,))
    scene = Scene(32, 18)
    database.store.load_project(USER, "Lab 1", scene)
    assert [d.name for d in saved_objects(scene)] == ["Ball 1", "Ball 2"]
