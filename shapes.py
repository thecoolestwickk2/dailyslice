"""Daily level generator. The same date string always yields the same three levels.

Every round picks a silhouette (many kinds), then maybe a twist on the rules:

  Round 1  Warm-Up   convex shapes, no extra rule
  Round 2  The Twist dents and hand-made concave shapes + one of 4 rules:
                     red     one red zone no cut may touch
                     twinred two red zones
                     green   one cut must cross the green patch
                     odd     dots A and B must end up in different pieces
  Round 3  The Boss  jagged shapes, 3 cuts, 5 pieces + one of 4 rules:
                     star     one cut must pass through the star
                     twostars two stars to visit
                     trio     dots A, B and C all in different pieces
                     starred  a star to visit and a red zone to dodge
"""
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
    kind: str = "plain"      # which rule twist this level has
    zones: tuple = ()        # red zones: no cut may touch
    must: Polygon | None = None   # green patch: some cut must cross it
    pins: tuple = ()         # stars: each needs a cut through it
    apart: tuple = ()        # lettered dots: must all land in different pieces


INTRO = {
    "plain": "Easy does it. Four pieces, two swipes.",
    "red": "Careful now: the red scribble bites.",
    "twinred": "Two red scribbles this time. Thread between them.",
    "green": "Something's growing! A cut has to cross the green patch.",
    "odd": "Dots A and B can't stand each other. Split them up.",
    "star": "The big one. Your knife has to visit the star.",
    "twostars": "Two stars to visit. A cut for each, or one clever line.",
    "trio": "Three dots, three different pieces. Good luck!",
    "starred": "Visit the star, dodge the red. Easy, right?",
}


def describe(level) -> str:
    text = f"{level.cuts} cuts, {level.pieces} pieces, none smaller than 8%."
    if level.zones:
        text += " No cut may touch the red scribble." if len(level.zones) == 1 \
            else " No cut may touch the red scribbles."
    if level.must is not None:
        text += " One cut must cross the green patch."
    if len(level.pins) == 1:
        text += " One cut must go through the star."
    elif level.pins:
        text += " Every star needs a cut through it."
    if level.apart:
        letters = ", ".join("ABC"[: len(level.apart)])
        text += f" Dots {letters} must end up in different pieces."
    return text


# ------------------------------------------------------------------ silhouettes
def ring(radii, start=-90.0):
    """Corners evenly spaced around the centre, one per radius."""
    return [(CENTER + r * math.cos(math.radians(start + i * 360 / len(radii))),
             CENTER + r * math.sin(math.radians(start + i * 360 / len(radii))))
            for i, r in enumerate(radii)]


# key -> (name, group, corners). Keys end up in free-play links, so keep them short.
SILHOUETTES = {
    "triangle": ("Triangle", "convex", ring([215] * 3)),
    "square": ("Square", "convex", ring([210] * 4, -45)),
    "pentagon": ("Pentagon", "convex", ring([210] * 5)),
    "hexagon": ("Hexagon", "convex", ring([205] * 6)),
    "octagon": ("Octagon", "convex", ring([205] * 8, -22.5)),
    "house": ("House", "convex", [(110, 220), (250, 80), (390, 220), (390, 400), (110, 400)]),
    "kite": ("Kite", "convex", [(250, 40), (400, 230), (250, 460), (100, 230)]),
    "trapezoid": ("Trapezoid", "convex", [(120, 130), (380, 130), (450, 380), (50, 380)]),
    "elbow": ("L-shape", "concave", [(110, 100), (260, 100), (260, 250), (400, 250), (400, 400), (110, 400)]),
    "arrow": ("Arrow", "concave", [(80, 190), (260, 190), (260, 100), (430, 250), (260, 400), (260, 310), (80, 310)]),
    "star": ("Star", "concave", ring([215, 105] * 5)),
    "cross": ("Plus sign", "concave", [(180, 40), (320, 40), (320, 180), (460, 180), (460, 320), (320, 320),
                                       (320, 460), (180, 460), (180, 320), (40, 320), (40, 180), (180, 180)]),
    "tee": ("T-shape", "concave", [(60, 70), (440, 70), (440, 190), (310, 190), (310, 440), (190, 440),
                                   (190, 190), (60, 190)]),
    "ushape": ("U-shape", "concave", [(70, 70), (200, 70), (200, 250), (300, 250), (300, 70), (430, 70),
                                      (430, 430), (70, 430)]),
    "stairs": ("Staircase", "concave", [(60, 60), (200, 60), (200, 170), (340, 170), (340, 280), (440, 280),
                                        (440, 440), (60, 440)]),
    "bolt": ("Lightning bolt", "jagged", [(270, 30), (110, 270), (230, 270), (190, 470), (400, 200),
                                          (270, 200), (340, 30)]),
    "comb": ("Comb", "jagged", [(60, 50), (440, 50), (440, 160), (190, 160), (190, 200), (440, 200),
                                (440, 300), (190, 300), (190, 340), (440, 340), (440, 450), (60, 450)]),
}


