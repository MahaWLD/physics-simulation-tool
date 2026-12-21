"""Signing in and creating an account show what happened in the window, not only in the terminal."""
import hashlib

import mysql.connector
import pytest
from PyQt5 import QtWidgets

import passwords
from passwords import hash_password, verify_password


class CredentialsCursor:
    """Answers the account window's queries from a dict of username -> (password hash, account type)."""

    def __init__(self, users=None):
        self.users = dict(users or {})
        self.fail_with = None   # an error to raise for every query, as when MySQL has stopped
        self.fail_on = None     # start of the one kind of query that should fail
        self.queries = []
        self._row = None

    def execute(self, query, params=()):
        if self.fail_with:
            raise self.fail_with
        q = query.upper()
        self.queries.append(q)
        if self.fail_on and q.startswith(self.fail_on):
            raise mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server", errno=2013)
        if q.startswith("SELECT * FROM CREDENTIALS"):
            user = self.users.get(params[0])
            self._row = (params[0], *user) if user else None
        elif q.startswith("INSERT INTO CREDENTIALS"):
            username, password, account_type = params
            if username in self.users:
                raise mysql.connector.IntegrityError(msg=f"Duplicate entry '{username}' for key 'PRIMARY'",
                                                     errno=1062)
            self.users[username] = (password, account_type)
        elif q.startswith("UPDATE CREDENTIALS SET PASSWORD = %S WHERE USERNAME = %S"):
            password, username = params
            if username in self.users:
                self.users[username] = (password, self.users[username][1])
        else:
            raise AssertionError(f"unexpected query: {query}")

    def fetchone(self):
        return self._row

    def updates(self):
        return [q for q in self.queries if q.startswith("UPDATE")]


class Connection:
    def __init__(self):
        self.commits = 0

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


def old_style_hash(password):
    """How passwords were stored before they were salted: a plain SHA-256 hex digest."""
    return hashlib.sha256(password.encode()).hexdigest()


@pytest.fixture
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def credentials(monkeypatch):
    import Pages.add_user_window

    monkeypatch.setattr(passwords, "ITERATIONS", 10)   # a real hash takes a noticeable fraction of a second
    cursor = CredentialsCursor({"maha": (hash_password("secret"), "S"),
                                "old": (old_style_hash("secret"), "S")})
    cursor.db = Connection()
    monkeypatch.setattr(Pages.add_user_window, "cursor", cursor)
    monkeypatch.setattr(Pages.add_user_window, "db", cursor.db)
    return cursor


@pytest.fixture
def dialogs(monkeypatch):
    shown = {"information": [], "warning": []}
    for kind in shown:
        monkeypatch.setattr(QtWidgets.QMessageBox, kind,
                            lambda parent, title, text, *rest, kind=kind: shown[kind].append((title, text)))
    return shown


@pytest.fixture
def account_window(app, credentials, monkeypatch):
    """The sign-in window, with the main menu and other pages (which need the database) left out."""
    from Pages.add_user_window import AddUser

    stack = QtWidgets.QStackedWidget()
    window = AddUser(stack)
    window.entered = []
    monkeypatch.setattr(window, "_AddUser__create_pages", lambda username: window.entered.append(username))
    monkeypatch.setattr(window, "_AddUser__create_teacher_pages", lambda: None)
    window.show()
    return window


def sign_in(window, username, password):
    window.username_entry.setText(username)
    window.password_entry.setText(password)
    window.login_button.click()


def sign_up(window, username, password):
    window.username_entry_2.setText(username)
    window.password_entry_2.setText(password)
    window.confirm_password_entry.setText(password)
    window.register_button.click()


def test_signing_in_goes_to_the_main_menu(account_window, dialogs, capsys):
    sign_in(account_window, "maha", "secret")

    assert account_window.entered == ["maha"]
    assert not account_window.isVisible()
    assert dialogs["warning"] == []
    assert capsys.readouterr().out == ""


def test_wrong_password_is_shown_in_the_window(account_window, dialogs):
    sign_in(account_window, "maha", "wrong")

    assert account_window.invalid_label.text() == "Username or password incorrect"
    assert account_window.entered == []


def test_unknown_username_gets_the_same_message_as_a_wrong_password(account_window, dialogs):
    # so signing in can't be used to find out which usernames exist
    sign_in(account_window, "nobody", "secret")

    assert account_window.invalid_label.text() == "Username or password incorrect"
    assert account_window.entered == []


def test_unknown_username_takes_as_long_to_check_as_a_wrong_password(account_window, dialogs, monkeypatch):
    import passwords
    hashed = []
    real = passwords._pbkdf2
    monkeypatch.setattr(passwords, "_pbkdf2", lambda pw, salt, n: hashed.append(n) or real(pw, salt, n))

    sign_in(account_window, "maha", "wrong")
    wrong_password = list(hashed)
    hashed.clear()
    sign_in(account_window, "nobody", "wrong")

    assert hashed == wrong_password == [passwords.ITERATIONS]   # the same hashing work either way


def test_existing_account_with_a_short_password_still_signs_in(account_window, dialogs):
    # the minimum length is checked only when an account is created ("secret" is 6 characters)
    sign_in(account_window, "maha", "secret")

    assert account_window.entered == ["maha"]


def test_up_to_date_hash_is_not_rewritten_on_sign_in(account_window, credentials, dialogs):
    stored = credentials.users["maha"][0]
    sign_in(account_window, "maha", "secret")

    assert account_window.entered == ["maha"]
    assert credentials.updates() == []
    assert credentials.users["maha"][0] == stored


