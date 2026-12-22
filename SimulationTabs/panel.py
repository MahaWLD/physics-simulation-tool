"""The column beside the scene, and the panels it shows one at a time."""
from PyQt5 import QtCore, QtWidgets

from theme import set_role


class Panel(QtWidgets.QWidget):
    """Something to show in the side column, such as the form for adding a ball. A panel closes itself when it is done
    with, as a window would, and the column then goes back to the panel before it."""

    panel_title = ""
    first_field = None  # the box to give the keyboard to when the panel opens, if it is one to type in straight away
    opened = QtCore.pyqtSignal(QtWidgets.QWidget)   # another panel, to show in place of this one until it closes
    closed = QtCore.pyqtSignal()

    def closeEvent(self, event):
        super().closeEvent(event)
        self.closed.emit()


def focus_with_tab_only(widget):
    """Stop a click on any of a widget's buttons giving it the keyboard. Space then presses a button that was reached with
    Tab, and is free to play and pause the simulation the rest of the time."""
    for button in widget.findChildren(QtWidgets.QAbstractButton):
        button.setFocusPolicy(QtCore.Qt.TabFocus)


class SidePanel(QtWidgets.QWidget):
    """Shows one panel at a time under its title, with a button to close it, and one to go back to the panel that opened
    it. It hides itself when there is nothing to show."""

    changed = QtCore.pyqtSignal()   # a different panel is showing, or none

    def __init__(self, parent=None):
        super().__init__(parent)
        self.__panels = []  # the panel showing is last, after the ones to go back to

        self.back_button = QtWidgets.QToolButton()
        self.back_button.setText("‹ Back")
        self.back_button.clicked.connect(lambda: self.panel.close())
        self.title_label = QtWidgets.QLabel()
        set_role(self.title_label, "title")
        self.close_button = QtWidgets.QToolButton()
        self.close_button.setText("✕")
        self.close_button.setToolTip("Close this panel")
        self.close_button.setAccessibleName("Close this panel")
        self.close_button.clicked.connect(self.close_all)

        header = QtWidgets.QHBoxLayout()
        header.addWidget(self.back_button)
        header.addWidget(self.title_label, 1)
        header.addWidget(self.close_button)

        self.__area = QtWidgets.QWidget()   # holds the panels, so that a tall one can be scrolled
        self.__area.setObjectName("panelArea")
        self.__stack = QtWidgets.QVBoxLayout(self.__area)
        self.__stack.setContentsMargins(0, 0, 0, 0)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.__area)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.addLayout(header)
        layout.addWidget(scroll, 1)
        self.hide()

    @property
    def panel(self):
        """The panel showing, or None."""
        return self.__panels[-1] if self.__panels else None

    @property
    def first_panel(self):
        """The panel that was opened from the toolbar, which the one showing may have been opened from, or None."""
        return self.__panels[0] if self.__panels else None

    def show_panel(self, panel):
        """Show this panel instead of any that are open."""
        self.close_all()
        self.__add(panel)

    def close_all(self):
        while self.__panels:
            self.panel.close()

    def __add(self, panel):
        if self.panel is not None:
            self.panel.hide()
        self.__panels.append(panel)
        focus_with_tab_only(panel)
        for kind in (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox, QtWidgets.QAbstractSlider, QtWidgets.QTabBar):
            for widget in panel.findChildren(kind):
                if not isinstance(widget, QtWidgets.QScrollBar):
                    widget.installEventFilter(self)
                    if widget.focusPolicy() == QtCore.Qt.WheelFocus:
                        widget.setFocusPolicy(QtCore.Qt.StrongFocus)    # by clicking or Tab, but not by the wheel
        panel.opened.connect(self.__add)
        panel.closed.connect(self.__panel_closed)
        self.__stack.addWidget(panel, 0, QtCore.Qt.AlignTop)
        self.__show_current()

    def eventFilter(self, widget, event):
        # The mouse wheel only changes a box, list or tab that is being used, so it is safe to scroll the column past one.
        # Numbers have no spaces, so Space is left to play and pause: Qt asks who wants it before it uses a shortcut
        if (event.type() == QtCore.QEvent.Wheel and not widget.hasFocus()
                or event.type() == QtCore.QEvent.ShortcutOverride and event.key() == QtCore.Qt.Key_Space
                and isinstance(widget, QtWidgets.QAbstractSpinBox)):
            event.ignore()  # so Qt offers it to what is behind
            return True
        return super().eventFilter(widget, event)

    def __panel_closed(self):
        panel = self.sender()
        if panel not in self.__panels:
            return
        panel.opened.disconnect(self.__add)
        panel.closed.disconnect(self.__panel_closed)
        self.__panels.remove(panel)
        self.__stack.removeWidget(panel)
        panel.setParent(None)   # its owner may show it again
        QtCore.QTimer.singleShot(0, lambda: panel)  # keeps it until its own closeEvent, which is running, is over
        self.__show_current()

    def __show_current(self):
        panel = self.panel
        if panel is not None:
            self.title_label.setText(panel.panel_title)
            self.back_button.setVisible(len(self.__panels) > 1)
            panel.show()
        self.setVisible(panel is not None)
        self.changed.emit()
        if panel is not None and panel.first_field is not None:
            panel.first_field.setFocus(QtCore.Qt.TabFocusReason)    # as Tab does, which also selects what is in it
