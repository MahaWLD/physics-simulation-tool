import pygame.mouse
import pymunk.pygame_util
import os
from datetime import datetime
import json

from database import cursor, db
from undo_redo import UndoRedoList
from simulation_objects import *


class Simulation:
    def __init__(self, width, height, window, username):
        self.WIDTH, self.HEIGHT = width, height
        self.window = window
        self.space = pymunk.Space()
        self.username = username
        pygame.init()
        pygame.display.set_caption("Physics Simulation Tool")

        # pause by default
        self.resume = False

        # default FPS and time step
        self.FPS = 60
        self.DT = 1 / self.FPS

        # simulated time in seconds: it only advances while the simulation runs, by the time step actually used
        self.simulated_time = 0.0
        self.__saved_time = 0.0

        # for pixel to metres and vice versa conversions
        self.__PIXELS_PER_METRE = 50

        # initialise gravitational acceleration
        gravitational_acceleration = self.get_gravitational_acceleration("Earth")
        self.space.gravity = (0, self.__metres_to_pixels(gravitational_acceleration))

        # undo redo list
        self.__undo_redo_list = UndoRedoList()

        # to store current objects and models in the scene
        self.objects = []
        self.models = []

        self.__PLATFORM_HEIGHT = 250

        # create boundaries
        self.__create_preset_objects()

        self.state_file = "simulation_state.json"
        if not os.path.exists(self.state_file):  # if file does not exist
            with open(self.state_file, "w") as f:  # create file
                json.dump({}, f)  # initialises the file with an empty object

        self.save_state(self.state_file)

        self.cannon_projectile_mapping = {}

    def __metres_to_pixels(self, metres):
        return metres * self.__PIXELS_PER_METRE

    def __pixels_to_metres(self, pixels):
        return pixels / self.__PIXELS_PER_METRE

    @staticmethod
    def __resolve_vectors(vector_magnitude, angle_in_degrees):
        angle_in_rad = math.radians(angle_in_degrees)
        vector_x = vector_magnitude * math.cos(angle_in_rad)
        vector_y = vector_magnitude * math.sin(angle_in_rad)
        return vector_x, vector_y

    @staticmethod
    def __combine_vectors(vector_x, vector_y):
        combined = math.sqrt(vector_x ** 2 + vector_y ** 2)  # pythagoras
        return combined

    @staticmethod
    def apply_force(obj, force):
        obj.body.apply_force_at_world_point((force[0], force[1]), obj.body.position)

    @staticmethod
    def __apply_impulse(obj, force):
        obj.body.apply_impulse_at_world_point((force[0], force[1]), obj.body.position)

    def __to_screen(self, vector_x, vector_y):
        # user input is in metres with up as positive; the screen is in pixels with y pointing down,
        # so the vertical component is flipped here, and only here
        return self.__metres_to_pixels(float(vector_x)), -self.__metres_to_pixels(float(vector_y))

    def __to_user(self, vector_x, vector_y):
        # the reverse of __to_screen: pixels with y down -> metres with up as positive
        return self.__pixels_to_metres(vector_x), -self.__pixels_to_metres(vector_y)

    def apply_force_to_object(self, obj, force_data, resolved):
        if resolved:
            force_x, force_y = force_data["force_x"], force_data["force_y"]
        else:
            # angle measured anticlockwise from the positive horizontal
            force_x, force_y = self.__resolve_vectors(force_data["force"], force_data["angle"])
        screen_force_x, screen_force_y = self.__to_screen(force_x, force_y)
        obj.force_x += screen_force_x
        obj.force_y += screen_force_y

    def __create_preset_objects(self):
        # preset object configurations
        object_configs = [
            (Platform, (self.WIDTH // 2, self.HEIGHT - 125), 0.5, 0.5, (self.WIDTH, self.__PLATFORM_HEIGHT)),
            (Boundary, (self.WIDTH // 2, 0), 0.5, 0.5, (self.WIDTH, 5), "Ceiling"),
            (Boundary, (0, self.HEIGHT // 2), 0.5, 0.5, (5, self.HEIGHT), "Left wall"),
            (Boundary, (self.WIDTH, self.HEIGHT // 2), 0.5, 0.5, (5, self.HEIGHT), "Right wall")
        ]

        for obj_class, pos, elasticity, friction, *args in object_configs:
            obj = obj_class(self.space, self.window, pos, elasticity, friction, *args)
            obj.create_shape()

            if obj.obj_type == "object":
                self.objects.append(obj)
            else:
                self.models.append(obj)

    def add_object(self, object_data, resolved):
        if resolved:
            velocity_x, velocity_y = object_data["initial_velocity_x"], object_data["initial_velocity_y"]
        else:
            # angle measured anticlockwise from the positive horizontal
            velocity_x, velocity_y = self.__resolve_vectors(object_data["initial_velocity"],
                                                            object_data["velocity_angle"])
        screen_velocity_x, screen_velocity_y = self.__to_screen(velocity_x, velocity_y)
        mass = float(object_data["mass"])
        impulse_x, impulse_y = mass * screen_velocity_x, mass * screen_velocity_y  # impulse = mass * velocity

        if object_data["object"].lower() == "ball":
            obj = Ball(self.space, self.window, object_data["position"], object_data["elasticity"],
                       object_data["friction"], self.__metres_to_pixels(object_data["radius"]),
                       object_data["mass"])
        elif object_data["object"].lower() == "block":
            obj = Block(self.space, self.window, object_data["position"], object_data["elasticity"],
                        object_data["friction"],
                        (self.__metres_to_pixels(object_data["width"]),
                         self.__metres_to_pixels(object_data["height"])), object_data["mass"])
        else:
            return

        obj.create_shape()
        self.objects.append(obj)
        self.__apply_impulse(obj, (impulse_x, impulse_y))

        # a loaded project also restores applied forces (newtons, up positive) and the object's angle
        if "force_x" in object_data:
            force_x, force_y = self.__to_screen(object_data["force_x"] or 0, object_data["force_y"] or 0)
            obj.force_x += force_x
            obj.force_y += force_y
            obj.body.angle = float(object_data["angle"] or 0)

        # append action to undo_redo_list (its display() method prints the list, for debugging)
        self.__undo_redo_list.append("add object", self.get_object_data(obj))

    def delete_object(self, obj, add_to_undo_list):
        object_data = self.get_object_data(obj)
        if add_to_undo_list:
            self.__undo_redo_list.append("delete object", object_data)
        obj.delete_shape()
        self.objects.remove(obj)

    @staticmethod
    def get_mouse_position():
        mouse_clicked = False
        while not mouse_clicked:
            for event in pygame.event.get():
                if event.type == pygame.MOUSEBUTTONDOWN:
                    mouse_clicked = True
        return pygame.mouse.get_pos()

    def add_cannon(self, position_x):
        # create cannon
        Cannon.name = Cannon(self.space, self.window, position_x)
        self.models.append(Cannon.name)

        # create projectile
        Projectile.name = Projectile(self.space, self.window, (position_x, self.HEIGHT - self.__PLATFORM_HEIGHT - 35),
                                     0.5, 0.5, 35, 50)
        Projectile.name.create_shape()
        self.objects.append(Projectile.name)

        # map projectile to cannon
        self.cannon_projectile_mapping[Cannon.name] = Projectile.name  # hash table

    def launch_projectile(self, projectile, angle, initial_velocity):
        initial_velocity = self.__metres_to_pixels(initial_velocity)
        velocity_x, velocity_y = self.__resolve_vectors(initial_velocity, angle)
        velocity_y = -velocity_y  # upwards is the positive direction
        impulse_x, impulse_y = (projectile.mass * velocity_x,
                                projectile.mass * velocity_y)
        self.__apply_impulse(projectile, (impulse_x, impulse_y))

    def reload_cannon(self, cannon, projectile):
        # reposition projectile
        projectile.body.position = (cannon.position_x + 100, self.HEIGHT - self.__PLATFORM_HEIGHT - 35)
        # stop the projectile so it sits still and level in the cannon
        projectile.body.velocity = (0, 0)
        projectile.body.angular_velocity = 0
        projectile.body.angle = 0

    def save_state(self, filename):
        # a list to store the data for each object
        objects_data = []

        # save position, velocity and angle of each object; vectors are saved as plain [x, y] lists, because
        # a zero pymunk vector counts as empty and would be written as [], which restart couldn't load
        for obj in self.objects:
            obj_data = {
                "object_name": obj.name,
                "position": [float(obj.body.position.x), float(obj.body.position.y)],
                "velocity": [float(obj.body.velocity.x), float(obj.body.velocity.y)],
                "angle": obj.body.angle
            }
            objects_data.append(obj_data)

        # write the list of object data to a JSON file
        with open(filename, "w") as f:
            json.dump(objects_data, f, indent=4)  # serialisation

    def load_state(self, filename):
        with open(filename, "r") as f:
            objects_data = json.load(f)  # deserialization

        for obj_data in objects_data:
            # find the object with the corresponding name or identifier
            for obj in self.objects:
                if obj.name == obj_data["object_name"]:
                    # update the object's position and velocity
                    obj.body.position = obj_data["position"]
                    obj.body.velocity = obj_data["velocity"]
                    obj.body.angle = obj_data["angle"]
                    break  # once the object is found and updated, exit the loop

        self.space.step(self.DT)

    def step(self):
        # advance the physics by one time step, and the simulated time with it
        self.space.step(self.DT)
        self.simulated_time += self.DT

    def save_time(self):
        # call alongside save_state, so that restarting goes back to the time of the saved state too
        self.__saved_time = self.simulated_time

    def load_time(self):
        # call alongside load_state
        self.simulated_time = self.__saved_time

    def can_undo(self):
        return self.__undo_redo_list.can_undo()

    def can_redo(self):
        return self.__undo_redo_list.can_redo()

    # undo_action and redo_action return a short message saying what happened, for the simulator page to show
    def undo_action(self):
        action, data = self.__undo_redo_list.undo()
        if action == "add object":
            skipped_because = self.__undo_add_object(data)
        elif action == "delete object":
            skipped_because = self.__undo_delete_object(data)
        else:
            return "Nothing to undo"
        if skipped_because:
            return f"Nothing undone: {skipped_because}"
        return f"Undid: {self.__describe_action(action, data)}"

    # the two helpers below skip the action if the scene no longer matches it, e.g. the object left the
    # screen and was removed automatically, which is not recorded in the list.
    # They return the reason the action was skipped, or None if it was done.
    def __undo_add_object(self, object_data):
        obj = object_data["object"]
        if obj not in self.objects:
            return f"{object_data['object_name']} is no longer in the scene"
        obj.delete_shape()
        self.objects.remove(obj)
        return None

    def __undo_delete_object(self, object_data):
        if object_data["object"] in self.objects:
            return f"{object_data['object_name']} is already in the scene"
        self.add_object_back(object_data)
        return None

    def redo_action(self):
        action, data = self.__undo_redo_list.redo()
        if action == "add object":
            skipped_because = self.__undo_delete_object(data)
        elif action == "delete object":
            skipped_because = self.__undo_add_object(data)
        else:
            return "Nothing to redo"
        if skipped_because:
            return f"Nothing redone: {skipped_because}"
        return f"Redid: {self.__describe_action(action, data)}"

    @staticmethod
    def __describe_action(action, object_data):
        # e.g. "add Ball 1" for the action "add object"
        verb = {"add object": "add", "delete object": "delete"}[action]
        return f"{verb} {object_data['object_name']}"

    def add_object_back(self, object_data):
        # put the original object back rather than creating a new one, so every action in the
        # undo/redo list that refers to it still points to the object that is in the scene
        obj = object_data["object"]

        # restore the state recorded with the action (create_shape uses pos, mass, elasticity and friction)
        obj.pos = object_data["position"]
        obj.mass = object_data["mass"]
        obj.elasticity = object_data["elasticity"]
        obj.friction = object_data["friction"]
        obj.create_shape()  # adds the body and shape back to the space
        obj.body.velocity = (object_data["initial_velocity_x"], object_data["initial_velocity_y"])
        obj.body.angular_velocity = object_data["angular_velocity"]
        obj.body.angle = object_data["angle"]
        obj.force_x, obj.force_y = object_data["force_x"], object_data["force_y"]
        self.objects.append(obj)

    @staticmethod
    def get_object_data(obj):
        obj_data = {
            "object": obj,
            "object_name": obj.name,
            "object_type": obj.__class__.__name__,
            "position": obj.body.position,
            "mass": obj.body.mass,
            "initial_velocity_x": obj.body.velocity[0],
            "initial_velocity_y": obj.body.velocity[1],
            "angle": obj.body.angle,
            "angular_velocity": obj.body.angular_velocity,
            "elasticity": obj.shape.elasticity,
            "friction": obj.shape.friction,
            "force_x": obj.force_x,  # applied force in screen units, as stored on the object
            "force_y": obj.force_y
        }
        if obj_data["object_type"] == "Ball":
            obj_data["radius"] = obj.radius
        elif obj_data["object_type"] == "Block":
            obj_data["width"] = obj.size[0]
            obj_data["height"] = obj.size[1]
        return obj_data

    def get_graph_data(self, obj):
        obj_data = {
            "Height": round(self.__calculate_height(obj), 2),
            "Velocity": round(self.__calculate_velocity(obj), 2),
            "Vertical velocity": round(self.__pixels_to_metres(obj.body.velocity[1]), 2),
            "Horizontal velocity": round(self.__pixels_to_metres(obj.body.velocity[0]), 2),
            "Kinetic energy": round(self.__calculate_kinetic_energy(obj), 2),
            "Gravitational potential energy": round(self.__calculate_gravitational_potential_energy(obj), 2)
        }
        return obj_data

    def __calculate_height(self, obj):
        height = self.HEIGHT - self.__PLATFORM_HEIGHT - obj.body.position[1]
        if obj.__class__.__name__ == "Ball":
            height -= obj.radius
        elif obj.__class__.__name__ == "Block":
            height -= obj.size[1] // 2
        return self.__pixels_to_metres(height)

    def __calculate_velocity(self, obj):
        velocity = self.__combine_vectors(obj.body.velocity[0], obj.body.velocity[1])
        return self.__pixels_to_metres(velocity)

    def __calculate_kinetic_energy(self, obj):
        velocity = self.__calculate_velocity(obj)
        ke = 1 / 2 * obj.shape.mass * velocity ** 2
        return ke

    def __calculate_gravitational_potential_energy(self, obj):
        height = self.__calculate_height(obj)
        g = self.__pixels_to_metres(self.space.gravity[1])
        gpe = obj.shape.mass * g * height
        return gpe

    # how each kind of vector is drawn: arrow length in pixels per unit, arrow colour, label text colour, units
    __VECTOR_STYLES = {
        "velocity": (10, "blue", (0, 0, 139), "m/s"),
        "force": (0.1, "red", (150, 0, 0), "N"),
        "weight": (0.1, "grey", (60, 60, 60), "N"),
    }
    # an object does not appear to be moving or have a force exerted upon it at a velocity or force smaller than
    # this, so a smaller component gets no arrowhead and no label
    __SMALLEST_SHOWN_COMPONENT = 0.0001
    # a component that is shown is never drawn shorter than this, in pixels, so its direction can always be seen
    # (e.g. a 2 kg ball's weight would otherwise be 2 pixels long); its label still gives the real value
    __SHORTEST_ARROW = 20
    __ARROWHEAD_SIZE = 10
    __ARROW_HALF_WIDTH = 3  # arrows are drawn 5 pixels wide
    __LABEL_PADDING = (5, 2)  # space around the text inside a label's background, in pixels
    __LABEL_GAP = 4  # space between a label and the arrow tip, the object or another label, in pixels
    __LABEL_BACKGROUND = (255, 255, 255, 215)  # white and slightly see-through, so labels read well on the grid

    def __draw_vectors(self, obj, drawing):
        """Draw the arrows and labels for one kind of vector on obj: "velocity", or "force" (the applied force and
        the weight). Labels are placed for every vector shown on obj, so velocity and force labels never overlap."""
        vectors = self.__shown_vectors(obj, drawing)
        kinds_drawn = ("velocity",) if drawing == "velocity" else ("force", "weight")
        centre = obj.body.position

        # each vector is drawn as its horizontal and vertical components
        for kind, vector in vectors:
            if kind not in kinds_drawn:
                continue
            colour = self.__VECTOR_STYLES[kind][1]
            for axis in (0, 1):
                end = list(centre)
                end[axis] += self.__arrow_length(kind, vector[axis])
                pygame.draw.line(self.window, colour, centre, end, 5)
                if abs(vector[axis]) > self.__SMALLEST_SHOWN_COMPONENT:
                    pygame.draw.polygon(self.window, colour, self.__arrowhead_points(end, axis, vector[axis]))

        font = pygame.font.SysFont("Calibre", 28)  # font and font size
        for kind, text, rect in self.__place_vector_labels(obj, vectors, font):
            if kind in kinds_drawn:
                self.__draw_vector_label(font, kind, text, rect)

    def __arrow_length(self, kind, value):
        """The length in pixels of the arrow for one component of a vector (negative for left or up): in proportion
        to the value, but at least __SHORTEST_ARROW for a component big enough to be shown."""
        length = value * self.__VECTOR_STYLES[kind][0]
        if abs(value) > self.__SMALLEST_SHOWN_COMPONENT and abs(length) < self.__SHORTEST_ARROW:
            length = self.__SHORTEST_ARROW if value > 0 else -self.__SHORTEST_ARROW
        return length

    def __shown_vectors(self, obj, drawing):
        """Each vector shown on obj as (kind, (x, y)), in screen directions, in the order their labels are placed.
        The kind being drawn now is included even if its arrows are switched off."""
        vectors = []
        if drawing == "velocity" or getattr(obj, "show_velocity_vectors", False):
            vectors.append(("velocity", tuple(self.__pixels_to_metres(obj.body.velocity))))
        if drawing == "force" or getattr(obj, "show_force_vectors", False):
            # any forces that have been applied on the object, then the weight force acting on it
            vectors.append(("force", (self.__pixels_to_metres(obj.force_x), self.__pixels_to_metres(obj.force_y))))
            vectors.append(("weight", (0, obj.shape.mass * self.__pixels_to_metres(self.space.gravity[1]))))  # W = mg
        return vectors

    def __arrowhead_points(self, tip, axis, value):
        """The corners of the arrowhead at the tip of an arrow along an axis, pointing the way of value's sign."""
        size = self.__ARROWHEAD_SIZE
        direction = 1 if value > 0 else -1
        x, y = tip
        if axis == 0:
            return [(x, y - size), (x + direction * size, y), (x, y + size)]
        return [(x - size, y), (x, y + direction * size), (x + size, y)]

    def __arrow_rects(self, centre, axis, length):
        """Rectangles covering an arrow's line and its arrowhead, for an arrow along an axis (0 horizontal,
        1 vertical) whose tip is length pixels from the centre (negative for left or up)."""
        cx, cy = centre
        size, half_width = self.__ARROWHEAD_SIZE, self.__ARROW_HALF_WIDTH
        head_start = length if length > 0 else length - size  # the arrowhead reaches size pixels past the tip
        if axis == 0:
            line = pygame.Rect(round(cx + min(0, length)), round(cy - half_width), round(abs(length)), 2 * half_width)
            head = pygame.Rect(round(cx + head_start), round(cy - size), size, 2 * size)
        else:
            line = pygame.Rect(round(cx - half_width), round(cy + min(0, length)), 2 * half_width, round(abs(length)))
            head = pygame.Rect(round(cx - size), round(cy + head_start), 2 * size, size)
        return [line, head]

    @staticmethod
    def __object_rect(obj):
        """The screen rectangle the object covers, allowing for a block's rotation."""
        body, shape = obj.body, obj.shape
        if isinstance(shape, pymunk.Circle):
            points = [body.local_to_world(shape.offset)]
        else:  # a block: its corners
            points = [body.local_to_world(vertex) for vertex in shape.get_vertices()]
        border = shape.radius  # a ball's radius, or a block's rounded border
        left = math.floor(min(p.x for p in points) - border)
        top = math.floor(min(p.y for p in points) - border)
        right = math.ceil(max(p.x for p in points) + border)
        bottom = math.ceil(max(p.y for p in points) + border)
        return pygame.Rect(left, top, right - left, bottom - top)

    @staticmethod
    def __reach(rect, centre, axis, direction):
        """How far rect reaches from the centre along an axis (0 horizontal, 1 vertical), in the direction given
        by the sign of direction."""
        if axis == 0:
            return rect.right - centre[0] if direction > 0 else centre[0] - rect.left
        return rect.bottom - centre[1] if direction > 0 else centre[1] - rect.top

    def __place_vector_labels(self, obj, vectors, font):
        """Choose a rectangle for the label of each component that has an arrowhead.
        Returns (kind, text, rect) for each, in placement order.

        Each label goes just past the tip of its arrow, or just past the object if the arrow ends inside it,
        and must stay clear of the object, every arrow and the labels placed before it."""
        centre = (round(obj.body.position.x), round(obj.body.position.y))  # whole pixels, so rectangles line up
        object_rect = self.__object_rect(obj)

        components = []  # (kind, axis, value, arrow length in pixels)
        obstacles = [object_rect]
        for kind, vector in vectors:
            for axis in (0, 1):
                if abs(vector[axis]) > self.__SMALLEST_SHOWN_COMPONENT:
                    length = self.__arrow_length(kind, vector[axis])
                    components.append((kind, axis, vector[axis], length))
                    obstacles += self.__arrow_rects(centre, axis, length)

        labels = []
        padding_x, padding_y = self.__LABEL_PADDING
        for kind, axis, value, length in components:
            units = self.__VECTOR_STYLES[kind][3]
            text = f"{abs(value):.2f} {units}"  # show value to 2 decimal places
            text_width, text_height = font.size(text)
            size = (text_width + 2 * padding_x, text_height + 2 * padding_y)
            # past the arrowhead, and past the object in case the arrow is shorter than the object
            start = max(abs(length) + self.__ARROWHEAD_SIZE, self.__reach(object_rect, centre, axis, value))
            rect = self.__find_label_spot(centre, axis, value, size, start + self.__LABEL_GAP, obstacles)
            obstacles.append(rect)
            labels.append((kind, text, rect))
        return labels

    def __find_label_spot(self, centre, axis, direction, size, start, obstacles):
        """The nearest clear rectangle for a label beyond an arrow's tip, at least start pixels from the centre
        along the arrow's axis, in the arrow's direction.

        At each distance it tries the label centred on the arrow's line, then beside the line on either side. If
        those are taken, it moves out to just past the next obstacle. Labels are kept on screen where possible:
        one pushed back from the screen edge sits beside the arrow or, if that is taken, just past the object or
        another label."""
        gap = self.__LABEL_GAP
        reaches = [self.__reach(rect, centre, axis, direction) + gap for rect in obstacles]
        distances = sorted({start} | {reach for reach in reaches if reach > start})

        # where the label can sit across the arrow's line (its top for a horizontal arrow, its left for a vertical
        # one): on or beside the line, or else just past an obstacle, nearest the line first
        width, height = size
        cx, cy = centre
        beside = self.__ARROWHEAD_SIZE + gap  # clear of another arrow's arrowhead or a label centred on the line
        if axis == 0:
            on_line = (cy - height / 2, cy - beside - height, cy + beside)  # centred, above, below
            off_line = [rect.top - gap - height for rect in obstacles] + [rect.bottom + gap for rect in obstacles]
            off_line.sort(key=lambda top: abs(top + height / 2 - cy))
        else:
            on_line = (cx - width / 2, cx + beside, cx - beside - width)  # centred, right, left
            off_line = [rect.left - gap - width for rect in obstacles] + [rect.right + gap for rect in obstacles]
            off_line.sort(key=lambda left: abs(left + width / 2 - cx))

        screen = self.window.get_rect()
        for across_positions, keep_on_screen in ((on_line, True), (off_line, True), (on_line, False)):
            for distance in distances:
                for across in across_positions:
                    rect = self.__label_rect(centre, axis, direction, size, distance, across)
                    if keep_on_screen:
                        rect = rect.clamp(screen)
                    # keep at least half the gap between the label and everything else
                    if rect.inflate(gap, gap).collidelist(obstacles) == -1:
                        return rect
        # not reached: past the furthest obstacle, the spot centred on the line is always clear
        return rect

    @staticmethod
    def __label_rect(centre, axis, direction, size, distance, across):
        """A label's rectangle with its near edge distance pixels from the centre along an axis, in the given
        direction, and its top (for a horizontal arrow) or left (for a vertical arrow) at across."""
        width, height = size
        if axis == 0:
            left = centre[0] + distance if direction > 0 else centre[0] - distance - width
            return pygame.Rect(round(left), round(across), width, height)
        top = centre[1] + distance if direction > 0 else centre[1] - distance - height
        return pygame.Rect(round(across), round(top), width, height)

    def __draw_vector_label(self, font, kind, text, rect):
        """Draw a label's text, in a darker shade of its arrow's colour, on a light rounded background."""
        _, arrow_colour, text_colour, _ = self.__VECTOR_STYLES[kind]
        label = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(label, self.__LABEL_BACKGROUND, label.get_rect(), border_radius=6)
        pygame.draw.rect(label, arrow_colour, label.get_rect(), width=1, border_radius=6)
        text_surface = font.render(text, True, text_colour)
        label.blit(text_surface, text_surface.get_rect(center=label.get_rect().center))
        self.window.blit(label, rect)

    def draw_velocity_vectors(self, obj):
        self.__draw_vectors(obj, "velocity")

    def draw_force_vectors(self, obj):
        # draw any forces that have been applied on the object, and the weight force acting on it
        self.__draw_vectors(obj, "force")

    def edit_gravitational_acceleration(self, acceleration):
        self.space.gravity = (0, self.__metres_to_pixels(acceleration))

    def get_current_gravitational_acceleration(self):
        # the gravity the scene is using now, in m/s² and positive downwards: the reverse of the method above
        return self.__pixels_to_metres(self.space.gravity[1])

    @staticmethod
    def edit_object_properties(obj, data):
        if hasattr(obj, "mass"):
            obj.shape.mass = data["mass"]
        if hasattr(obj, "elasticity"):
            obj.shape.elasticity = data["elasticity"]
        if hasattr(obj, "friction"):
            obj.shape.friction = data["friction"]

    @staticmethod
    def get_gravitational_acceleration(planet):
        gravitational_accelerations = {
            "Earth": 9.8,
            "Moon": 1.6,
            "Mars": 3.7,
            "Jupiter": 23.1
        }
        return gravitational_accelerations[planet]

    def change_fps(self, fps):
        self.FPS = fps
        self.DT = 1 / self.FPS

    def set_to_default_fps(self):
        self.FPS = 60
        self.DT = 1 / self.FPS

    def __find_project_id(self, project_name):
        # projects belong to a user, so only this user's projects count
        query = "SELECT projectID FROM SavedProjects WHERE project_name = %s AND userID = %s LIMIT 1"
        cursor.execute(query, (project_name, self.username))
        existing_project = cursor.fetchone()
        return existing_project[0] if existing_project else None

    def project_exists(self, project_name):
        # whether saving under this name would replace one of this user's saved projects
        return self.__find_project_id(project_name) is not None

    def save_as_project(self, project_name):
        # saves the scene for this user, replacing any project of theirs with the same name (the save window
        # asks first); it all saves or none of it does: on an error the database is left as it was, and the
        # error is raised for the window to show
        try:
            project_id = self.__find_project_id(project_name)

            if project_id is not None:
                # update existing record
                update_query = "UPDATE SavedProjects SET FPS = %s, date_created = %s WHERE projectID = %s"
                cursor.execute(update_query, (self.FPS, datetime.now(), project_id))
            else:
                # insert new record
                insert_query = "INSERT INTO SavedProjects (project_name, userID, FPS, date_created) " \
                               "VALUES (%s, %s, %s, %s)"
                cursor.execute(insert_query, (project_name, self.username, self.FPS, datetime.now()))
                project_id = cursor.lastrowid

            self.save_objects(project_id)
            db.commit()
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass    # e.g. the connection has gone, which rolls back anyway; report the original error
            raise

    def save_objects(self, project_id):
        # part of save_as_project, which commits or rolls back: errors are raised, not caught here, so one
        # object that fails to save can't leave the project saved without it
        # Delete existing objects associated with the project
        delete_query = "DELETE FROM Objects WHERE projectID = %s"
        cursor.execute(delete_query, (project_id,))

        # Insert objects
        insert_ball_query = "INSERT INTO Objects (object_name, projectID, object_type, " \
                            "position_x, position_y, velocity_x, velocity_y, force_x, force_y, " \
                            "angle, mass, friction, elasticity, radius) " \
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"

        insert_block_query = "INSERT INTO Objects (object_name, projectID, object_type, " \
                             "position_x, position_y, velocity_x, velocity_y, force_x, force_y, " \
                             "angle, mass, friction, elasticity, width, height) " \
                             "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"

        for obj in self.objects:
            if obj.__class__.__name__ == "Ball":
                cursor.execute(insert_ball_query, (
                    obj.name, project_id, "Ball",
                    obj.body.position[0], obj.body.position[1],
                    *self.__to_user(*obj.body.velocity),   # m/s, up positive
                    *self.__to_user(obj.force_x, obj.force_y),  # N, up positive
                    obj.body.angle, obj.body.mass,
                    obj.shape.friction, obj.shape.elasticity,
                    self.__pixels_to_metres(obj.radius)
                ))
            elif obj.__class__.__name__ == "Block":
                cursor.execute(insert_block_query, (
                    obj.name, project_id, "Block",
                    obj.body.position[0], obj.body.position[1],
                    *self.__to_user(*obj.body.velocity),   # m/s, up positive
                    *self.__to_user(obj.force_x, obj.force_y),  # N, up positive
                    obj.body.angle, obj.body.mass,
                    obj.shape.friction, obj.shape.elasticity,
                    self.__pixels_to_metres(obj.size[0]), self.__pixels_to_metres(obj.size[1])
                ))

        # Insert cannons
        insert_cannon_query = "INSERT INTO Objects (object_name, projectID, object_type, position_x) " \
                              "VALUES(%s, %s, %s, %s)"
        for cannon in self.models:
            if isinstance(cannon, Cannon):
                cursor.execute(insert_cannon_query, (cannon.name, project_id, 'Cannon', cannon.position_x))

    def load_project(self, project_name):
        # adds this user's saved project to the scene; errors are raised for the saved projects page to show

        # restore the frame rate it was saved with; change_fps sets the time step to match
        query = "SELECT FPS FROM SavedProjects WHERE project_name = %s AND userID = %s LIMIT 1"
        cursor.execute(query, (project_name, self.username))
        project = cursor.fetchone()
        if project is not None and project[0] is not None:     # otherwise it keeps the default
            # the Settings window's slider goes from 10 to 100 FPS, the only values the app saves; anything else
            # (from editing the database) is brought within that range, which also avoids dividing by 0
            self.change_fps(min(max(int(project[0]), 10), 100))

        query = '''
            SELECT o.object_name, o.object_type, o.position_x, o.position_y,
            o.velocity_x, o.velocity_y, o.force_x, o.force_y, o.angle, o.mass, o.friction, o.elasticity,
            o.radius, o.width, o.height
        FROM Objects o
        JOIN SavedProjects sp ON o.projectID = sp.projectID
        WHERE sp.project_name = %s AND sp.userID = %s
        '''

        cursor.execute(query, (project_name, self.username))

        # fetch the project data
        project_data = cursor.fetchall()

        # data processing
        for row in project_data:
            object_name, object_type, position_x, position_y, velocity_x, velocity_y, force_x, force_y, angle, \
            mass, friction, elasticity, radius, width, height = row

            object_data = {
                "object_name": object_name,
                "object": object_type,
                "position": (position_x, position_y),
                "initial_velocity_x": velocity_x,
                "initial_velocity_y": velocity_y,
                "force_x": force_x,
                "force_y": force_y,
                "angle": angle,
                "mass": mass,
                "friction": friction,
                "elasticity": elasticity,
                "radius": radius,
                "width": width,
                "height": height
            }

            if object_type == "Ball" or object_type == "Block":
                self.add_object(object_data, resolved=True)
            elif object_type == "Cannon":
                self.add_cannon(position_x)
