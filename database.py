"""MySQL connection for the app.

The connection opens the first time the database is used, not when this module
is imported. That means modules which use the database (and tests of them) can
be imported without MySQL running.

Connection details come from environment variables, defaulting to the local
set-up described in the README:

    SIM_DB_HOST      localhost
    SIM_DB_PORT      3306
    SIM_DB_USER      root
    SIM_DB_PASSWORD  root
    SIM_DB_NAME      simulation_db

The database itself must already exist. The tables are created on first
connection if they are missing, and older tables are brought up to date (see
_widen_password_column, _widen_mass_column and _add_gravity_column).

Existing code keeps using `from database import cursor, db`: both names stand in
for the real connection and cursor, and connect when first used.
"""
import os

import mysql.connector

_connection = None
_cursor = None

PASSWORD_COLUMN_LENGTH = 255    # room for the salted hashes made by passwords.py, with space to spare

# Masses are entered to 3 decimal places (down to 0.001 kg), so they're stored that way. 11 digits keeps the 8
# whole-number digits the column had when it held 2 decimal places, so every mass saved before still fits.
MASS_DECIMAL_PLACES = 3
MASS_COLUMN_TYPE = f"DECIMAL(11, {MASS_DECIMAL_PLACES})"

GRAVITY_COLUMN_TYPE = "DECIMAL(10, 2)"  # the simulator sets gravity to 2 decimal places


def connection_settings():
    """Connection details from the environment. Contains no password, so it can go in an error message."""
    return {
        "host": os.environ.get("SIM_DB_HOST", "localhost"),
        "port": int(os.environ.get("SIM_DB_PORT", "3306")),
        "user": os.environ.get("SIM_DB_USER", "root"),
        "database": os.environ.get("SIM_DB_NAME", "simulation_db"),
    }


def get_connection():
    """Return the shared connection, opening it and creating any missing tables on first use."""
    global _connection, _cursor
    if _connection is None:
        connection = mysql.connector.connect(
            password=os.environ.get("SIM_DB_PASSWORD", "root"),
            **connection_settings()
        )
        cursor = connection.cursor()
        _create_tables(cursor)
        _widen_password_column(cursor)
        _widen_mass_column(cursor)
        _add_gravity_column(cursor)
        connection.commit()
        _connection, _cursor = connection, cursor  # only kept once set-up has succeeded
    return _connection


def get_cursor():
    """Return the shared cursor, connecting first if needed."""
    get_connection()
    return _cursor


def _create_tables(cursor):
    cursor.execute(f'''CREATE TABLE IF NOT EXISTS Credentials(
                   username VARCHAR(50) PRIMARY KEY NOT NULL,
                   password VARCHAR({PASSWORD_COLUMN_LENGTH}) NOT NULL,
                   account_type CHAR(1) NOT NULL)''')
    # password holds a salted hash from passwords.py, never the password itself

    cursor.execute(f'''CREATE TABLE IF NOT EXISTS SavedProjects(
                    projectID int PRIMARY KEY NOT NULL AUTO_INCREMENT,
                    project_name VARCHAR(50) NOT NULL,
                    userID VARCHAR(50) NOT NULL,
                    FOREIGN KEY(userID) REFERENCES Credentials(username),
                    FPS INT DEFAULT 60,
                    date_created DATETIME,
                    gravity {GRAVITY_COLUMN_TYPE})''')

    cursor.execute(f'''CREATE TABLE IF NOT EXISTS Objects(
                    objectID INT AUTO_INCREMENT PRIMARY KEY,
                    object_name VARCHAR(50) NOT NULL,
                    projectID int NOT NULL,
                    UNIQUE(object_name, projectID),
                    FOREIGN KEY(projectID) REFERENCES SavedProjects(projectID),
                    object_type VARCHAR(50) NOT NULL,
                    position_x smallint UNSIGNED NOT NULL, position_y smallint UNSIGNED,
                    velocity_x DECIMAL(10, 2), velocity_y DECIMAL(10, 2),
                    force_x DECIMAL(10, 2), force_y DECIMAL(10, 2),
                    angle DECIMAL(10, 2), mass {MASS_COLUMN_TYPE},
                    friction DECIMAL(10, 2), elasticity DECIMAL(10, 2),
                    radius DECIMAL(10, 2), width DECIMAL(10, 2), height DECIMAL(10, 2))''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS Questions(
                    questionID int PRIMARY KEY NOT NULL AUTO_INCREMENT,
                    model VARCHAR(50) NOT NULL,
                    difficulty_level TEXT NOT NULL,
                    question TEXT NOT NULL,
                    correct_answer TEXT NOT NULL)''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS ProgressTracker(
                    questionID int NOT NULL,
                    FOREIGN KEY(questionID) REFERENCES Questions(questionID),
                    userID VARCHAR(50) NOT NULL,
                    FOREIGN KEY(userID) REFERENCES Credentials(username),
                    answer TEXT,
                    result BOOLEAN,
                    PRIMARY KEY (userID, questionID)
                    )''')


