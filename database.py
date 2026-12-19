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
connection if they are missing.

Existing code keeps using `from database import cursor, db`: both names stand in
for the real connection and cursor, and connect when first used.
"""
import os

import mysql.connector

_connection = None
_cursor = None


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
        connection.commit()
        _connection, _cursor = connection, cursor  # only kept once set-up has succeeded
    return _connection


def get_cursor():
    """Return the shared cursor, connecting first if needed."""
    get_connection()
    return _cursor


def _create_tables(cursor):
    cursor.execute('''CREATE TABLE IF NOT EXISTS Credentials(
                   username VARCHAR(50) PRIMARY KEY NOT NULL,
                   password VARCHAR(64) NOT NULL,
                   account_type CHAR(1) NOT NULL)''')
    # using hash 256 bits

    cursor.execute('''CREATE TABLE IF NOT EXISTS SavedProjects(
                    projectID int PRIMARY KEY NOT NULL AUTO_INCREMENT,
                    project_name VARCHAR(50) NOT NULL,
                    userID VARCHAR(50) NOT NULL,
                    FOREIGN KEY(userID) REFERENCES Credentials(username),
                    FPS INT DEFAULT 60,
                    date_created DATETIME)''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS Objects(
                    objectID INT AUTO_INCREMENT PRIMARY KEY,
                    object_name VARCHAR(50) NOT NULL,
                    projectID int NOT NULL,
                    UNIQUE(object_name, projectID),
                    FOREIGN KEY(projectID) REFERENCES SavedProjects(projectID),
                    object_type VARCHAR(50) NOT NULL,
                    position_x smallint UNSIGNED NOT NULL, position_y smallint UNSIGNED,
                    velocity_x DECIMAL(10, 2), velocity_y DECIMAL(10, 2),
                    force_x DECIMAL(10, 2), force_y DECIMAL(10, 2),
                    angle DECIMAL(10, 2), mass DECIMAL(10, 2),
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


class _ConnectOnFirstUse:
    """Stands in for the connection or cursor, and connects the first time it is used."""

    def __init__(self, get):
        self._get = get

    def __getattr__(self, name):  # only called for attributes not set in __init__
        return getattr(self._get(), name)


db = _ConnectOnFirstUse(get_connection)
cursor = _ConnectOnFirstUse(get_cursor)
