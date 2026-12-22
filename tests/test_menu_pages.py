"""The menu pages fit whatever size the window is, stay readable in dark mode, are up to date each time they are shown,
and lead to the simulator and back."""
import mysql.connector
import pytest
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtTest import QTest

import Pages.main_menu
import Pages.question_editor_page
import Pages.saved_projects_page
import Pages.settings
import Pages.student_results_page
from conftest import PROJECT_ROOT

SIZES = [(1600, 900), (1366, 768), (1280, 720), (960, 540), (1920, 1080), (1000, 900)]
LOGIN, MAIN_MENU, SAVED_PROJECTS, PREBUILT, QUESTION_EDITOR, STUDENT_PROGRESS = range(6)
ALL_PAGES = range(6)


class MenuCursor:
    """Answers the menu pages' queries. Set `error` to make every query fail, as when MySQL has stopped."""

    def __init__(self):
        self.projects = ["Lab 1", "Lab 2"]
        self.questions = [(1, "Projectile Motion", "Easy", "How far does it go?", 12.5)]
        self.results = [(1, "bob", 12.5, 1)]
        self.error = None
        self.queries = []

    def execute(self, query, params=()):
        if self.error:
            raise self.error
        self.query = " ".join(query.split())
        self.queries.append(self.query)

    def fetchone(self):
        return ("T",) if "account_type" in self.query else (None,)

    def fetchall(self):
        if "SavedProjects" in self.query:
            return [(name,) for name in self.projects]
        return {"SELECT * FROM Questions": self.questions, "SELECT * FROM ProgressTracker": self.results}[self.query]


@pytest.fixture(autouse=True)
def preferences(monkeypatch):
    fresh = Pages.settings.Preferences()
    monkeypatch.setattr(Pages.settings, "preferences", fresh)
    return fresh


@pytest.fixture
def cursor(monkeypatch):
    cursor = MenuCursor()
    for module in (Pages.main_menu, Pages.question_editor_page, Pages.saved_projects_page, Pages.settings,
                   Pages.student_results_page):
        monkeypatch.setattr(module, "cursor", cursor)
    return cursor


@pytest.fixture
def stack(cursor, monkeypatch):
    """The main window with a teacher signed in, so with every page."""
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])  # noqa: F841  (kept until the test is over)
    from main import MainWindow
    from Pages.add_user_window import AddUser
    from Pages.login_page import LoginPage

    monkeypatch.chdir(PROJECT_ROOT)
    stack = MainWindow()
    stack.addWidget(LoginPage(stack))
    AddUser(stack)._AddUser__open_main_menu("teacher", "T")
    stack.resize(1600, 900)
    stack.show()
    yield stack
    stack.close()
    stack.deleteLater()


def show_page(stack, index, size=None):
    if size:
        stack.resize(*size)
    stack.setCurrentIndex(index)
    QtWidgets.QApplication.processEvents()
    return stack.currentWidget()


def texts(page):
    """The labels and buttons showing words on a page, leaving out windows such as Settings."""
    return [widget for widget in page.findChildren((QtWidgets.QLabel, QtWidgets.QPushButton))
            if widget.window() is page.window() and widget.isVisible() and widget.text()]


def size_of_text(widget):
    room = widget.contentsRect()
    flags = int(widget.alignment()) if isinstance(widget, QtWidgets.QLabel) else 0
    if isinstance(widget, QtWidgets.QLabel) and widget.wordWrap():
        flags |= QtCore.Qt.TextWordWrap
    return widget.fontMetrics().boundingRect(room, flags, widget.text()).size()


# ---- Any size of window -------------------------------------------------------------------------------------

@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("index", ALL_PAGES)
def test_everything_on_a_page_is_inside_it_and_no_words_are_cut_off(stack, index, size):
    page = show_page(stack, index, size)
    if index == MAIN_MENU:
        page.guest_message.setText("Sign in to access saved projects")

    assert (stack.width(), stack.height()) == size and page.size() == stack.size()
    for child in page.children():
        # titles are designed one pixel wider than the page
        if isinstance(child, QtWidgets.QWidget) and not child.isWindow():
            assert page.rect().adjusted(0, 0, 2, 2).contains(child.geometry())
    for widget in texts(page):
        text, room = size_of_text(widget), widget.contentsRect()
        assert text.width() <= room.width() and text.height() <= room.height(), widget.text()
    for table in page.findChildren(QtWidgets.QTableWidget):
        header = table.horizontalHeader()
        for i in range(table.columnCount()):
            assert header.sectionSize(i) >= header.sectionSizeHint(i), table.horizontalHeaderItem(i).text()


