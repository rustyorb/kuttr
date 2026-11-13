"""Shape operations on millimetre polylines. Pure geometry: nothing here touches hardware.

Every function takes the editor's path lists in sheet coordinates and returns
{'paths', 'width', 'height', 'x', 'y'}: paths shifted to start at 0,0 plus the
sheet position they came from, the same shape weld() returns.
"""
import math
from .geometry import MAX_POINTS, bounds, normalize, validate_paths


def number(value, name, low, high):
    try:
        value = float(value)
    except (ValueError, TypeError):
        raise ValueError(f'{name} must be a number.')
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{name} must be between {low:g} and {high:g}.')
    return value


def _solid(paths):
    """Closed paths -> one shapely geometry. Nesting depth decides what is a hole
    (even-odd by containment), so overlapping outlines are united, not XORed."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    rings = []
    for path in paths:
        if path['closed'] and len(path['points']) >= 4:
            ring = Polygon(path['points'])
            if not ring.is_valid:
                ring = ring.buffer(0)
            if not ring.is_empty:
                rings.append(ring)
    parents = []
    for i, ring in enumerate(rings):
        containers = [j for j, other in enumerate(rings) if j != i and other.area > ring.area and other.contains(ring)]
        parents.append(min(containers, key=lambda j: rings[j].area) if containers else None)
    shapes = []
    for i, ring in enumerate(rings):
        depth, parent = 0, parents[i]
        while parent is not None:
            depth, parent = depth+1, parents[parent]
        if depth % 2 == 0:
            holes = [rings[j] for j, parent in enumerate(parents) if parent == i]
            shapes.append(ring.difference(unary_union(holes)) if holes else ring)
    return unary_union(shapes)


def _lines(paths):
    from shapely.geometry import LineString
    return [LineString(p['points']) for p in paths if not p['closed']]


def _paths(geometry):
    out = []
    for part in getattr(geometry, 'geoms', [geometry]):
        if part.is_empty:
            continue
        if part.geom_type == 'Polygon':
            for ring in [part.exterior, *part.interiors]:
                out.append({'points': [[x, y] for x, y in ring.coords], 'closed': True})
        elif part.geom_type in ('LineString', 'LinearRing'):
            out.append({'points': [[x, y] for x, y in part.coords], 'closed': False})
        elif hasattr(part, 'geoms'):
            out.extend(_paths(part))
    return out


def _result(paths, empty):
    paths = [p for p in paths if len(p['points']) >= 2]
    if not paths:
        raise ValueError(empty)
    if sum(len(p['points']) for p in paths) > MAX_POINTS:
        raise ValueError('The result has too many points. Simplify the artwork first.')
    x, y, _, _ = bounds(paths)
    return {**normalize(paths), 'x': x, 'y': y}


def _closed_groups(groups, minimum, verb):
    if not isinstance(groups, list) or len(groups) < minimum:
        raise ValueError(f'Select {"two or more shapes" if minimum > 1 else "a shape"} to {verb}.')
    solids = []
    for paths in groups:
        paths = validate_paths(paths)
        if any(not p['closed'] for p in paths):
            raise ValueError(f'Open lines cannot be used to {verb}. Use closed shapes.')
        solids.append(_solid(paths))
    return solids


def boolean(groups, op):
    """subtract: the first object minus the rest. intersect: what all share.
    exclude: everything except where they overlap."""
    solids = _closed_groups(groups, 2, {'subtract': 'subtract', 'intersect': 'intersect', 'exclude': 'exclude'}.get(op, 'combine'))
    from shapely.ops import unary_union
    if op == 'subtract':
        result = solids[0].difference(unary_union(solids[1:]))
        empty = 'Nothing is left: the shapes on top cover the first one completely.'
    elif op == 'intersect':
        result = solids[0]
        for other in solids[1:]:
            result = result.intersection(other)
        empty = 'These shapes do not overlap, so there is nothing in common to keep.'
    elif op == 'exclude':
        result = solids[0]
        for other in solids[1:]:
            result = result.symmetric_difference(other)
        empty = 'Nothing is left after removing the overlap.'
    else:
        raise ValueError('Unknown shape operation.')
    return _result(_paths(result), empty)


def offset(groups, distance, join='round'):
    """Grow (positive) or shrink (negative) by a distance in mm. Open lines grow
    into outlined strokes; they cannot shrink."""
    distance = number(distance, 'Offset distance', -50, 50)
    if abs(distance) < 0.05:
        raise ValueError('Enter an offset of at least 0.05 mm.')
    if join not in ('round', 'mitre', 'bevel'):
        raise ValueError('Unknown corner style.')
    from shapely.ops import unary_union
    if not isinstance(groups, list) or not groups:
        raise ValueError('Select something to offset.')
    paths = [p for group in groups for p in validate_paths(group)]
    segments = max(8, min(64, int(abs(distance)*4)+8))
    parts = []
    solid = _solid(paths)
    if not solid.is_empty:
        parts.append(solid.buffer(distance, quad_segs=segments, join_style=join, mitre_limit=4))
    if distance > 0:
        parts.extend(line.buffer(distance, quad_segs=segments, cap_style='round', join_style=join if join != 'mitre' else 'round') for line in _lines(paths))
    return _result(_paths(unary_union(parts)) if parts else [], 'Nothing is left at that inset. Use a smaller distance.' if distance < 0 else 'Open lines only grow outwards. Use a positive distance.')


def split(paths):
    """One object per separate piece: an outer contour keeps its own holes."""
    paths = validate_paths(paths)
    solid = _solid(paths)
    pieces = [_paths(part) for part in getattr(solid, 'geoms', [solid]) if not part.is_empty]
    pieces += [[p] for p in paths if not p['closed']]
    pieces = [p for p in pieces if p]
    if len(pieces) < 2:
        raise ValueError('This is already a single piece.')
    if len(pieces) > 400:
        raise ValueError('This would make more than 400 pieces. Break apart a smaller selection.')
    pieces.sort(key=lambda piece: (round(bounds(piece)[1]/5), bounds(piece)[0]))
    return {'objects': [_result(piece, '') for piece in pieces]}


def simplify(paths, tolerance):
    """Fewer points within a tolerance in mm (Douglas-Peucker per contour)."""
    tolerance = number(tolerance, 'Tolerance', 0.01, 5)
    from shapely.geometry import LineString
    paths = validate_paths(paths)
    before = sum(len(p['points']) for p in paths)
    out = []
    for path in paths:
        points = [[x, y] for x, y in LineString(path['points']).simplify(tolerance, preserve_topology=False).coords]
        if len(points) >= (4 if path['closed'] else 2):
            out.append({'points': points, 'closed': path['closed']})
    result = _result(out, 'Nothing is left at that tolerance. Use a smaller one.')
    return {**result, 'before': before, 'after': sum(len(p['points']) for p in out)}


def hatch(groups, spacing, angle=45):
    """Fill closed shapes with parallel pen strokes, drawn back and forth."""
    spacing = number(spacing, 'Line spacing', 0.3, 50)
    angle = number(angle, 'Angle', -180, 180)
    from shapely.geometry import LineString
    from shapely.affinity import rotate
    from shapely.ops import unary_union
    solid = unary_union(_closed_groups(groups, 1, 'fill'))
    if solid.is_empty:
        raise ValueError('Select a closed shape to fill.')
    turned = rotate(solid, -angle, origin=(0, 0))
    x0, y0, x1, y1 = turned.bounds
    if (y1-y0)/spacing > 4000:
        raise ValueError('That spacing makes more than 4000 lines. Use a wider spacing.')
    r = math.radians(angle)
    cos, sin = math.cos(r), math.sin(r)
    out, row, y = [], 0, y0+spacing/2
    while y < y1:
        hit = LineString([(x0-1, y), (x1+1, y)]).intersection(turned)
        runs = sorted((list(part.coords) for part in getattr(hit, 'geoms', [hit]) if part.geom_type == 'LineString' and part.length > 0.05), key=lambda c: min(c[0][0], c[-1][0]))
        if row % 2:
            runs = [run[::-1] for run in runs[::-1]]
        for run in runs:
            run = sorted(run, key=lambda p: p[0], reverse=bool(row % 2))
            out.append({'points': [[px*cos-py*sin, px*sin+py*cos] for px, py in (run[0], run[-1])], 'closed': False})
        row, y = row+1, y+spacing
    return _result(out, 'The shape is too small for that spacing.')


def bend(paths, degrees):
    """Wrap artwork around an arc. Positive arches up like a rainbow, negative
    sags like a smile; the value is the arc the full width covers."""
    degrees = number(degrees, 'Bend', -360, 360)
    paths = validate_paths(paths)
    if abs(degrees) < 0.5:
        return normalize(paths)
    x0, y0, x1, y1 = bounds(paths)
    width, height = max(x1-x0, 0.025), y1-y0
    radius = width/math.radians(degrees)
    step = max(0.25, width/1500)
    out, count = [], 0
    for path in paths:
        points = []
        for a, b in zip(path['points'], path['points'][1:]):
            pieces = max(1, math.ceil(math.dist(a, b)/step))
            points.extend([a[0]+(b[0]-a[0])*i/pieces, a[1]+(b[1]-a[1])*i/pieces] for i in range(pieces))
        points.append(path['points'][-1])
        count += len(points)
        if count > MAX_POINTS:
            raise ValueError('This lettering is too detailed to bend. Use fewer characters or a smaller bend.')
        bent = []
        for x, y in points:
            turn, reach = (x-x0-width/2)/radius, radius+(y1-y)
            bent.append([reach*math.sin(turn), -reach*math.cos(turn)])
        out.append({'points': bent, 'closed': path['closed']})
    return normalize(out)


def dash(paths, cut, gap):
    """Perforation: replace each path with dashes of `cut` mm separated by `gap` mm."""
    cut, gap = number(cut, 'Cut length', 0.3, 100), number(gap, 'Gap', 0.2, 100)
    out = []
    for path in validate_paths(paths):
        piece, left, cutting = [path['points'][0]], cut, True
        for a, b in zip(path['points'], path['points'][1:]):
            done, span = 0.0, math.dist(a, b)
            while span-done > left:
                done += left
                at = [a[0]+(b[0]-a[0])*done/span, a[1]+(b[1]-a[1])*done/span]
                if cutting:
                    piece.append(at)
                    out.append({'points': piece, 'closed': False})
                piece, cutting = [at], not cutting
                left = cut if cutting else gap
            left -= span-done
            if cutting:
                piece.append(b)
        if cutting and len(piece) > 1:
            out.append({'points': piece, 'closed': False})
        if len(out) > 20_000:
            raise ValueError('That makes more than 20,000 dashes. Use a longer cut or gap.')
    return _result(out, 'The paths are shorter than one dash.')


def bridges(groups, width):
    """Stencil bridges: every enclosed island (the middle of an O) is tied to
    the surrounding material by an uncut strip `width` mm wide, placed where
    the island sits closest to the outside."""
    width = number(width, 'Bridge width', 0.5, 20)
    from shapely.geometry import LineString
    from shapely.ops import nearest_points, unary_union
    solid = unary_union(_closed_groups(groups, 1, 'bridge'))
    strips = []
    for part in getattr(solid, 'geoms', [solid]):
        if part.geom_type != 'Polygon':
            continue
        for hole in part.interiors:
            a, b = nearest_points(hole, part.exterior)
            span = math.dist(a.coords[0], b.coords[0]) or 1
            ux, uy = (b.x-a.x)/span, (b.y-a.y)/span
            strips.append(LineString([(a.x-ux*0.6, a.y-uy*0.6), (b.x+ux*0.6, b.y+uy*0.6)]).buffer(width/2, cap_style='flat'))
    if not strips:
        raise ValueError('Nothing here has an enclosed island, so no bridges are needed.')
    result = _result(_paths(solid.difference(unary_union(strips))), 'Nothing is left after adding bridges.')
    return {**result, 'bridges': len(strips)}


def tile(groups, panel_width, panel_height, overlap):
    """Split oversized artwork into panels that each fit the cutter. Panels
    overlap by `overlap` mm so neighbours can be laid over each other."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    panel_width, panel_height = number(panel_width, 'Panel width', 20, 600), number(panel_height, 'Panel length', 20, 3000)
    overlap = number(overlap, 'Overlap', 0, 50)
    if overlap >= min(panel_width, panel_height)/2:
        raise ValueError('The overlap must be less than half a panel.')
    if not isinstance(groups, list) or not groups:
        raise ValueError('Select something to split into panels.')
    paths = [p for group in groups for p in validate_paths(group)]
    solid, lines = _solid(paths), _lines(paths)
    x0, y0, x1, y1 = bounds(paths)
    cols = max(1, math.ceil((x1-x0-overlap)/(panel_width-overlap)))
    rows = max(1, math.ceil((y1-y0-overlap)/(panel_height-overlap)))
    if cols*rows < 2:
        raise ValueError('This already fits in one panel.')
    # Equal panels: the same count, but no thin leftover strip at the end.
    panel_width, panel_height = (x1-x0+(cols-1)*overlap)/cols, (y1-y0+(rows-1)*overlap)/rows
    if cols*rows > 60:
        raise ValueError('That makes more than 60 panels. Use larger panels.')
    panels = []
    for row in range(rows):
        for col in range(cols):
            px, py = x0+col*(panel_width-overlap), y0+row*(panel_height-overlap)
            window = box(px, py, min(px+panel_width, x1), min(py+panel_height, y1))
            parts = ([] if solid.is_empty else [solid.intersection(window)])+[line.intersection(window) for line in lines]
            made = [p for p in _paths(unary_union(parts)) if len(p['points']) >= 2]
            if made:
                panels.append({**_result(made, ''), 'col': col+1, 'row': row+1})
    return {'panels': panels, 'cols': cols, 'rows': rows}


