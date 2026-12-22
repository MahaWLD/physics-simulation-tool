import math

from PyQt5.QtWidgets import QWidget
from PyQt5 import QtCore, QtGui, QtWidgets

from engine import Cannon
from SimulationTabs.number_input import NumberInput, MASS_LIMITS, ELASTICITY_LIMITS, FRICTION_LIMITS


class SceneObjectProperties(QWidget):
    def __init__(self, simulation):
        super().__init__()
        self.__WIDTH, self.__HEIGHT = 330, 590
        self.__simulation = simulation
        self.__shown_values = {}  # what each property box was last set to (see __edit_properties)
        self.__shown_gravity = None  # likewise for the gravitational acceleration box
        self.__initIU()
        self.__update_object_combobox()

        # objects come and go while the panel is open (added, deleted, undone, or off the screen), so compare
        # the list with the scene a few times a second and refresh it when they differ
        self.__list_refresh_timer = QtCore.QTimer(self)
        self.__list_refresh_timer.setInterval(250)
        self.__list_refresh_timer.timeout.connect(self.__refresh_list_if_scene_changed)

    def showEvent(self, event):
        super().showEvent(event)
        self.__show_scene_gravity()  # it may have changed while the panel was closed
        self.__refresh_list_if_scene_changed()
        self.__list_refresh_timer.start()

    def closeEvent(self, event):
        self.__list_refresh_timer.stop()
        super().closeEvent(event)

    def __initIU(self):
        self.setGeometry(100, 100, self.__WIDTH, self.__HEIGHT)
        self.setWindowTitle("Properties")

        self.groupBox = QtWidgets.QGroupBox(self)
        self.groupBox.setGeometry(QtCore.QRect(16, 16, 298, 146))
        self.groupBox.setStyleSheet("background-color:#7bb2e3")

        self.scene_properties_label = QtWidgets.QLabel(self.groupBox)
        self.scene_properties_label.setGeometry(QtCore.QRect(0, 0, 298, 38))
        font = QtGui.QFont()
        font.setPointSize(12)
        font.setBold(True)
        font.setWeight(75)
        self.scene_properties_label.setFont(font)
        self.scene_properties_label.setAlignment(QtCore.Qt.AlignCenter)

        # the label is too long to share a line with its box, so the box goes underneath
        self.gravitational_acceleration_label = QtWidgets.QLabel(self.groupBox)
        self.gravitational_acceleration_label.setGeometry(QtCore.QRect(12, 38, 274, 22))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.gravitational_acceleration_label.setFont(font)

        self.gravitational_acceleration_spinbox = QtWidgets.QDoubleSpinBox(self.groupBox)
        self.gravitational_acceleration_spinbox.setGeometry(QtCore.QRect(12, 63, 124, 24))
        font = QtGui.QFont()
        font.setPointSize(10)
        self.gravitational_acceleration_spinbox.setFont(font)
        self.gravitational_acceleration_spinbox.setStyleSheet("background-color: #d1dbe3")
        self.gravitational_acceleration_spinbox.setRange(0, 100)  # Jupiter's is 23.1 m/s²
        self.gravitational_acceleration_spinbox.setDecimals(2)
        self.gravitational_acceleration_spinbox.setSingleStep(0.1)
        self.gravitational_acceleration_spinbox.setSuffix(" m/s²")

        self.earth_gravitational_acceleration_button = QtWidgets.QPushButton(self.groupBox)
        self.earth_gravitational_acceleration_button.setGeometry(QtCore.QRect(12, 99, 64, 31))
        self.earth_gravitational_acceleration_button.setStyleSheet("background-color: rgb(96, 220, 137);")

        self.moon_gravitational_acceleration_button = QtWidgets.QPushButton(self.groupBox)
        self.moon_gravitational_acceleration_button.setGeometry(QtCore.QRect(82, 99, 64, 31))
        self.moon_gravitational_acceleration_button.setStyleSheet("background-color: white")

        self.mars_gravitational_acceleration_button = QtWidgets.QPushButton(self.groupBox)
        self.mars_gravitational_acceleration_button.setGeometry(QtCore.QRect(152, 99, 64, 31))
        self.mars_gravitational_acceleration_button.setStyleSheet("background-color: white")

        self.jupiter_gravitational_acceleration_button = QtWidgets.QPushButton(self.groupBox)
        self.jupiter_gravitational_acceleration_button.setGeometry(QtCore.QRect(222, 99, 64, 31))
        self.jupiter_gravitational_acceleration_button.setStyleSheet("background-color: white")

        self.__planet_buttons = {
            "Earth": self.earth_gravitational_acceleration_button,
            "Moon": self.moon_gravitational_acceleration_button,
            "Mars": self.mars_gravitational_acceleration_button,
            "Jupiter": self.jupiter_gravitational_acceleration_button
        }

        self.groupBox_2 = QtWidgets.QGroupBox(self)
        self.groupBox_2.setGeometry(QtCore.QRect(16, 166, 298, 408))
        self.groupBox_2.setStyleSheet("background-color:#7bb2e3")

        self.object_properties_label = QtWidgets.QLabel(self.groupBox_2)
        self.object_properties_label.setGeometry(QtCore.QRect(0, 0, 298, 40))
        font = QtGui.QFont()
        font.setPointSize(12)
        font.setBold(True)
        font.setWeight(75)
        self.object_properties_label.setFont(font)
        self.object_properties_label.setAlignment(QtCore.Qt.AlignCenter)

        self.object_selected_label = QtWidgets.QLabel(self.groupBox_2)
        self.object_selected_label.setGeometry(QtCore.QRect(12, 44, 136, 22))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.object_selected_label.setFont(font)

        self.object_selected_combobox = QtWidgets.QComboBox(self.groupBox_2)
        self.object_selected_combobox.setGeometry(QtCore.QRect(150, 43, 136, 24))
        self.object_selected_combobox.setStyleSheet("background-color: #d1dbe3")

        self.velocity_vectors_checkbox = QtWidgets.QCheckBox(self.groupBox_2)
        self.velocity_vectors_checkbox.setGeometry(QtCore.QRect(12, 78, 220, 22))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.velocity_vectors_checkbox.setFont(font)

        self.force_vectors_checkbox = QtWidgets.QCheckBox(self.groupBox_2)
        self.force_vectors_checkbox.setGeometry(QtCore.QRect(12, 104, 220, 22))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.force_vectors_checkbox.setFont(font)

        self.apply_force_button = QtWidgets.QPushButton(self.groupBox_2)
        self.apply_force_button.setGeometry(QtCore.QRect(48, 136, 201, 25))
        self.apply_force_button.setStyleSheet("background-color:rgb(111, 212, 255)")

        self.remove_all_forces_button = QtWidgets.QPushButton(self.groupBox_2)
        self.remove_all_forces_button.setGeometry(QtCore.QRect(48, 168, 201, 25))
        self.remove_all_forces_button.setStyleSheet("background-color:rgb(111, 212, 255)")

        self.mass_label = QtWidgets.QLabel(self.groupBox_2)
        self.mass_label.setGeometry(QtCore.QRect(12, 208, 136, 22))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.mass_label.setFont(font)

        self.mass_spinbox = QtWidgets.QDoubleSpinBox(self.groupBox_2)
        self.mass_spinbox.setGeometry(QtCore.QRect(150, 207, 136, 24))
        font = QtGui.QFont()
        font.setPointSize(10)
        self.mass_spinbox.setFont(font)
        self.mass_spinbox.setStyleSheet("background-color: #d1dbe3")
        # the same limits as the add-object form, so the panel can show any mass the form creates
        self.mass_spinbox.setDecimals(MASS_LIMITS.decimals)
        self.mass_spinbox.setRange(MASS_LIMITS.minimum, MASS_LIMITS.maximum)
        self.mass_spinbox.setSingleStep(0.1)
        self.mass_spinbox.setSuffix(" kg")

        self.elasticity_label = QtWidgets.QLabel(self.groupBox_2)
        self.elasticity_label.setGeometry(QtCore.QRect(12, 238, 136, 22))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.elasticity_label.setFont(font)

        self.elasticity_spinbox = QtWidgets.QDoubleSpinBox(self.groupBox_2)
        self.elasticity_spinbox.setGeometry(QtCore.QRect(150, 237, 136, 24))
        font = QtGui.QFont()
        font.setPointSize(10)
        self.elasticity_spinbox.setFont(font)
        self.elasticity_spinbox.setStyleSheet("background-color: #d1dbe3")
        # a ratio, so no unit; the same limits as the add-object form
        self.elasticity_spinbox.setDecimals(ELASTICITY_LIMITS.decimals)
        self.elasticity_spinbox.setRange(ELASTICITY_LIMITS.minimum, ELASTICITY_LIMITS.maximum)
        self.elasticity_spinbox.setSingleStep(0.05)

        self.friction_label = QtWidgets.QLabel(self.groupBox_2)
        self.friction_label.setGeometry(QtCore.QRect(12, 268, 136, 22))
        font = QtGui.QFont()
        font.setPointSize(12)
        self.friction_label.setFont(font)

        self.friction_spinbox = QtWidgets.QDoubleSpinBox(self.groupBox_2)
        self.friction_spinbox.setGeometry(QtCore.QRect(150, 267, 136, 24))
        font = QtGui.QFont()
        font.setPointSize(10)
        self.friction_spinbox.setFont(font)
        self.friction_spinbox.setStyleSheet("background-color: #d1dbe3")
        # a ratio, so no unit; the same limits as the add-object form
        self.friction_spinbox.setDecimals(FRICTION_LIMITS.decimals)
        self.friction_spinbox.setRange(FRICTION_LIMITS.minimum, FRICTION_LIMITS.maximum)
        self.friction_spinbox.setSingleStep(0.05)

        self.__property_spinboxes = {
            "mass": self.mass_spinbox,
            "elasticity": self.elasticity_spinbox,
            "friction": self.friction_spinbox
        }

        self.confirm_edits_button = QtWidgets.QPushButton(self.groupBox_2)
        self.confirm_edits_button.setGeometry(QtCore.QRect(48, 304, 201, 25))
        self.confirm_edits_button.setStyleSheet("background-color:rgb(111, 212, 255)")

        self.delete_object_button = QtWidgets.QPushButton(self.groupBox_2)
        self.delete_object_button.setGeometry(QtCore.QRect(48, 338, 201, 25))
        self.delete_object_button.setStyleSheet("background-color:rgb(255, 40, 40)")

        # short messages, e.g. when the selected object is no longer in the scene
        self.status_label = QtWidgets.QLabel(self.groupBox_2)
        self.status_label.setGeometry(QtCore.QRect(8, 368, 282, 34))
        font = QtGui.QFont()
        font.setPointSize(10)
        self.status_label.setFont(font)
        self.status_label.setAlignment(QtCore.Qt.AlignCenter)
        self.status_label.setWordWrap(True)  # room for two lines, for objects with long names

        self.scene_properties_label.setText("Scene properties")
        self.gravitational_acceleration_label.setText("Gravitational acceleration:")
        self.earth_gravitational_acceleration_button.setText("Earth")
        self.moon_gravitational_acceleration_button.setText("Moon")
        self.mars_gravitational_acceleration_button.setText("Mars")
        self.jupiter_gravitational_acceleration_button.setText("Jupiter")
        self.object_properties_label.setText("Object properties")
        self.mass_label.setText("Mass:")
        self.object_selected_label.setText("Object selected:")
        self.velocity_vectors_checkbox.setText("Velocity vectors")
        self.force_vectors_checkbox.setText("Force vectors")
        self.apply_force_button.setText("Apply force")
        self.remove_all_forces_button.setText("Remove all forces")
        self.elasticity_label.setText("Elasticity:")
        self.friction_label.setText("Friction:")
        self.confirm_edits_button.setText("Confirm edits")
        self.delete_object_button.setText("Delete object")

        self.__show_scene_gravity()

        self.__button_actions()

    def __button_actions(self):
        for button in self.__planet_buttons.values():
            button.clicked.connect(self.__edit_gravitational_acceleration)

        self.object_selected_combobox.currentIndexChanged.connect(self.__display_properties)
        self.confirm_edits_button.clicked.connect(self.__edit_properties)
        self.apply_force_button.clicked.connect(self.__show_apply_force_window)
        self.remove_all_forces_button.clicked.connect(self.__remove_all_forces)
        self.delete_object_button.clicked.connect(self.__delete_object_selected)

        # connected once, here: connecting them each time properties were shown added a duplicate
        # connection every time, so one click ran the action several times
        self.velocity_vectors_checkbox.stateChanged.connect(self.__show_hide_velocity_vectors)
        self.force_vectors_checkbox.stateChanged.connect(self.__show_hide_force_vectors)

        self.gravitational_acceleration_spinbox.textChanged.connect(self.__edit_properties)
        self.gravitational_acceleration_spinbox.valueChanged.connect(self.__highlight_planet_button)

    def __show_scene_gravity(self):
        # show the gravity the scene is using. Signals are blocked because setting the box would otherwise run
        # __edit_properties, which applies the gravity and any object edits
        box = self.gravitational_acceleration_spinbox
        box.blockSignals(True)
        box.setValue(self.__simulation.get_current_gravitational_acceleration())
        box.blockSignals(False)
        self.__shown_gravity = box.value()
        self.__highlight_planet_button()

    def __highlight_planet_button(self):
        # highlight the planet whose gravity the box shows, or none if it shows a value of the user's own
        shown = self.gravitational_acceleration_spinbox.value()
        for planet, button in self.__planet_buttons.items():
            matches = math.isclose(shown, self.__simulation.get_gravitational_acceleration(planet), abs_tol=1e-9)
            button.setStyleSheet("background-color: rgb(96, 220, 137);" if matches else "background-color: white")

    def __edit_gravitational_acceleration(self):
        planet = next(name for name, button in self.__planet_buttons.items() if button == self.sender())
        acceleration = self.__simulation.get_gravitational_acceleration(planet)
        self.gravitational_acceleration_spinbox.setValue(acceleration)  # which highlights the planet's button
        self.__simulation.edit_gravitational_acceleration(acceleration)

    def __find_object_selected(self):
        # the object, boundary or cannon with the selected name, or None if it has gone
        return self.__simulation.scene.find(self.object_selected_combobox.currentText())

    def __object_in_scene(self):
        # the list only refreshes a few times a second, so the selected object may have just left the screen,
        # been deleted or been undone; if so, refresh the list and say so rather than act on an object that has gone
        obj = self.__find_object_selected()
        if obj in self.__simulation.objects:
            return obj
        name = self.object_selected_combobox.currentText()
        self.__update_object_combobox()
        self.status_label.setText(f"{name} is no longer in the scene" if name else "Select an object first")
        return None

    @staticmethod
    def __show_value(spinbox, value):
        # None means the selected object doesn't have this property: leave the box empty and greyed out
        spinbox.setEnabled(value is not None)
        if value is None:
            spinbox.clear()
        else:
            spinbox.setValue(value)

    def __display_properties(self):
        obj = self.__find_object_selected()
        self.status_label.setText("")

        # show this object's settings without running the checkboxes' actions
        for checkbox, setting in ((self.velocity_vectors_checkbox, "show_velocity_vectors"),
                                  (self.force_vectors_checkbox, "show_force_vectors")):
            checkbox.blockSignals(True)
            checkbox.setChecked(getattr(obj, setting, False))
            checkbox.blockSignals(False)

        # a platform or wall has no mass, and a cannon has none of these properties
        if obj is None or isinstance(obj, Cannon):
            values = {"mass": None, "elasticity": None, "friction": None}
        else:
            values = {
                "mass": getattr(obj, "mass", None),     # kg
                "elasticity": obj.elasticity,
                "friction": obj.friction
            }
        for name, spinbox in self.__property_spinboxes.items():
            self.__show_value(spinbox, values[name])
        self.__shown_values = {name: spinbox.value() for name, spinbox in self.__property_spinboxes.items()}

        if obj in self.__simulation.objects:
            self.apply_force_button.setEnabled(True)
            self.remove_all_forces_button.setEnabled(True)
            self.delete_object_button.setEnabled(True)
            self.velocity_vectors_checkbox.setEnabled(True)
            self.force_vectors_checkbox.setEnabled(True)
        else:
            self.apply_force_button.setEnabled(False)
            self.remove_all_forces_button.setEnabled(False)
            self.delete_object_button.setEnabled(False)
            self.velocity_vectors_checkbox.setEnabled(False)
            self.force_vectors_checkbox.setEnabled(False)

    def __edit_properties(self):
        # like the property boxes below, the gravity box shows the scene's value rounded and kept within its
        # limits, so apply it only once the user has changed it; until then the scene keeps its exact value
        gravitational_acceleration = self.gravitational_acceleration_spinbox.value()
        if gravitational_acceleration != self.__shown_gravity:
            self.__simulation.edit_gravitational_acceleration(gravitational_acceleration)
            self.__shown_gravity = gravitational_acceleration

        obj = self.__find_object_selected()
        if obj is None:
            if self.object_selected_combobox.currentText():
                self.__object_in_scene()  # the selected object has gone: refresh the list and say so
            return
        if isinstance(obj, Cannon):
            return  # a cannon has no mass, elasticity or friction to edit

        # a box shows the value rounded to its decimal places and kept within its limits, so take only the
        # values the user has changed; the rest keep the object's exact value. A greyed-out box is a property
        # the object doesn't have, such as a platform's mass.
        properties_data = {name: float(spinbox.value()) for name, spinbox in self.__property_spinboxes.items()
                           if spinbox.isEnabled() and spinbox.value() != self.__shown_values.get(name)}
        if properties_data:
            self.__simulation.edit_object_properties(obj, properties_data)
        self.__display_properties()

    def __names_in_scene(self):
        # the objects, then the platform, ceiling and walls, then the cannons
        scene = self.__simulation.scene
        return [obj.name for obj in scene.objects + scene.boundaries + scene.models]

    def __names_in_list(self):
        combo = self.object_selected_combobox
        return [combo.itemText(i) for i in range(combo.count())]

    def __refresh_list_if_scene_changed(self):
        if self.object_selected_combobox.view().isVisible():
            return  # don't move the items while the user is choosing one; the next check will catch up
        if self.__names_in_list() == self.__names_in_scene():
            return
        selected = self.object_selected_combobox.currentText()
        self.__update_object_combobox()
        if selected and self.object_selected_combobox.currentText() != selected:
            self.status_label.setText(f"{selected} is no longer in the scene")

    def __update_object_combobox(self):
        # keep the selection while its object is in the scene, without showing its properties again, so values
        # the user is part-way through typing aren't reset; if the selection has to change, show the new one's
        combo = self.object_selected_combobox
        selected = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(self.__names_in_scene())
        combo.setCurrentIndex(max(combo.findText(selected), 0))
        combo.blockSignals(False)
        if not selected or combo.currentText() != selected:
            self.__display_properties()

    def __delete_object_selected(self):
        object_selected = self.__object_in_scene()
        if object_selected is None:
            return
        self.__simulation.delete_object(object_selected)
        self.__update_object_combobox()  # take the deleted object out of the list

    # the checkboxes set the object's setting to match, rather than toggling it, so the two can't drift apart
    def __show_hide_velocity_vectors(self):
        obj = self.__object_in_scene()
        if obj is not None:
            obj.show_velocity_vectors = self.velocity_vectors_checkbox.isChecked()

    def __show_hide_force_vectors(self):
        obj = self.__object_in_scene()
        if obj is not None:
            obj.show_force_vectors = self.force_vectors_checkbox.isChecked()

    def __show_apply_force_window(self):
        obj = self.__object_in_scene()
        if obj is None:
            return
        self.apply_force_window = ForceInput(self.__simulation, obj.name)
        self.apply_force_window.show()

    def __remove_all_forces(self):
        obj = self.__object_in_scene()
        if obj is None:
            return
        self.__simulation.remove_all_forces(obj)


