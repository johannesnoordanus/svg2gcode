"""
Implementation of a series of continuous straight line-segments.
"""
import warnings
import copy

from svg2gcode.svg_to_gcode.geometry import Chain, Curve, Line
from svg2gcode.svg_to_gcode import TOLERANCES


class LineSegmentChain(Chain):
    """
    The LineSegmentChain class inherits form the abstract Chain class. It represents a series of continuous straight
    line-segments.

    LineSegmentChains can be instantiated either conventionally or through the static method line_segment_approximation(),
    which approximates any Curve with a series of line-segments contained in a new LineSegmentChain instance.
    """

    def __repr__(self):
        return f"{type(self)}({len(self._curves)} curves: {[line.__repr__() for line in self._curves[:2]]}...)"

    def append(self, new_curve: Line):
        if self._curves:
            line = self._curves[-1]

            # Assert continuity
            if abs(line.end - new_curve.start) > TOLERANCES['input']:
                warnings.warn(f"The end of the last line is different from the start of the new line"
                              f" |{line.end} - {new_curve.start}| >= {TOLERANCES['input']}")

            # Join lines
            new_curve.start = line.end

        self._curves.append(new_curve)

    @staticmethod
    def clockwise(line_chains: list[Chain]) -> bool | None:
        """
        Return true when line chain rotates clockwise

        """

        leftmost_line = None
        # Search non horizontal line with lowest x
        if line_chains:
            for line_chain in line_chains:
                for line in line_chain:
                    if leftmost_line is None or leftmost_line.start.x > line.start.x:
                        leftmost_line = line

        if leftmost_line is not None:
            d_x = leftmost_line.end.x - leftmost_line.start.x
            d_y = leftmost_line.end.y - leftmost_line.start.y
            # This is because line chains are loops - having connected end points - and we
            # have the leftmost start point, so a line vector (directions) can
            # either go up (higher y value) and right (higher x value) which indicates
            # the line chain is rotation clockwise or down which indicates a counter
            # clockwise rotation.
            # Another way of viewing this is that the leftmost start point pins the loop
            # down because lines cannot be left of it.
            #print(f"leftmost line: start: {leftmost_line.start}, end: {leftmost_line.end}, clockwise: {d_x >= 0 and d_y >= 0}")

            # note that d_x and d_y == 0 cannot occeur because each line segment has a length > 0
            return d_x >= 0 and d_y >= 0

        # Not defined
        return None

    @staticmethod
    def delta_chain(line_chain, offset: float) -> "LineSegmentChain":
        """
        Return a line chain offset to the given chain. If the chain rotates clockwise a positive offset
        results in a delta chain outwards of (enclosing/wrapping around) the given line chain.

        """
        delta_chain = LineSegmentChain()

        for line in line_chain:
            # get line parallel at an offset
            line_delta = Line.offset_line(offset, line)

            if delta_chain.chain_size():
                # calculate intersection of previous line and current line
                intersect = Line.line_intersection(delta_chain.get(-1), line_delta, strict = True, precision = 6)

                if intersect is not None:
                    # lines cross
                    # set prev_line end to intersect
                    prev_line = copy.deepcopy(delta_chain.get(-1))
                    prev_line.end = intersect
                    delta_chain.set(-1, prev_line)

                    # set line_delta start to intersect
                    line_delta.start = intersect
                else:
                    # lines do not intersect and do not connect, add edge to fill the gap
                    line_gap = Line(delta_chain.get(-1).end, line_delta.start)
                    delta_chain.append(line_gap)

            delta_chain.append(line_delta)

        # check if line chain is a loop
        if line_chain.get(0).start == line_chain.get(-1).end:
            # calculate intersection of last delta line and first delta line
            intersect = Line.line_intersection(delta_chain.get(-1), delta_chain.get(0), strict = True, precision = 6)

            if intersect is not None:
                # lines cross
                # set new start of first line of delta chain
                first_line = copy.deepcopy(delta_chain.get(0))
                first_line.start = intersect
                delta_chain.set(0, first_line)

                # set new end of last line of delta chain
                last_line = copy.deepcopy(delta_chain.get(-1))
                last_line.end = intersect
                delta_chain.set(-1, last_line)
            else:
                # lines do not intersect and do not connect, add edge to fill the gap
                line_gap = Line(delta_chain.get(-1).end, delta_chain.get(0).start)
                delta_chain.append(line_gap)

        return delta_chain

    @staticmethod
    def line_segment_approximation(shape, increment_growth=11 / 10, error_cap=None, error_floor=None) -> "LineSegmentChain":
        """
        This method approximates any shape using straight line segments.

        :param shape: The shape to be approximated.
        :param increment_growth: the scale by which line_segments grow and shrink. Must be > 1.
        :param error_cap: the maximum acceptable deviation from the curve.
        :param error_floor: the maximum minimum deviation from the curve before segment length starts growing again.
        :return: A LineSegmentChain which approximates the given shape.
        """

        error_cap = TOLERANCES['approximation'] if error_cap is None else error_cap
        error_floor = (increment_growth - 1) * error_cap if error_floor is None else error_floor

        if error_cap <= 0:
            raise ValueError(f"This algorithm is approximate. error_cap must be a non-zero positive float. Not {error_cap}")

        if increment_growth <= 1:
            raise ValueError(f"increment_growth must be > 1. Not {increment_growth}")

        lines = LineSegmentChain()

        if isinstance(shape, Line):
            lines.append(shape)
            return lines

        t = 0
        line_start = shape.start
        increment = 5

        while t < 1:
            new_t = t + increment

            if new_t > 1:
                new_t = 1

            line_end = shape.point(new_t)
            line = Line(line_start, line_end, shape.path_attrib)

            distance = Curve.max_distance(shape, line, t_range1=(t, new_t))

            # If the error is too high, reduce increment and restart cycle
            if distance > error_cap:
                increment /= increment_growth
                continue

            # If the error is very low, increase increment but DO NOT restart cycle.
            if distance < error_floor:
                increment *= increment_growth

            lines.append(line)

            line_start = line_end
            t = new_t

        return lines