def _widen_password_column(cursor):
    """Make room for salted password hashes in a Credentials table made when the column held only 64 characters.

    CREATE TABLE IF NOT EXISTS leaves an existing table as it is, so the column is checked here instead. It's only
    changed when it's too short, so this is safe to run on every start, and widening a VARCHAR keeps its values.
    """
    cursor.execute("SELECT CHARACTER_MAXIMUM_LENGTH FROM INFORMATION_SCHEMA.COLUMNS "
                   "WHERE TABLE_SCHEMA = DATABASE() AND LOWER(TABLE_NAME) = 'credentials' AND COLUMN_NAME = 'password'")
    # LOWER: MySQL on Windows stores table names in lower case, so match either spelling
    row = cursor.fetchone()
    if row is not None and row[0] is not None and int(row[0]) < PASSWORD_COLUMN_LENGTH:
        cursor.execute(f"ALTER TABLE Credentials MODIFY password VARCHAR({PASSWORD_COLUMN_LENGTH}) NOT NULL")


def _widen_mass_column(cursor):
    """Store masses to 3 decimal places in an Objects table made when the column held only 2.

    With 2 places, a mass under 0.005 kg was saved as 0 and its project couldn't be opened, and 0.057 kg became 0.06.
    Like the password column, it's only changed when needed, so this is safe on every start, and widening keeps the
    saved values (12.34 becomes 12.340).
    """
    cursor.execute("SELECT NUMERIC_SCALE FROM INFORMATION_SCHEMA.COLUMNS "
                   "WHERE TABLE_SCHEMA = DATABASE() AND LOWER(TABLE_NAME) = 'objects' AND COLUMN_NAME = 'mass'")
    row = cursor.fetchone()
    if row is not None and row[0] is not None and int(row[0]) < MASS_DECIMAL_PLACES:
        cursor.execute(f"ALTER TABLE Objects MODIFY mass {MASS_COLUMN_TYPE}")


def _add_gravity_column(cursor):
    """Give a SavedProjects table made before projects were saved with their gravity a column for it.

    It is empty (NULL) for the projects already there, which open with Earth's gravity as they always have. The column
    is only added when it's missing, so this is safe on every start.
    """
    cursor.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
                   "WHERE TABLE_SCHEMA = DATABASE() AND LOWER(TABLE_NAME) = 'savedprojects' "
                   "AND COLUMN_NAME = 'gravity'")
    if cursor.fetchone() is None:
        cursor.execute(f"ALTER TABLE SavedProjects ADD COLUMN gravity {GRAVITY_COLUMN_TYPE}")


class _ConnectOnFirstUse:
    """Stands in for the connection or cursor, and connects the first time it is used."""

    def __init__(self, get):
        self._get = get

    def __getattr__(self, name):  # only called for attributes not set in __init__
        return getattr(self._get(), name)


db = _ConnectOnFirstUse(get_connection)
cursor = _ConnectOnFirstUse(get_cursor)
