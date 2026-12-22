import math

from PyQt5 import QtCore, QtWidgets

from engine import Cannon
from SimulationTabs.diagram import Diagram
from SimulationTabs.number_input import NumberInput, MASS_LIMITS, ELASTICITY_LIMITS, FRICTION_LIMITS
from SimulationTabs.panel import Panel
from theme import set_role


def _labelled(text, field):
    """A label for a field, which is also the field's name for screen readers unless it has one."""
    label = QtWidgets.QLabel(f"{text}:")
    label.setBuddy(field)
    if not field.accessibleName():
        field.setAccessibleName(text)
    return label


def _heading(text):
    label = QtWidgets.QLabel(text)
    set_role(label, "heading")
    return label


class SceneObjectProperties(Panel):
    panel_title = "Properties"

    def __init__(self, simulation):
        super().__init__()
        self.__simulation = simulation
        self.__shown_values = {}  # what each property box was last set to (see __edit_properties)
        self.__shown_gravity = None  # likewise for the gravitational acceleration box
        self.__initUI()
        self.__update_object_combobox()

        # objects come and go while the panel is open (added, deleted, undone, or off the screen), so compare
        # the list with the scene a few times a second and refresh it when they differ
        self.__list_refresh_timer = QtCore.QTimer(self)
        self.__list_refresh_timer.setInterval(250)
        self.__list_refresh_timer.timeout.connect(self.__refresh_list_if_scene_changed)

    def showEvent(self, event):
        super().showEvent(event)
        self.__show_scene_gravity()  # it may have changed while the panel was hidden
        self.__refresh_list_if_scene_changed()
        self.__list_refresh_timer.start()

    def hideEvent(self, event):
        # closed, or covered by another panel such as the one for applying a force
        self.__list_refresh_timer.stop()
        super().hideEvent(event)

    def __initUI(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(self.__make_scene_section())
        layout.addWidget(self.__make_object_section())

        # Tab moves through everything from top to bottom
        in_order = [self.gravitational_acceleration_spinbox, *self.__planet_buttons.values(),
                    self.object_selected_combobox, self.velocity_vectors_checkbox, self.force_vectors_checkbox,
                    self.apply_force_button, self.remove_all_forces_button, *self.__property_spinboxes.values(),
                    self.confirm_edits_button, self.delete_object_button]
        for before, after in zip(in_order, in_order[1:]):
            self.setTabOrder(before, after)

        self.__show_scene_gravity()
        self.__button_actions()

    def __make_scene_section(self):
        self.gravitational_acceleration_spinbox = QtWidgets.QDoubleSpinBox()
        self.gravitational_acceleration_spinbox.setRange(0, 100)  # Jupiter's is 23.1 m/s²
        self.gravitational_acceleration_spinbox.setDecimals(2)
        self.gravitational_acceleration_spinbox.setSingleStep(0.1)
        self.gravitational_acceleration_spinbox.setSuffix(" m/s²")
        self.gravitational_acceleration_label = _labelled("Gravitational acceleration",
                                                          self.gravitational_acceleration_spinbox)

        self.earth_gravitational_acceleration_button = QtWidgets.QPushButton("Earth")
        self.moon_gravitational_acceleration_button = QtWidgets.QPushButton("Moon")
        self.mars_gravitational_acceleration_button = QtWidgets.QPushButton("Mars")
        self.jupiter_gravitational_acceleration_button = QtWidgets.QPushButton("Jupiter")
        self.__planet_buttons = {
            "Earth": self.earth_gravitational_acceleration_button,
            "Moon": self.moon_gravitational_acceleration_button,
            "Mars": self.mars_gravitational_acceleration_button,
            "Jupiter": self.jupiter_gravitational_acceleration_button
        }
        planets = QtWidgets.QHBoxLayout()
        planets.setSpacing(6)
        for planet, button in self.__planet_buttons.items():
            button.setToolTip(f"{planet}: {self.__simulation.get_gravitational_acceleration(planet):g} m/s²")
            planets.addWidget(button, 1)

        self.scene_section = QtWidgets.QWidget()
        grid = self.__make_grid(self.scene_section)
        grid.addWidget(_heading("Scene"), 0, 0, 1, 2)
        grid.addWidget(self.gravitational_acceleration_label, 1, 0)
        grid.addWidget(self.gravitational_acceleration_spinbox, 1, 1)
        grid.addLayout(planets, 2, 0, 1, 2)
        return self.scene_section

    def __make_object_section(self):
        self.object_selected_combobox = QtWidgets.QComboBox()
        self.object_selected_label = _labelled("Object selected", self.object_selected_combobox)

        self.velocity_vectors_checkbox = QtWidgets.QCheckBox("Velocity arrows")
        self.force_vectors_checkbox = QtWidgets.QCheckBox("Force arrows")
        arrows = QtWidgets.QHBoxLayout()
        arrows.setSpacing(6)
        arrows.addWidget(self.velocity_vectors_checkbox, 1)
        arrows.addWidget(self.force_vectors_checkbox, 1)

        self.apply_force_button = QtWidgets.QPushButton("Apply force…")
        self.remove_all_forces_button = QtWidgets.QPushButton("Remove all forces")
        forces = QtWidgets.QHBoxLayout()
        forces.setSpacing(6)
        forces.addWidget(self.apply_force_button, 1)
        forces.addWidget(self.remove_all_forces_button, 1)

        # the same limits as the add-object form, so the panel can show any value the form creates. Elasticity and
        # friction are ratios, so they have no unit
        self.mass_spinbox = self.__make_property_box(MASS_LIMITS, 0.1)
        self.mass_spinbox.setSuffix(" kg")
        self.mass_label = _labelled("Mass", self.mass_spinbox)
        self.elasticity_spinbox = self.__make_property_box(ELASTICITY_LIMITS, 0.05)
        self.elasticity_label = _labelled("Elasticity", self.elasticity_spinbox)
        self.friction_spinbox = self.__make_property_box(FRICTION_LIMITS, 0.05)
        self.friction_label = _labelled("Friction", self.friction_spinbox)
        self.__property_spinboxes = {
            "mass": self.mass_spinbox,
            "elasticity": self.elasticity_spinbox,
            "friction": self.friction_spinbox
        }

        self.confirm_edits_button = QtWidgets.QPushButton("Apply changes")
        self.confirm_edits_button.setToolTip("Give the object the mass, elasticity and friction above")
        self.delete_object_button = QtWidgets.QPushButton("Delete object")
        set_role(self.delete_object_button, "danger")
        actions = QtWidgets.QHBoxLayout()
        actions.setSpacing(6)
        actions.addWidget(self.confirm_edits_button, 1)
        actions.addWidget(self.delete_object_button, 1)

        # short messages, e.g. when the selected object is no longer in the scene
        self.status_label = QtWidgets.QLabel()
        self.status_label.setWordWrap(True)

        self.object_section = QtWidgets.QWidget()
        grid = self.__make_grid(self.object_section)
        grid.addWidget(_heading("Object"), 0, 0, 1, 2)
        grid.addWidget(self.object_selected_label, 1, 0)
        grid.addWidget(self.object_selected_combobox, 1, 1)
        grid.addLayout(arrows, 2, 0, 1, 2)
        grid.addLayout(forces, 3, 0, 1, 2)
        for row, (label, box) in enumerate(((self.mass_label, self.mass_spinbox),
                                            (self.elasticity_label, self.elasticity_spinbox),
                                            (self.friction_label, self.friction_spinbox)), start=4):
            grid.addWidget(label, row, 0)
            grid.addWidget(box, row, 1)
        grid.addLayout(actions, 7, 0, 1, 2)
        grid.addWidget(self.status_label, 8, 0, 1, 2)
        return self.object_section

    @staticmethod
    def __make_grid(section):
        # labels on the left and what they name on the right, which takes the rest of the width
        grid = QtWidgets.QGridLayout(section)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        return grid

    @staticmethod
    def __make_property_box(limits, step):
        box = QtWidgets.QDoubleSpinBox()
        box.setDecimals(limits.decimals)
        box.setRange(limits.minimum, limits.maximum)
        box.setSingleStep(step)
        return box

    def __button_actions(self):
        for button in self.__planet_buttons.values():
            button.clicked.connect(self.__edit_gravitational_acceleration)

        self.object_selected_combobox.currentIndexChanged.connect(self.__display_properties)
        self.confirm_edits_button.clicked.connect(self.__edit_properties)
        self.apply_force_button.clicked.connect(self.__open_apply_force)
        self.remove_all_forces_button.clicked.connect(self.__remove_all_forces)
        self.delete_object_button.clicked.connect(self.__delete_object_selected)

        # connected once, here: connecting them each time properties were shown added a duplicate
        # connection every time, so one click ran the action several times
        self.velocity_vectors_checkbox.stateChanged.connect(self.__show_hide_velocity_vectors)
        self.force_vectors_checkbox.stateChanged.connect(self.__show_hide_force_vectors)

        self.gravitational_acceleration_spinbox.textChanged.connect(self.__edit_properties)
        self.gravitational_acceleration_spinbox.valueChanged.connect(self.__highlight_planet_button)

    def __say(self, text, role="hint"):
        self.status_label.setText(text)
        set_role(self.status_label, role)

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
            set_role(button, "chosen" if matches else None)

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
        self.__say(f"{name} is no longer in the scene" if name else "Select an object first", "error")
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
        self.__say("")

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
        self.confirm_edits_button.setEnabled(any(value is not None for value in values.values()))

        movable = obj in self.__simulation.objects  # a ball, block or projectile, not a boundary or a cannon
        for widget in (self.apply_force_button, self.remove_all_forces_button, self.delete_object_button,
                       self.velocity_vectors_checkbox, self.force_vectors_checkbox):
            widget.setEnabled(movable)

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
            self.__say(f"{selected} is no longer in the scene", "error")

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
        self.__say(f"Deleted {object_selected.name}")

    # the checkboxes set the object's setting to match, rather than toggling it, so the two can't drift apart
    def __show_hide_velocity_vectors(self):
        obj = self.__object_in_scene()
        if obj is not None:
            obj.show_velocity_vectors = self.velocity_vectors_checkbox.isChecked()

    def __show_hide_force_vectors(self):
        obj = self.__object_in_scene()
        if obj is not None:
            obj.show_force_vectors = self.force_vectors_checkbox.isChecked()

    def __open_apply_force(self):
        obj = self.__object_in_scene()
        if obj is None:
            return
        self.apply_force_window = ForceInput(self.__simulation, obj.name)
        self.opened.emit(self.apply_force_window)

    def __remove_all_forces(self):
        obj = self.__object_in_scene()
        if obj is None:
            return
        self.__simulation.remove_all_forces(obj)


class ForceInput(Panel):
    panel_title = "Apply force"

    def __init__(self, simulation, object_name):
        super().__init__()
        self.__simulation = simulation
        # the object is found by its name when the button is pressed: by then it may have gone, or undo may have put
        # back a new object with the same name
        self.__object_name = object_name
        self.__initUI()

    def __initUI(self):
        self.apply_force_label = _heading(f"Force on {self.__object_name}")
        self.apply_force_label.setWordWrap(True)

        # forces in newtons with up and right positive; up to 10 000 N, which holds up 1000 kg on Earth, and applying
        # a force again adds to it
        self.x_spinbox = NumberInput(None, "Horizontal force", "N", -10000, 10000, value=0, step=10)
        self.x_label = _labelled("Horizontal (N)", self.x_spinbox)
        self.y_spinbox = NumberInput(None, "Vertical force", "N", -10000, 10000, value=0, step=10)
        self.y_label = _labelled("Vertical (N)", self.y_spinbox)
        self.positive_direction_image = Diagram("Images/Simulator/Positive direction.png", 80,
                                                 "Up and right are positive")

        # the angle is anticlockwise from the positive horizontal
        self.force_spinbox = NumberInput(None, "Force", "N", 0, 10000, value=0, step=10)
        self.force_label = _labelled("Force (N)", self.force_spinbox)
        self.angle_spinbox = NumberInput(None, "Angle", "°", -360, 360, value=0, step=5)
        self.angle_label = _labelled("Angle (°)", self.angle_spinbox)
        self.angle_image = Diagram("Images/Simulator/Angle.png", 100,
                                    "Angles are measured anticlockwise from the right")

        self.tabWidget = QtWidgets.QTabWidget()
        self.tab = self.__make_tab(((self.x_label, self.x_spinbox), (self.y_label, self.y_spinbox)),
                                   self.positive_direction_image)
        self.tabWidget.addTab(self.tab, "Horizontal and vertical")
        self.tab_2 = self.__make_tab(((self.force_label, self.force_spinbox), (self.angle_label, self.angle_spinbox)),
                                     self.angle_image)
        self.tabWidget.addTab(self.tab_2, "At an angle")

        self.done_button = QtWidgets.QPushButton("Apply force")
        set_role(self.done_button, "primary")

        self.invalid_label = QtWidgets.QLabel()  # shows what is wrong with the input, if anything
        self.invalid_label.setWordWrap(True)
        set_role(self.invalid_label, "error")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        for widget in (self.apply_force_label, self.tabWidget, self.done_button, self.invalid_label):
            layout.addWidget(widget)

        boxes = (self.x_spinbox, self.y_spinbox, self.force_spinbox, self.angle_spinbox)
        in_order = [self.tabWidget, *boxes, self.done_button]   # Tab skips the boxes on the tab that isn't showing
        for before, after in zip(in_order, in_order[1:]):
            self.setTabOrder(before, after)

        self.first_field = self.x_spinbox
        self.done_button.clicked.connect(self.__collect_data)
        for box in boxes:
            box.lineEdit().returnPressed.connect(self.done_button.click)    # Enter

    @staticmethod
    def __make_tab(rows, picture):
        tab = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(tab)
        grid.setColumnStretch(1, 1)
        for row, (label, box) in enumerate(rows):
            grid.addWidget(label, row, 0)
            grid.addWidget(box, row, 1)
        grid.addWidget(picture, 0, 2, len(rows), 1, QtCore.Qt.AlignCenter)
        return tab

    def __collect_data(self):
        resolved = self.tabWidget.currentWidget() is self.tab   # which way of entering the force is showing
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
