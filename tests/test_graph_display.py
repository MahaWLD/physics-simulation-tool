"""What the graph shows: the last 5 seconds of one measurement, scaled to fit, for the object and measurement chosen last."""
import pygame
import pytest

from helpers import ball_data, run_frames as draw_frames

SIZE = 400, 200     # what the graph is drawn at in these tests, in pixels
LINE = bytes((0, 0, 255))


@pytest.fixture(autouse=True)
def low_frame_rate(sim):
    sim.change_fps(10)      # the samples are the same at any frame rate, and this draws the fewest frames


def run(page, sim, seconds):
    """Run the simulator for this long."""
    sim.resume = True
    draw_frames(page, round(seconds * sim.FPS))
    sim.resume = False
    draw_frames(page, 1)


def plot(page, name, variable):
    """Choose what to plot, opening the graph if it isn't open."""
    if page.graph_panel.isHidden():
        page.graph_button.click()
    page.graph_panel.refresh()
    page.graph_panel.object_selected_combobox.setCurrentText(name)
    page.graph_panel.variable_combobox.setCurrentText(variable)


def line(page):
    """The pixels of the graph's line, as (x, y) from the graph's top left corner."""
    colours = pygame.image.tostring(page.graph_panel.graph.surface_of(SIZE), "RGB")     # 3 bytes a pixel, a row at a time
    return [(i % SIZE[0], i // SIZE[0]) for i in range(len(colours) // 3) if colours[3 * i:3 * i + 3] == LINE]


def width(pixels):
    return max(x for x, _ in pixels) - min(x for x, _ in pixels)


def height(pixels):
    return max(y for _, y in pixels) - min(y for _, y in pixels)


def add_ball(sim, **overrides):
    return sim.add_object(ball_data(**{"position": (400, 300), "elasticity": 0.5, **overrides}), resolved=True)


@pytest.mark.parametrize("variable, velocity", [("Vertical velocity", (0, 5)), ("Horizontal velocity", (-3, 0)),
                                                ("Height", (0, 0)), ("Kinetic energy", (0, 0))])
def test_the_scale_fits_the_line(page, sim, variable, velocity):
    ball = add_ball(sim, initial_velocity_x=velocity[0], initial_velocity_y=velocity[1])
    plot(page, ball.name, variable)
    run(page, sim, 1)
    pixels = line(page)
    if variable == "Horizontal velocity":   # steady at -3 m/s: a level line, well below zero
        assert height(pixels) <= 3 and min(y for _, y in pixels) > 80
    else:
        assert height(pixels) > 75  # of the 200 pixels, which also hold the title and the times


@pytest.mark.parametrize("low, high, marks", [
    (0, 0.1, [0, 0.05, 0.1]), (0, 1, [0, 0.5, 1]), (0, 6.5, [0, 2, 4, 6, 8]), (-3, 0, [-3, -2, -1, 0]),
    (-9.8, 5, [-10, -5, 0, 5]), (0, 127.4, [0, 50, 100, 150]), (0, 12.5e6, [0, 5e6, 10e6, 15e6])])
def test_the_scale_is_marked_with_round_numbers(low, high, marks):
    from SimulationTabs.graph import scale_marks

    assert scale_marks(low, high) == pytest.approx(marks)


@pytest.mark.parametrize("value, gap, text", [(0.05, 0.05, "0.05"), (0, 0.5, "0.0"), (4, 2, "4"), (-10, 5, "-10"),
                                              (1500, 500, "1,500"), (15e6, 5e6, "1.5e+07")])
def test_marks_have_the_decimal_places_they_need(value, gap, text):
    from SimulationTabs.graph import mark_text

    assert mark_text(value, gap) == text


def test_a_large_negative_value_stays_on_the_graph(page, sim):
    ball = add_ball(sim, radius=0.1, position=(800, 60))
    sim.edit_gravitational_acceleration(100)
    sim.apply_force_to_object(ball, {"force_x": 0, "force_y": -1000}, resolved=True)
    plot(page, ball.name, "Vertical velocity")
    run(page, sim, 0.1)     # falling at 60 m/s by the end
    falling = line(page)
    assert height(falling) > 60
    assert max(y for _, y in falling) < SIZE[1] - 15     # not run off the bottom, over the times


def test_it_shows_the_last_5_seconds(page, sim):
    sim.edit_gravitational_acceleration(0)
    ball = add_ball(sim, initial_velocity_x=1)
    plot(page, ball.name, "Horizontal velocity")
    run(page, sim, 1)
    after_1 = width(line(page))
    run(page, sim, 1)
    after_2 = width(line(page))
    run(page, sim, 3)
    after_5 = width(line(page))
    # samples start at 0 and are 0.02 s apart, so the last one in the first second is at 0.98 s
    assert after_2 == pytest.approx(after_1 * 1.98 / 0.98, abs=3)
    assert after_5 == pytest.approx(after_1 * 4.98 / 0.98, abs=6)
    run(page, sim, 1)
    assert width(line(page)) == pytest.approx(after_5, abs=3)    # it scrolls from then on


@pytest.mark.parametrize("change", ["object", "variable"])
def test_choosing_something_else_starts_a_new_line(page, sim, change):
    first, second = add_ball(sim), add_ball(sim, position=(700, 300))
    plot(page, first.name, "Height")
    run(page, sim, 0.5)
    assert line(page)

    plot(page, *(second.name, "Height") if change == "object" else (first.name, "Velocity"))
    draw_frames(page, 1)
    assert not line(page)
    run(page, sim, 0.5)
    assert line(page)


def test_plotting_the_same_thing_again_keeps_the_line(page, sim):
    ball = add_ball(sim)
    plot(page, ball.name, "Height")
    run(page, sim, 0.5)
    before = line(page)
    plot(page, ball.name, "Height")
    draw_frames(page, 1)
    assert line(page) == before


def test_restarting_clears_the_line(page, sim):
    ball = add_ball(sim)
    plot(page, ball.name, "Height")
    sim.save_restart_point()    # as pressing play does
    run(page, sim, 0.5)
    assert line(page)
    page.restart_button.click()
    draw_frames(page, 1)
    assert not line(page)


def test_there_is_a_gap_while_the_object_is_out_of_the_scene(page, sim):
    sim.edit_gravitational_acceleration(0)
    ball = add_ball(sim, initial_velocity_x=1)
    plot(page, ball.name, "Horizontal velocity")
    run(page, sim, 1)
    sim.delete_object(ball)
    run(page, sim, 1)
    sim.undo_action()
    run(page, sim, 1)
    columns = sorted({x for x, _ in line(page)})
    gaps = [b - a for a, b in zip(columns, columns[1:]) if b - a > 1]
    assert len(gaps) == 1 and gaps[0] > 40     # about a third of the line's width


def test_the_graph_looks_the_same_on_a_screen_that_is_scaled_up(page, sim):
    ball = add_ball(sim)
    plot(page, ball.name, "Height")
    run(page, sim, 1)
    normal = line(page)
    size = SIZE[0] * 2, SIZE[1] * 2
    colours = pygame.image.tostring(page.graph_panel.graph.surface_of(size, scale=2), "RGB")
    doubled = [(i % size[0], i // size[0]) for i in range(len(colours) // 3) if colours[3 * i:3 * i + 3] == LINE]
    for measure in (width, height):
        assert measure(doubled) == pytest.approx(2 * measure(normal), abs=8)
    assert len(doubled) == pytest.approx(4 * len(normal), rel=0.15)     # twice as long and twice as thick