@pytest.mark.parametrize("index", ALL_PAGES)
def test_pages_look_as_designed_at_the_size_they_were_designed_for(stack, index):
    page = show_page(stack, index, (1280, 720))
    smaller = page.settings_button.geometry()
    page = show_page(stack, index, (1600, 900))     # back to full size, with nothing lost to rounding

    assert smaller == QtCore.QRect(1136, 568, 60, 60)
    assert page.settings_button.geometry() == QtCore.QRect(1420, 710, 75, 75)
    assert page.settings_button.iconSize() == QtCore.QSize(75, 75)
    if index != LOGIN:
        assert page.title.font().pointSizeF() == 48


def test_widgets_inside_frames_and_containers_are_scaled_too(stack):
    menu = show_page(stack, MAIN_MENU, (1600, 900))
    designed_button = menu.new_project_button.geometry()
    designed_name = menu.username_label.geometry()
    menu = show_page(stack, MAIN_MENU, (1200, 675))

    assert menu.new_project_button.geometry() == QtCore.QRectF(
        designed_button.x() * .75, designed_button.y() * .75,
        designed_button.width() * .75, designed_button.height() * .75).toRect()
    assert abs(menu.username_label.width() - designed_name.width() * .75) <= 1
    assert menu.username_label.font().pointSizeF() == 22 * .75
    # buttons added for teachers are scaled like the rest
    assert menu.question_editor_button.geometry().topLeft() == QtCore.QPoint(420, 488)


def test_page_is_centred_in_a_window_of_another_shape(stack):
    page = show_page(stack, SAVED_PROJECTS, (1600, 1100))    # 200 taller than the design
    assert page.project_list.geometry() == QtCore.QRect(400, 380, 811, 301)
    page = show_page(stack, SAVED_PROJECTS, (2000, 900))    # 400 wider
    assert page.project_list.geometry() == QtCore.QRect(600, 280, 811, 301)


def test_guest_message_is_clear_of_the_buttons_and_the_edge_of_their_frame(stack):
    menu = show_page(stack, MAIN_MENU, (1600, 900))
    message = menu.guest_message.geometry()
    button = menu.load_project_button
    assert message.top() > menu.frame.y() + button.geometry().bottom()
    assert message.bottom() < menu.frame.geometry().bottom()


def test_background_fills_the_page_at_any_size(stack):
    for size in ((1000, 900), (1920, 1080)):
        page = show_page(stack, MAIN_MENU, size)
        assert page.py_surface.get_size() == size
        assert page.label.size() == QtCore.QSize(*size) and page.label.pixmap().size() == QtCore.QSize(*size)


def test_small_text_stays_readable_in_a_small_window(stack):
    for index in ALL_PAGES:
        page = show_page(stack, index, (960, 540))
        for widget in texts(page):
            assert QtGui.QFontInfo(widget.font()).pixelSize() >= 11, widget.text()


def test_other_windows_are_not_scaled(stack):
    menu = show_page(stack, MAIN_MENU)
    window = menu.settings_window
    window.show()
    QtWidgets.QApplication.processEvents()  # its layout settles
    before = window.size(), window.dark_mode_checkbox.font().pointSizeF(), window.dark_mode_checkbox.size()

    show_page(stack, MAIN_MENU, (960, 540))
    assert (window.size(), window.dark_mode_checkbox.font().pointSizeF(), window.dark_mode_checkbox.size()) == before
    window.close()


@pytest.mark.parametrize("screen, expected, fills_screen", [((1920, 1040), (1600, 900), False),
                                                            ((1366, 728), None, True),
                                                            ((1600, 900), None, True)])   # no room for its title bar
def test_window_opens_at_full_size_only_if_the_screen_has_room(stack, monkeypatch, screen, expected, fills_screen):
    import main

    class Screen:
        def availableGeometry(self):
            return QtCore.QRect(0, 0, *screen)

    monkeypatch.setattr(main.QGuiApplication, "primaryScreen", staticmethod(Screen))
    window = main.MainWindow()
    window.open()
    assert window.isVisible() and window.isMaximized() == fills_screen
    if expected:
        assert (window.width(), window.height()) == expected
    window.close()


