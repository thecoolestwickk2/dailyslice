"""Free play: pick or roll three practice shapes, and pack them into a share link.

A link looks like  /free?s=square-0.twist-48213.boss-907
Each part is a shape kind plus a seed, which is all that's needed to rebuild it.
"""
import dataclasses
import math
import random
import re
from functools import lru_cache

from shapely.geometry import Polygon

import shapes

CENTER = shapes.CENTER
BOT_COUNT = 120          # fewer than the daily 250, so new shapes are ready quickly


def _ring(radii, start=-90.0):
    """Corners evenly spaced around the centre, one per radius."""
    return [(CENTER + r * math.cos(math.radians(start + i * 360 / len(radii))),
             CENTER + r * math.sin(math.radians(start + i * 360 / len(radii))))
            for i, r in enumerate(radii)]


# Hand-made shapes. They play by Warm-Up rules: 2 cuts, 4 pieces.
PRESETS = {
    "triangle": ("Triangle", _ring([210] * 3)),
    "square": ("Square", _ring([210] * 4, -45)),
    "hexagon": ("Hexagon", _ring([200] * 6)),
    "star": ("Star", _ring([215, 105] * 5)),
    "house": ("House", [(110, 220), (250, 80), (390, 220), (390, 400), (110, 400)]),
    "elbow": ("L-shape", [(110, 100), (260, 100), (260, 250), (400, 250), (400, 400), (110, 400)]),
    "arrow": ("Arrow", [(80, 190), (260, 190), (260, 100), (430, 250), (260, 400), (260, 310), (80, 310)]),
}
GENERATED = {"warmup": shapes._round1, "twist": shapes._round2, "boss": shapes._round3}
NAMES = {"warmup": "Random pentagon", "twist": "Random twist (red zone)", "boss": "Random boss (star, 3 cuts)",
         **{key: name for key, (name, _) in PRESETS.items()}}

_PART = re.compile(r"([a-z]{1,10})-(\d{1,6})")


def new_seed() -> int:
    return random.randrange(1, 1_000_000)


def random_spec() -> list:
    """Three fresh shapes in the daily's easy, tricky, boss order."""
    return [(kind, new_seed()) for kind in ("warmup", "twist", "boss")]


def encode(spec) -> str:
    return ".".join(f"{kind}-{seed}" for kind, seed in spec)


def decode(code: str):
    """[(kind, seed)] * 3, or None if the link is damaged. Input is untrusted."""
    parts = (code or "")[:80].split(".")
    matches = [_PART.fullmatch(p) for p in parts]
    if len(parts) != 3 or not all(m and m[1] in NAMES for m in matches):
        return None
    return [(m[1], int(m[2])) for m in matches]


@lru_cache(maxsize=256)
def level(kind: str, seed: int, round_no: int = 1) -> shapes.Level:
    if kind in PRESETS:
        # The seed spins the shape; seed 0 keeps it upright.
        name, points = PRESETS[kind]
        angle = math.radians(seed % 360)
        cos, sin = math.cos(angle), math.sin(angle)
        spun = [(CENTER + (x - CENTER) * cos - (y - CENTER) * sin,
                 CENTER + (x - CENTER) * sin + (y - CENTER) * cos) for x, y in points]
        return shapes.Level(round_no, name, Polygon(spun), cuts=2, pieces=4)
    rng = random.Random(f"free:{kind}:{seed}")
    while True:
        built = GENERATED[kind](rng)
        if built.polygon.is_valid and shapes._solvable(built, rng):
            return dataclasses.replace(built, round_no=round_no)


def levels(spec) -> tuple:
    return tuple(level(kind, seed, number) for number, (kind, seed) in enumerate(spec, start=1))
