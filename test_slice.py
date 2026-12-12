"""Run:  python test_slice.py   (or: pytest test_slice.py)"""
import datetime as dt
import random

from shapely.geometry import box

import badges
import daily
import freeplay
import scorer
import shapes
import slicer
import storage

DAY = "2026-12-10"
box_500 = box(0, 0, 500, 500)


def test_levels_are_deterministic_and_correct():
    first = shapes.daily_levels(DAY)
    shapes.daily_levels.cache_clear()
    again = shapes.daily_levels(DAY)
    assert [l.polygon.wkt for l in first] == [l.polygon.wkt for l in again]
    r1, r2, r3 = first
    for level in first:
        assert level.polygon.is_valid and level.polygon.contains(level.polygon.centroid)
    assert r1.polygon.convex_hull.area - r1.polygon.area < 1             # round 1 is convex
    assert r2.polygon.convex_hull.area > r2.polygon.area * 1.05          # round 2 is dented
    assert r2.kind in shapes.KINDS[2] and r3.kind in shapes.KINDS[3]


def test_a_perfect_500_exists():
    for offset in range(3):
        day = str(dt.date(2026, 12, 11) + dt.timedelta(offset))
        puzzle = daily.get(day)
        rounds, got = [], set()
        for level, cuts, bots in zip(puzzle.levels, puzzle.proof, puzzle.bots):
            result = slicer.evaluate(level, cuts)
            assert result.valid
            new = badges.new_awards(level.polygon, cuts, result.chunks, got)
            got |= {n for n, _ in new}
            score = scorer.uniqueness(scorer.fingerprint(cuts, result.ratios), [f for _, f in bots])
            rounds.append({"score": score, "badges": new})
        assert storage.totals(rounds) == (300, 200, 500), (day, storage.totals(rounds))


def test_badges_add_up_and_count_once():
    assert sum(b.points for b in badges.ALL_BADGES if b.points > 0) == 200
    twice = [{"score": 0, "badges": [["Bullseye", 20]]}] * 2
    assert storage.totals(twice) == (0, 20, 20)


def test_split_rules_and_snap():
    from shapely.geometry import box
    square = box(100, 100, 400, 400)
    level = shapes.Level(1, "t", square, 2, 4)
    cross = [(250, 0, 250, 10), (0, 250, 10, 250)]
    result = slicer.evaluate(level, cross)
    assert result.valid and all(abs(r - 0.25) < 1e-9 for r in result.ratios)
    assert not slicer.evaluate(level, [(105, 0, 105, 10), cross[1]]).valid
    assert slicer.snap((105, 0, 105, 500), [(100, 100)]) == (100, 0, 100, 500)
    names = {b.name for b in badges.qualifying(square, cross, result.chunks)}
    assert names == {"Fair Share", "Bullseye", "Square Deal", "Look-Alikes"}
    diagonals = [(100, 100, 400, 400), (100, 400, 400, 100)]
    chunks = slicer.split_all(square, diagonals)
    names = {b.name for b in badges.qualifying(square, diagonals, chunks)}
    assert {"Compass Arrow", "Connect the Dots"} <= names


def test_scoring():
    common = ([0, 90], [25, 25, 25, 25])
    crowd = [common] * 200 + [([30, 60], [10, 20, 30, 40])] * 50
    assert scorer.uniqueness(common, crowd) <= 40
    assert scorer.uniqueness(([130, 160], [10, 10, 20, 60]), crowd) == 100
    assert scorer.fingerprint([(0, 0, 100, 1)], [0.251]) == scorer.fingerprint([(2, 2, 102, 3)], [0.26])


def test_rules_of_every_twist():
    from shapely.geometry import Polygon
    square = box(100, 100, 400, 400)
    cross = [(250, 0, 250, 10), (0, 250, 10, 250)]
    plain = dict(polygon=square, cuts=2, pieces=4)
    def level(**kw):
        return shapes.Level(1, "t", **{**plain, **kw})
    zone = box(240, 240, 260, 260)           # sits where the two cuts cross
    assert not slicer.evaluate(level(zones=(zone,)), cross).valid
    assert slicer.evaluate(level(zones=(box(110, 110, 120, 120),)), cross).valid
    assert slicer.evaluate(level(must=zone), cross).valid
    assert not slicer.evaluate(level(must=box(110, 110, 120, 120)), cross).valid
    assert slicer.evaluate(level(pins=((250, 100),)), cross).valid
    assert not slicer.evaluate(level(pins=((130, 130),)), cross).valid
    assert slicer.evaluate(level(apart=((150, 150), (350, 350))), cross).valid
    assert not slicer.evaluate(level(apart=((150, 150), (150, 350))), [(250, 0, 250, 10), (0, 120, 10, 120)]).valid
    assert not slicer.evaluate(level(apart=((253, 150), (350, 350))), cross).valid      # a cut sits on a dot
    assert slicer.snap((105, 0, 105, 500), ((100, 100), (300, 300))) == (100, 0, 100, 500)
    two = slicer.snap((101, 99, 299, 301), ((100, 100), (300, 300)))
    assert two == (100, 100, 300, 300)


def test_share_card_format():
    rounds = [{"score": 90, "badges": [["Compass Arrow", 30]]}, {"score": 50, "badges": []},
              {"score": 10, "badges": [["Bullseye", 20]]}]
    lines = storage.share_card("2026-12-11", rounds).split("\n")
    assert lines[0] == "🔪 Daily Slice #2: 200/500" and lines[1].startswith("Try it yourself: https://")
    assert lines[2] == "🟩🟨⬜ 🧭🎯", lines


def test_every_rule_and_shape_appears():
    seen = set()
    for i in range(12):
        for n in (2, 3):
            seen.add(shapes.make(n, random.Random(f"seen{i}:{n}")).kind)
    assert seen == set(shapes.KINDS[2] + shapes.KINDS[3]), seen


def test_free_play_links():
    spec = freeplay.random_spec()
    assert freeplay.decode(freeplay.encode(spec)) == spec
    for bad in ("", "square-1", "nope-1.square-1.square-1", "square-1.square-1.square-9999999", "<x>"):
        assert freeplay.decode(bad) is None
    first = [l.polygon.wkt for l in freeplay.levels(spec)]
    freeplay.level.cache_clear()
    assert [l.polygon.wkt for l in freeplay.levels(spec)] == first


def test_every_free_shape_is_playable_at_any_spin():
    for kind in freeplay.NAMES:
        for seed in (0, 37, 211):
            level = freeplay.level(kind, seed)
            assert level.polygon.is_valid and level.polygon.within(box_500), (kind, seed)
            assert shapes._solvable(level, random.Random(1), tries=6000, needed=3), (kind, seed)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
