"""Drawing an engine Scene onto a pygame surface.

The engine works in metres, with x to the right, y up and the origin at the scene's bottom-left corner. The screen
works in pixels, with x to the right, y down and the origin at the top-left corner. ScreenTransform is the one place
that converts between the two: everything here draws through it, and code that reads the mouse should use it too.

SceneDrawer draws a whole frame in one call, and draws the physics space once in it:

    drawer = SceneDrawer(ScreenTransform.for_scene(scene))     # once: loads the label font and the cannon image
    drawer.draw(surface, scene)                                 # every frame
    x, y = drawer.transform.screen_to_world(event.pos)          # where a click was, in metres

It draws what the simulator has always drawn, and it looks the same: pymunk's own drawing of the boundaries and
objects, an outline inside each block's edges, the cannon image (without the gaps it used to have when turned), and each object's velocity and force arrows
with their labels.
"""
import math
import os
from array import array

import pygame
import pymunk
import pymunk.pygame_util

from engine import Block, Cannon

# The app's scale: 50 pixels to the metre, so its 32 m by 18 m scene fills a 1600 by 900 pixel window.
PIXELS_PER_METRE = 50

CANNON_IMAGE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Images", "Simulator", "Models",
                                 "Cannon.png")
# The cannon image is drawn at its own size, centred on the cannon's x, with its top edge this many pixels above the
# ground's top surface, where it has always been. The image is turned about its centre, which is where the cannon
# pivots, and has empty space around the cannon so that the barrel stays inside it when turned.
CANNON_TOP_ABOVE_GROUND = 200

# How each kind of vector is drawn: arrow length in pixels per unit, arrow colour, label text colour, units.
VECTOR_STYLES = {
    "velocity": (10, "blue", (0, 0, 139), "m/s"),
    "force": (0.1, "red", (150, 0, 0), "N"),
    "weight": (0.1, "grey", (60, 60, 60), "N"),
}
# The kinds drawn by each of an object's two settings: show_velocity_vectors, and show_force_vectors, which shows the
# applied force and the weight.
_KINDS_SHOWN_BY = {"velocity": ("velocity",), "force": ("force", "weight")}
# An object does not appear to be moving or have a force exerted upon it at a velocity or force smaller than this,
# so a smaller component gets no arrowhead and no label.
SMALLEST_SHOWN_COMPONENT = 0.0001
# A component that is shown is never drawn shorter than this, in pixels, so its direction can always be seen (a 2 kg
# ball's weight would otherwise be 2 pixels long); its label still gives the real value.
SHORTEST_ARROW = 20
ARROWHEAD_SIZE = 10
ARROW_WIDTH = 5
ARROW_HALF_WIDTH = 3  # rounded up from half of ARROW_WIDTH, so the space kept clear covers the whole line
# Name and size, for pygame.font.SysFont: the name the simulator has always asked for. No font of that name is usually
# installed (Calibri is a different name), so pygame uses its default font.
LABEL_FONT = ("Calibre", 28)
LABEL_PADDING = (5, 2)  # space around the text inside a label's background, in pixels
LABEL_GAP = 4  # space between a label and the arrow tip, the object or another label, in pixels
LABEL_BACKGROUND = (255, 255, 255, 215)  # white and slightly see-through, so labels read well on the grid
LABEL_CORNER_RADIUS = 6

BLOCK_OUTLINE_WIDTH = 2     # pixels

# pymunk marks each point where two shapes touch with a short line along the collision normal, reaching this many
# pixels past the contact on each side.
CONTACT_MARK_REACH = 2


