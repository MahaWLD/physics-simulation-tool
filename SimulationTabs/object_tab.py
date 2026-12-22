from PyQt5 import QtWidgets

from placement import Placement
from SimulationTabs.diagram import Diagram
from SimulationTabs.number_input import NumberInput, MASS_LIMITS, ELASTICITY_LIMITS, FRICTION_LIMITS
from SimulationTabs.panel import Panel
from theme import set_role


class ObjectTab(Panel):
    """What can be added to the scene."""

    panel_title = "Add"

    def __init__(self, simulation):
        super().__init__()
        self.__simulation = simulation
        self.__initUI()

    def __initUI(self):
        self.hint_label = QtWidgets.QLabel("Choose what to add, then click in the scene to place it.")
        self.hint_label.setWordWrap(True)
        set_role(self.hint_label, "hint")

        self.ball_button = QtWidgets.QPushButton("Ball")
        self.block_button = QtWidgets.QPushButton("Block")
        self.cannon_button = QtWidgets.QPushButton("Cannon")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        for widget in (self.hint_label, self.ball_button, self.block_button, self.cannon_button):
            layout.addWidget(widget)

        self.__button_actions()

    def __button_actions(self):
        self.ball_button.clicked.connect(lambda: self.__open_add_object("ball"))
        self.block_button.clicked.connect(lambda: self.__open_add_object("block"))
        self.cannon_button.clicked.connect(self.__add_cannon)

    def __open_add_object(self, item):
        self.add_object_window = AddObjectWindow(item, self.__simulation)
        self.opened.emit(self.add_object_window)

    def __add_cannon(self):
        self.__simulation.start_placing(
            Placement("cannon", lambda position: self.__simulation.add_cannon(position[0])))


