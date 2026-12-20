"""Logging out leaves nothing of the previous user: the next person to sign in sees only their own pages.

Each sign-in adds the user's pages after the login page, and pages refer to each other by position. Logging out
used to only switch back to the login page, so the next user was shown the previous user's main menu and saved
projects.
"""
import pytest
from PyQt5.QtWidgets import QApplication, QStackedWidget

import Pages.main_menu
import Pages.question_editor_page
import Pages.saved_projects_page
import Pages.settings
import Pages.student_results_page

PAGES_USING_THE_DATABASE = [Pages.main_menu, Pages.question_editor_page, Pages.saved_projects_page,
                            Pages.settings, Pages.student_results_page]


class FakeCursor:
    def __init__(self, account_types):
        self.account_types, self.last = account_types, None

    def execute(self, query, params=()):
        self.last = (query, params)

    def fetchone(self):
        query, params = self.last
        if "account_type" in query:
            return (self.account_types.get(params[0], "S"),)    # the account type of the user asked about
        return (None,)  # statistics for a user with no answers yet

    def fetchall(self):
        return []   # no saved projects


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def stack(app, monkeypatch):
    from Pages.login_page import LoginPage

    cursor = FakeCursor({"teacher": "T"})
    for module in PAGES_USING_THE_DATABASE:
        monkeypatch.setattr(module, "cursor", cursor)
    stack = QStackedWidget()
    stack.addWidget(LoginPage(stack))
    yield stack
    stack.close()


def sign_in(stack, username, account_type="S"):
    from Pages.add_user_window import AddUser

    window = AddUser(stack)
    window._AddUser__open_main_menu(username, account_type)


def guest(stack):
    stack.widget(0)._LoginPage__guest_login()


def log_out(stack):
    stack.currentWidget()._MainMenu__logout()


def shown_user(stack):
    return stack.currentWidget().username_label.text()


def page_users(stack):
    """The username each page after the login page belongs to, where it records one."""
    users = []
    for i in range(1, stack.count()):
        page = stack.widget(i)
        name = next((getattr(page, attr) for attr in vars(page) if attr.endswith("__username")), None)
        users.append(name)
    return users


def test_logging_out_removes_the_users_pages(stack):
    sign_in(stack, "alice")
    log_out(stack)
    assert stack.count() == 1 and stack.currentIndex() == 0


def test_next_user_sees_only_their_own_pages(stack):
    sign_in(stack, "alice")
    log_out(stack)
    sign_in(stack, "bob")

    assert shown_user(stack) == "bob"
    assert "alice" not in page_users(stack)
    assert stack.count() == 4   # login, main menu, saved projects, prebuilt models


def test_guest_after_a_signed_in_user(stack):
    sign_in(stack, "alice")
    log_out(stack)
    guest(stack)

    assert shown_user(stack) == "Guest"
    assert "alice" not in page_users(stack)


def test_student_after_a_teacher_gets_no_teacher_pages(stack):
    sign_in(stack, "teacher", "T")
    assert stack.count() == 6   # plus the question editor and student progress pages
    log_out(stack)
    sign_in(stack, "bob")

    assert stack.count() == 4
    assert shown_user(stack) == "bob"


def test_signing_in_twice_without_logging_out_keeps_one_set_of_pages(stack):
    guest(stack)
    sign_in(stack, "alice")

    assert stack.count() == 4
    assert shown_user(stack) == "alice"