def keepout(groups, gap=3):
    """The area a finished job used up: each object's hull, grown by `gap` mm.
    Saved with a remnant so later jobs are nested around it."""
    from shapely.geometry import MultiPoint
    from shapely.ops import unary_union
    gap = number(gap, 'Gap', 0, 50)
    hulls = [MultiPoint([q for p in validate_paths(group) for q in p['points']]).convex_hull.buffer(gap, quad_segs=4) for group in groups]
    return _result(_paths(unary_union(hulls).simplify(0.2)), 'Nothing was cut.')


def qr(text, size):
    """A QR code as cut outlines `size` mm wide. Touching modules are merged so
    the blade cuts each island once."""
    size = number(size, 'Size', 10, 600)
    text = str(text)
    if not text.strip() or len(text) > 1000:
        raise ValueError('Enter between 1 and 1000 characters for the code.')
    import segno
    from shapely.geometry import box
    from shapely.ops import unary_union
    try:
        matrix = [list(row) for row in segno.make(text, error='m', micro=False).matrix]
    except Exception:
        raise ValueError('That text cannot be put in a QR code.')
    cell = size/len(matrix)
    cells = []
    for y, row in enumerate(matrix):
        x = 0
        while x < len(row):
            if row[x]:
                end = x
                while end < len(row) and row[end]:
                    end += 1
                cells.append(box(x*cell, y*cell, end*cell, (y+1)*cell))
                x = end
            else:
                x += 1
    result = normalize(_paths(unary_union(cells)))
    return {**result, 'modules': len(matrix), 'module': round(cell, 3), 'warnings': [f'Each square is {cell:.2f} mm. Under about 1.5 mm they are hard to weed.'] if cell < 1.5 else []}
