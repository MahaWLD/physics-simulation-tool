"""Masses are stored to 3 decimal places, including in databases made when the column held only 2."""
import pytest

import database


class SchemaCursor:
    """Answers the start-up queries, with an Objects mass column of the given decimal places (None: not found)."""

    def __init__(self, mass_places):
        self.mass_places = mass_places
        self.queries = []
        self._row = None

    def execute(self, query, params=()):
        q = " ".join(query.split()).upper()
        self.queries.append(q)
        if "INFORMATION_SCHEMA.COLUMNS" in q:
            asks_for_mass = "'OBJECTS'" in q and "'MASS'" in q and self.mass_places is not None
            self._row = (self.mass_places,) if asks_for_mass else None
        elif q.startswith("ALTER TABLE OBJECTS MODIFY MASS"):
            self.mass_places = 3

    def fetchone(self):
        return self._row

    def mass_alterations(self):
        return [q for q in self.queries if q.startswith("ALTER TABLE OBJECTS")]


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


def test_new_objects_table_stores_masses_to_3_decimal_places(connect):
    cursor = SchemaCursor(None)
    connect(cursor)
    create = next(q for q in cursor.queries if q.startswith("CREATE TABLE IF NOT EXISTS OBJECTS"))
    assert "MASS DECIMAL(11, 3)" in create


def test_mass_column_with_2_decimal_places_is_widened_once_and_committed(connect):
    cursor = SchemaCursor(2)
    connection = connect(cursor)
    assert cursor.mass_alterations() == ["ALTER TABLE OBJECTS MODIFY MASS DECIMAL(11, 3)"]
    assert connection.commits == 1

    connect(cursor)     # the next start finds it already widened
    assert len(cursor.mass_alterations()) == 1


@pytest.mark.parametrize("places", [3, 4, None])
def test_mass_column_that_is_wide_enough_or_missing_is_left_alone(connect, places):
    cursor = SchemaCursor(places)
    connect(cursor)
    assert cursor.mass_alterations() == []


def test_mass_column_is_checked_in_the_current_database_whatever_the_table_name_case(connect):
    cursor = SchemaCursor(2)
    connect(cursor)
    check = next(q for q in cursor.queries if "NUMERIC_SCALE" in q)
    # table names are compared in lower case, because MySQL on Windows stores them that way
    assert "TABLE_SCHEMA = DATABASE()" in check and "LOWER(TABLE_NAME) = 'OBJECTS'" in check
    assert cursor.queries.index(check) > max(i for i, q in enumerate(cursor.queries) if q.startswith("CREATE"))
