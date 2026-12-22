from PyQt5 import QtWidgets

from SimulationTabs.diagram import Diagram
from SimulationTabs.number_input import NumberInput
from SimulationTabs.panel import Panel
from theme import set_role


class ProjectileInput(Panel):
    """The form for aiming and firing a cannon. It stays open, so the cannon can be fired again."""

    panel_title = "Aim and fire"

    def __init__(self, simulation, cannon):
        super().__init__()
        self.__simulation = simulation
        self.__cannon = cannon  # the scene finds its projectile when it fires
        self.__initUI()

    def __initUI(self):
        # anticlockwise from the positive horizontal: 0° fires to the right and 90° straight up; past 90° the
        # cannon's picture would be drawn upside down, so it stops there; it starts at the cannon's current angle,
        # so leaving it as it is keeps the cannon where it is
        self.angle_spinbox = NumberInput(self, "Angle", "°", 0, 90, value=self.__cannon.angle_degrees, step=5)
        self.angle_label = QtWidgets.QLabel("Angle (°)")
        self.angle_label.setBuddy(self.angle_spinbox)

        # starts at 10 m/s so Fire works straight away; 0 only turns the cannon
        self.initial_velocity_spinbox = NumberInput(self, "Initial velocity", "m/s", 0, 50, value=10, step=1)
        self.initial_velocity_label = QtWidgets.QLabel("Initial velocity (m/s)")
        self.initial_velocity_label.setBuddy(self.initial_velocity_spinbox)

        fields = QtWidgets.QFormLayout()
        fields.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        fields.addRow(self.angle_label, self.angle_spinbox)
        fields.addRow(self.initial_velocity_label, self.initial_velocity_spinbox)

        diagram = Diagram("Images/Simulator/Angle.png", 100, "The angle is measured anticlockwise from the horizontal")

        self.fire_button = QtWidgets.QPushButton("Fire")
        self.fire_button.setToolTip("Turn the cannon to this angle and fire it")
        set_role(self.fire_button, "primary")
        self.aim_button = QtWidgets.QPushButton("Aim only")
        self.aim_button.setToolTip("Turn the cannon to this angle without firing it")
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self.fire_button, 1)
        buttons.addWidget(self.aim_button, 1)

        self.invalid_label = QtWidgets.QLabel()  # shows what is wrong, if anything
        self.invalid_label.setWordWrap(True)
        set_role(self.invalid_label, "error")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addLayout(fields)
        layout.addWidget(diagram)
        layout.addLayout(buttons)
        layout.addWidget(self.invalid_label)

        self.first_field = self.angle_spinbox
        self.__button_actions()

    def __button_actions(self):
        self.fire_button.clicked.connect(self.__fire)
        self.aim_button.clicked.connect(self.__aim_only)
        for box in (self.angle_spinbox, self.initial_velocity_spinbox):
            box.lineEdit().returnPressed.connect(self.fire_button.click)

    def __fire(self):
        # check both boxes before using either, so the cannon isn't turned when the velocity can't be used
        try:
            angle = self.angle_spinbox.read()
            initial_velocity = self.initial_velocity_spinbox.read()
        except ValueError as ve:
            self.invalid_label.setText(str(ve))
            return
        self.__use(angle, initial_velocity)

    def __aim_only(self):
        try:
            angle = self.angle_spinbox.read()
        except ValueError as ve:
            self.invalid_label.setText(str(ve))
            return
        self.__use(angle, 0)

    def __use(self, angle, initial_velocity):
        if not any(cannon is self.__cannon for cannon in self.__simulation.scene.models):
            # e.g. it was added after play was pressed, and restart took it away
            self.invalid_label.setText(f"{self.__cannon.name} is no longer in the scene")
            return

        try:
            if angle != self.__cannon.angle_degrees:  # so the picture isn't turned again for nothing
                self.__simulation.aim_cannon(self.__cannon, angle)
            if initial_velocity > 0:
                self.__simulation.launch_projectile(self.__cannon, self.__cannon.angle_degrees, initial_velocity)
        except Exception as e:
            self.invalid_label.setText(f"Could not launch the projectile: {e}")
            return

        self.invalid_label.setText("")