class AddObjectWindow(Panel):
    """The form for adding a ball or a block. It stays open after its button is pressed, so the same object can be placed
    again, and cancelling the placing loses nothing."""

    def __init__(self, obj, simulation):
        """obj: "ball" or "block"."""
        super().__init__()
        self.__object = obj
        self.__simulation = simulation
        self.__placement = None  # the last one this form asked for
        self.panel_title = f"Add {obj}"
        self.__initUI()

    def __initUI(self):
        # The boxes are made in reading order, so Tab moves through them in that order.
        # Their limits suit the scene, which is 32 m wide and 18 m high, with 13 m of space above the ground.
        self.mass_spinbox = NumberInput(self, "Mass", "kg", MASS_LIMITS.minimum, MASS_LIMITS.maximum, value=50,
                                        step=1, decimals=MASS_LIMITS.decimals)
        # the arrows step by about a tenth of the mass: 1 at 50 kg, 0.1 at 5 kg
        self.mass_spinbox.setStepType(QtWidgets.QAbstractSpinBox.AdaptiveDecimalStepType)

        fields = QtWidgets.QFormLayout()
        fields.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        self.mass_label = self.__add_field(fields, "Mass (kg)", self.mass_spinbox)

        if self.__object == "ball":
            self.radius_spinbox = NumberInput(self, "Radius", "m", 0.1, 5, value=1, step=0.1)
            self.radius_label = self.__add_field(fields, "Radius (m)", self.radius_spinbox)
        else:
            self.width_spinbox = NumberInput(self, "Width", "m", 0.1, 30, value=1, step=0.1)
            self.width_label = self.__add_field(fields, "Width (m)", self.width_spinbox)
            self.height_spinbox = NumberInput(self, "Height", "m", 0.1, 12, value=1, step=0.1)
            self.height_label = self.__add_field(fields, "Height (m)", self.height_spinbox)

        # 0 is no bounce and 1 a perfect bounce; above 1 would add energy at each bounce
        self.elasticity_spinbox = NumberInput(self, "Elasticity", "", ELASTICITY_LIMITS.minimum,
                                              ELASTICITY_LIMITS.maximum, value=0.5, step=0.1,
                                              decimals=ELASTICITY_LIMITS.decimals)
        self.elasticity_label = self.__add_field(fields, "Elasticity", self.elasticity_spinbox)

        # 0 is frictionless; the friction between two surfaces is their two values multiplied together
        self.friction_spinbox = NumberInput(self, "Friction", "", FRICTION_LIMITS.minimum, FRICTION_LIMITS.maximum,
                                            value=0.5, step=0.1, decimals=FRICTION_LIMITS.decimals)
        self.friction_label = self.__add_field(fields, "Friction", self.friction_spinbox)

        self.velocity_label = QtWidgets.QLabel("Velocity")
        set_role(self.velocity_label, "heading")

        # velocities in m/s with up and right positive
        self.x_spinbox = NumberInput(self, "Horizontal velocity", "m/s", -50, 50, value=0, step=1)
        self.y_spinbox = NumberInput(self, "Vertical velocity", "m/s", -50, 50, value=0, step=1)
        self.tab, self.x_label, self.y_label = self.__velocity_tab(
            "Horizontal (m/s)", self.x_spinbox, "Vertical (m/s)", self.y_spinbox,
            Diagram("Images/Simulator/Positive direction.png", 64, "Up and right are positive"))

        # the angle is anticlockwise from the positive horizontal
        self.velocity_spinbox = NumberInput(self, "Velocity", "m/s", 0, 50, value=0, step=1)
        self.angle_spinbox = NumberInput(self, "Angle", "°", -360, 360, value=0, step=5)
        self.tab_2, self.velocity_label_2, self.angle_label = self.__velocity_tab(
            "Velocity (m/s)", self.velocity_spinbox, "Angle (°)", self.angle_spinbox,
            Diagram("Images/Simulator/Angle.png", 78, "The angle is measured anticlockwise from the horizontal"))

        self.tabWidget = QtWidgets.QTabWidget()
        self.tabWidget.addTab(self.tab, "Horizontal and vertical")
        self.tabWidget.addTab(self.tab_2, "At an angle")

        self.done_button = QtWidgets.QPushButton(f"Place {self.__object}")
        set_role(self.done_button, "primary")

        self.invalid_label = QtWidgets.QLabel()  # shows what is wrong with the input, if anything
        self.invalid_label.setWordWrap(True)
        set_role(self.invalid_label, "error")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addLayout(fields)
        for widget in (self.velocity_label, self.tabWidget, self.done_button, self.invalid_label):
            layout.addWidget(widget)

        self.first_field = self.mass_spinbox
        self.__button_actions()

    @staticmethod
    def __add_field(form, text, box):
        label = QtWidgets.QLabel(text)
        label.setBuddy(box)
        form.addRow(label, box)
        return label

    @classmethod
    def __velocity_tab(cls, first_text, first_box, second_text, second_box, diagram):
        # two boxes, one above the other, with the diagram beside them
        tab = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout()
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        first_label = cls.__add_field(form, first_text, first_box)
        second_label = cls.__add_field(form, second_text, second_box)
        row = QtWidgets.QHBoxLayout(tab)
        row.addLayout(form, 1)
        row.addWidget(diagram)
        return tab, first_label, second_label

    def __button_actions(self):
        self.done_button.clicked.connect(self.__place)
        self.tabWidget.currentChanged.connect(self.__update_placement)
        boxes = self.findChildren(NumberInput)
        for box in boxes:
            box.lineEdit().returnPressed.connect(self.done_button.click)
            box.valueChanged.connect(self.__update_placement)

        # Tab follows the reading order; the boxes of the tab that isn't showing are skipped
        sizes = [self.radius_spinbox] if self.__object == "ball" else [self.width_spinbox, self.height_spinbox]
        order = [self.mass_spinbox, *sizes, self.elasticity_spinbox, self.friction_spinbox, self.tabWidget.tabBar(),
                 self.x_spinbox, self.y_spinbox, self.velocity_spinbox, self.angle_spinbox, self.done_button]
        for before, after in zip(order, order[1:]):
            self.setTabOrder(before, after)

    def __read(self):
        """The object's data, and whether its velocity is resolved into horizontal and vertical. Raises ValueError with a
        message for the user if a box can't be used."""
        resolved = self.tabWidget.currentWidget() is self.tab   # the velocity is entered in the tab that is showing
        data = {
            "object": self.__object,
            "mass": self.mass_spinbox.read(),
            "elasticity": self.elasticity_spinbox.read(),
            "friction": self.friction_spinbox.read()
        }

        if self.__object == "ball":
            data["radius"] = self.radius_spinbox.read()
        else:
            data["width"] = self.width_spinbox.read()
            data["height"] = self.height_spinbox.read()

        if resolved:
            data["initial_velocity_x"] = self.x_spinbox.read()
            data["initial_velocity_y"] = self.y_spinbox.read()
        else:
            data["initial_velocity"] = self.velocity_spinbox.read()
            data["velocity_angle"] = self.angle_spinbox.read()
        return data, resolved

    def __is_placing(self):
        return self.__placement is not None and self.__simulation.placing is self.__placement

    def __place(self):
        # check every box before asking for a place in the scene, so the user can correct any mistake
        try:
            data, resolved = self.__read()
        except ValueError as ve:
            if self.__is_placing():     # a click would add the object as it was before the mistake
                self.__simulation.cancel_placing()
            self.invalid_label.setText(str(ve))
            return

        self.invalid_label.setText("")
        self.__start_placing(data, resolved)

    def __start_placing(self, data, resolved):
        # the simulator page calls __add once the user clicks in the scene
        self.__placement = Placement(
            self.__object, lambda position: self.__add({**data, "position": position}, resolved),
            radius=data.get("radius"), width=data.get("width"), height=data.get("height"))
        self.__simulation.start_placing(self.__placement)

    def __update_placement(self):
        # a change made while the object is waiting to be placed applies to it, and to its outline in the scene
        if not self.__is_placing():
            return
        try:
            data, resolved = self.__read()
        except ValueError:
            return  # a number is still being typed
        announced = self.__placement.announced
        self.__start_placing(data, resolved)
        self.__placement.announced = announced  # the user has already been told to click in the scene

    def __add(self, data, resolved):
        try:
            self.__simulation.add_object(data, resolved=resolved)
        except Exception as e:  # unexpected: show the reason in the form instead of failing silently
            self.invalid_label.setText(f"Could not add the {self.__object}: {e}")
