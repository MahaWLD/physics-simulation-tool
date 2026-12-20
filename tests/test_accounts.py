"""Signing in and creating an account show what happened in the window, not only in the terminal."""
import hashlib

import mysql.connector
import pytest
from PyQt5 import QtWidgets


class CredentialsCursor:
    """Answers the account window's queries from a dict of username -> (password hash, account type)."""

    def __init__(self, users=None):
        self.users = dict(users or {})
        self.fail_with = None   # an error to raise for every query, as when MySQL has stopped
        self._row = None

    def execute(self, query, params=()):
        if self.fail_with:
            raise self.fail_with
        q = query.upper()
        if q.startswith("SELECT * FROM CREDENTIALS"):
            user = self.users.get(params[0])
            self._row = (params[0], *user) if user else None
        elif q.startswith("INSERT INTO CREDENTIALS"):
            username, password, account_type = params
            if username in self.users:
                raise mysql.connector.IntegrityError(msg=f"Duplicate entry '{username}' for key 'PRIMARY'",
                                                     errno=1062)
            self.users[username] = (password, account_type)
        else:
            raise AssertionError(f"unexpected query: {query}")

    def fetchone(self):
        return self._row


class Connection:
    def commit(self):
        pass

    def rollback(self):
        pass


def hashed(password):
    return hashlib.sha256(password.encode()).hexdigest()


@pytest.fixture
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def credentials(monkeypatch):
    import Pages.add_user_window

    cursor = CredentialsCursor({"maha": (hashed("secret"), "S")})
    monkeypatch.setattr(Pages.add_user_window, "cursor", cursor)
    monkeypatch.setattr(Pages.add_user_window, "db", Connection())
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

    assert account_window.invalid_label.text() == "Password incorrect"
    assert account_window.entered == []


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


def test_new_account_is_confirmed_in_a_message(account_window, credentials, dialogs, capsys):
    sign_up(account_window, "sam", "pass")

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
    sign_up(account_window, "sam", "pass")

    assert "sam" in credentials.users
    assert dialogs["information"] == []
    assert len(dialogs["warning"]) == 1
    title, text = dialogs["warning"][0]
    assert "Your account was created" in text and "sign in" in text
    assert account_window.isVisible()


def test_taken_username_is_shown_in_the_window(account_window, dialogs, capsys):
    sign_up(account_window, "maha", "pass")

    assert account_window.invalid_label_2.text() == "Username already exists - pick another"
    assert dialogs["warning"] == [] and dialogs["information"] == []
    assert account_window.entered == []
    assert capsys.readouterr().out == ""


def test_other_database_error_while_signing_up_is_not_called_a_taken_username(account_window, credentials,
                                                                             dialogs):
    credentials.fail_with = mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server",
                                                                    errno=2013)
    sign_up(account_window, "sam", "pass")

    assert account_window.invalid_label_2.text() != "Username already exists - pick another"
    assert len(dialogs["warning"]) == 1
    title, text = dialogs["warning"][0]
    assert title == "Couldn't create the account"
    assert "Lost connection to MySQL server" in text
    assert dialogs["information"] == []
    assert account_window.entered == []
    assert account_window.isVisible()