class ForceInput(QWidget):
    def __init__(self, simulation, object_name):
        super().__init__()
        self.__WIDTH, self.__HEIGHT = 486, 232  # room for two lines of error message under the tabs
        self.__simulation = simulation
        # the object is found by its name when Done is pressed: by then it may have gone, or undo may have put
        # back a new object with the same name
        self.__object_name = object_name
        self.__initUI()

    @staticmethod
    def __label(parent, text, geometry):
        label = QtWidgets.QLabel(text, parent)
        label.setGeometry(geometry)
        font = QtGui.QFont()
        font.setPointSize(12)
        label.setFont(font)
        return label

    @staticmethod
    def __done_button(parent):
        button = QtWidgets.QPushButton("Done", parent)
        button.setGeometry(QtCore.QRect(362, 10, 85, 31))
        font = QtGui.QFont()
        font.setPointSize(14)
        button.setFont(font)
        button.setStyleSheet("background-color: rgb(96, 220, 137);")
        return button

    def __initUI(self):
        self.resize(self.__WIDTH, self.__HEIGHT)
        self.setWindowTitle("Apply force")
        self.setStyleSheet("background-color: #d1dbe3")

        self.apply_force_label = QtWidgets.QLabel(self)
        self.apply_force_label.setGeometry(QtCore.QRect(10, 14, 466, 30))
        font = QtGui.QFont()
        font.setPointSize(16)
        font.setBold(True)
        font.setWeight(75)
        self.apply_force_label.setFont(font)
        self.apply_force_label.setAlignment(QtCore.Qt.AlignCenter)

        self.tabWidget = QtWidgets.QTabWidget(self)
        self.tabWidget.setGeometry(QtCore.QRect(13, 50, 460, 125))

        # forces in newtons with up and right positive; up to 10 000 N, which holds up 1000 kg (the heaviest
        # object) on Earth, and applying a force again adds to it
        self.tab = QtWidgets.QWidget()

        self.x_label = self.__label(self.tab, "Horizontal (N):", QtCore.QRect(15, 10, 125, 30))
        self.y_label = self.__label(self.tab, "Vertical (N):", QtCore.QRect(15, 50, 125, 30))

        self.positive_direction_image = QtWidgets.QLabel(self.tab)
        self.positive_direction_image.setGeometry(QtCore.QRect(148, 10, 70, 70))
        self.positive_direction_image.setPixmap(QtGui.QPixmap("Images/Simulator/Positive direction.png"))
        self.positive_direction_image.setScaledContents(True)

        self.x_spinbox = NumberInput(self.tab, "Horizontal force", "N", -10000, 10000, value=0, step=10)
        self.x_spinbox.setGeometry(QtCore.QRect(228, 10, 120, 30))
        self.y_spinbox = NumberInput(self.tab, "Vertical force", "N", -10000, 10000, value=0, step=10)
        self.y_spinbox.setGeometry(QtCore.QRect(228, 50, 120, 30))

        self.done_button = self.__done_button(self.tab)

        self.tabWidget.addTab(self.tab, "Horizontal and vertical")

        # the angle is anticlockwise from the positive horizontal
        self.tab_2 = QtWidgets.QWidget()

        self.force_label = self.__label(self.tab_2, "Force (N):", QtCore.QRect(15, 10, 115, 30))
        self.angle_label = self.__label(self.tab_2, "Angle (°):", QtCore.QRect(15, 50, 115, 30))

        self.angle_image = QtWidgets.QLabel(self.tab_2)
        self.angle_image.setGeometry(QtCore.QRect(138, 20, 77, 45))
        self.angle_image.setPixmap(QtGui.QPixmap("Images/Simulator/Angle.png"))
        self.angle_image.setScaledContents(True)

        self.force_spinbox = NumberInput(self.tab_2, "Force", "N", 0, 10000, value=0, step=10)
        self.force_spinbox.setGeometry(QtCore.QRect(228, 10, 120, 30))
        self.angle_spinbox = NumberInput(self.tab_2, "Angle", "°", -360, 360, value=0, step=5)
        self.angle_spinbox.setGeometry(QtCore.QRect(228, 50, 120, 30))

        self.done_button_2 = self.__done_button(self.tab_2)

        self.tabWidget.addTab(self.tab_2, "At an angle")

        self.invalid_label = QtWidgets.QLabel(self)  # shows what is wrong with the input, if anything
        self.invalid_label.setGeometry(QtCore.QRect(13, 180, 460, 44))
        font = QtGui.QFont()
        font.setPointSize(11)
        self.invalid_label.setFont(font)
        self.invalid_label.setStyleSheet("color: red")
        self.invalid_label.setWordWrap(True)

        self.apply_force_label.setText("Apply force")

        self.__button_actions()

    def __button_actions(self):
        self.done_button.clicked.connect(self.__collect_data)
        self.done_button_2.clicked.connect(self.__collect_data)

    def __collect_data(self):
        button = self.sender()
        resolved = button == self.done_button  # which tab's Done button was pressed
        force_data = {}

        try:
            if resolved:
                force_data["force_x"] = self.x_spinbox.read()
                force_data["force_y"] = self.y_spinbox.read()
            else:
                force_data["force"] = self.force_spinbox.read()
                force_data["angle"] = self.angle_spinbox.read()
        except ValueError as ve:  # if a box can't be used, keep the form open
            self.invalid_label.setText(str(ve))
            return

        obj = self.__simulation.find_object(self.__object_name)
        if obj is None:  # deleted, undone or off the screen since the form was opened: keep the form open
            self.invalid_label.setText(f"{self.__object_name} is no longer in the scene")
            return

        try:
            self.__simulation.apply_force_to_object(obj, force_data, resolved=resolved)
        except Exception as e:
            self.invalid_label.setText(f"Could not apply the force: {e}")
            return

        self.invalid_label.setText("")
        self.close()