# ---- Dark mode ----------------------------------------------------------------------------------------------

def text_colour(label):
    return label.palette().color(QtGui.QPalette.WindowText)


@pytest.mark.parametrize("index", ALL_PAGES)
def test_words_on_the_background_are_light_in_dark_mode_and_dark_otherwise(stack, preferences, index):
    page = show_page(stack, index)
    assert text_colour(page.title).lightness() < 60

    preferences.dark_mode = True    # while the page is showing
    page._grid()    # its next frame, a sixtieth of a second later
    assert text_colour(page.title).lightness() > 200
    if index == MAIN_MENU:
        assert text_colour(page.guest_message).lightness() > 200
        assert text_colour(page.new_project_label).lightness() < 60     # this is on a light button

    preferences.dark_mode = False
    page._grid()
    assert text_colour(page.title).lightness() < 60


def drawn_colours(widget):
    """How light the darkest and lightest parts of a widget are, as drawn on the page."""
    page = widget.window()
    picture = page.grab(QtCore.QRect(widget.mapTo(page, QtCore.QPoint(0, 0)), widget.size())).toImage()
    lightness = [picture.pixelColor(x, y).lightness() for x in range(picture.width()) for y in range(picture.height())]
    return min(lightness), max(lightness)


def test_account_box_is_readable_in_dark_mode(stack, preferences):
    preferences.show_grid = False
    preferences.dark_mode = True
    menu = show_page(stack, MAIN_MENU)
    menu._grid()    # its next frame
    headings = [button for button in menu.account_toolbox.findChildren(QtWidgets.QAbstractButton)
                if button.text() in ("Account", "Log out") and button is not menu.logout_button]
    assert len(headings) == 2
    for heading in headings:
        assert heading.palette().color(QtGui.QPalette.ButtonText).lightness() > 200
        assert drawn_colours(heading)[1] > 200

    # these are on light colours of their own
    assert text_colour(menu.username_label).lightness() < 60
    assert menu.logout_button.palette().color(QtGui.QPalette.ButtonText).lightness() < 60


# ---- Coming back to a page ----------------------------------------------------------------------------------

def names(project_list):
    return [project_list.item(i).text() for i in range(project_list.count())]


def cells(table):
    return [[table.item(row, column).text() for column in range(table.columnCount())]
            for row in range(table.rowCount())]


def test_saved_projects_are_loaded_again_each_time_the_page_is_shown(stack, cursor):
    page = show_page(stack, SAVED_PROJECTS)
    assert names(page.project_list) == ["Lab 1", "Lab 2"]

    show_page(stack, MAIN_MENU)
    cursor.projects = ["Lab 1", "Lab 2", "Lab 3"]
    assert names(show_page(stack, SAVED_PROJECTS).project_list) == ["Lab 1", "Lab 2", "Lab 3"]

    show_page(stack, MAIN_MENU)
    cursor.projects = []
    page = show_page(stack, SAVED_PROJECTS)
    assert names(page.project_list) == [] and page.message_label.text() == "No saved projects yet."


def test_saved_projects_page_recovers_when_the_database_comes_back(stack, cursor):
    cursor.error = mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server", errno=2013)
    page = show_page(stack, SAVED_PROJECTS)
    assert names(page.project_list) == []
    assert "Couldn't load your saved projects" in page.message_label.text()
    assert "Lost connection to MySQL server" in page.message_label.text()
    assert "restart the app" not in page.message_label.text()

    show_page(stack, MAIN_MENU)
    cursor.error = None
    page = show_page(stack, SAVED_PROJECTS)
    assert names(page.project_list) == ["Lab 1", "Lab 2"] and page.message_label.text() == ""


def test_student_results_are_loaded_again_each_time_the_page_is_shown(stack, cursor):
    page = show_page(stack, STUDENT_PROGRESS)
    assert cells(page.question_table) == [["1", "Projectile Motion", "Easy", "How far does it go?"]]
    assert cells(page.student_results_table) == [["1", "bob", "12.5", "1"]]

    show_page(stack, MAIN_MENU)
    cursor.results = [(1, "bob", 12.5, 1), (1, "alice", 3.0, 0)]
    page = show_page(stack, STUDENT_PROGRESS)
    assert cells(page.student_results_table) == [["1", "bob", "12.5", "1"], ["1", "alice", "3.0", "0"]]