def spin(points, degrees):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return [(CENTER + (x - CENTER) * c - (y - CENTER) * s, CENTER + (x - CENTER) * s + (y - CENTER) * c)
            for x, y in points]


def fit(points, margin=30):
    """Shrink (never grow) to stay on the canvas, and centre the shape."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    size = max(max(xs) - min(xs), max(ys) - min(ys))
    scale = min(1.0, (CANVAS - 2 * margin) / size)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return [(CENTER + (x - cx) * scale, CENTER + (y - cy) * scale) for x, y in points]


def placed(points, degrees, sx=1.0, sy=1.0) -> Polygon:
    """Stretch, spin and fit a silhouette into the board."""
    stretched = [(CENTER + (x - CENTER) * sx, CENTER + (y - CENTER) * sy) for x, y in points]
    return Polygon(np.round(fit(spin(stretched, degrees)), 1))


def _silhouette(rng, group) -> Polygon:
    key = rng.choice([k for k, (_, g, _) in SILHOUETTES.items() if g == group])
    return placed(SILHOUETTES[key][2], rng.uniform(0, 360), rng.uniform(0.85, 1.15), rng.uniform(0.85, 1.15))


def _polar_polygon(rng, sides, radii) -> Polygon:
    """Vertices at increasing angles around the centre, so edges never cross."""
    step = 2 * math.pi / sides
    start = rng.uniform(0, 2 * math.pi)
    angles = np.array([start + i * step + rng.uniform(-0.25, 0.25) * step for i in range(sides)])
    r = np.array(radii)
    points = np.column_stack([CENTER + r * np.cos(angles), CENTER + r * np.sin(angles)])
    return Polygon(np.round(points, 1))


def _convex(rng) -> Polygon:
    if rng.random() < 0.5:
        return _silhouette(rng, "convex")
    # Points on one circle are always convex; stretching keeps them convex.
    while True:
        sides = rng.choice([3, 4, 5, 5, 6, 7])
        poly = _polar_polygon(rng, sides, [200] * sides)
        poly = affinity.scale(poly, rng.uniform(0.8, 1.15), rng.uniform(0.8, 1.15), origin=(CENTER, CENTER))
        if poly.area > 45_000:               # not a thin sliver
            return poly


def _concave(rng) -> Polygon:
    if rng.random() < 0.5:
        return _silhouette(rng, "concave")
    while True:
        sides = rng.choice([7, 7, 8, 9])
        radii = [rng.uniform(170, 225) for _ in range(sides)]
        for i in rng.sample(range(sides), rng.choice([2, 2, 3])):
            radii[i] = rng.uniform(85, 130)       # dents make it concave
        poly = _polar_polygon(rng, sides, radii)
        if poly.is_valid and poly.convex_hull.area - poly.area >= 0.08 * poly.area \
                and poly.contains(poly.centroid):
            return poly


def _jagged(rng) -> Polygon:
    pick = rng.random()
    if pick < 0.25:
        return _silhouette(rng, "jagged")
    sides = 9 if pick < 0.55 else 11 if pick < 0.8 else 14
    while True:
        if sides == 14:        # spiky seven-point star
            radii = [rng.uniform(190, 232) if i % 2 == 0 else rng.uniform(95, 140) for i in range(sides)]
        else:
            radii = [rng.uniform(190, 232) if i % 2 == 0 else rng.uniform(115, 170) for i in range(sides)]
        poly = _polar_polygon(rng, sides, radii)
        if poly.is_valid and poly.contains(poly.centroid):
            return poly


# ---------------------------------------------------------------- rule extras
def _blob(rng, x, y, radius) -> Polygon:
    angles = sorted(rng.uniform(0, 2 * math.pi) for _ in range(6))
    angles = [i * math.pi / 3 + rng.uniform(-0.3, 0.3) for i in range(6)]
    return Polygon([(x + radius * rng.uniform(0.75, 1.15) * math.cos(a),
                     y + radius * rng.uniform(0.75, 1.15) * math.sin(a)) for a in angles])


def _spots(rng, poly, count, lo, hi, gap):
    """Small blobs fully inside the shape and kept apart, or None if they won't fit."""
    inner, safe = poly.buffer(-14), poly.buffer(-8)
    minx, miny, maxx, maxy = poly.bounds
    blobs = []
    for _ in range(500):
        x, y, radius = rng.uniform(minx, maxx), rng.uniform(miny, maxy), rng.uniform(lo, hi)
        if not inner.contains(Point(x, y)):
            continue
        blob = _blob(rng, x, y, radius)
        if safe.contains(blob) and all(blob.distance(o) >= gap for o in blobs):
            blobs.append(blob)
            if len(blobs) == count:
                return tuple(blobs)
    return None


def _dots(rng, poly, count, apart=110):
    """Points well inside the shape and far from each other."""
    inner = poly.buffer(-24)
    minx, miny, maxx, maxy = poly.bounds
    found = []
    for _ in range(600):
        x, y = round(rng.uniform(minx, maxx), 1), round(rng.uniform(miny, maxy), 1)
        if inner.contains(Point(x, y)) and all(math.dist((x, y), d) >= apart for d in found):
            found.append((x, y))
            if len(found) == count:
                return tuple(found)
    return None


