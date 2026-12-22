from PyQt5 import QtCore, QtGui, QtWidgets

import pygame

import theme
from Pages.settings import Settings, preferences
from scene_view import SceneView, new_scene_surface
from simulation import Simulation
from SimulationTabs.graph import GraphPanel
from SimulationTabs.InteractiveMode.interactive_mode_tab import InteractiveMode
from SimulationTabs.object_tab import ObjectTab
from SimulationTabs.panel import SidePanel, focus_with_tab_only
from SimulationTabs.projectile_input_tab import ProjectileInput
from SimulationTabs.save_project_tab import SaveProject
from SimulationTabs.scene_object_properties_tab import SceneObjectProperties

SCENE_SIZE = 1600, 900  # the pixels the scene is drawn with, whatever size it is shown at
SIDE_COLUMN_WIDTH = 400
MESSAGE_SECONDS = 10
LONGEST_STATUS = "Running at 1/10 speed · t = 9999.9 s"
ICONS = "Images/Simulator/Icons/"


def new_simulation(username):
    return Simulation(*SCENE_SIZE, new_scene_surface(SCENE_SIZE), username)


def open_simulator(stack, simulation):
    """Show the simulator in the main window, after the user's other pages, and return its page. Leaving it goes back to
    the main menu and removes the page."""
    def leave():
        stack.setCurrentIndex(1)    # the main menu
        stack.removeWidget(page)
        page.deleteLater()

    page = SimulatorPage(simulation, leave)
    stack.addWidget(page)
    stack.setCurrentWidget(page)
    return page


