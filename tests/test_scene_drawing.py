"""ScreenTransform and SceneDrawer: converting between metres and pixels, drawing a whole frame in one go, and the
velocity and force arrows and labels drawn from the engine's values in SI units.
"""
from itertools import combinations

import pygame
import pymunk
import pytest

import scene_drawing
from engine import ObjectDescription, Scene
from scene_drawing import SHORTEST_ARROW, SceneDrawer, ScreenTransform, rotate_with_rotation_matrix

SCREEN = pygame.Rect(0, 0, 1600, 900)
RED = (255, 0, 0, 255)


@pytest.fixture
def scene():
    return Scene(32, 18)


@pytest.fixture
def transform(scene):
    return ScreenTransform.for_scene(scene)


@pytest.fixture
def surface():
    return pygame.Surface(SCREEN.size)


def add(scene, kind="Ball", position=(8, 12), velocity=(0, 0), force=(0, 0), angle=0.0, mass=2.0,
        show_velocity=True, show_force=False, **size):
    """Add a ball or block with the given motion and arrows shown, through the scene's public interface."""
    if kind == "Ball":
        size.setdefault("radius", 0.5)
    else:
        size.setdefault("width", 1.0)
        size.setdefault("height", 1.0)
    number = sum(1 for obj in scene.objects if obj.kind == kind) + 1
    return scene.add_from(ObjectDescription(
        kind=kind, name=f"{kind} {number}", position=position, mass=mass, elasticity=0.5, friction=0.5,
        velocity=velocity, angle=angle, applied_force=force, show_velocity_vectors=show_velocity,
        show_force_vectors=show_force, **size))


# ---- ScreenTransform ------------------------------------------------------------------------------------------

def test_the_app_scene_is_1600_by_900_pixels(transform):
    assert transform.pixels_per_metre == 50
    assert transform.screen_height == 900


@pytest.mark.parametrize("world, screen", [
    ((0, 0), (0, 900)),  # the scene's bottom-left corner is at the bottom-left of the screen
    ((0, 18), (0, 0)),  # its top-left corner is the screen's origin
    ((32, 18), (1600, 0)),
    ((16, 5), (800, 650)),  # the middle of the ground's top
    ((4, 12), (200, 300)),
])
def test_world_to_screen_scales_and_flips_y(transform, world, screen):
    assert transform.world_to_screen(world) == pytest.approx(screen)


def test_higher_in_the_world_is_higher_on_screen(transform):
    _, lower = transform.world_to_screen((3, 6))
    _, higher = transform.world_to_screen((3, 7))
    assert higher == lower - 50


@pytest.mark.parametrize("point", [(0, 0), (4, 12), (31.99, 0.01), (12.345, 6.789), (-1, 20)])
def test_round_trip_from_the_world(transform, point):
    assert transform.screen_to_world(transform.world_to_screen(point)) == pytest.approx(point, abs=1e-12)


@pytest.mark.parametrize("pixel", [(0, 0), (1599, 899), (800, 650), (123, 456)])
def test_round_trip_from_the_screen(transform, pixel):
    assert transform.world_to_screen(transform.screen_to_world(pixel)) == pytest.approx(pixel, abs=1e-9)


@pytest.mark.parametrize("click, metres", [
    ((800, 650), (16, 5)),
    ((0, 900), (0, 0)),
    ((1600, 0), (32, 18)),
    ((123, 456), (2.46, 8.88)),
])
def test_mouse_position_in_metres(transform, click, metres):
    assert transform.screen_to_world(click) == pytest.approx(metres)


def test_a_click_on_an_object_finds_it(scene, transform):
    ball = add(scene, position=(7.3, 9.1), radius=0.2)
    click = tuple(round(value) for value in transform.world_to_screen(ball.position))  # a click is whole pixels
    found = scene.space.point_query_nearest(transform.screen_to_world(click), 0, pymunk.ShapeFilter())
    assert found is not None and found.shape is ball.shape


def test_lengths(transform):
    assert transform.length_to_screen(0.5) == 25
    assert transform.length_to_world(35) == pytest.approx(0.7)