class ScreenTransform:
    """Converts between world coordinates and screen coordinates.

    World coordinates are in metres, with x to the right, y up and the origin at the scene's bottom-left corner, as
    the engine uses them. Screen coordinates are in pixels, with x to the right, y down and the origin at the
    surface's top-left corner, as pygame and the mouse use them. The scene's bottom-left corner is the screen's
    bottom-left corner, so flipping y uses the screen's height.

    Points and lengths are scaled. Directions, such as a velocity or a force drawn as an arrow, only have y flipped:
    arrows have scales of their own."""

    def __init__(self, pixels_per_metre, screen_height):
        """pixels_per_metre: how many pixels one metre covers. screen_height: the height in pixels of the surface the
        scene is drawn on, whose bottom edge is the scene's bottom edge."""
        self._pixels_per_metre = _finite(pixels_per_metre, "pixels_per_metre")
        if self._pixels_per_metre <= 0:
            raise ValueError(f"pixels_per_metre must be more than 0, not {pixels_per_metre!r}")
        self._screen_height = _finite(screen_height, "screen_height")

    @classmethod
    def for_scene(cls, scene, pixels_per_metre=PIXELS_PER_METRE):
        """The transform that draws the whole height of the scene at pixels_per_metre, on a surface exactly that
        tall: the app's 18 m tall scene at 50 pixels to the metre is 900 pixels tall."""
        return cls(pixels_per_metre, scene.height * pixels_per_metre)

    @property
    def pixels_per_metre(self):
        return self._pixels_per_metre

    @property
    def screen_height(self):
        """In pixels."""
        return self._screen_height

    def world_to_screen(self, point):
        """A point (x, y) in metres, as (x, y) in pixels. Not rounded: round to draw on a single pixel."""
        x, y = point
        return x * self._pixels_per_metre, self._screen_height - y * self._pixels_per_metre

    def screen_to_world(self, point):
        """A point (x, y) in pixels, such as a click's event.pos or pygame.mouse.get_pos(), as (x, y) in metres."""
        x, y = point
        return x / self._pixels_per_metre, (self._screen_height - y) / self._pixels_per_metre

    def length_to_screen(self, metres):
        """A length or distance in metres, such as a radius, in pixels."""
        return metres * self._pixels_per_metre

    def length_to_world(self, pixels):
        """A length or distance in pixels, in metres."""
        return pixels / self._pixels_per_metre

    @staticmethod
    def direction_to_screen(vector):
        """A vector (x, y) with y up, such as a velocity in m/s or a force in N, in screen directions (y down), in
        the same units."""
        x, y = vector
        return x, -y

    @staticmethod
    def direction_to_world(vector):
        """A vector (x, y) in screen directions (y down), with y up, in the same units."""
        x, y = vector
        return x, -y

    @staticmethod
    def angle_to_screen(radians):
        """An angle in radians, anticlockwise positive in the world, as the angle of the same turn on screen, where
        y points down, so the same turn is a negative angle."""
        return -radians

    def pymunk_transform(self):
        """This conversion, from world to screen, as a pymunk.Transform, for pymunk's debug drawing: it maps (x, y)
        to (a x + c y + tx, b x + d y + ty)."""
        scale = self._pixels_per_metre
        return pymunk.Transform(a=scale, b=0, c=0, d=-scale, tx=0, ty=self._screen_height)

    def __repr__(self):
        return f"ScreenTransform(pixels_per_metre={self._pixels_per_metre!r}, screen_height={self._screen_height!r})"


def _finite(value, name):
    if isinstance(value, (bool, str, bytes)):
        raise ValueError(f"{name} must be a number, not {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, not {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number, not {value!r}")
    return number


