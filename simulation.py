"""The simulator's scene, and what the simulator page and its windows do to it.

Simulation is a thin layer over the parts that do the work:
 - scene: the physics, in SI units: metres with y up from the bottom of the scene (engine.Scene)
 - transform: the one conversion between screen pixels and metres (scene_drawing.ScreenTransform)
 - history: undo and redo (history.History)
 - drawer: draws the scene and the velocity and force arrows (scene_drawing.SceneDrawer)
 - ProjectStore: saves and opens projects in the database (projects.py)

It adds what belongs to the simulator rather than the physics: whether it is running, its frame rate, the point
that restart goes back to, and the user whose projects it saves and opens.
"""
import pygame

from database import cursor, db
from engine import PLANET_GRAVITY, MovableObject, Scene, resolve_vector
from history import History
from projects import ProjectStore
from scene_drawing import PIXELS_PER_METRE, SceneDrawer, ScreenTransform

DEFAULT_FPS = 60


class Simulation:
    def __init__(self, width, height, window, username):
        self.WIDTH, self.HEIGHT = width, height  # the window's size in pixels
        self.window = window
        self.username = username
        pygame.init()
        pygame.display.set_caption("Physics Simulation Tool")

        # pause by default
        self.resume = False

        # default FPS and time step
        self.FPS = DEFAULT_FPS
        self.DT = 1 / self.FPS

        # the scene fills the window: 1600 by 900 pixels at 50 pixels to the metre is 32 by 18 metres
        self.scene = Scene(width / PIXELS_PER_METRE, height / PIXELS_PER_METRE)
        self.transform = ScreenTransform.for_scene(self.scene)
        self.history = History(self.scene)
        self.drawer = SceneDrawer(self.transform)

        # the scene as it was when play was last pressed, for restart to go back to; None until play is pressed
        self.__restart_point = None

    @property
    def objects(self):
        """The balls, blocks and projectiles in the scene, in the order they were added, as a new list."""
        return self.scene.objects

    @property
    def simulated_time(self):
        """In seconds. It only advances while the simulation runs, by the time step in use."""
        return self.scene.time

    # ---- Adding and removing objects -------------------------------------------------------------------------

    @staticmethod
    def get_mouse_position():
        # waits for a click in the scene and returns where it was, in screen pixels
        mouse_clicked = False
        while not mouse_clicked:
            for event in pygame.event.get():
                if event.type == pygame.MOUSEBUTTONDOWN:
                    mouse_clicked = True
        return pygame.mouse.get_pos()

    def add_object(self, object_data, resolved):
        """Add the ball or block from the add-object form, record it for undo, and return it.

        object_data["position"] is where the user clicked, in screen pixels. Everything else the user entered is in
        SI units with up positive. resolved says which velocity was entered: horizontal and vertical parts, or a
        speed and an angle anticlockwise from the positive horizontal."""
        if resolved:
            velocity = (object_data["initial_velocity_x"], object_data["initial_velocity_y"])
        else:
            velocity = resolve_vector(object_data["initial_velocity"], object_data["velocity_angle"])
        values = {"position": self.transform.screen_to_world(object_data["position"]),
                  "velocity": velocity,
                  "mass": object_data["mass"],
                  "elasticity": object_data["elasticity"],
                  "friction": object_data["friction"]}

        kind = object_data["object"].lower()
        if kind == "ball":
            return self.history.add_ball(radius=object_data["radius"], **values)
        if kind == "block":
            return self.history.add_block(width=object_data["width"], height=object_data["height"], **values)
        return None

    def add_cannon(self, position_x):
        """Add a cannon, with its projectile in it, centred position_x pixels from the left of the screen, where the
        user clicked. Adding a cannon isn't recorded for undo."""
        x, _ = self.transform.screen_to_world((position_x, 0))
        return self.scene.add_cannon(x)

    def find_object(self, name):
        """The ball, block or projectile in the scene with this name, or None if it is no longer in the scene."""
        obj = self.scene.find(name)
        return obj if isinstance(obj, MovableObject) else None

    def delete_object(self, obj):
        """Delete a ball, block or projectile from the scene, and record it for undo."""
        self.history.delete(obj)

    # ---- Forces and properties -------------------------------------------------------------------------------

    def apply_force_to_object(self, obj, force_data, resolved):
        """Add the force from the apply-force form, in newtons with up positive, to the object's applied force.
        resolved says which was entered: horizontal and vertical parts, or a size and an angle anticlockwise from
        the positive horizontal. The applied force acts on every step until it is removed. It is recorded for
        undo."""
        if resolved:
            force = (force_data["force_x"], force_data["force_y"])
        else:
            force = resolve_vector(force_data["force"], force_data["angle"])
        self.history.apply_force(obj, force)

    def remove_all_forces(self, obj):
        """Remove the object's applied force, and record it for undo."""
        self.history.clear_forces(obj)

    def edit_object_properties(self, obj, data):
        """Change any of the mass (kg), elasticity and friction given in data, and record the change for undo. A
        boundary, such as the platform, has an elasticity and friction but no mass."""
        self.history.edit_properties(obj, **{name: data[name] for name in ("mass", "elasticity", "friction")
                                             if name in data})

    # ---- Gravity -----------------------------------------------------------------------------------------------

    def edit_gravitational_acceleration(self, acceleration):
        """Set the scene's gravitational acceleration, in m/s² downwards."""
        self.scene.gravity = acceleration

    def get_current_gravitational_acceleration(self):
        """The gravitational acceleration the scene is using now, in m/s², positive downwards."""
        return self.scene.gravity

    @staticmethod
    def get_gravitational_acceleration(planet):
        """A planet's gravitational acceleration in m/s² downwards: Earth, Moon, Mars or Jupiter."""
        return PLANET_GRAVITY[planet]

    # ---- Cannons -----------------------------------------------------------------------------------------------

    def launch_projectile(self, cannon, angle, initial_velocity):
        """Aim the cannon at angle degrees, anticlockwise from the positive horizontal, and fire its projectile at
        initial_velocity m/s in that direction."""
        self.scene.launch(cannon, angle, initial_velocity)

    def reload_cannon(self, cannon):
        """Put the cannon's projectile back in its barrel, at rest and level."""
        self.scene.reload(cannon)

    # ---- Running and restarting --------------------------------------------------------------------------------

    def step(self):
        """Advance the physics by one time step, with every object's applied force acting on it. The simulated time
        advances with it."""
        self.scene.step(self.DT)

    def save_restart_point(self):
        """Remember the scene as it is now, for restart to go back to. The simulator page calls this when play is
        pressed."""
        self.__restart_point = self.scene.snapshot()

    def restart(self):
        """Put the scene back exactly as it was when play was last pressed: its objects, where they were and how
        they were moving, its cannons, its gravity and the simulated time. Objects still in the scene are updated
        in place. Until play has been pressed nothing has run, so there is nothing to go back to."""
        if self.__restart_point is not None:
            self.scene.restore(self.__restart_point)

    # ---- Undo and redo -----------------------------------------------------------------------------------------

    def can_undo(self):
        """Whether there is an action to undo, for fading out the undo button."""
        return self.history.can_undo()

    def can_redo(self):
        """Whether there is an undone action to redo, for fading out the redo button."""
        return self.history.can_redo()

    def undo_action(self):
        """Undo the newest action, and return a short message saying what happened, such as "Undid: add Ball 1"."""
        return self.history.undo()

    def redo_action(self):
        """Redo the oldest undone action, and return a short message saying what happened."""
        return self.history.redo()

    # ---- The graph ---------------------------------------------------------------------------------------------

    def get_graph_data(self, obj):
        """The object's measurements, named as the graph and its CSV file name them, rounded to 2 decimal places:
        the height of its bottom above the ground (m), its speed and its vertical (up positive) and horizontal
        velocity (m/s), and its kinetic and gravitational potential energy (J)."""
        return {name: round(value, 2) for name, value in self.scene.measurements(obj).items()}

    # ---- Frame rate --------------------------------------------------------------------------------------------

    def change_fps(self, fps):
        """Run at fps frames a second, stepping the physics by 1/fps seconds each frame."""
        self.FPS = fps
        self.DT = 1 / self.FPS

    def set_to_default_fps(self):
        self.change_fps(DEFAULT_FPS)

    # ---- Saving and opening projects ---------------------------------------------------------------------------

    @staticmethod
    def __project_store():
        # made each time from this module's cursor and db: the app's MySQL connection, which connects the first
        # time it is used
        return ProjectStore(cursor, db)

    def project_exists(self, project_name):
        """Whether saving under this name would replace one of this user's saved projects."""
        return self.__project_store().project_exists(self.username, project_name)

    def save_as_project(self, project_name):
        """Save the scene and its frame rate for this user, replacing any project of theirs with the same name (the
        save window asks first). It all saves or none of it does; an error is raised for the window to show."""
        self.__project_store().save_project(self.username, project_name, self.scene, self.FPS)

    def load_project(self, project_name):
        """Add this user's saved project to the scene and restore the frame rate it was saved with. An error is
        raised for the saved projects page to show."""
        fps = self.__project_store().load_project(self.username, project_name, self.scene)
        if fps is not None:     # otherwise it keeps the default
            self.change_fps(fps)
