"""The blade engine: infinite straight cuts and the rules that judge them.

A "cut" is the segment the player dragged: (x1, y1, x2, y2).
A "level" is any object with: polygon, cuts, pieces, dead_zone, pinned.
"""
import math
from dataclasses import dataclass

import shapely
from shapely.geometry import LineString, Point, Polygon

MIN_SHARE = 0.08     # smallest legal chunk, as a share of the whole shape
SNAP_PX = 8.0        # a cut this close to the gold vertex snaps onto it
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


def snap(cut, pinned):
    """Slide a near-miss sideways so it passes exactly through the pinned vertex.

    Without this, a cut 5px off the vertex shaves a tiny sliver and gets rejected.
    """
    if pinned is None:
        return tuple(cut)
    x1, y1, x2, y2 = cut
    length = math.hypot(x2 - x1, y2 - y1)
    nx, ny = -(y2 - y1) / length, (x2 - x1) / length
    offset = (pinned[0] - x1) * nx + (pinned[1] - y1) * ny
    if abs(offset) >= SNAP_PX:
        return tuple(cut)
    return (x1 + nx * offset, y1 + ny * offset, x2 + nx * offset, y2 + ny * offset)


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
    return level.dead_zone is not None and any(extend(c).intersects(level.dead_zone) for c in cuts)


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
        errors.append("A cut crosses the red zone")
    # Checked even mid-round: a chunk that is already too small can never grow.
    if any(r < MIN_SHARE for r in ratios):
        errors.append(f"Every chunk needs at least {MIN_SHARE:.0%} of the area")
    if complete:
        if len(chunks) != level.pieces:
            errors.append(f"Need exactly {level.pieces} chunks, you have {len(chunks)}")
        if level.pinned is not None:
            pin = Point(level.pinned)
            if not any(l.distance(pin) < SNAP_PX for l in lines):
                errors.append("One cut must pass through the gold vertex")
    return Result(chunks, ratios, errors, complete)
