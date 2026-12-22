"""Closing the graph must clear the data recorded for "Save as CSV"."""
import pytest
from PyQt5.QtWidgets import QApplication

from helpers import ball_data


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def page(sim, app):
    """A simulator page with only what the "Display graph" button needs (no pygame or Qt windows shown)."""
    from PyQt5.QtWidgets import QMainWindow
    from Pages.simulator_page import SimulatorPage
    from SimulationTabs.graph import GraphDataInput

    page = SimulatorPage.__new__(SimulatorPage)
    QMainWindow.__init__(page)  # set up the Qt object only; Page.__init__ would build the whole UI
    page._SimulatorPage__simulation = sim
    page._SimulatorPage__graph_input = GraphDataInput(sim)  # as SimulatorPage.__init__ does
    page.buttons = []
    page.object_data = {}
    yield page
    page._SimulatorPage__graph_input.hide()


def graph_shown(page):
    graph_input = page._SimulatorPage__graph_input
    return graph_input.graph.show_graph and graph_input.isVisible()


def csv_buttons(page):
    return [b for b in page.buttons if getattr(b, "text", None) == "Save as CSV"]


def test_display_graph_button_opens_and_closes_the_graph(page):
    toggle = page._SimulatorPage__toggle_graph

    toggle()  # first click opens the graph
    assert graph_shown(page)
    assert len(csv_buttons(page)) == 1

    toggle()  # second click closes it
    assert not graph_shown(page)
    assert csv_buttons(page) == []

    toggle()  # and it can be opened again, with a single Save as CSV button
    assert graph_shown(page)
    assert len(csv_buttons(page)) == 1


def test_closing_the_graph_clears_recorded_data(page, sim):
    toggle = page._SimulatorPage__toggle_graph
    sim.add_object(ball_data(), resolved=True)
    ball = sim.objects[-1]

    toggle()  # open
    page.object_data = {ball.name: [sim.get_graph_data(ball)]}  # as run() records while the graph is shown

    toggle()  # close
    assert page.object_data == {}