def test_directions_and_angles_only_flip(transform):
    assert transform.direction_to_screen((3, 4)) == (3, -4)  # units unchanged: arrows have their own scale
    assert transform.direction_to_world((3, -4)) == (3, 4)
    assert transform.angle_to_screen(0.3) == -0.3


def test_another_scale_and_screen():
    transform = ScreenTransform(100, 600)
    assert transform.world_to_screen((1, 1)) == (100, 500)
    assert transform.screen_to_world((100, 500)) == (1, 1)


@pytest.mark.parametrize("bad", [0, -50, float("nan"), float("inf"), "50", True, None])
def test_pixels_per_metre_must_be_a_positive_number(bad):
    with pytest.raises(ValueError):
        ScreenTransform(bad, 900)


def test_pymunk_transform_does_the_same(transform):
    pymunk_transform = transform.pymunk_transform()
    for point in [(0, 0), (4, 12), (12.345, 6.789)]:
        assert tuple(pymunk_transform @ pymunk.Vec2d(*point)) == pytest.approx(transform.world_to_screen(point))


# ---- Drawing a frame ------------------------------------------------------------------------------------------

def busy_scene(scene):
    """Balls and blocks with every arrow shown, and two cannons, one aimed."""
    for i in range(4):
        add(scene, position=(4 + 6 * i, 12), velocity=(3, -2), force=(150, 100), show_force=True)
        add(scene, "Block", position=(4 + 6 * i, 8), velocity=(-1, 4), angle=0.5, show_force=True)
    scene.add_cannon(6)
    scene.aim(scene.add_cannon(24), 40)


def test_a_frame_draws_the_space_once(scene, transform, surface, monkeypatch):
    drawn = []
    real_debug_draw = pymunk.Space.debug_draw

    def counting_debug_draw(space, options):
        drawn.append(space)
        return real_debug_draw(space, options)

    monkeypatch.setattr(pymunk.Space, "debug_draw", counting_debug_draw)
    busy_scene(scene)  # 10 objects, counting the cannons' projectiles: the old code drew the space 14 times
    drawer = SceneDrawer(transform)

    drawer.draw(surface, scene)
    assert drawn == [scene.space]

    for _ in range(4):
        drawer.draw(surface, scene)
    assert len(drawn) == 5


def colours_across(surface, x, top, bottom):
    """The colour of each pixel down a column of the surface."""
    return [tuple(surface.get_at((x, y)))[:3] for y in range(top, bottom)]


