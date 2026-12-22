from typing import NamedTuple

from PyQt5 import QtCore, QtWidgets


class Limits(NamedTuple):
    minimum: float
    maximum: float
    decimals: int


# shared by the add-object form and the properties panel, so whatever one accepts the other can show
MASS_LIMITS = Limits(0.001, 10000, 3)   # kg; 3 decimal places for light objects, e.g. a 0.057 kg tennis ball
ELASTICITY_LIMITS = Limits(0, 1, 2)     # 1 is a perfect bounce; above 1 an object would gain energy each bounce
FRICTION_LIMITS = Limits(0, 5, 2)       # can usefully go above 1: pymunk multiplies the two surfaces' frictions


class NumberInput(QtWidgets.QDoubleSpinBox):
    """A box for entering one number, such as a mass in kg, used by the simulator's forms.

    It only accepts numbers within its limits, so text such as "abc", "nan" or "inf" can't be typed.
    The name and unit are used in the message shown when the number in the box can't be used.
    """

    def __init__(self, parent, name, unit, minimum, maximum, value, step, decimals=2):
        super().__init__(parent)
        self.__name = name
        self.__unit = unit
        self.setLocale(QtCore.QLocale.c())  # always a full stop for the decimal point, whatever the system uses
        self.setDecimals(decimals)  # set before the limits and value, which are rounded to this many places
        self.setRange(minimum, maximum)
        self.setSingleStep(step)
        self.setValue(value)
        self.setAccessibleName(f"{name} ({unit})" if unit else name)
        self.setToolTip("B" + self.limits_text()[1:])   # "Between ..."

    def textFromValue(self, value):
        # show 50 and 0.5 rather than 50.00 and 0.50
        text = f"{value:.{self.decimals()}f}"
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        if text == "-0":
            text = "0"
        return text

    def limits_text(self):
        # e.g. "between 0.1 and 1000 kg"; no space before the degree sign
        unit = self.__unit if self.__unit in ("", "°") else " " + self.__unit
        return f"between {self.textFromValue(self.minimum())} and {self.textFromValue(self.maximum())}{unit}"

    def read(self):
        """Return the number in the box, or raise ValueError with a message for the user if it can't be used."""
        # while a number is being typed the text can be unfinished or below the limit (e.g. "", "-", or "0" when
        # the smallest mass is 0.1); value() would then quietly give the last valid number instead
        if not self.hasAcceptableInput():
            raise ValueError(f"{self.__name} must be a number {self.limits_text()}")
        return self.value()

    def keyPressEvent(self, event):
        # forms connect Enter (the text box's returnPressed) to their main button
        if event.key() not in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            super().keyPressEvent(event)
        elif event.isAutoRepeat():
            event.accept()  # holding Enter down counts once, or it would fire a cannon again and again
        elif not self.hasAcceptableInput():
            # Qt would put the last valid number back in place of the unfinished text, so only say Enter was pressed
            event.accept()
            self.lineEdit().returnPressed.emit()
        else:
            super().keyPressEvent(event)

    def focusOutEvent(self, event):
        # when the box loses focus (e.g. Done is clicked on Windows), Qt puts the last valid number back in place
        # of unfinished text without saying so; keep the text instead, so the form can say what is wrong with it
        text = self.lineEdit().text()
        acceptable = self.hasAcceptableInput()
        super().focusOutEvent(event)
        if not acceptable:
            self.lineEdit().setText(text)
