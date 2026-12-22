"""Projects are saved with their gravity, in a column that databases made before it was saved are given."""
import pytest

import database


class SchemaCursor:
    """Answers the start-up queries for a database whose SavedProjects table does or doesn't have the column."""

    def __init__(self, has_gravity):
        self.has_gravity = has_gravity
        self.queries = []
        self._row = None

    def execute(self, query, params=()):
        q = " ".join(query.split()).upper()
        self.queries.append(q)
        if "INFORMATION_SCHEMA.COLUMNS" in q:
            asks_for_gravity = "'SAVEDPROJECTS'" in q and "'GRAVITY'" in q
            self._row = ("gravity",) if asks_for_gravity and self.has_gravity else None
        elif q.startswith("ALTER TABLE SAVEDPROJECTS ADD"):
            assert not self.has_gravity     # MySQL refuses to add a column twice
            self.has_gravity = True

    def fetchone(self):
        return self._row

    def alterations(self):
        return [q for q in self.queries if q.startswith("ALTER TABLE SAVEDPROJECTS")]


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
    def start(cursor):
        monkeypatch.setattr(database, "_connection", None)
        monkeypatch.setattr(database, "_cursor", None)
        connection = SchemaConnection(cursor)
        monkeypatch.setattr(database.mysql.connector, "connect", lambda **settings: connection)
        database.get_connection()
        return connection
    return start


def test_a_new_projects_table_has_the_column(connect):
    cursor = SchemaCursor(True)
    connect(cursor)
    create = next(q for q in cursor.queries if q.startswith("CREATE TABLE IF NOT EXISTS SAVEDPROJECTS"))
    assert "GRAVITY DECIMAL(10, 2)" in create
    assert cursor.alterations() == []


def test_an_older_projects_table_is_given_the_column_once(connect):
    cursor = SchemaCursor(False)
    connection = connect(cursor)
    # nothing is said about what it holds, so it is empty (NULL) for the projects already there
    assert cursor.alterations() == ["ALTER TABLE SAVEDPROJECTS ADD COLUMN GRAVITY DECIMAL(10, 2)"]
    assert connection.commits == 1

    connect(cursor)     # the next start finds it there
    assert len(cursor.alterations()) == 1


def test_the_column_is_looked_for_in_the_current_database_whatever_the_table_name_case(connect):
    cursor = SchemaCursor(True)
    connect(cursor)
    check = next(q for q in cursor.queries if "'GRAVITY'" in q)
    # table names are compared in lower case, because MySQL on Windows stores them that way
    assert "TABLE_SCHEMA = DATABASE()" in check and "LOWER(TABLE_NAME) = 'SAVEDPROJECTS'" in check
