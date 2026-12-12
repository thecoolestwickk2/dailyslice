"""The blade engine: infinite straight cuts and the rules that judge them.

A "cut" is the segment the player dragged: (x1, y1, x2, y2).
A "level" is any object with: polygon, cuts, pieces, zones, must, pins, apart.
"""
import math
from dataclasses import dataclass

import shapely
from shapely.geometry import LineString, Point, Polygon

MIN_SHARE = 0.08     # smallest legal chunk, as a share of the whole shape
SNAP_PX = 8.0        # a cut this close to a star snaps onto it
DOT_PX = 6.0         # a cut closer than this to a dot is "on" it
REACH = 2000.0       # how far each side a cut is extended
DUST_AREA = 1.0      # px^2; ignore floating-point crumbs


@dataclass
class Result:
    chunks: list
    ratios: list
    errors: list      # human-readable rule violations
    complete: bool    # all cuts for this round have been placed

    @property
    def valid(self) -> bool:
        return self.complete and not self.errors


def extend(cut) -> LineString:
    x1, y1, x2, y2 = cut
    length = math.hypot(x2 - x1, y2 - y1)
    if length == 0:
        raise ValueError("a cut needs two different points")
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    return LineString([(x1 - ux * REACH, y1 - uy * REACH), (x2 + ux * REACH, y2 + uy * REACH)])


def snap(cut, pins):
    """Slide a near-miss sideways so it passes exactly through a star.

    Without this, a cut 5px off a star shaves a tiny sliver and gets rejected.
    If the line is near two stars it is re-aimed through both.
    """
    x1, y1, x2, y2 = cut
    length = math.hypot(x2 - x1, y2 - y1)
    nx, ny = -(y2 - y1) / length, (x2 - x1) / length
    near = sorted((abs(off), off, p) for p in pins
                  for off in [(p[0] - x1) * nx + (p[1] - y1) * ny] if abs(off) < SNAP_PX)
    if len(near) >= 2:
        (_, _, a), (_, _, b) = near[:2]
        return (a[0], a[1], b[0], b[1])
    if near:
        off = near[0][1]
        return (x1 + nx * off, y1 + ny * off, x2 + nx * off, y2 + ny * off)
    return tuple(cut)


def _halves(cut):
    """The two huge rectangles on either side of a cut."""
    (ax, ay), (bx, by) = extend(cut).coords
    length = math.hypot(bx - ax, by - ay)
    nx, ny = -(by - ay) / length * REACH, (bx - ax) / length * REACH
    return [Polygon([(ax, ay), (bx, by), (bx + s * nx, by + s * ny), (ax + s * nx, ay + s * ny)])
            for s in (1, -1)]


def split_all(polygon: Polygon, cuts) -> list:
    # Intersecting with each side is several times faster than shapely.ops.split,
    # which matters when the daily solver tries thousands of cuts.
    pieces = [polygon]
    for cut in cuts:
        halves = _halves(cut)
        pieces = [
            part
            for piece in pieces
            for side in shapely.intersection(piece, halves)
            for part in getattr(side, "geoms", [side])
            if part.geom_type == "Polygon" and part.area > DUST_AREA
        ]
    return pieces


def hits_dead_zone(level, cuts) -> bool:
    return any(extend(c).intersects(zone) for c in cuts for zone in level.zones)


def is_solution(level, cuts) -> bool:
    """Fast yes/no for bulk searches: skips the slow split when the red zone is hit."""
    return not hits_dead_zone(level, cuts) and evaluate(level, cuts).valid


def evaluate(level, cuts) -> Result:
    chunks = split_all(level.polygon, cuts)
    total = level.polygon.area
    ratios = [c.area / total for c in chunks]
    complete = len(cuts) == level.cuts
    errors = []
    lines = [extend(c) for c in cuts]

    if hits_dead_zone(level, cuts):
        errors.append("A cut touches a red zone")
    # Checked even mid-round: a chunk that is already too small can never grow.
    if any(r < MIN_SHARE for r in ratios):
        errors.append(f"Every chunk needs at least {MIN_SHARE:.0%} of the area")
    if complete:
        if len(chunks) != level.pieces:
            errors.append(f"Need exactly {level.pieces} chunks, you have {len(chunks)}")
        if level.must is not None and not any(l.intersects(level.must) for l in lines):
            errors.append("One cut must cross the green patch")
        if any(not any(l.distance(Point(pin)) < SNAP_PX for l in lines) for pin in level.pins):
            errors.append("Every star needs a cut through it")
        if level.apart:
            dots = [Point(d) for d in level.apart]
            if any(l.distance(d) < DOT_PX for l in lines for d in dots):
                errors.append("A cut is right on top of a dot")
            else:
                owner = [next((i for i, c in enumerate(chunks) if c.contains(d)), None) for d in dots]
                if None in owner or len(set(owner)) < len(owner):
                    errors.append("The dots must all be in different pieces")
    return Result(chunks, ratios, errors, complete)
