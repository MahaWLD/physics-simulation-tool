from PyQt5.QtWidgets import QWidget
from PyQt5 import QtCore, QtGui, QtWidgets

from SimulationTabs.number_input import NumberInput


class ProjectileInput(QWidget):
    def __init__(self, simulation, cannon):
        super().__init__()
        self.__WIDTH, self.__HEIGHT = 345, 300
        self.__simulation = simulation
        self.__cannon = cannon  # the scene finds its projectile when it fires
        self.__initUI()

    def __initUI(self):
        self.resize(self.__WIDTH, self.__HEIGHT)
        self.setStyleSheet("background-color: #d1dbe3")
        self.setWindowTitle("Projectile input")

        self.angle_label = QtWidgets.QLabel(self)
        self.angle_label.setGeometry(QtCore.QRect(20, 20, 185, 31))
        font = QtGui.QFont()
        font.setPointSize(14)
        self.angle_label.setFont(font)

        # anticlockwise from the positive horizontal: 0° fires to the right and 90° straight up; past 90° the
        # cannon's picture would be drawn upside down, so it stops there; it starts at the cannon's current angle,
        # so leaving it as it is keeps the cannon where it is
        self.angle_spinbox = NumberInput(self, "Angle", "°", 0, 90, value=self.__cannon.angle_degrees, step=5)
        self.angle_spinbox.setGeometry(QtCore.QRect(215, 20, 110, 31))

        self.initial_velocity_label = QtWidgets.QLabel(self)
        self.initial_velocity_label.setGeometry(QtCore.QRect(20, 60, 185, 31))
        font = QtGui.QFont()
        font.setPointSize(14)
        self.initial_velocity_label.setFont(font)

        # 0 m/s rotates the cannon without firing
        # starts at 10 m/s so Done fires straight away; 0 only rotates the cannon
        self.initial_velocity_spinbox = NumberInput(self, "Initial velocity", "m/s", 0, 50, value=10, step=1)
        self.initial_velocity_spinbox.setGeometry(QtCore.QRect(215, 60, 110, 31))

        self.invalid_label = QtWidgets.QLabel(self)
        self.invalid_label.setGeometry(QtCore.QRect(20, 212, 305, 36))
        font = QtGui.QFont()
        font.setPointSize(11)
        self.invalid_label.setFont(font)
        self.invalid_label.setStyleSheet("color: red")
        self.invalid_label.setWordWrap(True)  # room for two lines, e.g. when the launch fails

        self.confirm_button_box = QtWidgets.QDialogButtonBox(self)
        self.confirm_button_box.setGeometry(QtCore.QRect(90, 252, 165, 41))
        self.confirm_button_box.setStyleSheet("background-color: #ffffff")
        self.confirm_button_box.setStandardButtons(QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Ok)

        self.positive_direction_image = QtWidgets.QLabel(self)
        self.positive_direction_image.setGeometry(QtCore.QRect(60, 100, 111, 110))
        self.positive_direction_image.setText("")
        self.positive_direction_image.setPixmap(
            QtGui.QPixmap("Images/Simulator/Positive direction.png"))

        self.angle_direction_image = QtWidgets.QLabel(self)
        self.angle_direction_image.setGeometry(QtCore.QRect(180, 100, 81, 61))
        self.angle_direction_image.setText("")
        self.angle_direction_image.setPixmap(QtGui.QPixmap("Images/Simulator/Angle.png"))
        self.angle_direction_image.setScaledContents(True)

        self.angle_label.setText("Angle (°):")
        self.initial_velocity_label.setText("Initial velocity (m/s):")

        self.__button_actions()

    def __button_actions(self):
        self.confirm_button_box.accepted.connect(self.__save)
        self.confirm_button_box.rejected.connect(self.close)

    def __save(self):
        # check both boxes before using either, so the cannon isn't rotated when the velocity can't be used
        try:
            angle = self.angle_spinbox.read()
            initial_velocity = self.initial_velocity_spinbox.read()
        except ValueError as ve:  # keep the form open
            self.invalid_label.setText(str(ve))
            return

        try:
            if angle != self.__cannon.angle_degrees:  # the picture is turned pixel by pixel for each new angle
                self.__simulation.scene.aim(self.__cannon, angle)
            if initial_velocity > 0:
                self.__simulation.launch_projectile(self.__cannon, self.__cannon.angle_degrees, initial_velocity)
        except Exception as e:
            self.invalid_label.setText(f"Could not launch the projectile: {e}")
            return

        self.invalid_label.setText("")
        self.close()
