"""The toolbar's button opens and closes the graph, and closing it clears the data recorded for "Save as CSV"."""
from helpers import ball_data, run_frames


def test_the_button_opens_and_closes_the_graph(page):
    for shown in (True, False, True):
        page.graph_button.click()
        assert page.graph_panel.isHidden() is not shown
        assert page.graph_button.isChecked() is shown
        assert page.side_column.isHidden() is not shown    # the scene has the whole width without it


def test_the_graphs_own_close_button_does_the_same(page):
    page.graph_button.click()
    page.graph_panel.close_button.click()
    assert page.graph_panel.isHidden()
    assert not page.graph_button.isChecked()
    assert page.side_column.isHidden()


def test_closing_the_graph_clears_recorded_data(page, sim):
    ball = sim.add_object(ball_data(), resolved=True)
    page.graph_button.click()
    sim.resume = True
    run_frames(page, 5)
    assert page.graph_panel.object_data[ball.name]
    page.graph_button.click()
    assert page.graph_panel.object_data == {}


def test_the_graph_carries_on_recording_whichever_panel_is_open(page, sim):
    ball = sim.add_object(ball_data(), resolved=True)
    page.graph_button.click()
    page.properties_button.click()
    sim.resume = True
    run_frames(page, 5)
    page.object_tab_button.click()
    before = len(page.graph_panel.object_data[ball.name])
    run_frames(page, 5)
    assert len(page.graph_panel.object_data[ball.name]) > before
