"""The simulator's scene, and what the simulator page and its windows do to it.

Simulation is a thin layer over the parts that do the work:
 - scene: the physics, in SI units: metres with y up from the bottom of the scene (engine.Scene)
 - transform: the one conversion between screen pixels and metres (scene_drawing.ScreenTransform)
 - history: undo and redo (history.History)
 - drawer: draws the scene and the velocity and force arrows (scene_drawing.SceneDrawer)
 - ProjectStore: saves and opens projects in the database (projects.py)

It adds what belongs to the simulator rather than the physics: whether it is running, its frame rate and speed, the
object waiting to be placed, the point that restart goes back to, and the user whose projects it saves and opens.
"""
from database import cursor, db
from engine import PLANET_GRAVITY, MovableObject, Scene, resolve_vector
from history import History
from projects import ProjectStore
from scene_drawing import PIXELS_PER_METRE, SceneDrawer, ScreenTransform

DEFAULT_FPS = 60

# The physics always moves in steps of this many seconds, whatever the frame rate, so the frame rate can't change the
# results. It is small enough to keep a thrown ball within 1 cm of the equations of motion after a second. At 10, 20,
# 30, 50, 60 and 100 FPS a frame is a whole number of steps.
TIME_STEP = 1 / 600

# the speeds the simulation can be watched at, in the order the speed button goes through them, and what each is called
SPEEDS = {1: "1", 1 / 2: "1/2", 1 / 4: "1/4", 1 / 10: "1/10"}

# the graph and its CSV file have a sample every 0.02 seconds of simulated time, whatever the frame rate
STEPS_PER_SAMPLE = 12


