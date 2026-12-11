"""Achievements. The eight good ones add up to exactly 200 points.

Each check is check(poly, cuts, chunks) -> bool. Each badge can be earned once per
day. To add one, write a check and add a Badge, keeping the positive total at 200
(daily.py will then make sure every day's shapes still allow all of them).
"""
import itertools
import math
from dataclasses import dataclass
from typing import Callable

from shapely.geometry import Point

from slicer import extend

CORNER_PX = 8        # how close a cut must pass to count as "through" a corner


@dataclass(frozen=True)
class Badge:
    name: str
    points: int
    icon: str
    how: str
    check: Callable


def _ratios(poly, chunks):
    return [c.area / poly.area for c in chunks]


def _corner_count(chunk, tolerance=2.0, nub=9.0) -> int:
    """Corners a person would see: ignores points on straight edges and tiny nubs.

    A cut that misses a corner by a pixel leaves a speck of an extra edge; without
    this, that "triangle" would count as having four sides.
    """
    pts = []
    for p in list(chunk.exterior.coords)[:-1]:
        if not pts or math.dist(p, pts[-1]) > nub:
            pts.append(p)
    if len(pts) > 1 and math.dist(pts[0], pts[-1]) <= nub:
        pts.pop()
    i = 0
    while i < len(pts) and len(pts) > 3:
        (ax, ay), (bx, by), (cx, cy) = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
        base = math.hypot(cx - ax, cy - ay)
        height = abs((cx - ax) * (by - ay) - (cy - ay) * (bx - ax)) / base if base else 0
        if height < tolerance:
            pts.pop(i)
            i = 0
        else:
            i += 1
    return len(pts)


def _angle_gaps(cuts):
    """Angle between every pair of cuts, 0 (parallel) to 90 (square)."""
    angles = [math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180 for x1, y1, x2, y2 in cuts]
    for (i, a), (j, b) in itertools.combinations(enumerate(angles), 2):
        yield i, j, min(abs(a - b), 180 - abs(a - b))


def fair_share(poly, cuts, chunks):
    r = _ratios(poly, chunks)
    return max(r) - min(r) <= 0.10


def compass_arrow(poly, cuts, chunks):
    triangles = [c for c in chunks if _corner_count(c) == 3]
    return any(a.distance(b) < 1e-6 for a, b in itertools.combinations(triangles, 2))


def bullseye(poly, cuts, chunks):
    centre = Point(poly.centroid)
    return any(extend(c).distance(centre) <= 5 for c in cuts)


def twin_blades(poly, cuts, chunks):
    return any(gap <= 4 for _, _, gap in _angle_gaps(cuts))


def square_deal(poly, cuts, chunks):
    return any(gap >= 87 and extend(cuts[i]).intersection(extend(cuts[j])).within(poly)
               for i, j, gap in _angle_gaps(cuts))


def connect_the_dots(poly, cuts, chunks):
    corners = [Point(p) for p in poly.exterior.coords[:-1]]
    return any(sum(extend(c).distance(p) <= CORNER_PX for p in corners) >= 2 for c in cuts)


def look_alikes(poly, cuts, chunks):
    r = sorted(_ratios(poly, chunks))
    return any(b - a <= 0.02 for a, b in zip(r, r[1:]))


def big_cheese(poly, cuts, chunks):
    return 0.50 <= max(_ratios(poly, chunks)) <= 0.60


def wood_shavings(poly, cuts, chunks):
    # With an 8% minimum chunk the biggest legal chunk is 76% (4 pieces) or 68% (5).
    return max(_ratios(poly, chunks)) > 0.60


ALL_BADGES = [
    Badge("Fair Share", 30, "⚖️", "Keep your biggest and smallest pieces within 10% of each other.", fair_share),
    Badge("Compass Arrow", 30, "🧭", "Make two triangles that touch each other.", compass_arrow),
    Badge("Twin Blades", 25, "⚔️", "Draw two cuts that are almost parallel (within 4°).", twin_blades),
    Badge("Connect the Dots", 25, "✏️", "Run one cut through two of the shape's corners.", connect_the_dots),
    Badge("Look-Alikes", 25, "👯", "Make two pieces the same size (within 2%).", look_alikes),
    Badge("Big Cheese", 25, "🧀", "Leave one big piece worth 50% to 60% of the shape.", big_cheese),
    Badge("Bullseye", 20, "🎯", "Cut right through the little × in the middle.", bullseye),
    Badge("Square Deal", 20, "📐", "Cross two cuts inside the shape at a right angle.", square_deal),
    Badge("Wood Shavings", -30, "🪵", "Oops: one piece hogs more than 60% of the shape.", wood_shavings),
]
BY_NAME = {b.name: b for b in ALL_BADGES}


def qualifying(poly, cuts, chunks) -> list:
    return [b for b in ALL_BADGES if b.check(poly, cuts, chunks)]


def new_awards(poly, cuts, chunks, already) -> list:
    """[(name, points)] earned now that weren't earned earlier today."""
    return [(b.name, b.points) for b in qualifying(poly, cuts, chunks) if b.name not in already]
