"""Builds a day's puzzle and proves a perfect 500 is possible before using it.

The proof: one solution per round, each scoring 100 for uniqueness, which between
them earn all the achievements without Wood Shavings, and which still work when
the drag is a couple of pixels off. If the search can't find that, the day's
shapes are re-rolled (still deterministically from the date).
"""
import itertools
import json
import math
import random
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from shapely.geometry import Polygon

import badges
import scorer
import shapes
import slicer

WOBBLE_PX = 2        # how shaky a hand the perfect run must tolerate
GOOD = [b for b in badges.ALL_BADGES if b.points > 0]
EVERYTHING = (1 << len(GOOD)) - 1


@dataclass(frozen=True)
class Day:
    levels: tuple
    bots: tuple      # per round: ((cuts, fingerprint), ...)
    proof: tuple     # per round: cuts of one perfect run (never shown to players)


def _line(rng, level):
    centre = level.polygon.centroid
    corners = list(level.polygon.exterior.coords)[:-1]
    kind = rng.random()
    if level.apart and kind < 0.35:
        return shapes.smart_cut(rng, level)
    if kind < 0.30:
        return shapes.random_cut(rng)
    if kind < 0.55:
        return shapes.random_cut(rng, (centre.x, centre.y))
    if kind < 0.80:
        a, b = rng.sample(corners, 2)
        return (*a, *b)
    return shapes.random_cut(rng, rng.choice(corners))


def _candidate(rng, level):
    cuts = [_line(rng, level)]
    while len(cuts) < level.cuts:
        cut = _line(rng, level)
        if rng.random() < 0.35:          # parallel or square to an earlier cut
            x1, y1, x2, y2 = rng.choice(cuts)
            angle = math.atan2(y2 - y1, x2 - x1) + rng.choice([0, math.pi / 2])
            cut = (cut[0], cut[1], cut[0] + 100 * math.cos(angle), cut[1] + 100 * math.sin(angle))
        cuts.append(cut)
    return shapes.force_pins(level, cuts)