class SimulatorPage(QtWidgets.QWidget):
    """The simulator: a toolbar, the scene, and a column beside it for the panels and the graph.

    A timer calls frame() at the simulation's frame rate while the page is showing. Each frame advances the physics if
    the simulation is running, then draws the scene and brings the controls up to date."""

    def __init__(self, simulation, leave=None):
        """leave: called to go back to the main menu, once any changes have been saved or given up."""
        super().__init__()
        self.__simulation = simulation  # aggregation
        self.__leave = leave
        self.__theme = theme.LIGHT
        self.__cannon_controls = {}     # each cannon in the scene -> its buttons
        self.__interactive_mode = None  # made when it is first opened, then kept, so it remembers the question

        self.settings_window = Settings(self)
        self.settings_window.set_simulation(simulation)
        self.settings_window.set_username(simulation.username)

        self.__initUI()
        self.__add_shortcuts()
        preferences.add_listener(self.__apply_preferences)
        self.__apply_preferences()

        self.__frame_timer = QtCore.QTimer(self)
        self.__frame_timer.setTimerType(QtCore.Qt.PreciseTimer)
        self.__frame_timer.timeout.connect(self.frame)

    # ---- Setting up --------------------------------------------------------------------------------------------

    def __initUI(self):
        self.setObjectName("page")
        self.setAttribute(QtCore.Qt.WA_StyledBackground)

        self.view = SceneView(self.__simulation.window)
        self.view.clicked.connect(self.__scene_clicked)

        # short messages, such as "Undid: add Ball 1", over the top of the scene; clicks go through to the scene
        self.message_label = QtWidgets.QLabel(self.view)
        self.message_label.setObjectName("message")
        self.message_label.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.message_label.hide()
        self.__message_timer = QtCore.QTimer(self)
        self.__message_timer.setSingleShot(True)
        self.__message_timer.setInterval(MESSAGE_SECONDS * 1000)
        self.__message_timer.timeout.connect(self.__message_expired)

        self.side_panel = SidePanel()
        self.side_panel.changed.connect(self.__side_panel_changed)
        self.graph_panel = GraphPanel(self.__simulation)
        self.graph_panel.message.connect(self.show_message)
        self.graph_panel.close_button.clicked.connect(self.__side_panel_changed)
        self.side_column = QtWidgets.QFrame()
        self.side_column.setObjectName("sideColumn")
        self.side_column.setFixedWidth(SIDE_COLUMN_WIDTH)
        column = QtWidgets.QVBoxLayout(self.side_column)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.side_panel, 1)
        column.addWidget(self.graph_panel, 0, QtCore.Qt.AlignBottom)

        body = QtWidgets.QHBoxLayout()
        body.addWidget(self.view, 1)
        body.addWidget(self.side_column)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.__make_toolbar())
        layout.addLayout(body, 1)

        focus_with_tab_only(self)
        self.__side_panel_changed()

    def __make_toolbar(self):
        toolbar = QtWidgets.QFrame()
        toolbar.setObjectName("toolbar")
        row = QtWidgets.QHBoxLayout(toolbar)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(6)

        def add_button(text, tool_tip, action, icon=None, shortcut=None):
            button = QtWidgets.QToolButton()
            button.setText(text)
            button.setAccessibleName(text)
            button.icon_path = ICONS + icon if icon else None   # drawn in the theme's colours later
            button.setIconSize(QtCore.QSize(20, 20))
            if shortcut is not None:
                tool_tip += f" ({QtGui.QKeySequence(shortcut).toString(QtGui.QKeySequence.NativeText)})"
            button.setToolTip(tool_tip)
            button.clicked.connect(action)
            row.addWidget(button)
            return button

        self.menu_button = add_button("‹ Menu", "Go back to the main menu", self.__go_to_menu)
        self.save_button = add_button("Save", "Save this project", self.show_save_panel, shortcut=QtGui.QKeySequence.Save)
        if self.__simulation.username == "Guest":
            self.save_button.setEnabled(False)
            self.save_button.setToolTip("Sign in to save projects")
        row.addSpacing(10)

        self.pause_resume_button = add_button("Play", "", self.__pause_resume, "ResumeIcon.svg")
        self.restart_button = add_button("Restart", "Go back to how it was when you last pressed play", self.__restart,
                                         "RestartIcon.svg")
        self.speed_button = add_button("", "Change the speed: slow motion doesn't change the results",
                                       self.__change_speed)
        # running or paused, and the simulated time
        self.status_label = QtWidgets.QLabel()
        row.addWidget(self.status_label)
        row.addStretch(1)

        self.undo_button = add_button("Undo", "Undo", self.__undo_action, "UndoIcon.svg", QtGui.QKeySequence.Undo)
        self.redo_button = add_button("Redo", "Redo", self.__redo_action, "RedoIcon.svg", QtGui.QKeySequence.Redo)
        row.addSpacing(10)

        # each of these opens a panel beside the scene, and closes it again
        self.object_tab_button = add_button("Add", "Add a ball, a block or a cannon", self.__toggle_object_tab)
        self.properties_button = add_button("Properties", "Gravity, and an object's properties and forces",
                                            self.__toggle_properties)
        self.graph_button = add_button("Graph", "Plot an object's motion or energy", self.__toggle_graph)
        self.interactive_mode_button = add_button("Questions", "Answer questions about the model",
                                                  self.__toggle_interactive_mode)
        self.settings_button = add_button("Settings", "Display and frame rate settings", self.__toggle_settings,
                                          "SettingsIcon.png")
        self.settings_button.setToolButtonStyle(QtCore.Qt.ToolButtonIconOnly)
        for button in (self.object_tab_button, self.properties_button, self.graph_button,
                       self.interactive_mode_button, self.settings_button):
            button.setCheckable(True)
        return toolbar

    def __add_shortcuts(self):
        # Cmd on a Mac and Ctrl elsewhere. A box being typed in uses these keys itself first: space types a space, and
        # undo undoes the typing
        def add(keys, action):
            shortcut = QtWidgets.QShortcut(QtGui.QKeySequence(keys), self)
            shortcut.activated.connect(action)

        add(QtCore.Qt.Key_Space, self.__pause_resume)
        add(QtCore.Qt.Key_Escape, self.__cancel_placing)
        add(QtGui.QKeySequence.Undo, self.__undo_action)
        for keys in {key.toString() for key in (*QtGui.QKeySequence.keyBindings(QtGui.QKeySequence.Redo),
                                               QtGui.QKeySequence("Ctrl+Shift+Z"))}:
            add(keys, self.__redo_action)
        if self.__simulation.username != "Guest":
            add(QtGui.QKeySequence.Save, self.show_save_panel)

    def event(self, event):
        # Qt asks this before it uses a shortcut: Space presses the button reached with Tab, if there is one, instead
        if (event.type() == QtCore.QEvent.ShortcutOverride and event.key() == QtCore.Qt.Key_Space
                and isinstance(self.focusWidget(), QtWidgets.QAbstractButton)):
            event.accept()
            return True
        return super().event(event)

    def __apply_preferences(self):
        self.__theme = theme.theme_for(preferences.dark_mode)
        self.setStyleSheet(theme.style_sheet(self.__theme))
        # wide enough for its longest text, so the buttons after it don't move as the time changes
        self.status_label.ensurePolished()
        self.status_label.setMinimumWidth(self.status_label.fontMetrics().horizontalAdvance(LONGEST_STATUS))
        for button in self.findChildren(QtWidgets.QToolButton):
            if getattr(button, "icon_path", None):
                button.setIcon(theme.icon(button.icon_path, self.__theme))
        self.graph_panel.set_theme(self.__theme)
        self.__simulation.drawer.arrow_edge = self.__theme.ink if self.__theme is theme.DARK else None
        self.__background = self.__make_background()

    def __make_background(self):
        # everything behind the scene's objects: the grid, a metre's length and the positive directions
        background = new_scene_surface(SCENE_SIZE)
        background.fill(self.__theme.scene)
        if preferences.show_grid:
            width, height = SCENE_SIZE
            for x in range(0, width, 50):
                pygame.draw.line(background, self.__theme.grid, (x, 0), (x, height))
            for y in range(0, height, 50):
                pygame.draw.line(background, self.__theme.grid, (0, y), (width, y))
        for path, position in (("Images/Simulator/Scale.png", (1450, 50)),
                               ("Images/Simulator/Positive direction.png", (50, 50))):
            image = pygame.image.load(path)     # black lines on a clear background
            image.fill(self.__theme.ink, special_flags=pygame.BLEND_RGB_MAX)
            background.blit(image, position)
        return background

    # ---- Each frame --------------------------------------------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        self.view.setFocus()    # rather than the first button
        self.__start_timer()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.__frame_timer.stop()

    def __start_timer(self):
        self.__frame_timer.start(round(1000 / self.__simulation.FPS))

    def frame(self):
        """Advance the physics by a frame if the simulation is running, then draw the scene and update the controls."""
        simulation = self.__simulation
        if self.__frame_timer.isActive() and self.__frame_timer.interval() != round(1000 / simulation.FPS):
            self.__start_timer()    # the frame rate has been changed in the settings

        if simulation.resume:   # this also advances the simulated time and records the graph's data
            simulation.advance_frame(self.graph_panel.record_sample)
        # a safety net: objects can't pass through the walls, but any outside the scene is removed (not recorded for undo)
        simulation.scene.remove_objects_outside()

        simulation.window.blit(self.__background, (0, 0))
        simulation.drawer.draw(simulation.window, simulation.scene)
        self.__show_placing()
        self.view.update()

        self.__update_controls()

    def __update_controls(self):
        simulation = self.__simulation
        self.status_label.setText(self.__status_text())
        self.speed_button.setText(f"Speed: {simulation.speed_name}x")
        self.undo_button.setEnabled(simulation.can_undo())
        self.redo_button.setEnabled(simulation.can_redo())

        text, icon = ("Pause", "PauseIcon.svg") if simulation.resume else ("Play", "ResumeIcon.svg")
        if self.pause_resume_button.text() != text or self.pause_resume_button.icon_path != ICONS + icon:
            self.pause_resume_button.icon_path = ICONS + icon
            self.pause_resume_button.setIcon(theme.icon(ICONS + icon, self.__theme))
        self.pause_resume_button.setText(text)
        self.pause_resume_button.setAccessibleName(text)
        self.pause_resume_button.setToolTip(f"{text} (Space)")

        self.__update_cannon_controls()
        if not self.graph_panel.isHidden():
            self.graph_panel.refresh()

    def __status_text(self):
        state = "Running" if self.__simulation.resume else "Paused"
        if self.__simulation.speed != 1:
            state += f" at {self.__simulation.speed_name} speed"
        return f"{state} · t = {self.__simulation.simulated_time:.1f} s"

    # ---- Messages ----------------------------------------------------------------------------------------------

    def show_message(self, text):
        """Show a short message over the scene for a few seconds, in place of any other."""
        self.message_label.setText(text)
        self.message_label.show()
        self.message_label.raise_()
        self.__place_message()
        self.__message_timer.start()

    def __place_message(self):
        self.message_label.adjustSize()
        self.message_label.move((self.view.width() - self.message_label.width()) // 2, 16)

    def __message_expired(self):
        if self.__simulation.placing is not None:
            self.show_message(self.__simulation.placing.prompt)     # still waiting for the click
        else:
            self.message_label.hide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.__place_message()

    # ---- The toolbar's buttons ---------------------------------------------------------------------------------

    def __pause_resume(self):
        if self.__simulation.resume:
            self.__simulation.resume = False
        else:
            self.__simulation.resume = True
            self.__simulation.save_restart_point()  # restart goes back to here

    def __restart(self):
        self.__simulation.resume = False
        self.__simulation.restart()  # back to when play was last pressed, with the time then
        self.graph_panel.clear()
        self.show_message("Simulation restarted")

    def __change_speed(self):
        self.__simulation.change_to_next_speed()

    def __undo_action(self):
        self.show_message(self.__simulation.undo_action())  # e.g. "Undid: add Ball 1"

    def __redo_action(self):
        self.show_message(self.__simulation.redo_action())

    # ---- Placing objects ---------------------------------------------------------------------------------------

    def __scene_clicked(self, x, y):
        placing = self.__simulation.placing
        if placing is not None:
            self.__simulation.place_at((x, y))
            if self.message_label.text() == placing.prompt:
                self.message_label.hide()

    def __cancel_placing(self):
        if self.__simulation.placing is not None:
            self.show_message(self.__simulation.cancel_placing())

    def __show_placing(self):
        # says what to do when an object or cannon starts waiting to be placed, and draws its outline at the mouse
        placing = self.__simulation.placing
        if placing is None:
            return
        if not placing.announced:
            placing.announced = True
            self.show_message(placing.prompt)
        position = self.view.mouse_position
        if position is not None:
            placing.draw_outline(self.__simulation.window, self.__simulation, position, self.__theme.ink)

    # ---- Cannons -----------------------------------------------------------------------------------------------

    def __update_cannon_controls(self):
        # each cannon has its buttons under it, from the first frame it is in the scene until it leaves it
        cannons = self.__simulation.scene.models
        for cannon in list(self.__cannon_controls):
            if cannon not in cannons:   # e.g. it was added after play was pressed, and restart took it away
                self.__cannon_controls.pop(cannon).deleteLater()
        for cannon in cannons:
            if cannon not in self.__cannon_controls:
                controls = CannonControls(cannon, self.view)
                controls.aim_button.clicked.connect(lambda _, cannon=cannon: self.__show_projectile_input(cannon))
                controls.reload_button.clicked.connect(lambda _, cannon=cannon: self.__simulation.reload_cannon(cannon))
                controls.show()
                self.__cannon_controls[cannon] = controls
            rect = self.__simulation.drawer.cannon_rect(self.__simulation.scene, cannon)
            self.__cannon_controls[cannon].place_below(self.view.from_scene((rect.centerx, 690)))

    def cannon_controls(self, cannon):
        """The buttons under a cannon."""
        return self.__cannon_controls[cannon]

    def __show_projectile_input(self, cannon):
        self.side_panel.show_panel(ProjectileInput(self.__simulation, cannon))

    # ---- The panels --------------------------------------------------------------------------------------------

    def __toggle_panel(self, panel_type, make):
        # the toolbar's button for a panel opens it, or closes it if it is open
        if isinstance(self.side_panel.first_panel, panel_type):
            self.side_panel.close_all()
        else:
            self.side_panel.show_panel(make())

    def __side_panel_changed(self):
        # shows which panels are open, and gives the scene the whole width when none is
        first = self.side_panel.first_panel
        for button, panel_type in ((self.object_tab_button, ObjectTab), (self.properties_button, SceneObjectProperties),
                                   (self.interactive_mode_button, InteractiveMode), (self.settings_button, Settings)):
            button.setChecked(isinstance(first, panel_type))
        self.graph_button.setChecked(not self.graph_panel.isHidden())
        self.side_column.setVisible(first is not None or not self.graph_panel.isHidden())

    def __toggle_object_tab(self):
        self.__toggle_panel(ObjectTab, lambda: ObjectTab(self.__simulation))

    def __toggle_properties(self):
        self.__toggle_panel(SceneObjectProperties, lambda: SceneObjectProperties(self.__simulation))

    def __toggle_interactive_mode(self):
        if self.__interactive_mode is None:
            self.__interactive_mode = InteractiveMode(self.__simulation, self.__simulation.username)
        self.__toggle_panel(InteractiveMode, lambda: self.__interactive_mode)

    def __toggle_settings(self):
        self.__toggle_panel(Settings, lambda: self.settings_window)

    def __toggle_graph(self):
        if self.graph_panel.isHidden():
            self.graph_panel.show()
            self.graph_panel.refresh()
        else:
            self.graph_panel.close()    # which clears its data
        self.__side_panel_changed()

    # ---- Saving and leaving ------------------------------------------------------------------------------------

    def show_save_panel(self, _=None, then=None):
        """Open the panel for saving the project. then: called once it has been saved."""
        def saved(message):
            self.show_message(message)
            if then is not None:
                then()

        self.side_panel.show_panel(SaveProject(self.__simulation, on_saved=saved))

    def may_leave(self, then):
        """Whether the simulator can be closed now. If there are unsaved changes this asks what to do with them. When the
        user chooses to save, it returns False and opens the save panel, which calls then once they're saved."""
        if not self.__simulation.has_unsaved_changes:
            return True
        guest = self.__simulation.username == "Guest"
        running, self.__simulation.resume = self.__simulation.resume, False     # hold still while they decide
        choice = self.__ask_about_changes(guest)
        if choice == "leave":
            return True
        if choice == "save":
            self.show_save_panel(then=then)
        else:
            self.__simulation.resume = running
        return False

    def __ask_about_changes(self, guest):
        # "save", "leave" (without saving) or "stay"
        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Question)
        box.setWindowTitle("Leave the simulator?")
        if guest:
            box.setText("Leave without saving?")
            box.setInformativeText("Projects can only be saved when you're signed in, so your changes will be lost.")
            save_button = None
        else:
            box.setText("Save your changes before leaving?")
            box.setInformativeText("If you don't save them, they will be lost.")
            save_button = box.addButton("Save", QtWidgets.QMessageBox.AcceptRole)
        leave_button = box.addButton("Leave" if guest else "Don't save", QtWidgets.QMessageBox.DestructiveRole)
        stay_button = box.addButton("Stay" if guest else "Cancel", QtWidgets.QMessageBox.RejectRole)
        box.setDefaultButton(save_button or stay_button)
        box.setEscapeButton(stay_button)
        box.exec_()
        clicked = box.clickedButton()
        if clicked is leave_button:
            return "leave"
        return "save" if save_button is not None and clicked is save_button else "stay"

    def __go_to_menu(self):
        if self.may_leave(then=self.__leave):
            self.__leave()


class CannonControls(QtWidgets.QWidget):
    """The buttons shown under a cannon in the scene."""

    def __init__(self, cannon, view):
        super().__init__(view)
        self.aim_button = QtWidgets.QPushButton("Aim and fire")
        self.aim_button.setToolTip(f"Set {cannon.name}'s angle and launch speed")
        self.reload_button = QtWidgets.QPushButton("Reload")
        self.reload_button.setToolTip("Put the projectile back in the barrel")
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self.aim_button)
        layout.addWidget(self.reload_button)
        focus_with_tab_only(self)

    def place_below(self, point):
        """Move so the middle of the top edge is at point, or as near as fits in the scene."""
        size = self.sizeHint()
        self.resize(size)
        x = min(max(point.x() - size.width() // 2, 4), self.parent().width() - size.width() - 4)
        self.move(x, min(point.y(), self.parent().height() - size.height() - 4))
