"""Sharpie / pen drawing: artwork -> ink strokes. Pure geometry, no hardware.

A blade follows the artwork's edge and the edge is the result. A felt tip lays
down a line of real width, so the drawing grows by half the tip on every side
and a closed shape stays hollow unless something fills it. `ink` handles both:

- fill '' (outline): every path is drawn on its own line, as before.
- fill 'fill': each object's closed shapes are filled with back-and-forth
  strokes, kept half a tip inside the edge so the ink stops at the artwork.
- fill 'both': the same fill plus an outline also pulled in by half a tip, so
  the finished drawing measures the size the artwork says.

Strokes are spaced at 80 % of the tip, so neighbouring lines overlap and no
paper shows between them. Consecutive strokes are joined pen-down when the
link stays inside the shape: every pen lift is a chance for a felt tip to blot
or skip, so fewer lifts make a cleaner fill.
"""
import math
from .ops import number, _solid, _paths

FILLS = ('', 'fill', 'both')
OVERLAP = 0.8
ANGLE = 45
CARRY = ('pressure', 'speed', 'passes')


def _strokes(solid, spacing, angle=ANGLE):
    """Hatch rows across a solid, alternate rows reversed. -> [[(x,y),(x,y)], ...]"""
    from shapely.affinity import rotate
    from shapely.geometry import LineString
    turned = rotate(solid, -angle, origin=(0, 0))
    x0, y0, x1, y1 = turned.bounds
    if (y1-y0)/spacing > 6000:
        raise ValueError('That fill needs more than 6000 strokes. Use a wider pen tip or a smaller design.')
    r = math.radians(angle)
    cos, sin = math.cos(r), math.sin(r)
    back = lambda p: (p[0]*cos-p[1]*sin, p[0]*sin+p[1]*cos)
    rows, y, flip = [], y0+spacing/2, False
    while y < y1:
        hit = LineString([(x0-1, y), (x1+1, y)]).intersection(turned)
        runs = []
        for part in getattr(hit, 'geoms', [hit]):
            if part.geom_type == 'LineString' and part.length > 0.05:
                a, b = sorted([part.coords[0], part.coords[-1]])
                runs.append((a, b))
        runs.sort()
        if flip:
            runs = [(b, a) for a, b in reversed(runs)]
        rows.extend([back(a), back(b)] for a, b in runs)
        y, flip = y+spacing, not flip
    return rows


def _chain(strokes, solid, spacing):
    """Join stroke ends pen-down when the link is short and stays on the shape."""
    from shapely.geometry import LineString
    if not strokes:
        return []
    # Several chains stay open at once, so a shape with a hole is filled as
    # one zig-zag down each side of it instead of breaking on every row.
    room = solid.buffer(spacing*0.25)
    lines, open_ = [], []
    for stroke in strokes:
        near = [c for c in open_ if math.dist(c[-1], stroke[0]) <= spacing*3]
        for chain in sorted(near, key=lambda c: math.dist(c[-1], stroke[0])):
            if room.covers(LineString([chain[-1], stroke[0]])):
                chain.extend(stroke)
                break
        else:
            chain = list(stroke)
            open_.append(chain)
            lines.append(chain)
    return lines


def ink(paths, tip, fill):
    """Processed job paths -> (paths to draw, plain-sentence notes)."""
    tip = number(tip, 'Pen tip width', 0.2, 5)
    if fill not in FILLS:
        raise ValueError('Unknown pen fill.')
    if not fill:
        return [{k: v for k, v in p.items() if k != 'piece'} for p in paths], []
    groups, out, notes, thin = {}, [], [], 0
    for path in paths:
        if path['closed']:
            groups.setdefault(path.get('piece'), []).append(path)
        else:
            out.append({k: v for k, v in path.items() if k != 'piece'})
    spacing = tip*OVERLAP
    for group in groups.values():
        carry = {k: group[0][k] for k in CARRY if k in group[0]}
        solid = _solid(group)
        if solid.is_empty:
            continue
        inner = solid.buffer(-tip/2, join_style='round')
        if inner.is_empty or inner.area < tip*tip*0.25:
            # Thinner than the tip: one line along the artwork is all the pen can do.
            thin += 1
            out.extend({'points': p['points'], 'closed': True, **carry} for p in group)
            continue
        if fill == 'both':
            out.extend({**p, **carry} for p in _paths(inner))
        for line in _chain(_strokes(inner, spacing), inner, spacing):
            out.append({'points': [list(p) for p in line], 'closed': False, 'ink': True, **carry})
    if thin:
        notes.append({'level': 'warn', 'text': f'{thin} shape{"s are" if thin > 1 else " is"} thinner than the {tip:g} mm pen tip, so {"they are" if thin > 1 else "it is"} drawn as a single line, not filled.'})
    if any(p.get('ink') for p in out):
        notes.append({'level': 'info', 'text': f'Filled with {tip:g} mm strokes {spacing:.2g} mm apart, kept {tip/2:g} mm inside each edge so the ink stops at the artwork.'})
    return out, notes