def _options(day, level, bots, tries):
    """{badge bitmask: [cuts, ...]} for solutions that also score 100 for uniqueness."""
    rng = random.Random(f"{day}:proof{level.round_no}")
    found = []

    def attempt(cuts):
        if slicer.hits_dead_zone(level, cuts):
            return
        result = slicer.evaluate(level, cuts)
        if not result.valid:
            return
        hits = badges.qualifying(level.polygon, cuts, result.chunks)
        if any(b.points < 0 for b in hits):
            return
        mask = sum(1 << GOOD.index(b) for b in hits)
        found.append((mask, tuple(cuts), scorer.fingerprint(cuts, result.ratios)))

    for _ in range(tries):
        attempt(_candidate(rng, level))
    # Second pass: swap one cut of a good solution to stack more badges together.
    best = sorted(found, key=lambda f: -bin(f[0]).count("1"))[:150]
    for _ in range(tries // 2 if best else 0):
        cuts = list(rng.choice(best)[1])
        i = rng.randrange(len(level.pins), len(cuts))
        spare = _candidate(rng, level)[i]
        if rng.random() < 0.35:
            x1, y1, x2, y2 = cuts[i - 1]
            angle = math.atan2(y2 - y1, x2 - x1) + rng.choice([0, math.pi / 2])
            spare = (spare[0], spare[1], spare[0] + 100 * math.cos(angle), spare[1] + 100 * math.sin(angle))
        cuts[i] = spare
        attempt(cuts)
    if not found:
        return {}
    scores = scorer.uniqueness_many([f for _, _, f in found], [f for _, f in bots])
    options = {}
    for (mask, cuts, _), score in zip(found, scores):
        if score == 100 and len(options.setdefault(mask, [])) < 6:
            options[mask].append(cuts)
    return options


def _steady(level, bots, cuts, mask) -> bool:
    """Would a slightly shaky hand still get the same badges and score?"""
    if min(slicer.evaluate(level, cuts).ratios) < slicer.MIN_SHARE + 0.007:
        return False                       # too close to the 8% limit to be fair
    rng = random.Random(0)
    frame = level.polygon.envelope
    drags = []
    for cut in cuts:                       # the longest drag a player would make
        ends = list(slicer.extend(cut).intersection(frame).coords)
        drags.append((*ends[0], *ends[-1]))
    prints = []
    for trial in range(12):
        if trial - len(prints) > 1:        # already failed twice
            return False
        shaky = [slicer.snap(tuple(v + rng.uniform(-WOBBLE_PX, WOBBLE_PX) for v in d), level.pins)
                 for d in drags]
        result = slicer.evaluate(level, shaky)
        if not result.valid:
            continue
        hits = badges.qualifying(level.polygon, shaky, result.chunks)
        got = sum(1 << GOOD.index(b) for b in hits if b.points > 0)
        if got & mask == mask and all(b.points > 0 for b in hits):
            prints.append(scorer.fingerprint(shaky, result.ratios))
    if len(prints) < 11:
        return False
    return sum(s == 100 for s in scorer.uniqueness_many(prints, [f for _, f in bots])) >= 11


def _find_proof(day, levels, bots):
    options = [_options(day, level, crowd, tries)
               for level, crowd, tries in zip(levels, bots, (6000, 3000, 4000))]
    checked = {}

    def steady(i, need):
        """A solution for round i that reliably earns the badges in `need`."""
        if (i, need) not in checked:
            pool = (c for mask, group in options[i].items() if mask & need == need for c in group)
            checked[i, need] = next(
                (c for c in itertools.islice(pool, 12) if _steady(levels[i], bots[i], c, need)), None)
        return checked[i, need]

    # Only the badges each round is responsible for need to survive a shaky hand.
    tried = set()
    for masks in itertools.product(*options):
        if masks[0] | masks[1] | masks[2] != EVERYTHING:
            continue
        for order in itertools.permutations(range(3)):
            need, covered = [0, 0, 0], 0
            for i in order:
                need[i] = masks[i] & ~covered
                covered |= masks[i]
            if tuple(need) in tried:
                continue
            tried.add(tuple(need))
            proof = []
            for i in range(3):
                cuts = steady(i, need[i])
                if cuts is None:
                    break
                proof.append(cuts)
            else:
                return tuple(proof)
    return None


PUZZLES = Path(__file__).with_name("puzzles.json")   # written by prebuild.py


FORMAT = 3    # bump when levels change shape; old puzzles.json files are then ignored


def to_json(puzzle: Day) -> dict:
    def ring(poly):
        return None if poly is None else list(poly.exterior.coords)

    return {"levels": [{"n": l.round_no, "title": l.title, "poly": ring(l.polygon), "cuts": l.cuts,
                        "pieces": l.pieces, "kind": l.kind, "zones": [ring(z) for z in l.zones],
                        "must": ring(l.must), "pins": l.pins, "apart": l.apart}
                       for l in puzzle.levels],
            "bots": puzzle.bots, "proof": puzzle.proof}


def from_json(data: dict) -> Day:
    def tuples(value):
        return tuple(tuples(v) for v in value) if isinstance(value, list) else value

    levels = tuple(
        shapes.Level(d["n"], d["title"], Polygon(d["poly"]), d["cuts"], d["pieces"], d["kind"],
                     tuple(Polygon(z) for z in d["zones"]), Polygon(d["must"]) if d["must"] else None,
                     tuples(d["pins"]), tuples(d["apart"]))
        for d in data["levels"])
    return Day(levels, tuples(list(data["bots"])), tuples(list(data["proof"])))


@lru_cache(maxsize=4)
def _build(day: str) -> Day:
    if PUZZLES.exists():
        stored = json.loads(PUZZLES.read_text())
        if stored.get("_format") == FORMAT and stored.get(day):
            return from_json(stored[day])
    for attempt in range(20):
        levels = shapes.daily_levels(day, attempt)
        bots = tuple(scorer.bot_crowd(day, level) for level in levels)
        proof = _find_proof(day, levels, bots)
        if proof:
            return Day(levels, bots, proof)
    raise RuntimeError(f"no perfectible puzzle found for {day}")


def is_ready(day: str) -> bool:
    """True when the day can be served instantly (already built or stored)."""
    return day in _built or day in _stored_days()


@lru_cache(maxsize=1)
def _stored_days() -> frozenset:
    if not PUZZLES.exists():
        return frozenset()
    stored = json.loads(PUZZLES.read_text())
    return frozenset(stored) - {"_format"} if stored.get("_format") == FORMAT else frozenset()


_built = set()
_lock = threading.Lock()


def get(day: str) -> Day:
    with _lock:                  # never build the same day twice at once
        puzzle = _build(day)
        _built.add(day)
        return puzzle