class Simulation:
    DT = TIME_STEP

    def __init__(self, width, height, window, username):
        self.WIDTH, self.HEIGHT = width, height  # in pixels
        self.window = window    # the pygame surface the scene is drawn on, which the simulator page shows
        self.username = username
        # the name it was saved or opened with, or None, and whether the user has changed anything that saving would keep
        # since then. Objects moving as the simulation runs doesn't count: only what the user does
        self.project_name = None
        self.has_unsaved_changes = False

        # pause by default
        self.resume = False

        # how many times a second the screen is redrawn
        self.FPS = DEFAULT_FPS
        # how fast simulated time passes on screen: 1 is real time and 1/2 is half as fast. It isn't saved with projects
        self.speed = 1
        # simulated time, in seconds, left over from earlier frames because it was less than a whole step
        self.__time_owed = 0.0

        # the scene fills the window: 1600 by 900 pixels at 50 pixels to the metre is 32 by 18 metres
        self.scene = Scene(width / PIXELS_PER_METRE, height / PIXELS_PER_METRE)
        self.transform = ScreenTransform.for_scene(self.scene)
        self.history = History(self.scene)
        self.drawer = SceneDrawer(self.transform)

        # the new object or cannon waiting for the user to click where it goes (a placement.Placement), or None
        self.placing = None

        # the scene as it was when play was last pressed, for restart to go back to; None until play is pressed
        self.__restart_point = None

    @property
    def objects(self):
        """The balls, blocks and projectiles in the scene, in the order they were added, as a new list."""
        return self.scene.objects

    @property
    def simulated_time(self):
        """In seconds. It only advances while the simulation runs."""
        return self.scene.time

    # ---- Adding and removing objects -------------------------------------------------------------------------

    def start_placing(self, placement):
        """Wait for the user to click where a new object or cannon goes, instead of any that was already waiting. The
        simulation can carry on meanwhile: the simulator page handles the click, or Esc to cancel."""
        self.placing = placement

    def place_at(self, position):
        """Add the object or cannon that is waiting, where the user clicked, in screen pixels."""
        placement, self.placing = self.placing, None
        placement.add(position)

    def cancel_placing(self):
        """Forget the object or cannon that is waiting, and return a short message saying so."""
        kind, self.placing = self.placing.kind, None
        return f"Cancelled: the {kind} wasn't added"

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

        self.has_unsaved_changes = True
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
        self.has_unsaved_changes = True
        return self.scene.add_cannon(x)

    def find_object(self, name):
        """The ball, block or projectile in the scene with this name, or None if it is no longer in the scene."""
        obj = self.scene.find(name)
        return obj if isinstance(obj, MovableObject) else None

    def delete_object(self, obj):
        """Delete a ball, block or projectile from the scene, and record it for undo."""
        self.history.delete(obj)
        self.has_unsaved_changes = True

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
        self.has_unsaved_changes = True

    def remove_all_forces(self, obj):
        """Remove the object's applied force, and record it for undo."""
        self.history.clear_forces(obj)
        self.has_unsaved_changes = True

    def edit_object_properties(self, obj, data):
        """Change any of the mass (kg), elasticity and friction given in data, and record the change for undo. A
        boundary, such as the platform, has an elasticity and friction but no mass."""
        self.history.edit_properties(obj, **{name: data[name] for name in ("mass", "elasticity", "friction")
                                             if name in data})
        self.has_unsaved_changes = True

    # ---- Gravity -----------------------------------------------------------------------------------------------

    def edit_gravitational_acceleration(self, acceleration):
        """Set the scene's gravitational acceleration, in m/s² downwards."""
        if acceleration != self.scene.gravity:
            self.has_unsaved_changes = True     # it is saved with the project
        self.scene.gravity = acceleration

    def get_current_gravitational_acceleration(self):
        """The gravitational acceleration the scene is using now, in m/s², positive downwards."""
        return self.scene.gravity

    @staticmethod
    def get_gravitational_acceleration(planet):
        """A planet's gravitational acceleration in m/s² downwards: Earth, Moon, Mars or Jupiter."""
        return PLANET_GRAVITY[planet]

    # ---- Cannons -----------------------------------------------------------------------------------------------

    def aim_cannon(self, cannon, angle):
        """Point the cannon at angle degrees, anticlockwise from the positive horizontal, without firing it."""
        self.scene.aim(cannon, angle)
        self.has_unsaved_changes = True

    def launch_projectile(self, cannon, angle, initial_velocity):
        """Aim the cannon at angle degrees, anticlockwise from the positive horizontal, and fire its projectile from
        its barrel at initial_velocity m/s in that direction, wherever the projectile was before."""
        self.scene.reload(cannon)   # or the speed of one already in the air would be added to
        self.scene.launch(cannon, angle, initial_velocity)
        self.has_unsaved_changes = True

    def reload_cannon(self, cannon):
        """Put the cannon's projectile back in its barrel, at rest and level."""
        self.scene.reload(cannon)

    # ---- Running and restarting --------------------------------------------------------------------------------

    def step(self):
        """Advance the physics by one time step, with every object's applied force acting on it. The simulated time
        advances with it."""
        self.scene.step(self.DT)

    def advance_frame(self, record_sample=None):
        """Advance the physics by one frame, 1/FPS seconds (less in slow motion), in as many time steps as that takes.
        The simulator page calls this once a frame while the simulation runs. When a frame isn't a whole number of
        steps, the time left over is carried into the next one, so the simulation runs at the same speed at any frame
        rate. Slow motion takes the same steps over more frames, so it doesn't change the results.

        record_sample is called with no arguments each time a sample is due for the graph, with the scene as it is at
        that moment. The first is due before anything has moved."""
        self.__time_owed += self.speed / self.FPS
        # the small allowance stops rounding error from putting off a step that is due
        steps = int(self.__time_owed / self.DT + 1e-6)
        for _ in range(steps):
            if record_sample is not None and round(self.simulated_time / self.DT) % STEPS_PER_SAMPLE == 0:
                record_sample()
            self.step()
        self.__time_owed -= steps * self.DT

    def save_restart_point(self):
        """Remember the scene as it is now, for restart to go back to. The simulator page calls this when play is
        pressed."""
        self.__restart_point = self.scene.snapshot()

    def restart(self):
        """Put the scene back exactly as it was when play was last pressed: its objects, where they were and how
        they were moving, its cannons, its gravity and the simulated time. Objects still in the scene are updated
        in place. Until play has been pressed nothing has run, so there is nothing to go back to."""
        if self.__restart_point is not None:
            if self.__restart_point.gravity != self.scene.gravity:
                self.has_unsaved_changes = True     # the project may have been saved with the gravity it had until now
            self.scene.restore(self.__restart_point)
            self.__time_owed = 0.0

    # ---- Undo and redo -----------------------------------------------------------------------------------------

    def can_undo(self):
        """Whether there is an action to undo, for fading out the undo button."""
        return self.history.can_undo()

    def can_redo(self):
        """Whether there is an undone action to redo, for fading out the redo button."""
        return self.history.can_redo()

    def undo_action(self):
        """Undo the newest action, and return a short message saying what happened, such as "Undid: add Ball 1"."""
        self.has_unsaved_changes = self.has_unsaved_changes or self.can_undo()
        return self.history.undo()

    def redo_action(self):
        """Redo the oldest undone action, and return a short message saying what happened."""
        self.has_unsaved_changes = self.has_unsaved_changes or self.can_redo()
        return self.history.redo()

    # ---- The graph ---------------------------------------------------------------------------------------------

    def get_graph_data(self, obj):
        """The object's measurements, named as the graph and its CSV file name them, rounded to 2 decimal places:
        the height of its bottom above the ground (m), its speed and its vertical (up positive) and horizontal
        velocity (m/s), and its kinetic and gravitational potential energy (J)."""
        return {name: round(value, 2) for name, value in self.scene.measurements(obj).items()}

    # ---- Frame rate and speed ----------------------------------------------------------------------------------

    def change_fps(self, fps):
        """Redraw the screen fps times a second. The physics keeps its own time step, so its results don't change."""
        if fps != self.FPS:
            self.has_unsaved_changes = True     # it is saved with the project
        self.FPS = fps

    def set_to_default_fps(self):
        self.change_fps(DEFAULT_FPS)

    @property
    def speed_name(self):
        """The speed as the simulator shows it, such as "1/4"."""
        return SPEEDS[self.speed]

    def change_to_next_speed(self):
        """Go to the next slower speed, or from the slowest back to normal."""
        speeds = list(SPEEDS)
        self.speed = speeds[(speeds.index(self.speed) + 1) % len(speeds)]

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
        """Save the scene, its gravity and its frame rate for this user, replacing any project of theirs with the
        same name (the save window asks first). It all saves or none of it does; an error is raised for the window to
        show."""
        self.__project_store().save_project(self.username, project_name, self.scene, self.FPS)
        self.project_name = project_name
        self.has_unsaved_changes = False

    def load_project(self, project_name):
        """Add this user's saved project to the scene and restore the gravity and frame rate it was saved with. An
        error is raised for the saved projects page to show."""
        fps = self.__project_store().load_project(self.username, project_name, self.scene)
        if fps is not None:     # otherwise it keeps the default
            self.change_fps(fps)
        self.project_name = project_name
        self.has_unsaved_changes = False