def _stars(rng, poly, count):
    """Outer corners (the tips), at least 120px apart."""
    hull = set(poly.convex_hull.exterior.coords)
    tips = [c for c in list(poly.exterior.coords)[:-1] if c in hull]
    rng.shuffle(tips)
    chosen = []
    for tip in tips:
        if all(math.dist(tip, c) >= 120 for c in chosen):
            chosen.append(tip)
            if len(chosen) == count:
                return tuple(chosen)
    return None


# ----------------------------------------------------------------------- rounds
KINDS = {1: ["plain"], 2: ["red", "twinred", "green", "odd"], 3: ["star", "twostars", "trio", "starred"]}


def _round1(rng, kind="plain"):
    return Level(1, "Warm-Up", _convex(rng), cuts=2, pieces=4)


def _round2(rng, kind):
    poly = _concave(rng)
    if kind == "red":
        zones = _spots(rng, poly, 1, 22, 34, 0)
        extra = {"zones": zones}
    elif kind == "twinred":
        zones = _spots(rng, poly, 2, 16, 24, 60)
        extra = {"zones": zones}
    elif kind == "green":
        zone = _spots(rng, poly, 1, 26, 36, 0)
        extra = {"must": zone[0] if zone else None}
        zones = zone
    else:
        zones = extra = _dots(rng, poly, 2)
        extra = {"apart": zones}
    if not zones:
        return None
    return Level(2, "The Twist", poly, cuts=2, pieces=4, kind=kind, **extra)


def _round3(rng, kind):
    poly = _jagged(rng)
    if kind == "star":
        pins = _stars(rng, poly, 1)
        extra = {"pins": pins}
    elif kind == "twostars":
        pins = _stars(rng, poly, 2)
        extra = {"pins": pins}
    elif kind == "trio":
        pins = _dots(rng, poly, 3, apart=100)
        extra = {"apart": pins}
    else:
        pins = _stars(rng, poly, 1)
        zones = _spots(rng, poly, 1, 20, 30, 0)
        extra = {"pins": pins, "zones": zones}
        pins = pins and zones
    if not pins or len(pins) < (2 if kind == "twostars" else 1):
        return None
    return Level(3, "The Boss", poly, cuts=3, pieces=5, kind=kind, **extra)


def smart_cut(rng, level):
    """A cut aimed between two of the level's dots, the way a person would try it."""
    a, b = rng.sample(level.apart, 2)
    t = rng.uniform(0.25, 0.75)
    x, y = a[0] + (b[0] - a[0]) * t + rng.uniform(-12, 12), a[1] + (b[1] - a[1]) * t + rng.uniform(-12, 12)
    angle = math.atan2(b[1] - a[1], b[0] - a[0]) + math.pi / 2 + rng.uniform(-0.7, 0.7)
    return (x, y, x + 100 * math.cos(angle), y + 100 * math.sin(angle))


def random_cut(rng, through=None):
    """A uniformly random cut, optionally through a given point."""
    a = through or (rng.uniform(60, 440), rng.uniform(60, 440))
    angle = rng.uniform(0, math.pi)
    return (a[0], a[1], a[0] + 100 * math.cos(angle), a[1] + 100 * math.sin(angle))


def force_pins(level, cuts) -> list:
    """Re-aim the first cuts so each passes through one of the level's stars."""
    cuts = list(cuts)
    for i, (px, py) in enumerate(level.pins):
        x1, y1, x2, y2 = cuts[i]
        cuts[i] = (px, py, px + x2 - x1, py + y2 - y1)
    return cuts


def _solvable(level, rng, tries=900, needed=8) -> bool:
    """Reject layouts that random cuts can (almost) never solve."""
    found = 0
    for _ in range(tries):
        cuts = [smart_cut(rng, level) if level.apart and rng.random() < 0.6 else
                random_cut(rng, level.pins[i] if i < len(level.pins) else None)
                for i in range(level.cuts)]
        if slicer.is_solution(level, cuts):
            found += 1
            if found >= needed:
                return True
    return False


def make(number, rng) -> Level:
    """Build round `number` until it is valid and can actually be solved."""
    build = (_round1, _round2, _round3)[number - 1]
    kind = rng.choice(KINDS[number])        # pick the rule first so each one is equally likely
    while True:
        level = build(rng, kind)
        if level and level.polygon.is_valid and _solvable(level, rng):
            return level


@lru_cache(maxsize=32)
def daily_levels(day: str, attempt: int = 0) -> tuple:
    """`attempt` picks a fresh layout when daily.py rejects the previous one."""
    suffix = f":{attempt}" if attempt else ""
    # String seeds are stable across runs, unlike hash().
    return tuple(make(number, random.Random(f"{day}:round{number}{suffix}")) for number in (1, 2, 3))
