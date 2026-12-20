"""The PyQt windows (objects tab, forms, properties panel) must respond while the simulator is running.

The simulator's pygame loop blocks Qt's own event loop. On Windows pygame happens to pass Qt's events on,
but on a Mac it doesn't, so the windows were drawn but ignored every click. Qt timers wait for the same
event processing as clicks, so a timer firing during the loop shows that Qt's events are being handled.
"""
import pygame
import pytest
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_qt_events_are_handled_while_the_simulator_runs(app, sim, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    monkeypatch.setattr(pygame, "quit", lambda: None)  # the loop calls this on exit; other tests share the display
    page = SimulatorPage(sim)
    clicked = []

    def click_ball_then_stop():
        page._SimulatorPage__show_object_tab()
        page.objects_tab.object_button1.click()  # "Ball"
        clicked.append(page.objects_tab.add_object_window.isVisible())
        pygame.event.post(pygame.event.Event(pygame.QUIT))

    QTimer.singleShot(0, click_ball_then_stop)
    pygame.time.set_timer(pygame.QUIT, 3000, loops=1)  # safety net, so a failure can't hang the test run
    try:
        page.run()
    finally:
        pygame.time.set_timer(pygame.QUIT, 0)  # cancel the safety net and leave no QUIT behind for other tests
        pygame.event.clear(pygame.QUIT)
        for window in QApplication.topLevelWidgets():
            window.close()

    assert clicked == [True], "Qt events were not handled during the simulator loop"
