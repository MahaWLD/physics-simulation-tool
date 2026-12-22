from PyQt5.QtWidgets import QWidget
from PyQt5 import QtCore, QtGui, QtWidgets

from placement import Placement
from SimulationTabs.number_input import NumberInput, MASS_LIMITS, ELASTICITY_LIMITS, FRICTION_LIMITS


class ObjectTab(QWidget):
    def __init__(self, simulation):
        super().__init__()
        self.__WIDTH, self.__HEIGHT = 750, 200
        self.__simulation = simulation
        self.__initUI()

    def __initUI(self):
        self.resize(self.__WIDTH, self.__HEIGHT)
        self.setStyleSheet("background-color: #b4cede")
        self.setGeometry(550, 750, self.__WIDTH, self.__HEIGHT)
        self.setWindowTitle("Object Tab")

        self.horizontalLayout = QtWidgets.QHBoxLayout(self)

        self.tabWidget = QtWidgets.QTabWidget(self)

        self.tab = QtWidgets.QWidget()

        self.scrollArea = QtWidgets.QScrollArea(self.tab)
        self.scrollArea.setGeometry(QtCore.QRect(10, 10, 710, 130))
        self.scrollArea.setWidgetResizable(True)

        self.scrollAreaWidgetContents = QtWidgets.QWidget()
        self.scrollAreaWidgetContents.setEnabled(True)
        self.scrollAreaWidgetContents.setGeometry(QtCore.QRect(0, 0, 708, 128))

        self.horizontalLayout_2 = QtWidgets.QHBoxLayout(self.scrollAreaWidgetContents)

        self.object_button1 = QtWidgets.QPushButton(self.scrollAreaWidgetContents)
        self.object_button1.setStyleSheet("background-color: #d1dbe3")

        self.horizontalLayout_2.addWidget(self.object_button1)

        self.object_button2 = QtWidgets.QPushButton(self.scrollAreaWidgetContents)
        self.object_button2.setStyleSheet("background-color: #d1dbe3")

        self.horizontalLayout_2.addWidget(self.object_button2)

        self.object_button3 = QtWidgets.QPushButton(self.scrollAreaWidgetContents)
        self.object_button3.setStyleSheet("background-color: #d1dbe3")

        self.horizontalLayout_2.addWidget(self.object_button3)

        self.scrollArea.setWidget(self.scrollAreaWidgetContents)

        self.tabWidget.addTab(self.tab, "")

        self.tab_2 = QtWidgets.QWidget()

        self.scrollArea_2 = QtWidgets.QScrollArea(self.tab_2)
        self.scrollArea_2.setGeometry(QtCore.QRect(10, 10, 710, 130))
        self.scrollArea_2.setWidgetResizable(True)

        self.scrollAreaWidgetContents_2 = QtWidgets.QWidget()
        self.scrollAreaWidgetContents_2.setEnabled(True)
        self.scrollAreaWidgetContents_2.setGeometry(QtCore.QRect(0, 0, 708, 128))

        self.horizontalLayout_3 = QtWidgets.QHBoxLayout(self.scrollAreaWidgetContents_2)

        self.model1 = QtWidgets.QPushButton(self.scrollAreaWidgetContents_2)
        self.model1.setStyleSheet("background-color: #d1dbe3")

        self.horizontalLayout_3.addWidget(self.model1)

        self.model2 = QtWidgets.QPushButton(self.scrollAreaWidgetContents_2)
        self.model2.setStyleSheet("background-color: #d1dbe3")

        self.horizontalLayout_3.addWidget(self.model2)

        self.model3 = QtWidgets.QPushButton(self.scrollAreaWidgetContents_2)
        self.model3.setStyleSheet("background-color: #d1dbe3")

        self.horizontalLayout_3.addWidget(self.model3)

        self.scrollArea_2.setWidget(self.scrollAreaWidgetContents_2)

        self.tabWidget.addTab(self.tab_2, "")

        self.horizontalLayout.addWidget(self.tabWidget)

        self.object_button1.setText("Ball")
        self.object_button2.setText("Block")
        self.object_button3.setText("")

        self.model1.setText("Cannon")
        self.model2.setText("")
        self.model3.setText("")

        self.tabWidget.setTabText(0, "Objects")
        self.tabWidget.setTabText(1, "Prebuilt Models")

        self.__button_actions()

    def __button_actions(self):
        self.object_button1.clicked.connect(lambda: self.__open_add_object("ball"))
        self.object_button2.clicked.connect(lambda: self.__open_add_object("block"))
        self.model1.clicked.connect(self.__add_cannon)

    def __open_add_object(self, item):
        self.add_object_window = AddObjectWindow(item, self.__simulation)
        self.add_object_window.show()
        self.close()

    def __add_cannon(self):
        self.close()
        self.__simulation.start_placing(
            Placement("cannon", lambda position: self.__simulation.add_cannon(position[0])))


