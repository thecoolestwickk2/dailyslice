"""Hand-drawn look: wobbly outlines drawn twice, flipped by CSS so they "boil"."""
import math
import random
from urllib.parse import quote

from shapely.geometry import LineString

import slicer

INK = "#2b2a33"
CRAYONS = ["#8ecdf2", "#c9b2f5", "#ffb3c7", "#ffc98b", "#9fe0c4", "#ffe27a", "#b9c4ff"]
CUT = "#1f9d55"


def wobble(points, seed, amp=2.2, step=34) -> str:
    """An SVG path that follows `points` the way a shaky hand would.

    Each edge bows on its own and ends exactly on its corner, so corners stay
    sharp: players need to see precisely where they are.
    """
    rng = random.Random(seed)
    d = f"M{points[0][0]:.1f} {points[0][1]:.1f}"
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        length = math.hypot(bx - ax, by - ay) or 1
        n = max(1, round(length / (step * 2)))
        nx, ny = -(by - ay) / length, (bx - ax) / length
        for i in range(n):
            mid, end = (i + 0.5) / n, (i + 1) / n
            bow = rng.uniform(-amp, amp) * 1.6
            drift = rng.uniform(-amp, amp) * 0.4 if i < n - 1 else 0
            d += (f" Q{ax + (bx - ax) * mid + nx * bow:.1f} {ay + (by - ay) * mid + ny * bow:.1f}"
                  f" {ax + (bx - ax) * end + nx * drift:.1f} {ay + (by - ay) * end + ny * drift:.1f}")
    return d


def boil(points, color=INK, width=2.5, amp=2.2, extra="", seed=0) -> str:
    key = f"{seed}:{points[0][0]:.0f},{points[0][1]:.0f},{points[-1][0]:.0f}:{len(points)}"
    return "".join(
        f'<path class="boil-{v}" d="{wobble(points, key + v, amp)}" fill="none" stroke="{color}" '
        f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" {extra}/>'
        for v in "ab")


def _fill(poly, color, opacity=1.0) -> str:
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in poly.exterior.coords)
    return f'<polygon points="{pts}" fill="{color}" fill-opacity="{opacity}"/>'


def _hatch(poly, color, gap=11) -> str:
    """Crayon scribble inside a shape."""
    minx, miny, maxx, maxy = poly.bounds
    out, c = "", minx - (maxy - miny)
    while c < maxx:
        part = LineString([(c, maxy), (c + maxy - miny, miny)]).intersection(poly)
        for seg in getattr(part, "geoms", [part]):
            if seg.geom_type == "LineString" and seg.length > 4:
                out += boil(list(seg.coords), color, 3, 1.5)
        c += gap
    return out


def _extras(level) -> str:
    svg = ""
    if level.dead_zone is not None:
        zone = level.dead_zone
        svg += (_fill(zone, "#ffd0cc") + _hatch(zone, "#e5484d")
                + boil(list(zone.exterior.coords), "#b4232a", 3))
    if level.pinned:
        x, y = level.pinned
        star = [(x + r * math.sin(i * math.pi / 5), y - r * math.cos(i * math.pi / 5))
                for i, r in ((i, 15 if i % 2 == 0 else 7) for i in range(11))]
        pts = " ".join(f"{a:.1f},{b:.1f}" for a, b in star)
        svg += f'<polygon points="{pts}" fill="#ffc933"/>' + boil(star, INK, 2, 0.8)
    return svg


def _centre_mark(poly) -> str:
    x, y = poly.centroid.x, poly.centroid.y
    return (boil([(x - 6, y - 6), (x + 6, y + 6)], INK, 2, 0.6, 'opacity="0.45"')
            + boil([(x - 6, y + 6), (x + 6, y - 6)], INK, 2, 0.6, 'opacity="0.45"'))