def _places_between(low, high, start, step, count):
    """Which of the places 0 to count - 1 have low <= start + place * step < high, as (first, one past the last).
    Everything is a whole number, so it is exact."""
    if step < 0:  # the same question with every sign changed
        low, high, start, step = 1 - high, 1 - low, -start, -step
    if step == 0:
        return (0, count) if low <= start < high else (0, 0)
    return max(0, -((start - low) // step)), min(count, -((start - high) // step))  # -(a // b) rounds -a / b up


def rotate_with_rotation_matrix(image, angle_degrees):
    """Return a copy of image turned angle_degrees anticlockwise about its centre, the same size as image.

    A 2 by 2 rotation matrix turns a position (x, y), measured from the centre (the pivot), by an angle t:

        [x']   [cos t  -sin t] [x]
        [y'] = [sin t   cos t] [y]

    On screen y points down, so turning anticlockwise as seen on screen is a turn of t = -angle in pixel coordinates.

    Sending each pixel of the image to its new place would leave gaps, because after rounding to whole pixels some
    places are sent two pixels and others none. So it works backwards: for each place (x', y') in the turned image,
    the inverse matrix finds the position it came from, and the nearest pixel there is copied. The inverse of a
    rotation matrix is its transpose, with the rows and columns swapped:

        [x]   [ cos t  sin t] [x']
        [y] = [-sin t  cos t] [y']

    So the only transparent places are those where the image was transparent, or that came from outside it. The cannon
    image takes about 5 thousandths of a second, and SceneDrawer keeps the result until the cannon's angle changes."""
    width, height = image.get_size()
    # image will rotate about the centre
    pivot_x, pivot_y = image.get_rect().center

    # rotate anti-clockwise from the horizontal positive
    angle_rad = math.radians(-angle_degrees)
    sin_theta = math.sin(angle_rad)
    cos_theta = math.cos(angle_rad)

    rotation_matrix = [
        [cos_theta, -sin_theta],
        [sin_theta, cos_theta]
    ]
    inverse_matrix = [list(column) for column in zip(*rotation_matrix)]  # its transpose

    # The matrix is applied to every pixel, so what follows is written for speed. Positions are kept as whole numbers
    # of 65536ths of a pixel, so that >> 16 gives the pixel a position is in. One place to the right in the turned
    # image always moves the position it came from by the same step: the inverse matrix's first column.
    (step_x, down_x), (step_y, down_y) = [[round(value * 65536) for value in row] for row in inverse_matrix]

    # nothing outside the visible part of the image needs copying
    visible = image.get_bounding_rect()
    left, right, top, bottom = (edge << 16 for edge in (visible.left, visible.right, visible.top, visible.bottom))

    pixels = memoryview(pygame.image.tobytes(image, "RGBA")).cast("I")  # one 4-byte number for each pixel, row by row
    rotated_pixels = memoryview(bytearray(4 * width * height)).cast("I")  # all transparent to start with

    for rotated_y in range(height):
        # the position that the first place in this row came from, plus half a pixel to round to the nearest
        x = (pivot_x << 16) - pivot_x * step_x + (rotated_y - pivot_y) * down_x + 32768
        y = (pivot_y << 16) - pivot_x * step_y + (rotated_y - pivot_y) * down_y + 32768

        # the places in this row that came from the visible part of the image, both across and down
        first_across, end_across = _places_between(left, right, x, step_x, width)
        first_down, end_down = _places_between(top, bottom, y, step_y, width)
        first, end = max(first_across, first_down), min(end_across, end_down)
        if first < end:
            row = rotated_y * width
            rotated_pixels[row + first:row + end] = array("I", [
                pixels[((y + rotated_x * step_y) >> 16) * width + ((x + rotated_x * step_x) >> 16)]
                for rotated_x in range(first, end)])

    return pygame.image.frombytes(rotated_pixels.tobytes(), (width, height), "RGBA")


class _ScreenDrawOptions(pymunk.pygame_util.DrawOptions):
    """pymunk's pygame drawing of a space in metres, drawn in pixels through a ScreenTransform.

    pymunk moves and scales each shape with the transform before drawing it. What the y flip changes besides is put
    right here: a circle's angle. The marks at contact points and the blocks' outlines are drawn by SceneDrawer."""

    def __init__(self, transform):
        super().__init__(None)  # the surface is set before each frame is drawn
        self._screen_transform = transform
        self.transform = transform.pymunk_transform()
        self.flags = self.DRAW_SHAPES | self.DRAW_CONSTRAINTS  # not DRAW_COLLISION_POINTS: drawn separately

    def draw_circle(self, pos, angle, radius, outline_color, fill_color):
        # pymunk passes a circle's angle on as it is in the world, anticlockwise positive, so the line showing how
        # far a ball has turned would turn the wrong way on screen
        super().draw_circle(pos, self._screen_transform.angle_to_screen(angle), radius, outline_color, fill_color)


class SceneDrawer:
    """Draws an engine Scene onto a pygame surface: the boundaries and objects, the cannons, and each object's
    velocity and force arrows with their labels, where its show_velocity_vectors or show_force_vectors is on.

    Make one when the simulator opens, and call draw(surface, scene) once a frame. The label font and the cannon
    image are loaded when it is made, and a turned cannon image is kept until the cannon's angle changes."""

    def __init__(self, transform, cannon_image=None):
        """transform: the ScreenTransform to draw through. cannon_image: a pygame surface to draw cannons with;
        by default the app's cannon image is loaded."""
        self._transform = transform
        pygame.font.init()  # does nothing if pygame is already initialised
        self._font = pygame.font.SysFont(*LABEL_FONT)
        self._cannon_image = cannon_image if cannon_image is not None else pygame.image.load(CANNON_IMAGE_PATH)
        self._turned_cannon_images = {}  # angle in degrees -> the cannon image turned to it, for the angles in use
        self._draw_options = _ScreenDrawOptions(transform)
        self.arrow_edge = None  # a colour for a thin edge around the arrows, to show them up on a dark background

    @property
    def transform(self):
        """The ScreenTransform this draws through. Use it to convert mouse positions to metres."""
        return self._transform

    # ---- The frame ---------------------------------------------------------------------------------------------

    def draw(self, surface, scene):
        """Draw a whole frame of the scene onto surface: draw_scene, then draw_vectors."""
        self.draw_scene(surface, scene)
        self.draw_vectors(surface, scene)

    def draw_scene(self, surface, scene):
        """Draw the boundaries and objects, as pymunk draws them, then the cannons. The space is drawn once."""
        self._draw_options.surface = surface
        scene.space.debug_draw(self._draw_options)
        self._draw_block_outlines(surface, scene)
        self._draw_contact_marks(scene)

        cannons = [model for model in scene.models if isinstance(model, Cannon)]
        for cannon in cannons:
            surface.blit(self._cannon_image_at(cannon.angle_degrees), self.cannon_rect(scene, cannon))
        self._forget_cannon_images_except(cannon.angle_degrees for cannon in cannons)

    def draw_vectors(self, surface, scene):
        """Draw each object's velocity and force arrows and their labels, where they are switched on. The weight
        drawn with the forces uses the scene's gravity."""
        for obj in scene.objects:
            self._draw_object_vectors(surface, obj, scene.gravity)

    # ---- Block outlines ----------------------------------------------------------------------------------------

    def _draw_block_outlines(self, surface, scene):
        """Draw an outline just inside the edges of each block, so that blocks touching each other can be told apart
        and each is drawn the size it is. It is thinner on a small block, to leave some of its middle showing."""
        colour = self._draw_options.shape_outline_color.as_int()
        for block in scene.objects:
            if not isinstance(block, Block):
                continue
            thickness = min(BLOCK_OUTLINE_WIDTH / self._transform.length_to_screen(1), block.width / 4, block.height / 4)
            outer, inner = (self._corners_on_screen(block, inset) for inset in (0, thickness))
            for side in range(4):
                end = (side + 1) % 4
                pygame.draw.polygon(surface, colour, (outer[side], outer[end], inner[end], inner[side]))

    def _corners_on_screen(self, block, inset):
        """The corners of the block in order, each moved in by inset metres from both of its sides. They are whole
        pixels, rounded as pymunk rounds the corners of the block it draws, so that the two line up."""
        x, y = block.width / 2 - inset, block.height / 2 - inset
        corners = [self._transform.world_to_screen(block.body.local_to_world(corner))
                   for corner in ((-x, -y), (x, -y), (x, y), (-x, y))]
        return [(round(across), round(down)) for across, down in corners]

    # ---- Contact marks -----------------------------------------------------------------------------------------

    def _draw_contact_marks(self, scene):
        """Mark each point where two shapes touched in the last step, as pymunk does: a short line through the
        contact point on each shape, along the collision normal, reaching CONTACT_MARK_REACH pixels past them.

        pymunk measures that reach in world units, which were pixels when the simulation ran in pixels; in metres
        it would reach 2 m, so the marks are drawn here instead. Every contact involves a movable object, so the
        arbiters (pymunk's record of a pair of shapes touching) are found through the objects' bodies."""
        options = self._draw_options
        transform = self._transform
        marks = {}  # the pair of shapes touching -> the lines marking their contact points, in pixels

        def note_contacts(arbiter):
            pair = frozenset(id(shape) for shape in arbiter.shapes)
            if pair in marks:  # two movable objects touching: seen from the first already
                return
            contacts = arbiter.contact_point_set
            normal = pymunk.Vec2d(*transform.direction_to_screen(contacts.normal))
            marks[pair] = [(pymunk.Vec2d(*transform.world_to_screen(point.point_a)) - normal * CONTACT_MARK_REACH,
                            pymunk.Vec2d(*transform.world_to_screen(point.point_b)) + normal * CONTACT_MARK_REACH)
                           for point in contacts.points]

        for obj in scene.objects:
            obj.body.each_arbiter(note_contacts)
        for lines in marks.values():
            for start, end in lines:
                options.draw_segment(start, end, options.collision_point_color)

    # ---- Cannons -----------------------------------------------------------------------------------------------

    def cannon_rect(self, scene, cannon):
        """The rectangle on screen, in pixels, that the cannon's image is drawn in: centred on the cannon's x, with
        its top CANNON_TOP_ABOVE_GROUND pixels above the ground. Turning the cannon doesn't change it."""
        width, height = self._cannon_image.get_size()
        centre_x, ground_y = self._transform.world_to_screen((cannon.x, scene.ground_top))
        return pygame.Rect(round(centre_x) - width // 2, round(ground_y) - CANNON_TOP_ABOVE_GROUND, width, height)

    def _cannon_image_at(self, angle_degrees):
        """The cannon image turned to angle_degrees, made the first time that angle is drawn."""
        if angle_degrees % 360 == 0:
            return self._cannon_image  # turning it by whole turns gives the same pixels
        image = self._turned_cannon_images.get(angle_degrees)
        if image is None:
            image = rotate_with_rotation_matrix(self._cannon_image, angle_degrees)
            self._turned_cannon_images[angle_degrees] = image
        return image

    def _forget_cannon_images_except(self, angles_in_use):
        keep = set(angles_in_use)
        for angle in list(self._turned_cannon_images):
            if angle not in keep:
                del self._turned_cannon_images[angle]

    # ---- Velocity and force arrows -----------------------------------------------------------------------------

    def _draw_object_vectors(self, surface, obj, gravity):
        """Draw obj's velocity arrows and labels if show_velocity_vectors is on, then its force arrows and labels
        (the applied force and the weight) if show_force_vectors is on. Labels are placed for every vector shown
        on obj together, so velocity and force labels never overlap."""
        settings = (("velocity", obj.show_velocity_vectors), ("force", obj.show_force_vectors))
        if not any(shown for _, shown in settings):
            return
        vectors = self._shown_vectors(obj, gravity)
        centre = self._transform.world_to_screen(obj.position)
        labels = self._place_vector_labels(surface.get_rect(), obj, centre, vectors)

        for setting, shown in settings:
            if not shown:
                continue
            kinds = _KINDS_SHOWN_BY[setting]
            for kind, vector in vectors:
                if kind in kinds:
                    self._draw_arrows(surface, kind, centre, vector)
            for kind, text, rect in labels:
                if kind in kinds:
                    self._draw_vector_label(surface, kind, text, rect)

    def _shown_vectors(self, obj, gravity):
        """Each vector shown on obj as (kind, (x, y)) in screen directions (y down), in the order their labels are
        placed: the velocity in m/s, then the applied force and the weight in N."""
        to_screen = self._transform.direction_to_screen
        vectors = []
        if obj.show_velocity_vectors:
            vectors.append(("velocity", to_screen(obj.velocity)))
        if obj.show_force_vectors:
            # any forces that have been applied on the object, then the weight force acting on it
            vectors.append(("force", to_screen(obj.applied_force)))
            vectors.append(("weight", to_screen((0.0, -obj.mass * gravity))))  # W = mg, downwards
        return vectors

    def _draw_arrows(self, surface, kind, centre, vector):
        """Draw a vector from the centre (in pixels) as its horizontal and vertical components, each with an
        arrowhead if it is big enough to be shown."""
        colour = VECTOR_STYLES[kind][1]
        ends = [list(centre), list(centre)]
        for axis in (0, 1):
            ends[axis][axis] += self._arrow_length(kind, vector[axis])

        if self.arrow_edge is not None:     # under both arrows, so it doesn't cross either
            for axis in (0, 1):
                if abs(vector[axis]) > SMALLEST_SHOWN_COMPONENT:
                    pygame.draw.line(surface, self.arrow_edge, centre, ends[axis], ARROW_WIDTH + 2)
                    pygame.draw.polygon(surface, self.arrow_edge,
                                        self._arrowhead_points(ends[axis], axis, vector[axis]), width=4)

        for axis in (0, 1):
            pygame.draw.line(surface, colour, centre, ends[axis], ARROW_WIDTH)
            if abs(vector[axis]) > SMALLEST_SHOWN_COMPONENT:
                pygame.draw.polygon(surface, colour, self._arrowhead_points(ends[axis], axis, vector[axis]))

    @staticmethod
    def _arrow_length(kind, value):
        """The length in pixels of the arrow for one component of a vector (negative for left or up): in proportion
        to the value, but at least SHORTEST_ARROW for a component big enough to be shown."""
        length = value * VECTOR_STYLES[kind][0]
        if abs(value) > SMALLEST_SHOWN_COMPONENT and abs(length) < SHORTEST_ARROW:
            length = SHORTEST_ARROW if value > 0 else -SHORTEST_ARROW
        return length

    @staticmethod
    def _arrowhead_points(tip, axis, value):
        """The corners of the arrowhead at the tip of an arrow along an axis, pointing the way of value's sign."""
        size = ARROWHEAD_SIZE
        direction = 1 if value > 0 else -1
        x, y = tip
        if axis == 0:
            return [(x, y - size), (x + direction * size, y), (x, y + size)]
        return [(x - size, y), (x, y + direction * size), (x + size, y)]

    @staticmethod
    def _arrow_rects(centre, axis, length):
        """Rectangles covering an arrow's line and its arrowhead, for an arrow along an axis (0 horizontal,
        1 vertical) whose tip is length pixels from the centre (negative for left or up)."""
        cx, cy = centre
        size, half_width = ARROWHEAD_SIZE, ARROW_HALF_WIDTH
        head_start = length if length > 0 else length - size  # the arrowhead reaches size pixels past the tip
        if axis == 0:
            line = pygame.Rect(round(cx + min(0, length)), round(cy - half_width), round(abs(length)), 2 * half_width)
            head = pygame.Rect(round(cx + head_start), round(cy - size), size, 2 * size)
        else:
            line = pygame.Rect(round(cx - half_width), round(cy + min(0, length)), 2 * half_width, round(abs(length)))
            head = pygame.Rect(round(cx - size), round(cy + head_start), 2 * size, size)
        return [line, head]

    def _object_rect(self, obj):
        """The screen rectangle the object covers, allowing for a block's rotation."""
        body, shape = obj.body, obj.shape
        if isinstance(shape, pymunk.Circle):
            world_points = [body.local_to_world(shape.offset)]
        else:  # a block: its corners
            world_points = [body.local_to_world(vertex) for vertex in shape.get_vertices()]
        points = [self._transform.world_to_screen(point) for point in world_points]
        border = self._transform.length_to_screen(shape.radius)  # a ball's radius; a block has none
        left = math.floor(min(x for x, _ in points) - border)
        top = math.floor(min(y for _, y in points) - border)
        right = math.ceil(max(x for x, _ in points) + border)
        bottom = math.ceil(max(y for _, y in points) + border)
        return pygame.Rect(left, top, right - left, bottom - top)

    @staticmethod
    def _reach(rect, centre, axis, direction):
        """How far rect reaches from the centre along an axis (0 horizontal, 1 vertical), in the direction given
        by the sign of direction."""
        if axis == 0:
            return rect.right - centre[0] if direction > 0 else centre[0] - rect.left
        return rect.bottom - centre[1] if direction > 0 else centre[1] - rect.top

    def _place_vector_labels(self, screen, obj, centre, vectors):
        """Choose a rectangle for the label of each component that has an arrowhead.
        Returns (kind, text, rect) for each, in placement order.

        Each label goes just past the tip of its arrow, or just past the object if the arrow ends inside it,
        and must stay clear of the object, every arrow and the labels placed before it."""
        centre = (round(centre[0]), round(centre[1]))  # whole pixels, so rectangles line up
        object_rect = self._object_rect(obj)

        components = []  # (kind, axis, value, arrow length in pixels)
        obstacles = [object_rect]
        for kind, vector in vectors:
            for axis in (0, 1):
                if abs(vector[axis]) > SMALLEST_SHOWN_COMPONENT:
                    length = self._arrow_length(kind, vector[axis])
                    components.append((kind, axis, vector[axis], length))
                    obstacles += self._arrow_rects(centre, axis, length)

        labels = []
        padding_x, padding_y = LABEL_PADDING
        for kind, axis, value, length in components:
            units = VECTOR_STYLES[kind][3]
            text = f"{abs(value):.2f} {units}"  # show value to 2 decimal places
            text_width, text_height = self._font.size(text)
            size = (text_width + 2 * padding_x, text_height + 2 * padding_y)
            # past the arrowhead, and past the object in case the arrow is shorter than the object
            start = max(abs(length) + ARROWHEAD_SIZE, self._reach(object_rect, centre, axis, value))
            rect = self._find_label_spot(screen, centre, axis, value, size, start + LABEL_GAP, obstacles)
            obstacles.append(rect)
            labels.append((kind, text, rect))
        return labels

    def _find_label_spot(self, screen, centre, axis, direction, size, start, obstacles):
        """The nearest clear rectangle for a label beyond an arrow's tip, at least start pixels from the centre
        along the arrow's axis, in the arrow's direction.

        At each distance it tries the label centred on the arrow's line, then beside the line on either side. If
        those are taken, it moves out to just past the next obstacle. Labels are kept on screen where possible:
        one pushed back from the screen edge sits beside the arrow or, if that is taken, just past the object or
        another label."""
        gap = LABEL_GAP
        reaches = [self._reach(rect, centre, axis, direction) + gap for rect in obstacles]
        distances = sorted({start} | {reach for reach in reaches if reach > start})

        # where the label can sit across the arrow's line (its top for a horizontal arrow, its left for a vertical
        # one): on or beside the line, or else just past an obstacle, nearest the line first
        width, height = size
        cx, cy = centre
        beside = ARROWHEAD_SIZE + gap  # clear of another arrow's arrowhead or a label centred on the line
        if axis == 0:
            on_line = (cy - height / 2, cy - beside - height, cy + beside)  # centred, above, below
            off_line = [rect.top - gap - height for rect in obstacles] + [rect.bottom + gap for rect in obstacles]
            off_line.sort(key=lambda top: abs(top + height / 2 - cy))
        else:
            on_line = (cx - width / 2, cx + beside, cx - beside - width)  # centred, right, left
            off_line = [rect.left - gap - width for rect in obstacles] + [rect.right + gap for rect in obstacles]
            off_line.sort(key=lambda left: abs(left + width / 2 - cx))

        for across_positions, keep_on_screen in ((on_line, True), (off_line, True), (on_line, False)):
            for distance in distances:
                for across in across_positions:
                    rect = self._label_rect(centre, axis, direction, size, distance, across)
                    if keep_on_screen:
                        rect = rect.clamp(screen)
                    # keep at least half the gap between the label and everything else
                    if rect.inflate(gap, gap).collidelist(obstacles) == -1:
                        return rect
        # not reached: past the furthest obstacle, the spot centred on the line is always clear
        return rect

    @staticmethod
    def _label_rect(centre, axis, direction, size, distance, across):
        """A label's rectangle with its near edge distance pixels from the centre along an axis, in the given
        direction, and its top (for a horizontal arrow) or left (for a vertical arrow) at across."""
        width, height = size
        if axis == 0:
            left = centre[0] + distance if direction > 0 else centre[0] - distance - width
            return pygame.Rect(round(left), round(across), width, height)
        top = centre[1] + distance if direction > 0 else centre[1] - distance - height
        return pygame.Rect(round(across), round(top), width, height)

    def _draw_vector_label(self, surface, kind, text, rect):
        """Draw a label's text, in a darker shade of its arrow's colour, on a light rounded background."""
        _, arrow_colour, text_colour, _ = VECTOR_STYLES[kind]
        label = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(label, LABEL_BACKGROUND, label.get_rect(), border_radius=LABEL_CORNER_RADIUS)
        pygame.draw.rect(label, arrow_colour, label.get_rect(), width=1, border_radius=LABEL_CORNER_RADIUS)
        text_surface = self._font.render(text, True, text_colour)
        label.blit(text_surface, text_surface.get_rect(center=label.get_rect().center))
        surface.blit(label, rect)
