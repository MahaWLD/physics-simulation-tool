"""The Credentials password column has room for salted hashes, including in databases made before it did."""
import mysql.connector
import pytest

import database


class SchemaCursor:
    """Answers the start-up queries, with a Credentials password column of the given length (None: not found)."""

    def __init__(self, password_length):
        self.password_length = password_length
        self.queries = []
        self.fail_on = None     # start of a query that should fail, as when the user may not alter tables
        self._row = None

    def execute(self, query, params=()):
        q = " ".join(query.split()).upper()
        self.queries.append(q)
        if self.fail_on and q.startswith(self.fail_on):
            raise mysql.connector.errors.ProgrammingError(msg="ALTER command denied", errno=1142)
        if "INFORMATION_SCHEMA.COLUMNS" in q:
            # only the password column's query gets an answer; the other column checks find nothing to change
            asks_for_password = "'CREDENTIALS'" in q and self.password_length is not None
            self._row = (self.password_length,) if asks_for_password else None
        elif q.startswith("ALTER TABLE CREDENTIALS MODIFY PASSWORD VARCHAR(255)"):
            self.password_length = 255

    def fetchone(self):
        return self._row

    def alterations(self):
        return [q for q in self.queries if q.startswith("ALTER TABLE CREDENTIALS")]


class SchemaConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commits = 0

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commits += 1


@pytest.fixture
def connect(monkeypatch):
    """Return a function that connects afresh to a database whose password column has the given length."""
    for name in ("SIM_DB_HOST", "SIM_DB_PORT", "SIM_DB_USER", "SIM_DB_PASSWORD", "SIM_DB_NAME"):
        monkeypatch.delenv(name, raising=False)

    def connect_to(cursor):
        monkeypatch.setattr(database, "_connection", None)
        monkeypatch.setattr(database, "_cursor", None)
        connection = SchemaConnection(cursor)
        monkeypatch.setattr(mysql.connector, "connect", lambda **kw: connection)
        database.get_connection()
        return connection

    return connect_to


def test_new_credentials_table_has_room_for_salted_hashes(connect):
    cursor = SchemaCursor(255)
    connect(cursor)

    create = next(q for q in cursor.queries if q.startswith("CREATE TABLE IF NOT EXISTS CREDENTIALS"))
    assert "PASSWORD VARCHAR(255) NOT NULL" in create


def test_short_password_column_is_widened_on_first_connection(connect):
    cursor = SchemaCursor(64)
    connection = connect(cursor)

    assert cursor.alterations() == ["ALTER TABLE CREDENTIALS MODIFY PASSWORD VARCHAR(255) NOT NULL"]
    assert connection.commits == 1
    assert database._connection is connection


def test_column_length_is_checked_in_the_current_database(connect):
    cursor = SchemaCursor(64)
    connect(cursor)

    check = next(q for q in cursor.queries if "INFORMATION_SCHEMA.COLUMNS" in q)
    assert "TABLE_SCHEMA = DATABASE()" in check
    # table names are compared in lower case, because MySQL on Windows stores them that way
    assert "LOWER(TABLE_NAME) = 'CREDENTIALS'" in check and "COLUMN_NAME = 'PASSWORD'" in check
    assert cursor.queries.index(check) > max(i for i, q in enumerate(cursor.queries) if q.startswith("CREATE"))


@pytest.mark.parametrize("length", [255, 300])
def test_column_that_is_long_enough_is_left_alone(connect, length):
    cursor = SchemaCursor(length)
    connect(cursor)

    assert cursor.alterations() == []


def test_widening_happens_once_however_often_the_app_starts(connect):
    cursor = SchemaCursor(64)
    for _ in range(3):
        connect(cursor)

    assert len(cursor.alterations()) == 1
    assert cursor.password_length == 255


def test_column_not_found_is_left_alone(connect):
    cursor = SchemaCursor(None)
    connect(cursor)

    assert cursor.alterations() == []


def test_failed_widening_is_not_kept_as_a_working_connection(connect):
    # saving a new hash into a 64-character column would fail or cut it short, so the app mustn't carry on
    cursor = SchemaCursor(64)
    cursor.fail_on = "ALTER TABLE CREDENTIALS"

    with pytest.raises(mysql.connector.Error):
        connect(cursor)
    assert database._connection is None