def test_account_with_an_old_unsalted_hash_still_signs_in(account_window, dialogs, capsys):
    sign_in(account_window, "old", "secret")

    assert account_window.entered == ["old"]
    assert dialogs["warning"] == []
    assert capsys.readouterr() == ("", "")


def test_old_unsalted_hash_is_replaced_with_a_salted_one_on_sign_in(account_window, credentials, dialogs):
    sign_in(account_window, "old", "secret")

    stored, account_type = credentials.users["old"]
    assert stored.startswith("pbkdf2_sha256$")
    assert verify_password("secret", stored)
    assert account_type == "S"
    assert credentials.db.commits == 1


def test_wrong_password_leaves_an_old_unsalted_hash_alone(account_window, credentials, dialogs):
    sign_in(account_window, "old", "wrong")

    assert account_window.invalid_label.text() == "Username or password incorrect"
    assert credentials.users["old"][0] == old_style_hash("secret")
    assert credentials.updates() == []


def test_failed_hash_upgrade_still_signs_in_and_warns_in_the_terminal(account_window, credentials, dialogs,
                                                                     capsys):
    credentials.fail_on = "UPDATE CREDENTIALS"
    sign_in(account_window, "old", "secret")

    assert account_window.entered == ["old"]
    assert not account_window.isVisible()
    assert dialogs["warning"] == []
    assert credentials.users["old"][0] == old_style_hash("secret")   # the old hash keeps working
    out, err = capsys.readouterr()
    assert out == ""
    assert "Warning" in err and "Lost connection to MySQL server" in err
    assert "secret" not in err and old_style_hash("secret") not in err and "pbkdf2" not in err

    credentials.fail_on = None
    account_window.show()
    sign_in(account_window, "old", "secret")    # tried again at the next sign-in
    assert credentials.users["old"][0].startswith("pbkdf2_sha256$")


def test_database_error_while_signing_in_is_shown_not_raised(account_window, credentials, dialogs):
    credentials.fail_with = mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server",
                                                                    errno=2013)
    sign_in(account_window, "maha", "secret")

    assert account_window.entered == []
    assert account_window.isVisible()
    assert len(dialogs["warning"]) == 1
    title, text = dialogs["warning"][0]
    assert title == "Couldn't sign in"
    assert "MySQL" in text and "Lost connection to MySQL server" in text



@pytest.mark.parametrize("password", ["a", "1234567", "seven77"])
def test_new_account_needs_a_password_of_at_least_8_characters(account_window, credentials, dialogs, password):
    sign_up(account_window, "sam", password)

    assert account_window.invalid_label_2.text() == "Password must be at least 8 characters"
    assert "sam" not in credentials.users
    assert account_window.entered == []
    assert account_window.isVisible()


def test_new_account_with_exactly_8_characters_is_created(account_window, credentials, dialogs):
    sign_up(account_window, "sam", "12345678")

    assert "sam" in credentials.users
    assert account_window.entered == ["sam"]


def test_sign_up_password_box_shows_the_minimum_length(account_window):
    assert account_window.password_entry_2.placeholderText() == "At least 8 characters"

def test_new_account_stores_a_salted_hash(account_window, credentials, dialogs):
    sign_up(account_window, "sam", "password1")
    sign_up(account_window, "alex", "password1")

    sam, alex = credentials.users["sam"][0], credentials.users["alex"][0]
    assert sam.startswith("pbkdf2_sha256$10$")
    assert verify_password("password1", sam) and not verify_password("wrong", sam)
    assert sam != alex      # the same password gives different stored values
    assert "password1" not in sam and old_style_hash("password1") != sam


def test_new_account_can_sign_in(account_window, credentials, dialogs):
    sign_up(account_window, "sam", "password1")
    account_window.entered.clear()
    account_window.show()
    sign_in(account_window, "sam", "password1")

    assert account_window.entered == ["sam"]
    assert credentials.updates() == []


def test_new_account_is_confirmed_in_a_message(account_window, credentials, dialogs, capsys):
    sign_up(account_window, "sam", "password1")

    assert "sam" in credentials.users
    assert account_window.entered == ["sam"]
    assert not account_window.isVisible()
    assert dialogs["information"] == [("Account created", "Account created. You're signed in as 'sam'.")]
    assert capsys.readouterr().out == ""


def test_account_created_but_main_menu_failing_says_to_sign_in(account_window, credentials, dialogs,
                                                              monkeypatch):
    def main_menu_fails(username):
        raise mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server", errno=2013)

    monkeypatch.setattr(account_window, "_AddUser__create_pages", main_menu_fails)
    sign_up(account_window, "sam", "password1")

    assert "sam" in credentials.users
    assert dialogs["information"] == []
    assert len(dialogs["warning"]) == 1
    title, text = dialogs["warning"][0]
    assert "Your account was created" in text and "sign in" in text
    assert account_window.isVisible()


def test_taken_username_is_shown_in_the_window(account_window, dialogs, capsys):
    sign_up(account_window, "maha", "password1")

    assert account_window.invalid_label_2.text() == "Username already exists - pick another"
    assert dialogs["warning"] == [] and dialogs["information"] == []
    assert account_window.entered == []
    assert capsys.readouterr().out == ""


def test_other_database_error_while_signing_up_is_not_called_a_taken_username(account_window, credentials,
                                                                             dialogs):
    credentials.fail_with = mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server",
                                                                    errno=2013)
    sign_up(account_window, "sam", "password1")

    assert account_window.invalid_label_2.text() != "Username already exists - pick another"
    assert len(dialogs["warning"]) == 1
    title, text = dialogs["warning"][0]
    assert title == "Couldn't create the account"
    assert "Lost connection to MySQL server" in text
    assert dialogs["information"] == []
    assert account_window.entered == []
    assert account_window.isVisible()