class AddObjectWindow(QWidget):
    def __init__(self, obj, simulation):
        super().__init__()
        self.__WIDTH, self.__HEIGHT = 520, 450
        self.__object = obj
        self.__simulation = simulation
        self.__initUI()

    @staticmethod
    def __label(parent, text, geometry, font_size):
        label = QtWidgets.QLabel(text, parent)
        label.setGeometry(geometry)
        font = QtGui.QFont()
        font.setPointSize(font_size)
        label.setFont(font)
        return label

    @staticmethod
    def __done_button(parent):
        button = QtWidgets.QPushButton("Done", parent)
        button.setGeometry(QtCore.QRect(365, 10, 80, 31))
        font = QtGui.QFont()
        font.setPointSize(14)
        button.setFont(font)
        button.setStyleSheet("background-color: rgb(96, 220, 137);")
        return button

    def __initUI(self):
        self.resize(self.__WIDTH, self.__HEIGHT)
        self.setWindowTitle("Add object")

        self.add_object_label = QtWidgets.QLabel(self)
        self.add_object_label.setGeometry(QtCore.QRect(10, 20, 500, 51))
        font = QtGui.QFont()
        font.setPointSize(24)
        font.setBold(True)
        font.setWeight(75)
        self.add_object_label.setFont(font)
        self.add_object_label.setAlignment(QtCore.Qt.AlignCenter)
        self.add_object_label.setText("Add " + str(self.__object))

        # The boxes are made in reading order, so Tab moves through them in that order.
        # Their limits suit the scene, which is 32 m wide and 18 m high (1600 x 900 pixels at 50 pixels per metre),
        # with 13 m of space above the ground. Sizes are in metres, as the simulation uses them.
        left_label, left_box, right_label, right_box = 30, 140, 280, 380  # x positions of the two columns

        self.mass_label = self.__label(self, "Mass (kg):", QtCore.QRect(left_label, 98, 105, 30), 14)
        self.mass_spinbox = NumberInput(self, "Mass", "kg", MASS_LIMITS.minimum, MASS_LIMITS.maximum, value=50,
                                        step=1, decimals=MASS_LIMITS.decimals)
        # the arrows step by about a tenth of the mass: 1 at 50 kg, 0.1 at 5 kg
        self.mass_spinbox.setStepType(QtWidgets.QAbstractSpinBox.AdaptiveDecimalStepType)
        self.mass_spinbox.setGeometry(QtCore.QRect(left_box, 98, 125, 30))  # wide enough for 9999.999

        # 0 is no bounce and 1 a perfect bounce; above 1 would add energy at each bounce
        self.elasticity_label = self.__label(self, "Elasticity:", QtCore.QRect(right_label, 98, 95, 30), 14)
        self.elasticity_spinbox = NumberInput(self, "Elasticity", "", ELASTICITY_LIMITS.minimum,
                                              ELASTICITY_LIMITS.maximum, value=0.5, step=0.1,
                                              decimals=ELASTICITY_LIMITS.decimals)
        self.elasticity_spinbox.setGeometry(QtCore.QRect(right_box, 98, 110, 30))

        if self.__object == "ball":
            self.radius_label = self.__label(self, "Radius (m):", QtCore.QRect(left_label, 138, 105, 30), 14)
            self.radius_spinbox = NumberInput(self, "Radius", "m", 0.1, 5, value=1, step=0.1)
            self.radius_spinbox.setGeometry(QtCore.QRect(left_box, 138, 125, 30))
        else:
            self.width_label = self.__label(self, "Width (m):", QtCore.QRect(left_label, 138, 105, 30), 14)
            self.width_spinbox = NumberInput(self, "Width", "m", 0.1, 30, value=1, step=0.1)
            self.width_spinbox.setGeometry(QtCore.QRect(left_box, 138, 125, 30))

        # 0 is frictionless; the friction between two surfaces is their two values multiplied together
        self.friction_label = self.__label(self, "Friction:", QtCore.QRect(right_label, 138, 95, 30), 14)
        self.friction_spinbox = NumberInput(self, "Friction", "", FRICTION_LIMITS.minimum, FRICTION_LIMITS.maximum,
                                            value=0.5, step=0.1, decimals=FRICTION_LIMITS.decimals)
        self.friction_spinbox.setGeometry(QtCore.QRect(right_box, 138, 110, 30))

        if self.__object != "ball":
            self.height_label = self.__label(self, "Height (m):", QtCore.QRect(left_label, 178, 105, 30), 14)
            self.height_spinbox = NumberInput(self, "Height", "m", 0.1, 12, value=1, step=0.1)
            self.height_spinbox.setGeometry(QtCore.QRect(left_box, 178, 125, 30))

        self.velocity_label = self.__label(self, "Velocity:", QtCore.QRect(30, 226, 200, 30), 14)

        self.tabWidget = QtWidgets.QTabWidget(self)
        self.tabWidget.setGeometry(QtCore.QRect(30, 262, 460, 125))

        # velocities in m/s with up and right positive
        self.tab = QtWidgets.QWidget()

        self.x_label = self.__label(self.tab, "Horizontal (m/s):", QtCore.QRect(15, 10, 140, 30), 12)
        self.y_label = self.__label(self.tab, "Vertical (m/s):", QtCore.QRect(15, 50, 140, 30), 12)

        self.positive_direction_image = QtWidgets.QLabel(self.tab)
        self.positive_direction_image.setGeometry(QtCore.QRect(160, 10, 70, 70))
        self.positive_direction_image.setPixmap(QtGui.QPixmap("Images/Simulator/Positive direction.png"))
        self.positive_direction_image.setScaledContents(True)

        self.x_spinbox = NumberInput(self.tab, "Horizontal velocity", "m/s", -50, 50, value=0, step=1)
        self.x_spinbox.setGeometry(QtCore.QRect(240, 10, 110, 30))
        self.y_spinbox = NumberInput(self.tab, "Vertical velocity", "m/s", -50, 50, value=0, step=1)
        self.y_spinbox.setGeometry(QtCore.QRect(240, 50, 110, 30))

        self.done_button = self.__done_button(self.tab)

        self.tabWidget.addTab(self.tab, "Horizontal and vertical")

        # the angle is anticlockwise from the positive horizontal
        self.tab_2 = QtWidgets.QWidget()

        self.velocity_label_2 = self.__label(self.tab_2, "Velocity (m/s):", QtCore.QRect(15, 10, 130, 30), 12)
        self.angle_label = self.__label(self.tab_2, "Angle (°):", QtCore.QRect(15, 50, 130, 30), 12)

        self.angle_image = QtWidgets.QLabel(self.tab_2)
        self.angle_image.setGeometry(QtCore.QRect(150, 20, 77, 45))
        self.angle_image.setPixmap(QtGui.QPixmap("Images/Simulator/Angle.png"))
        self.angle_image.setScaledContents(True)

        self.velocity_spinbox = NumberInput(self.tab_2, "Velocity", "m/s", 0, 50, value=0, step=1)
        self.velocity_spinbox.setGeometry(QtCore.QRect(240, 10, 110, 30))
        self.angle_spinbox = NumberInput(self.tab_2, "Angle", "°", -360, 360, value=0, step=5)
        self.angle_spinbox.setGeometry(QtCore.QRect(240, 50, 110, 30))

        self.done_button_2 = self.__done_button(self.tab_2)

        self.tabWidget.addTab(self.tab_2, "At an angle")

        self.invalid_label = QtWidgets.QLabel(self)  # shows what is wrong with the input, if anything
        self.invalid_label.setGeometry(QtCore.QRect(30, 392, 460, 44))
        font = QtGui.QFont()
        font.setPointSize(11)
        self.invalid_label.setFont(font)
        self.invalid_label.setStyleSheet("color: red")
        self.invalid_label.setWordWrap(True)  # room for two lines, e.g. when the object can't be added

        self.__button_actions()

    def __button_actions(self):
        self.done_button.clicked.connect(self.__collect_data)
        self.done_button_2.clicked.connect(self.__collect_data)

    def __collect_data(self):
        button = self.sender()
        resolved = button == self.done_button  # which tab's Done button was pressed

        # check every box before closing the form, so the user can correct any mistake
        try:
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
        except ValueError as ve:
            self.invalid_label.setText(str(ve))  # keep the form open
            return

        self.invalid_label.setText("")
        self.close()
        # the simulator page calls __add once the user clicks in the scene
        self.__simulation.start_placing(
            Placement(self.__object, lambda position: self.__add({**data, "position": position}, resolved),
                      radius=data.get("radius"), width=data.get("width"), height=data.get("height")))

    def __add(self, data, resolved):
        try:
            self.__simulation.add_object(data, resolved=resolved)
        except Exception as e:  # unexpected: reopen the form with the reason instead of failing silently
            self.invalid_label.setText(f"Could not add the {self.__object}: {e}")
            self.show()