def test_student_results_tables_keep_their_headings(stack):
    page = show_page(stack, STUDENT_PROGRESS)
    assert [page.student_results_table.horizontalHeaderItem(i).text() for i in range(4)] == [
        "Question Number", "User ID", "Answer", "Result"]
    assert [page.question_table.horizontalHeaderItem(i).text() for i in range(4)] == [
        "Question Number", "Model", "Difficulty Level", "Question"]


def test_error_loading_student_results_is_shown_on_the_page(stack, cursor):
    show_page(stack, STUDENT_PROGRESS)
    show_page(stack, MAIN_MENU)
    cursor.error = mysql.connector.errors.OperationalError(msg="Lost connection to MySQL server", errno=2013)

    page = show_page(stack, STUDENT_PROGRESS)
    assert "Couldn't load the results" in page.message_label.text()
    assert "Lost connection to MySQL server" in page.message_label.text()
    assert cells(page.question_table) == cells(page.student_results_table) == []   # not the results from last time

    cursor.error = None
    show_page(stack, MAIN_MENU)
    page = show_page(stack, STUDENT_PROGRESS)
    assert page.message_label.text() == "" and len(cells(page.student_results_table)) == 1


def test_only_the_page_showing_draws_its_background(stack):
    for index in (MAIN_MENU, SAVED_PROJECTS, MAIN_MENU):
        show_page(stack, index)
        assert [stack.widget(i).timer.isActive() for i in ALL_PAGES] == [i == index for i in ALL_PAGES]

    stack.hide()
    assert not stack.widget(MAIN_MENU).timer.isActive()


# ---- To the simulator and back ------------------------------------------------------------------------------

@pytest.mark.parametrize("index, button, covers", [
    (LOGIN, "sign_in_button", ["new_user_icon", "sign_in_label"]),
    (MAIN_MENU, "new_project_button", ["new_file_icon", "new_project_label"]),
    (MAIN_MENU, "load_project_button", ["load_project_icon", "load_project_label"]),
    (MAIN_MENU, "prebuilt_models_button", ["prebuilt_models_icon", "prebuilt_models_label"])])
def test_clicking_a_buttons_picture_or_words_presses_it(stack, index, button, covers):
    show_page(stack, index)
    page = stack.widget(index)
    button = getattr(page, button)
    button.clicked.disconnect()
    clicks = []
    button.clicked.connect(lambda: clicks.append(True))
    for name in covers:
        cover = getattr(page, name)
        middle = cover.mapTo(page, cover.rect().center())
        # a click goes to whatever childAt finds there, as Qt delivers a real one
        under = page.childAt(middle)
        QTest.mouseClick(under, QtCore.Qt.LeftButton, pos=under.mapFrom(page, middle))
    assert len(clicks) == len(covers)


def open_new(stack):
    show_page(stack, MAIN_MENU).new_project_button.click()


def open_prebuilt(stack):
    page = show_page(stack, PREBUILT)
    page.model_list.itemClicked.emit(page.model_list.item(0))


@pytest.mark.parametrize("open_project, objects", [(open_new, []), (open_prebuilt, ["Projectile 1"])])
def test_simulator_opens_in_the_main_window_and_leaves_to_the_menu(stack, open_project, objects):
    from Pages.simulator_page import SimulatorPage

    open_project(stack)
    simulator = stack.currentWidget()
    assert isinstance(simulator, SimulatorPage) and simulator.isVisible() and simulator.window() is stack
    assert [obj.name for obj in simulator._SimulatorPage__simulation.objects] == objects
    assert not any(stack.widget(i).timer.isActive() for i in ALL_PAGES)     # the menu pages stop drawing

    simulator.menu_button.click()   # nothing has been changed, so it doesn't ask
    assert stack.currentIndex() == MAIN_MENU and stack.count() == len(ALL_PAGES)
    assert stack.widget(MAIN_MENU).timer.isActive()


def test_logging_out_after_using_the_simulator_leaves_only_the_login_page(stack):
    for _ in range(2):
        open_new(stack)
        stack.currentWidget().menu_button.click()
    stack.currentWidget().logout_button.click()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)     # Qt deletes the removed pages

    assert stack.count() == 1 and stack.currentIndex() == LOGIN
    assert stack.currentWidget().timer.isActive() and stack.isVisible()
