"""On-screen messages don't pile up, and each stays for 10 seconds from when it appears."""
from PyQt5.QtTest import QTest


def timer(page):
    return page._SimulatorPage__message_timer


def test_a_new_message_replaces_the_current_one(page):
    page.show_message("First message")
    page.show_message("Second message")
    assert page.message_label.text() == "Second message"
    assert not page.message_label.isHidden()


def test_a_message_stays_for_10_seconds(page):
    page.show_message("First message")
    assert timer(page).isSingleShot() and timer(page).interval() == 10000


def test_each_message_has_its_own_time(page):
    timer(page).setInterval(300)
    page.show_message("First message")
    QTest.qWait(200)
    page.show_message("Second message")
    QTest.qWait(200)    # the first message's time is up, but not the second's
    assert not page.message_label.isHidden()


def test_a_message_goes_when_its_time_is_up(page):
    timer(page).setInterval(20)
    page.show_message("Short message")
    QTest.qWait(80)
    assert page.message_label.isHidden()


def test_a_message_is_at_the_top_middle_of_the_scene_at_any_size(page):
    for width in (1600, 900):
        page.view.resize(width, 600)
        page.show_message("Graph data saved to object_data.csv")
        box = page.message_label.geometry()
        assert abs(box.center().x() - width // 2) <= 1
        assert 0 < box.top() < 40 and page.view.rect().contains(box)
