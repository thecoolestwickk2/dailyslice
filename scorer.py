"""Rarity scoring against a crowd of 250 simulated players plus any real ones."""
import itertools
import math
import random
from functools import lru_cache

import numpy as np

import shapes
import slicer

BOT_COUNT = 250
ANGLE_STEP = 10      # degrees
AREA_STEP = 5        # percent
BANDWIDTH = 1.5      # in buckets: how close counts as "the same idea"
FULL_MARKS = 0.80    # rarer than 4 out of 5 players scores the full 100


def fingerprint(cuts, ratios):
    """Bucketed shape of an attempt, so a 2px nudge doesn't count as original."""
    angles = []
    for x1, y1, x2, y2 in cuts:
        deg = math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180
        angles.append(int(round(deg / ANGLE_STEP) * ANGLE_STEP) % 180)
    areas = [int(round(r * 100 / AREA_STEP) * AREA_STEP) for r in ratios]
    return (sorted(angles), sorted(areas))


def _densities(queries, crowd):
    """How crowded each query fingerprint's neighbourhood is."""
    qa = np.array([q[0] for q in queries], float)
    qr = np.array([q[1] for q in queries], float)
    ca = np.array([c[0] for c in crowd], float)
    cr = np.array([c[1] for c in crowd], float)
    # Angles wrap (170 deg is next to 0 deg), so try every pairing of the cuts.
    angle_sq = np.min([
        (np.minimum(d := np.abs(qa[:, None, list(p)] - ca[None, :, :]), 180 - d) ** 2).sum(axis=2)
        for p in itertools.permutations(range(qa.shape[1]))
    ], axis=0) / ANGLE_STEP ** 2
    area_sq = ((qr[:, None, :] - cr[None, :, :]) ** 2).sum(axis=2) / AREA_STEP ** 2
    return np.exp(-(angle_sq + area_sq) / BANDWIDTH ** 2).sum(axis=1)


@lru_cache(maxsize=32)
def _self_densities(crowd):
    return _densities(crowd, crowd) - 1               # don't count yourself


def uniqueness_many(player_fps, crowd_fps) -> list:
    """15 = the most obvious cut there is, 100 = rarer than 80% of the crowd."""
    mine = _densities(player_fps, crowd_fps)
    theirs = _self_densities(tuple((tuple(a), tuple(r)) for a, r in crowd_fps))
    share = (theirs[None, :] >= mine[:, None] - 1e-9).mean(axis=1)
    return [int(round(15 + 85 * min(1.0, float(s) / FULL_MARKS))) for s in share]


def uniqueness(player_fp, crowd_fps) -> int:
    return uniqueness_many([player_fp], crowd_fps)[0]


def _human_cut(rng, level):
    """One cut drawn the way people tend to: flat, upright, central, corner to corner."""
    if level.apart and rng.random() < 0.5:            # people aim between the dots
        return shapes.smart_cut(rng, level)
    c = level.polygon.centroid
    corners = list(level.polygon.exterior.coords)[:-1]
    jx, jy = c.x + rng.gauss(0, 18), c.y + rng.gauss(0, 18)
    style = rng.random()
    if style < 0.35:                                   # horizontal / vertical
        angle = rng.choice([0, math.pi / 2]) + rng.gauss(0, 0.04)
    elif style < 0.60:                                 # through the middle
        angle = rng.uniform(0, math.pi)
    elif style < 0.85:                                 # corner to corner
        (ax, ay), (bx, by) = rng.sample(corners, 2)
        return (ax, ay, bx, by)
    else:                                              # anything at all
        return shapes.random_cut(rng)
    return (jx, jy, jx + 100 * math.cos(angle), jy + 100 * math.sin(angle))


@lru_cache(maxsize=96)
def bot_crowd(day: str, level, count: int = BOT_COUNT) -> tuple:
    """((cuts, fingerprint), ...) for simulated players, same for everyone."""
    rng = random.Random(f"{day}:bots{level.round_no}")
    bots = []
    for _ in range(60_000):
        cuts = [_human_cut(rng, level) for _ in range(level.cuts)]
        cuts = shapes.force_pins(level, cuts)
        if slicer.hits_dead_zone(level, cuts):
            continue
        result = slicer.evaluate(level, cuts)
        if result.valid:
            bots.append((tuple(cuts), fingerprint(cuts, result.ratios)))
            if len(bots) == count:
                break
    # Very hard layouts may not reach the full count; top up with unrestricted random solutions.
    while len(bots) < 40:
        cuts = [shapes.smart_cut(rng, level) if level.apart and rng.random() < 0.6 else
                shapes.random_cut(rng, level.pins[i] if i < len(level.pins) else None)
                for i in range(level.cuts)]
        result = slicer.evaluate(level, cuts)
        if result.valid:
            bots.append((tuple(cuts), fingerprint(cuts, result.ratios)))
    return tuple(bots)