@pytest.mark.parametrize("width, height, pixels", [(2, 1, 50), (0.1, 0.1, 5), (1, 0.1, 5)])
def test_a_block_is_drawn_the_size_it_is_with_its_outline_inside(scene, transform, surface, width, height, pixels):
    block = scene.add_block(position=(8, 12), width=width, height=height, mass=1, elasticity=0.5, friction=0.5)
    block.show_velocity_vectors = False
    surface.fill((255, 255, 255))
    SceneDrawer(transform).draw(surface, scene)
    x, y = (round(value) for value in transform.world_to_screen((8, 12)))
    column = colours_across(surface, x, y - 100, y + 100)
    drawn = [colour for colour in column if colour != (255, 255, 255)]
    assert len(drawn) == pytest.approx(pixels, abs=1)
    assert drawn[0] == drawn[-1] != drawn[len(drawn) // 2]     # an outline round a different colour


@pytest.mark.parametrize("angle", [0, 0.3, 1.2, 2.5])
@pytest.mark.parametrize("x", [8, 8.004, 8.013])
def test_the_outline_covers_the_edge_of_the_block_all_the_way_round(scene, transform, surface, x, angle):
    add(scene, kind="Block", position=(x, 12.007), angle=angle, show_velocity=False)
    background = (255, 255, 255)
    surface.fill(background)
    SceneDrawer(transform).draw(surface, scene)
    left, top = (round(value) - 60 for value in transform.world_to_screen((x, 12.007)))
    pixels = {(across, down): tuple(surface.get_at((across, down)))[:3]
              for across in range(left, left + 120) for down in range(top, top + 120)}
    fill = pixels[left + 60, top + 60]
    edge = {pixels.get((across + 1, down)) for (across, down), colour in pixels.items() if colour == background}
    edge |= {pixels.get((across - 1, down)) for (across, down), colour in pixels.items() if colour == background}
    assert fill not in edge


def test_the_ground_and_walls_have_no_outline(scene, transform, surface):
    surface.fill((255, 255, 255))
    SceneDrawer(transform).draw(surface, scene)
    assert len(set(colours_across(surface, 400, 660, 890))) == 1


def test_fonts_are_made_once_when_the_drawer_is_made(scene, transform, surface, monkeypatch):
    made = []
    real_sysfont, real_font = pygame.font.SysFont, pygame.font.Font

    def counting_sysfont(*args, **kwargs):
        made.append("SysFont")
        return real_sysfont(*args, **kwargs)

    def counting_font(*args, **kwargs):
        made.append("Font")
        return real_font(*args, **kwargs)

    monkeypatch.setattr(pygame.font, "SysFont", counting_sysfont)
    monkeypatch.setattr(pygame.font, "Font", counting_font)
    busy_scene(scene)

    drawer = SceneDrawer(transform)
    assert made.count("SysFont") == 1
    made_with_the_drawer = list(made)

    for _ in range(20):  # each frame draws dozens of labels
        drawer.draw(surface, scene)
    assert made == made_with_the_drawer


@pytest.fixture
def turned(monkeypatch):
    """The angles the cannon image is turned to, each time it is turned."""
    angles = []
    real_rotate = scene_drawing.rotate_with_rotation_matrix

    def counting_rotate(image, angle_degrees):
        angles.append(angle_degrees)
        return real_rotate(image, angle_degrees)

    monkeypatch.setattr(scene_drawing, "rotate_with_rotation_matrix", counting_rotate)
    return angles


def test_a_turned_cannon_image_is_kept_until_the_angle_changes(scene, transform, surface, turned):
    drawer = SceneDrawer(transform, cannon_image=pygame.Surface((40, 30), pygame.SRCALPHA))  # quick to turn
    cannon = scene.add_cannon(16)
    for _ in range(3):
        drawer.draw(surface, scene)
    assert turned == []  # level: the image is drawn as it is

    scene.aim(cannon, 45)
    for _ in range(5):
        drawer.draw(surface, scene)
    assert turned == [45]

    scene.aim(cannon, 60)
    for _ in range(5):
        drawer.draw(surface, scene)
    assert turned == [45, 60]

    scene.aim(scene.add_cannon(6), 60)
    drawer.draw(surface, scene)
    assert turned == [45, 60]  # cannons at the same angle share the turned image

    scene.aim(cannon, 45)
    drawer.draw(surface, scene)
    assert turned == [45, 60, 45]  # no cannon was at 45 degrees, so that image wasn't kept


def test_the_cannon_image_is_where_it_has_always_been(scene, transform):
    drawer = SceneDrawer(transform)
    cannon = scene.add_cannon(16)  # its centre at 800 pixels
    width, height = pygame.image.load(scene_drawing.CANNON_IMAGE_PATH).get_size()
    assert drawer.cannon_rect(scene, cannon) == pygame.Rect(800 - width // 2, 450, width, height)
    scene.aim(cannon, 45)
    assert drawer.cannon_rect(scene, cannon).topleft == (800 - width // 2, 450)  # turning doesn't move it


def test_the_rotation_matrix_turns_anticlockwise_about_the_centre():
    image = pygame.Surface((5, 5), pygame.SRCALPHA)
    image.set_at((4, 2), RED)  # 2 pixels right of the centre

    quarter_turn = rotate_with_rotation_matrix(image, 90)

    assert quarter_turn.get_size() == (5, 5)
    assert quarter_turn.get_at((2, 0)) == RED  # 2 pixels above the centre
    assert quarter_turn.get_at((4, 2)).a == 0


def test_turning_by_whole_turns_keeps_every_pixel():
    image = pygame.image.load(scene_drawing.CANNON_IMAGE_PATH)
    for angle in (0, 360, -720):
        assert pygame.image.tobytes(rotate_with_rotation_matrix(image, angle), "RGBA") == \
               pygame.image.tobytes(image, "RGBA")


def visible(image):
    """The image's pixels that aren't fully transparent, as a mask."""
    return pygame.mask.from_surface(image, 0)


def holes(image):
    """The sizes, in pixels, of the transparent areas that are enclosed by visible pixels."""
    clear = visible(image)
    clear.invert()
    inside = image.get_rect().inflate(-2, -2)
    return [area.count() for area in clear.connected_components()
            if all(inside.contains(rect) for rect in area.get_bounding_rects())]    # not open to the image's edge


TURNS = [1, 10, 30, 45, 60, 80, 135, 200, 330]


@pytest.mark.parametrize("angle", TURNS)
def test_the_turned_cannon_has_no_holes_in_it(angle):
    image = pygame.image.load(scene_drawing.CANNON_IMAGE_PATH)
    assert holes(image) == []
    assert holes(rotate_with_rotation_matrix(image, angle)) == []


@pytest.mark.parametrize("angle", TURNS)
def test_the_turned_cannon_is_as_big_as_the_level_one(angle):
    image = pygame.image.load(scene_drawing.CANNON_IMAGE_PATH)
    turned_image = rotate_with_rotation_matrix(image, angle)
    assert turned_image.get_size() == image.get_size()
    # not exactly: turned edges fall between pixels
    assert visible(turned_image).count() == pytest.approx(visible(image).count(), rel=0.01)


def test_a_turned_solid_shape_is_solid():
    image = pygame.Surface((101, 101), pygame.SRCALPHA)
    pygame.draw.circle(image, RED, (50, 50), 40)
    turned_image = rotate_with_rotation_matrix(image, 33)
    middle = [turned_image.get_at((x, y)) for x in range(25, 76) for y in range(25, 76)]  # well inside the circle
    assert all(colour == RED for colour in middle)


@pytest.mark.parametrize("angle, centre", [(30, (84.6, 30)), (120, (30, 15.4)), (-45, (78.3, 78.3))])
def test_a_shape_turns_anticlockwise_by_the_angle(angle, centre):
    image = pygame.Surface((101, 101), pygame.SRCALPHA)
    pygame.draw.circle(image, RED, (90, 50), 5)  # 40 pixels right of the centre
    x, y = visible(rotate_with_rotation_matrix(image, angle)).centroid()
    assert (x, y) == pytest.approx(centre, abs=2)


def test_see_through_pixels_stay_as_see_through():
    image = pygame.Surface((41, 41), pygame.SRCALPHA)
    image.fill((10, 20, 30, 90), (10, 10, 21, 21))
    turned_image = rotate_with_rotation_matrix(image, 20)
    assert turned_image.get_at((20, 20)) == (10, 20, 30, 90)
    assert turned_image.get_at((0, 0)) == (0, 0, 0, 0)


def test_turning_does_not_change_the_image_it_is_given():
    image = pygame.image.load(scene_drawing.CANNON_IMAGE_PATH)
    before = pygame.image.tobytes(image, "RGBA")
    rotate_with_rotation_matrix(image, 45)
    assert pygame.image.tobytes(image, "RGBA") == before


# ---- Arrows and labels ----------------------------------------------------------------------------------------

class RecordingSurface(pygame.Surface):
    """A drawing surface that remembers the rectangle of everything blitted onto it: the labels."""

    def __init__(self, size):
        super().__init__(size)
        self.blitted = []

    def blit(self, source, dest, *args, **kwargs):
        topleft = dest.topleft if isinstance(dest, pygame.Rect) else dest
        self.blitted.append(pygame.Rect(topleft, source.get_size()))
        return super().blit(source, dest, *args, **kwargs)


@pytest.fixture
def drawn(monkeypatch):
    """What draw_vectors draws: each arrow line as (colour, start, end), each arrowhead as (colour, corners),
    and the text of each label."""
    record = {"lines": [], "arrowheads": [], "labels": []}
    real_line, real_polygon, real_sysfont = pygame.draw.line, pygame.draw.polygon, pygame.font.SysFont

    def record_line(surface, colour, start, end, width=1):
        record["lines"].append((colour, tuple(start), tuple(end)))
        return real_line(surface, colour, start, end, width)

    def record_polygon(surface, colour, points, *args, **kwargs):
        record["arrowheads"].append((colour, list(points)))
        return real_polygon(surface, colour, points, *args, **kwargs)

    class RecordingFont:
        def __init__(self, font):
            self._font = font

        def size(self, text):
            return self._font.size(text)

        def render(self, text, antialias, colour):
            record["labels"].append(text)
            return self._font.render(text, antialias, colour)

    monkeypatch.setattr(pygame.draw, "line", record_line)
    monkeypatch.setattr(pygame.draw, "polygon", record_polygon)
    monkeypatch.setattr(pygame.font, "SysFont", lambda *args, **kwargs: RecordingFont(real_sysfont(*args, **kwargs)))
    return record


def arrow_lengths(drawn, colour):
    return sorted(round(abs(end[0] - start[0]) + abs(end[1] - start[1]), 1)
                  for c, start, end in drawn["lines"] if c == colour)


def draw_vectors(scene, transform, surface=None):
    surface = surface or pygame.Surface(SCREEN.size)
    SceneDrawer(transform).draw_vectors(surface, scene)
    return surface


def test_small_weight_is_drawn_long_enough_to_see(scene, transform, drawn):
    add(scene, mass=2.0, show_velocity=False, show_force=True)  # weight 19.6 N: 2 pixels at the force scale
    draw_vectors(scene, transform)
    assert arrow_lengths(drawn, "grey") == [0, SHORTEST_ARROW]  # no horizontal part; the vertical at the minimum
    assert drawn["labels"] == ["19.60 N"]


def test_large_weight_stays_in_proportion(scene, transform, drawn):
    add(scene, mass=100.0, show_velocity=False, show_force=True)  # weight 980 N: 98 pixels
    draw_vectors(scene, transform)
    assert arrow_lengths(drawn, "grey") == [0, pytest.approx(98, abs=0.5)]


@pytest.mark.parametrize("speed, expected", [(0.2, SHORTEST_ARROW), (1, SHORTEST_ARROW), (5, 50)])
def test_velocity_arrows_have_the_same_minimum(scene, transform, drawn, speed, expected):
    add(scene, velocity=(speed, 0))
    draw_vectors(scene, transform)
    assert arrow_lengths(drawn, "blue") == [0, pytest.approx(expected, abs=0.5)]


def test_small_applied_force_is_drawn_long_enough_to_see(scene, transform, drawn):
    add(scene, force=(-10, 0), show_velocity=False, show_force=True)  # 10 N left: 1 pixel
    draw_vectors(scene, transform)
    assert arrow_lengths(drawn, "red") == [0, SHORTEST_ARROW]


def test_arrows_point_the_way_the_vector_does(scene, transform, drawn):
    ball = add(scene, velocity=(3, 4), force=(-150, -100), show_force=True)  # moving up and right, pushed down-left
    draw_vectors(scene, transform)
    centre_x, centre_y = transform.world_to_screen(ball.position)
    blue = [end for colour, _, end in drawn["lines"] if colour == "blue"]
    red = [end for colour, _, end in drawn["lines"] if colour == "red"]
    assert blue == [(centre_x + 30, centre_y), (centre_x, centre_y - 40)]  # up the screen is up
    assert red == [(centre_x - SHORTEST_ARROW, centre_y), (centre_x, centre_y + SHORTEST_ARROW)]


def test_components_too_small_to_show_get_no_arrowhead_or_label(scene, transform, drawn):
    add(scene, velocity=(3, 0.00005))
    draw_vectors(scene, transform)
    assert len(drawn["arrowheads"]) == 1
    assert drawn["labels"] == ["3.00 m/s"]


def test_an_object_at_rest_has_no_velocity_arrowheads_or_labels(scene, transform, drawn):
    add(scene)
    draw_vectors(scene, transform)
    assert drawn["arrowheads"] == []
    assert drawn["labels"] == []


def test_labels_give_sizes_to_two_decimal_places(scene, transform, drawn):
    add(scene, velocity=(-3, 4.256), force=(150, -100.004), show_force=True)
    draw_vectors(scene, transform)
    assert drawn["labels"] == ["3.00 m/s", "4.26 m/s", "150.00 N", "100.00 N", "19.60 N"]


@pytest.mark.parametrize("gravity, weight", [(1.6, "8.00 N"), (9.8, "49.00 N"), (23.1, "115.50 N")])
def test_the_weight_uses_the_scenes_gravity(scene, transform, drawn, gravity, weight):
    scene.gravity = gravity
    add(scene, mass=5, show_velocity=False, show_force=True)
    draw_vectors(scene, transform)
    assert drawn["labels"] == [weight]


SETTINGS = {
    "nothing": ((False, False), set()),
    "velocity only": ((True, False), {"blue"}),
    "force only": ((False, True), {"red", "grey"}),
    "velocity and force": ((True, True), {"blue", "red", "grey"}),
}


@pytest.mark.parametrize("shown, colours", SETTINGS.values(), ids=SETTINGS.keys())
def test_only_the_arrows_switched_on_are_drawn(scene, transform, drawn, shown, colours):
    add(scene, velocity=(3, 4), force=(150, 100), show_velocity=shown[0], show_force=shown[1])
    draw_vectors(scene, transform)
    assert {colour for colour, _, _ in drawn["lines"]} == colours


OBJECTS = {
    "ball moving right and up": dict(velocity=(3, 4)),
    "ball moving left and down": dict(velocity=(-3, -4)),
    "fast ball": dict(position=(10, 12), velocity=(20, -15)),
    "tiny ball": dict(radius=0.1, velocity=(2, 1)),
    "large ball": dict(radius=1.5, velocity=(-4, 3)),
    "rotated block": dict(kind="Block", velocity=(-2, 3), angle=0.6),
    "wide flat block": dict(kind="Block", width=3.0, height=0.3, velocity=(-1.5, 6)),
    "ball at the top-left corner": dict(position=(0.6, 17.4), velocity=(-5, 5)),
}

FORCES = {
    "velocity only": None,
    "weight only": (0, 0),
    "force up and right": (150, 100),
    "force down and left": (-150, -300),
}


def labels_and_arrows(scene, transform, drawn, **obj):
    """Draw one object's vectors, returning the object and the rectangles of its labels and of its arrows."""
    force = obj.pop("force", None)
    shown = dict(show_force=force is not None, force=force or (0, 0))
    ball = add(scene, **obj, **shown)
    surface = draw_vectors(scene, transform, RecordingSurface(SCREEN.size))
    arrows = []
    for _, (x1, y1), (x2, y2) in drawn["lines"]:
        arrows.append(pygame.Rect(round(min(x1, x2)) - 2, round(min(y1, y2)) - 2,
                                  round(abs(x2 - x1)) + 5, round(abs(y2 - y1)) + 5))
    for _, points in drawn["arrowheads"]:
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        arrows.append(pygame.Rect(round(min(xs)), round(min(ys)), round(max(xs) - min(xs)), round(max(ys) - min(ys))))
    return ball, surface.blitted, arrows


@pytest.mark.parametrize("force", FORCES.values(), ids=FORCES.keys())
@pytest.mark.parametrize("obj", OBJECTS.values(), ids=OBJECTS.keys())
def test_labels_clear_of_each_other_the_object_and_the_arrows(scene, transform, drawn, obj, force):
    ball, labels, arrows = labels_and_arrows(scene, transform, drawn, force=force, **obj)

    bb = ball.shape.cache_bb()  # in metres, y up
    left, top = transform.world_to_screen((bb.left, bb.top))
    right, bottom = transform.world_to_screen((bb.right, bb.bottom))
    object_rect = pygame.Rect(left, top, right - left, bottom - top)

    assert labels, "no labels drawn"
    for first, second in combinations(labels, 2):
        assert not first.colliderect(second), f"labels overlap: {first} and {second}"
    for label in labels:
        assert SCREEN.contains(label), f"label {label} is off the screen"
        assert not label.colliderect(object_rect), f"label {label} covers the object {object_rect}"
        for arrow in arrows:
            assert not label.colliderect(arrow), f"label {label} covers an arrow {arrow}"
