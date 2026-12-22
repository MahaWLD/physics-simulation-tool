"""The graph and its CSV data follow an object by name, and measure it in the units users enter.

The simulator page runs its real frame loop, one frame at a time, with the graph shown.
"""
import csv

import pygame
import pytest
from PyQt5.QtWidgets import QApplication

from helpers import ball_data


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def page(sim, app, monkeypatch):
    from Pages.simulator_page import SimulatorPage

    monkeypatch.setattr(pygame.time, "set_timer", lambda *args, **kwargs: None)
    monkeypatch.setattr(pygame, "quit", lambda: None)  # run() calls this on exit; other tests share the display
    page = SimulatorPage(sim)
    yield page
    for window in QApplication.topLevelWidgets():
        window.close()


def run_frames(page, count):
    for _ in range(count):
        pygame.event.clear()
        pygame.event.post(pygame.event.Event(pygame.QUIT))  # the loop finishes the current frame, then stops
        page.run()


def plot(page, name, variable="Height"):
    """Show the graph of an object's variable, as the user does with the graph window."""
    page._SimulatorPage__toggle_graph()
    graph_input = page._SimulatorPage__graph_input
    graph_input.update_object_list_button.click()
    graph_input.object_selected_combobox.setCurrentText(name)
    graph_input.variable_combobox.setCurrentText(variable)
    graph_input.plot_button.click()


def test_the_graph_carries_on_when_undo_puts_its_object_back(page, sim):
    ball = sim.add_object(ball_data(position=(400, 300)), resolved=True)
    plot(page, ball.name)
    sim.resume = True
    run_frames(page, 3)

    sim.delete_object(ball)
    run_frames(page, 2)     # nothing is recorded while it is out of the scene
    assert len(page.object_data[ball.name]) == 3

    sim.undo_action()       # a new object with the same name
    run_frames(page, 2)
    assert list(page.object_data) == [ball.name]
    assert len(page.object_data[ball.name]) == 5


def test_csv_rows_are_named_after_the_object(page, sim, tmp_path, monkeypatch):
    ball = sim.add_object(ball_data(position=(400, 300)), resolved=True)
    plot(page, ball.name)
    sim.resume = True
    run_frames(page, 2)

    monkeypatch.chdir(tmp_path)
    page._SimulatorPage__save_as_csv()
    with open(tmp_path / "object_data.csv", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["Object"] for row in rows] == [ball.name, ball.name]
    assert list(rows[0]) == ["Object", "Height", "Velocity", "Vertical velocity", "Horizontal velocity",
                             "Kinetic energy", "Gravitational potential energy"]


def test_vertical_velocity_is_positive_upwards_as_entered(sim):
    rising = sim.add_object(ball_data(initial_velocity_x=-2, initial_velocity_y=6), resolved=True)
    data = sim.get_graph_data(rising)
    assert (data["Horizontal velocity"], data["Vertical velocity"]) == (-2, 6)
    assert data["Velocity"] == pytest.approx(6.32, abs=0.005)


def test_a_projectile_in_its_cannon_is_at_height_zero(sim):
    cannon = sim.add_cannon(800)
    data = sim.get_graph_data(sim.scene.projectile_of(cannon))
    assert data["Height"] == 0     # measured from its bottom, which rests on the ground
    assert data["Gravitational potential energy"] == 0


def test_graph_values_are_rounded_to_two_decimal_places(sim):
    ball = sim.add_object(ball_data(initial_velocity_x=1.23456), resolved=True)
    assert sim.get_graph_data(ball)["Horizontal velocity"] == 1.23