def board(level, cuts, drag=None, fresh=False) -> str:
    """The playing board. `fresh` animates the newest cut and makes the pieces hop."""
    shown = cuts + ([drag] if drag else [])
    result = slicer.evaluate(level, shown)
    centre = level.polygon.centroid
    svg = ""
    for i, chunk in enumerate(result.chunks):
        color = CRAYONS[i % len(CRAYONS)] if shown else "#fff1b8"
        p = chunk.representative_point()
        body = _fill(chunk, color) + boil(list(chunk.exterior.coords), INK, 2.5)
        if fresh and shown:
            dx, dy = chunk.centroid.x - centre.x, chunk.centroid.y - centre.y
            d = math.hypot(dx, dy) or 1
            body = f'<g class="hop" style="--dx:{14 * dx / d:.1f}px;--dy:{14 * dy / d:.1f}px">{body}</g>'
        svg += body
    svg += _extras(level)
    for i, cut in enumerate(shown):
        ends = list(slicer.extend(cut).intersection(
            level.polygon.envelope.buffer(28, join_style="mitre")).coords)
        if len(ends) < 2:
            continue
        if drag is not None and i == len(shown) - 1:
            svg += boil(ends, CUT, 3, 1.5, 'stroke-dasharray="9 9"')
        elif fresh and i == len(shown) - 1:
            svg += (f'<path class="swipe" pathLength="1" d="{wobble(ends, str(cut))}" fill="none" '
                    f'stroke="{CUT}" stroke-width="4.5" stroke-linecap="round"/>')
        else:
            svg += boil(ends, CUT, 4.5)
    svg += _centre_mark(level.polygon)        # on top, so cuts never hide the target
    if shown:
        for chunk, ratio in zip(result.chunks, result.ratios):
            p = chunk.representative_point()
            color = "#c4161c" if ratio < slicer.MIN_SHARE else INK
            # Show a decimal near the limit, so 7.9% never reads as a legal "8%".
            near = abs(ratio - slicer.MIN_SHARE) < 0.006
            label = f"{math.floor(ratio * 1000) / 10:.1f}%" if near else f"{ratio:.0%}"
            svg += (f'<text class="ink-text" x="{p.x:.0f}" y="{p.y:.0f}" fill="{color}" stroke="#fffdf6" '
                    f'stroke-width="5" paint-order="stroke" font-size="25" text-anchor="middle" '
                    f'dominant-baseline="middle">{label}</text>')
    return svg


def thumbnail(level) -> str:
    """A small still picture of a level for the shape picker."""
    outline = list(level.polygon.exterior.coords)
    return ('<svg viewBox="20 20 460 460" width="110" height="110">'
            + _fill(level.polygon, "#fff1b8") + boil(outline, INK, 6) + _extras(level) + "</svg>")


def reveal(level, my_cuts, crowd_cuts) -> str:
    svg = _fill(level.polygon, "#fffdf6") + boil(list(level.polygon.exterior.coords), INK, 3)
    svg += _extras(level)

    def chords(cut):
        hit = slicer.extend(cut).intersection(level.polygon)
        return [list(p.coords) for p in getattr(hit, "geoms", [hit])
                if p.geom_type == "LineString" and p.length > 1]

    for cuts in crowd_cuts:        # plain lines here: hundreds of boiling paths would lag phones
        for cut in cuts:
            for (x1, y1), (x2, y2) in ((c[0], c[-1]) for c in chords(cut)):
                svg += (f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" '
                        f'stroke="#55535f" stroke-width="2" opacity="0.07"/>')
    for cut in my_cuts:
        for seg in chords(cut):
            svg += boil(seg, CUT, 5)
    return svg


def _border(seed) -> str:
    """A wobbly rectangle as a CSS background image that stretches to any box."""
    rect = [(3, 4), (197, 3), (196, 97), (4, 96), (3, 3)]
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100" preserveAspectRatio="none">'
           f'<path d="{wobble(rect, seed, 1.7, 30)}" fill="none" stroke="{INK}" stroke-width="2.4" '
           'stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>')
    return f'url("data:image/svg+xml,{quote(svg)}")'


def border_css() -> str:
    return "".join(
        f".sketch.s{i}::before{{background-image:{_border(f'a{i}')}}}"
        f".sketch.s{i}::after{{background-image:{_border(f'b{i}')}}}"
        for i in range(4))
