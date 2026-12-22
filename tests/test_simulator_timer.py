"""The simulator runs from a timer, so the rest of the window carries on working while it does, and it only runs while its
page is showing."""
import pytest
from PyQt5.QtTest import QTest

from helpers import ball_data


@pytest.fixture
def shown(page):
    page.resize(1366, 768)
    page.show()
    return page


def test_the_simulation_runs_while_the_page_is_showing(shown, sim):
    sim.resume = True
    QTest.qWait(200)
    assert sim.simulated_time > 0.05


def test_the_controls_work_while_the_simulation_runs(shown, sim):
    sim.add_object(ball_data(), resolved=True)
    sim.resume = True
    QTest.qWait(50)
    shown.properties_button.click()
    QTest.qWait(50)
    assert shown.side_panel.panel.isVisible()
    assert sim.resume


def test_it_stops_when_the_page_is_hidden(shown, sim):
    sim.resume = True
    QTest.qWait(50)
    shown.hide()    # as going to another page does
    stopped_at = sim.simulated_time
    QTest.qWait(80)
    assert sim.simulated_time == stopped_at


def test_the_timer_follows_the_frame_rate(shown, sim):
    timer = shown._SimulatorPage__frame_timer
    QTest.qWait(30)
    assert timer.interval() == 17   # 60 frames a second
    sim.change_fps(20)
    QTest.qWait(80)
    assert timer.interval() == 50
