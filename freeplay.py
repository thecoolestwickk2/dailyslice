"""Free play: pick or roll three practice shapes, and pack them into a share link.

A link looks like  /free?s=square-0.twist-48213.boss-907
Each part is a shape kind plus a seed, which is all that's needed to rebuild it.
"""
import dataclasses
import random
import re
from functools import lru_cache

import shapes

BOT_COUNT = 120          # fewer than the daily 250, so new shapes are ready quickly


# Every hand-made silhouette is available, played by Warm-Up rules (2 cuts, 4 pieces).
PRESETS = {key: (name, points) for key, (name, _, points) in shapes.SILHOUETTES.items()}
GENERATED = {"warmup": 1, "twist": 2, "boss": 3}
NAMES = {"warmup": "Random convex shape", "twist": "Random twist (dents + a rule)",
         "boss": "Random boss (3 cuts + a rule)", **{key: name for key, (name, _) in PRESETS.items()}}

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
        return shapes.Level(round_no, name, shapes.placed(points, seed % 360), cuts=2, pieces=4)
    built = shapes.make(GENERATED[kind], random.Random(f"free:{kind}:{seed}"))
    return dataclasses.replace(built, round_no=round_no)


def levels(spec) -> tuple:
    return tuple(level(kind, seed, number) for number, (kind, seed) in enumerate(spec, start=1))
