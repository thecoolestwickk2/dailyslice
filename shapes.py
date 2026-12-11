"""Daily level generator. The same date string always yields the same three levels."""
import math
import random
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from shapely import affinity
from shapely.geometry import Point, Polygon

import slicer

CANVAS = 500
CENTER = CANVAS / 2


@dataclass(frozen=True)
class Level:
    round_no: int
    title: str
    polygon: Polygon
    cuts: int
    pieces: int
    dead_zone: Polygon | None = None
    pinned: tuple | None = None


def _polar_polygon(rng, sides, radii) -> Polygon:
    """Vertices at increasing angles around the centre, so edges never cross."""
    step = 2 * math.pi / sides
    start = rng.uniform(0, 2 * math.pi)
    angles = np.array([start + i * step + rng.uniform(-0.25, 0.25) * step for i in range(sides)])
    r = np.array(radii)
    points = np.column_stack([CENTER + r * np.cos(angles), CENTER + r * np.sin(angles)])
    return Polygon(np.round(points, 1))


def _round1(rng) -> Level:
    # All points on one circle, then stretched: this is always convex.
    poly = _polar_polygon(rng, 5, [200] * 5)
    poly = affinity.scale(poly, xfact=rng.uniform(0.85, 1.1), yfact=rng.uniform(0.85, 1.1),
                          origin=(CENTER, CENTER))
    return Level(1, "Warm-Up", poly, cuts=2, pieces=4)


def _round2(rng) -> Level:
    while True:
        radii = [rng.uniform(170, 225) for _ in range(7)]
        for i in rng.sample(range(7), 2):
            radii[i] = rng.uniform(90, 130)       # dents make it concave
        poly = _polar_polygon(rng, 7, radii)
        if poly.convex_hull.area - poly.area < 0.08 * poly.area:
            continue
        zone = affinity.scale(poly, 0.2, 0.2, origin="centroid")
        angle = rng.uniform(0, 2 * math.pi)
        dist = rng.uniform(30, 60)
        zone = affinity.translate(zone, dist * math.cos(angle), dist * math.sin(angle))
        if poly.buffer(-12).contains(zone):
            return Level(2, "The Twist", poly, cuts=2, pieces=4, dead_zone=zone)


def _round3(rng) -> Level:
    radii = [rng.uniform(190, 232) if i % 2 == 0 else rng.uniform(115, 170) for i in range(9)]
    poly = _polar_polygon(rng, 9, radii)
    pinned = rng.choice(list(poly.exterior.coords)[:-1])
    return Level(3, "The Boss", poly, cuts=3, pieces=5, pinned=pinned)


def random_cut(rng, through=None):
    """A uniformly random cut, optionally through a given point."""
    a = through or (rng.uniform(60, 440), rng.uniform(60, 440))
    angle = rng.uniform(0, math.pi)
    return (a[0], a[1], a[0] + 100 * math.cos(angle), a[1] + 100 * math.sin(angle))


def _solvable(level, rng, tries=1500, needed=12) -> bool:
    """Reject layouts that random cuts can (almost) never solve."""
    found = 0
    for _ in range(tries):
        cuts = [random_cut(rng, level.pinned if i == 0 else None) for i in range(level.cuts)]
        if slicer.is_solution(level, cuts):
            found += 1
            if found >= needed:
                return True
    return False


@lru_cache(maxsize=32)
def daily_levels(day: str, attempt: int = 0) -> tuple:
    """`attempt` picks a fresh layout when daily.py rejects the previous one."""
    levels = []
    for number, build in enumerate((_round1, _round2, _round3), start=1):
        suffix = f":{attempt}" if attempt else ""
        rng = random.Random(f"{day}:round{number}{suffix}")   # string seeds are stable across runs
        while True:
            level = build(rng)
            if level.polygon.is_valid and _solvable(level, rng):
                break
        levels.append(level)
    return tuple(levels)
