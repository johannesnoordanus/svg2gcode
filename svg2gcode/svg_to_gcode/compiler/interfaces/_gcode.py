"""
Gcode interface
"""
import warnings
import math

from svg2gcode.svg_to_gcode.formulas import linear_map
from svg2gcode.svg_to_gcode.compiler.interfaces import Interface
from svg2gcode.svg_to_gcode.geometry import Vector
from svg2gcode.svg_to_gcode import TOLERANCES

VERBOSE = False


class Gcode(Interface):
    """
    Implements Gcode interface.
    """

    warn_nr = 0

    def __init__(self):
        self.init_state()
        self._machine_params = None
        # Round outputs to the same number of significant figures as the operational tolerance.
        self.precision = abs(round(math.log(TOLERANCES["operation"], 10)))

    def init_state(self):
        self.position = None
        self._next_speed = None
        self._current_speed = None
        self._next_laser_power = None
        self._current_laser_power = None
        self._laser_mode = None
        self._laser_mode_changed = True
        self._bounding_box = None
        self._unit = None
        self._fan_state = "M9"          # fan is off

    def set_machine_parameters(self, params):
        self._machine_params = params

    """
        GRBL 1.1 modes and defaults:
        Modal Group                     | Member Words
        --------------------------------|----------------------------------------------------------
        Motion Mode	                | G0 (default), G1, G2, G3, G38.2, G38.3, G38.4, G38.5, G80
        Coordinate System Select        | G54 (default), G55, G56, G57, G58, G59
        Plane Select	                | G17 (default), G18, G19
        Distance Mode                   | G90 (default), G91
        Arc IJK Distance Mode	        | G91.1 (default)
        Feed Rate Mode	                | G93, G94 (default)
        Units Mode	                | G20, G21 (default)
        Cutter Radius Compensation      | G40 (default)
        Tool Length Offset              | G43.1, G49 (default)
        Program Mode                    | M0 (default), M1, M2, M30
        Spindle State                   | M3, M4, M5 (default)
        Coolant State                   | M7, M8, M9 (default)
        Override Control                | M56
    """

    def code_initialize(self):
        # Set initial machine state.
        # Note gcode 1.1 modes below are default upon machine initialisation (see defaults above),
        # but are set to make sure they are after a previous job.
        # Note that distance mode G90 is set by default upon machine initialisation, but can
        # be set/changed later on via this interface.
        # Unit mode G21 (mm) is set by default and can also be changed later on via this interface.
        return ("\n; Machine settings:\n"
                "; G17: XY plane selection for arcs (vs. G18 XZ, G19 YZ),\n"
                "; G54: Primary work coordinate system,\n"
                "; G94: Units-per-minute feed rate mode,\n"
                "; G00: Rapid positioning mode\n"
                "G17 G54 G94 G00\n")

    def set_movement_speed(self, speed):
        self._next_speed = speed
        return ''

    def rapid_move(self, x=None, y=None, z=None):
	# While in laser mode, G0 command sets 'rapid move' and disables the laser during the move (non cut moves),
	# G1 sets 'linear move' and makes a cut when the laser mode is either M3 (constant laser power) or M4 (dynamic
	# laser power). M4 does a cut only when an actual move takes place (otherwise the laser is disabled).

	# Note that G1 can have parameters ('Spindle Speed' and or 'Feed Rate'), but G0 can have none.
	# Note also that G0 is the default motion mode upon power up and reset.
        # See https://github.com/gnea/grbl/wiki/Grbl-v1.1-Laser-Mode

        # Don't do anything if rapid move was called without passing a value.
        if x is None and y is None and z is None:
            warnings.warn("rapid_move command invoked without arguments.")
            return ''

        # remove decimal places in coordinates
        x_precision = 0 if x is not None and x.is_integer() else self.precision
        y_precision = 0 if y is not None and y.is_integer() else self.precision
        z_precision = 0 if z is not None and z.is_integer() else self.precision

        command = ''
        # Move if at least one coordinate is set and a coordinate is not the same as the current position.
        command += f" X{x:.{x_precision}f}" if (x is not None and (self.position is None or abs(self.position.x - x) > TOLERANCES["operation"])) else ''
        command += f" Y{y:.{y_precision}f}" if (y is not None and (self.position is None or abs(self.position.y - y) > TOLERANCES["operation"])) else ''
        command += f" Z{z:.{z_precision}f}" if z is not None else ''

        # Don't do anything if the move is redundant.
        if command == '':
            warnings.warn("rapid_move command to the same position.")
            return ''

        command = "G0" + command

        if self.position is not None or (x is not None and y is not None):
            if x is None:
                x = self.position.x

            if y is None:
                y = self.position.y

            self.position = Vector(x, y)

        if VERBOSE:
            print(f"Move to {x}, {y}, {z}")

        return command

    def linear_move(self, x=None, y=None, z=None):
	# While in laser mode, G0 command sets 'rapid move' and disables the laser during the move (non cut moves),
	# G1 sets 'linear move' and makes a cut when the laser mode is either M3 (constant laser power) or M4 (dynamic
	# laser power). M4 does a cut only when an actual move takes place (otherwise the laser is disabled).

	# Note that G1 can have parameters ('Spindle Speed' and or 'Feed Rate'), but G0 can have none.
	# Note also that G0 is the default motion mode upon power up and reset.
        # See https://github.com/gnea/grbl/wiki/Grbl-v1.1-Laser-Mode

        if self._next_speed is None:
            raise ValueError("Undefined movement speed. Call set_movement_speed before executing movement commands.")

        # Don't do anything if linear move was called without passing a value.
        if x is None and y is None and z is None:
            warnings.warn("linear_move command invoked without arguments.")
            return ''

        # remove decimal places in coordinates
        x_precision = 0 if x is not None and x.is_integer() else self.precision
        y_precision = 0 if y is not None and y.is_integer() else self.precision
        z_precision = 0 if z is not None and z.is_integer() else self.precision

        command = ''
        # Move if at least one coordinate is set and a coordinate is not the same as the current position.
        command += f" X{x:.{x_precision}f}" if (x is not None and (self.position is None or abs(self.position.x - x) > TOLERANCES["operation"])) else ''
        command += f" Y{y:.{y_precision}f}" if (y is not None and (self.position is None or abs(self.position.y - y) > TOLERANCES["operation"])) else ''
        command += f" Z{z:.{z_precision}f}" if z is not None else ''

        # Don't do anything if the move is redundant.
        if command == '':
            if Gcode.warn_nr > 10:
                warnings.warn("linear_move command to the same position.")
            Gcode.warn_nr += 1
            return ''

	# Note that G1 can have parameters 'Spindle Speed' (laser power) and or 'Feed Rate' (cutting speed), but G0 can have none.
        command = "G1" + command
	# add laser power (spindle speed) parameter when cutting speed changes
        if self._current_laser_power != self._next_laser_power:
            self._current_laser_power = self._next_laser_power
            command += f" S{self._current_laser_power}"
	# add movement speed (Feed rate) parameter when cutting speed changes
        if self._current_speed != self._next_speed:
            self._current_speed = self._next_speed
            command += f" F{self._current_speed}"

        if self.position is not None or (x is not None and y is not None):
            if x is None:
                x = self.position.x

            if y is None:
                y = self.position.y

            self.position = Vector(x, y)

        if VERBOSE:
            print(f"Move to {x}, {y}, {z}")

        return command + ''

    def set_fan_state(self, fan_state: str, force = False) -> str:
        # set fan to a new state or return ''
        if force or (fan_state != '' and self._fan_state != fan_state):
            # new state
            self._fan_state = fan_state
            return "\n" + fan_state

        # not a new state
        return ''

    def laser_off(self, fan_off = True):
        self._laser_mode = 'M5'
        self._laser_mode_changed = True
        new_state = "M9" if self._machine_params['fan'] and fan_off else ''
        new_mode = "M5" + self.set_fan_state(new_state) # laser off, (fan off when available)
        return f"{new_mode}"

    def set_laser_power(self, power, fan_on = True):
        if power < 0 or power > 1:
            raise ValueError(f"{power} is out of bounds. Laser power must be given between 0 and 1. "
                             f"The interface will scale it correctly.")

	# set power for next linear move
        return self.set_laser_power_value(int(linear_map(self._machine_params['minimum_laser_power'], self._machine_params['maximum_laser_power'], power)), fan_on)

    def set_laser_power_value(self, machine_value, fan_on = True) -> str:
        """
        Set laser power directly - in target machine values - not as a fraction.
        """
	# set power for next linear move
        self._next_laser_power = machine_value

        # (fan on when available), laser_on
        new_state = "M8" if self._machine_params['fan'] and fan_on else ''
        new_mode = self.set_fan_state(new_state) + ("\n" + self._laser_mode if self._laser_mode_changed else '')
        self._laser_mode_changed = False
	# return laser mode (M3 constant laser power or M4 dynamic laser power) when laser mode changed
        return f"; F{self._next_speed} {self._unit}/min, power S{machine_value}{new_mode}"

    def set_laser_mode(self, mode):
	# set constant/dynamic laser power mode
        previous_laser_mode = self._laser_mode
        self._laser_mode = 'M3' if mode == "constant" else 'M4'

        self._laser_mode_changed = previous_laser_mode != self._laser_mode
        return ''

    def set_distance_mode(self, distance_mode):
        # set absolute/relative coordinates
        return self.set_absolute_coordinates() if distance_mode == "absolute" else self.set_relative_coordinates()

    def set_absolute_coordinates(self):
        return "G90"

    def set_relative_coordinates(self):
        return "G91"

    def program_end(self):
        return "M2"

    def dwell(self, milliseconds):
        # Gcode G4 parameter is in seconds:
        # http://linuxcnc.org/docs/html/gcode/g-code.html#gcode:g4
        return f"G4 P{milliseconds/1000}"

    def set_origin_at_position(self):
        self.position = Vector(0, 0)
        return "G92 X0 Y0 Z0"

    def set_unit(self, unit):
        self._unit = unit
        if unit == "mm":
            return "G21"

        if unit == "inch":
            return "G20"

        return ''

    def home_axes(self):
        return "G28"
