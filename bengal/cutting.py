"""Conservative HP-GL generator. No machine writes occur in this module."""
import math
from .geometry import bounds, validate_paths
from .pen import ink

UNITS_PER_MM = 40  # Bengal manual Appendix A-I: 0.025 mm software resolution.
ORDERS = ('inside', 'travel', 'bands', 'listed')


def number(value, name, low, high):
    try:
        value = float(value)
    except (ValueError, TypeError):
        raise ValueError(f'{name} must be a number.')
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{name} must be between {low:g} and {high:g}.')
    return value


def optional(data, key, name, low, high):
    value = data.get(key)
    return None if value in (None, '') else round(number(value, name, low, high))


def area(path):
    p = path['points']
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(p, p[1:]+p[:1]))/2) if path['closed'] else 0


def weed_lines(paths, frame, which):
    """Straight cuts across the weeding border that split the waste into strips.
    A line is only placed in a band no artwork touches (1 mm clear on each
    side), so it can never cut through the design. 'h' lines run across the
    sheet between rows, 'v' lines run along the feed between columns."""
    if which not in ('', 'h', 'v', 'both'):
        raise ValueError('Unknown weeding line setting.')
    fx0, fy0, fx1, fy1 = frame
    lines = []
    for axis, wanted in ((1, which in ('h', 'both')), (0, which in ('v', 'both'))):
        if not wanted:
            continue
        spans = sorted((min(p[axis] for p in path['points'])-1, max(p[axis] for p in path['points'])+1) for path in paths)
        reach = spans[0][1]
        for low, high in spans[1:]:
            if low-reach > 0.5:
                at = (reach+low)/2
                lines.append({'points': [[fx0, at], [fx1, at]] if axis else [[at, fy0], [at, fy1]], 'closed': False, 'weed': True})
            reach = max(reach, high)
    return lines


def weed_boxes(paths, boxes, limits):
    """One weeding box per object or group. A box is refused when any path
    straddles its edge, so a box can never cut through artwork."""
    if not isinstance(boxes, list) or len(boxes) > 500:
        raise ValueError('Invalid weeding boxes.')
    lx0, ly0, lx1, ly1 = limits
    spans = [(min(p[0] for p in path['points']), min(p[1] for p in path['points']), max(p[0] for p in path['points']), max(p[1] for p in path['points'])) for path in paths]
    out = []
    for box in boxes:
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            raise ValueError('Invalid weeding boxes.')
        x0, y0, x1, y1 = (number(v, 'Weeding box', -1e6, 1e6) for v in box)
        if x1-x0 < 1 or y1-y0 < 1:
            raise ValueError('Invalid weeding boxes.')
        if x0 < lx0 or y0 < ly0 or x1 > lx1 or y1 > ly1:
            raise ValueError('Leave more room around the artwork for the weeding boxes.')
        for ax0, ay0, ax1, ay1 in spans:
            inside = ax0 >= x0-1e-6 and ay0 >= y0-1e-6 and ax1 <= x1+1e-6 and ay1 <= y1+1e-6
            apart = ax1 < x0 or ax0 > x1 or ay1 < y0 or ay0 > y1
            if not inside and not apart:
                raise ValueError('A weeding box would cut through artwork. Move the objects apart or use one border around everything.')
        out.append({'points': [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]], 'closed': True, 'weed': True, 'box': True})
    return out


def remove_duplicates(paths):
    """Drop a path that repeats an earlier one exactly, forwards or backwards."""
    seen, kept = set(), []
    for path in paths:
        key = tuple((round(x, 2), round(y, 2)) for x, y in path['points'])
        key = min(key, key[::-1])
        if key in seen:
            continue
        seen.add(key)
        kept.append(path)
    return kept, len(paths)-len(kept)


def preflight(paths, duplicates=0):
    """Plain-language findings about the paths that are about to be cut."""
    checks = []
    if duplicates:
        checks.append({'level': 'info', 'text': f'{duplicates} duplicate path{"" if duplicates == 1 else "s"} removed, so nothing is cut twice.'})
    art = [p for p in paths if not p.get('weed')]
    tiny = sum(1 for p in art if max(max(q[0] for q in p['points'])-min(q[0] for q in p['points']), max(q[1] for q in p['points'])-min(q[1] for q in p['points'])) < 1)
    if tiny:
        checks.append({'level': 'warn', 'text': f'{tiny} piece{" is" if tiny == 1 else "s are"} smaller than 1 mm and may lift or tear. Delete specks or enlarge the design.'})
    crossing = 0
    if sum(len(p['points']) for p in art) <= 60_000:
        from shapely.geometry import Polygon
        crossing = sum(1 for p in art if p['closed'] and len(p['points']) >= 4 and not Polygon(p['points']).is_valid)
    if crossing:
        checks.append({'level': 'warn', 'text': f'{crossing} shape{" crosses itself" if crossing == 1 else "s cross themselves"}. The blade follows the line as drawn; weld to clean it up.'})
    points = sum(len(p['points']) for p in art)
    length = sum(math.dist(a, b) for p in art for a, b in zip(p['points'], p['points'][1:]))
    if points > 3000 and length and points/length > 6:
        checks.append({'level': 'warn', 'text': f'Very dense outlines: {points/length:.0f} points per millimetre. Simplify for smoother, faster cutting.'})
    sharp = 0
    for p in art:
        pts = p['points']
        triples = zip(pts, pts[1:], pts[2:]+(pts[1:2] if p['closed'] else []))
        for a, b, c in triples:
            u, v = (a[0]-b[0], a[1]-b[1]), (c[0]-b[0], c[1]-b[1])
            lu, lv = math.hypot(*u), math.hypot(*v)
            if lu > 0.5 and lv > 0.5 and (u[0]*v[0]+u[1]*v[1])/(lu*lv) > 0.94:
                sharp += 1
    if sharp:
        checks.append({'level': 'info', 'text': f'{sharp} very sharp corner{"" if sharp == 1 else "s"} (under 20°). Lower the speed if the tips lift.'})
    return checks


def _inside(point, ring):
    x, y, hit = point[0], point[1], False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
        if (y0 > y) != (y1 > y) and x < (x1-x0)*(y-y0)/(y1-y0)+x0:
            hit = not hit
    return hit


def order_paths(paths, strategy, start, height):
    """Cut order. Every strategy cuts a contour before the contour that
    contains it, so an inner piece is never cut after its surround has come
    loose. 'inside' is the original rule (smallest area first). 'travel' goes to
    the nearest ready path and starts each closed shape at its nearest point.
    'bands' does the same within 50 mm strips of feed, so the vinyl moves in one
    direction. 'listed' keeps the order of the object list."""
    if strategy == 'inside' or len(paths) > 1500:
        return sorted(paths, key=area)
    spans = [(min(p[0] for p in path['points']), min(p[1] for p in path['points']), max(p[0] for p in path['points']), max(p[1] for p in path['points'])) for path in paths]
    areas = [area(p) for p in paths]
    children = [[] for _ in paths]
    for i, path in enumerate(paths):
        parent = None
        for j, other in enumerate(paths):
            if j == i or not other['closed'] or areas[j] <= areas[i]:
                continue
            a, b = spans[i], spans[j]
            if a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] <= b[3] and _inside(path['points'][0], other['points']):
                if parent is None or areas[j] < areas[parent]:
                    parent = j
        if parent is not None:
            children[parent].append(i)
    waiting = [len(c) for c in children]
    parent_of = {child: parent for parent, kids in enumerate(children) for child in kids}
    ready = [i for i in range(len(paths)) if not waiting[i]]
    band = lambda i: int((height-spans[i][3])//50)
    out, at = [], start
    while ready:
        pool = ready
        if strategy == 'listed':
            pick = min(pool)
        else:
            if strategy == 'bands':
                nearest = min(band(i) for i in pool)
                pool = [i for i in pool if band(i) == nearest]
            reach = lambda i: min(math.dist(at, paths[i]['points'][0]), math.inf if paths[i]['closed'] else math.dist(at, paths[i]['points'][-1]))
            pick = min(pool, key=reach)
        path, points = paths[pick], paths[pick]['points']
        if strategy != 'listed':
            if path['closed']:
                ring = points[:-1]
                first = min(range(len(ring)), key=lambda k: math.dist(at, ring[k]))
                points = ring[first:]+ring[:first]+[ring[first][:]]
            elif math.dist(at, points[-1]) < math.dist(at, points[0]):
                points = points[::-1]
        out.append({**path, 'points': points})
        at = points[-1]
        ready.remove(pick)
        parent = parent_of.get(pick)
        if parent is not None:
            waiting[parent] -= 1
            if not waiting[parent]:
                ready.append(parent)
    return out


def _run(path, passes, overcut):
    """The points the blade follows for one path, with extra passes and overcut."""
    points = path['points']
    if path.get('weed'):
        return points
    run = list(points)
    for extra in range(1, passes):
        run += points[1:] if path['closed'] else (points[::-1][1:] if extra % 2 else points[1:])
    if overcut and path['closed']:
        left = overcut
        for a, b in zip(points, points[1:]):
            step = math.dist(a, b)
            if step >= left:
                run.append([a[0]+(b[0]-a[0])*left/step, a[1]+(b[1]-a[1])*left/step])
                break
            run.append(b)
            left -= step
    return run


def emit(paths, cfg):
    """Ordered, processed paths -> HP-GL text plus distances. Pure."""
    width, height, mode, swap = cfg['width'], cfg['height'], cfg['mode'], cfg['swap']
    pressure, speed = cfg['pressure'], cfg['speed']
    sx, sy = cfg.get('scaleX', 1), cfg.get('scaleY', 1)
    # No IN or blade-offset commands: those stay as the cutter has them.
    # FS (force, grams) and VS (speed) are sent only when the user asks for them:
    # SignCut's GCC profile pairs FS/VS with the Bengal, PlotCalc lists 10-400 g
    # and speeds 10-420 (420 per axis is the spec's 600 mm/s diagonal, so the
    # unit is taken as mm/s), and VLCD2 sends inline VS to the same firmware.
    commands = ['PA;', 'PU;']
    if mode == 'cut':
        if pressure is not None:
            commands.append(f'FS{pressure};')
        if speed is not None:
            commands.append(f'VS{speed};')
    current = [pressure, speed]
    cut_length = travel = 0.0
    # The cutter's origin is the LOWER-RIGHT corner of the sheet as the operator
    # faces the machine (observed on the BN-60, 2026-11-09): "across" grows to
    # the left and "feed" grows away from the operator. The editor measures x
    # from the left edge and y from the top, so both axes are mirrored here.
    # That is a 90-degree rotation of the editor frame, not a reflection, so
    # lettering keeps its handedness.
    last = (width, height)
    for path in paths:
        points = _run(path, 1 if mode == 'frame' else path.get('passes', cfg.get('passes', 1)), 0 if mode == 'frame' else cfg.get('overcut', 0))
        travel += math.dist(last, points[0])
        transformed = []
        for x, y in points:
            across, feed = round((width-x)*UNITS_PER_MM*sx), round((height-y)*UNITS_PER_MM*sy)
            p = (feed, across) if swap else (across, feed)
            if not transformed or transformed[-1] != p:
                transformed.append(p)
        if len(transformed) < 2:
            continue
        if mode == 'cut':
            for slot, code, key in ((0, 'FS', 'pressure'), (1, 'VS', 'speed')):
                wanted = path.get(key, cfg[key])
                if wanted != current[slot]:
                    commands.append(f'{code}{wanted};')
                    current[slot] = wanted
        commands.append(f'PU{transformed[0][0]},{transformed[0][1]};')
        action = 'PU' if mode == 'frame' else 'PD'
        for i in range(1, len(transformed), 60):
            commands.append(action+','.join(f'{x},{y}' for x,y in transformed[i:i+60])+';')
        commands.append('PU;')
        cut_length += sum(math.dist(a,b) for a,b in zip(points, points[1:]))
        last = points[-1]
    if mode == 'cut':
        for slot, code, key in ((0, 'FS', 'pressure'), (1, 'VS', 'speed')):
            if current[slot] != cfg[key]:
                commands.append(f'{code}{cfg[key]};')
    commands.append('PU0,0;')
    hpgl = '\n'.join(commands)+'\n'
    if len(hpgl.encode('ascii')) > 450_000:
        raise ValueError('Job exceeds the conservative 450 KB transfer limit. Cut fewer copies or simplify the design.')
    return hpgl, round(cut_length), round(travel)


def prepare_job(data):
    width = number(data.get('width'), 'Usable width', 10, 600)
    height = number(data.get('height'), 'Usable length', 10, 3000)
    margin = number(data.get('margin', 5), 'Edge margin', 0, 50)
    mode = data.get('mode', 'cut')
    if mode not in ('cut', 'frame'):
        raise ValueError('Unknown job type.')
    pressure = optional(data, 'pressure', 'Blade pressure', 10, 400)
    speed = optional(data, 'speed', 'Cutting speed', 10, 420)
    passes = int(number(data.get('passes') or 1, 'Passes', 1, 5))
    overcut = number(data.get('overcut') or 0, 'Overcut', 0, 3)
    order = data.get('order') or 'inside'
    if order not in ORDERS:
        raise ValueError('Unknown cut order.')
    pen = data.get('pen')
    if mode != 'cut':
        pen = None
    elif pen is not None and not isinstance(pen, dict):
        raise ValueError('Invalid pen settings.')
    paths = validate_paths(data.get('paths', []), keep=('pressure', 'speed', 'passes', 'piece'))
    for path in paths:
        if 'piece' in path and (pen is None or not isinstance(path['piece'], int) or isinstance(path['piece'], bool)):
            path.pop('piece')
        for key, name, low, high in (('pressure', 'Blade pressure', 10, 400), ('speed', 'Cutting speed', 10, 420), ('passes', 'Passes', 1, 5)):
            if path.get(key) in (None, ''):
                path.pop(key, None)
                continue
            path[key] = round(number(path[key], name, low, high))
            if key != 'passes' and mode == 'cut' and (pressure if key == 'pressure' else speed) is None:
                raise ValueError(f'Set a {name.lower()} for the whole job before giving single objects their own. The cutter’s saved value cannot be restored in the middle of a job.')
    duplicates = 0
    if data.get('dedupe'):
        paths, duplicates = remove_duplicates(paths)
    x0, y0, x1, y1 = bounds(paths)
    if x0 < margin-1e-5 or y0 < margin-1e-5 or x1 > width-margin+1e-5 or y1 > height-margin+1e-5:
        raise ValueError('Artwork extends outside the usable vinyl. Move or resize it inside the dashed margin.')
    checks = preflight(paths, duplicates) if data.get('preflight') else []
    if pen is not None:
        # Sharpie / pen: fill and inset for the tip happen here, after the bounds
        # check (they only ever move ink inwards) and before ordering.
        paths, notes = ink(paths, pen.get('tip', 1), pen.get('fill', ''))
        checks.extend(notes)
    if mode == 'frame':
        paths = [{'points': [[x0,y0],[x1,y0],[x1,y1],[x0,y1],[x0,y0]], 'closed': True}]
    elif data.get('weedBoxes'):
        paths.extend(weed_boxes(paths, data['weedBoxes'], (margin, margin, width-margin, height-margin)))
    elif data.get('weedBox'):
        gap = number(data.get('weedGap', 3), 'Weeding border', 1, 20)
        if x0-gap < margin or y0-gap < margin or x1+gap > width-margin or y1+gap > height-margin:
            raise ValueError('Leave more room around the artwork for the weeding border.')
        paths.extend(weed_lines(paths, (x0-gap, y0-gap, x1+gap, y1+gap), data.get('weedLines') or ''))
        paths.append({'points': [[x0-gap,y0-gap],[x1+gap,y0-gap],[x1+gap,y1+gap],[x0-gap,y1+gap],[x0-gap,y0-gap]], 'closed': True, 'weed': True, 'box': True})
    swap = data.get('swapAxes', True)
    if not isinstance(swap, bool):
        raise ValueError('Invalid axis setting.')
    # Closed contours nested within another contour are cut first, so their
    # cuts finish before the outer piece can shift.
    paths = order_paths(paths, order, (width, height), height)
    cfg = {'width': width, 'height': height, 'mode': mode, 'swap': swap, 'pressure': pressure if mode == 'cut' else None, 'speed': speed if mode == 'cut' else None,
           'passes': passes, 'overcut': overcut, 'scaleX': number(data.get('scaleX') or 1, 'Width scale', 0.9, 1.1), 'scaleY': number(data.get('scaleY') or 1, 'Length scale', 0.9, 1.1)}
    hpgl, cut_length, travel = emit(paths, cfg)
    top = min(p[1] for path in paths for p in path['points'])
    return {'hpgl': hpgl, 'paths': paths, 'width': round(x1-x0,2), 'height': round(y1-y0,2),
            'pathCount': len(paths), 'openPaths': sum(not p['closed'] and not p.get('weed') and not p.get('ink') for p in paths),
            'weedLines': sum(bool(p.get('weed')) and not p.get('box') for p in paths),
            'cutLength': cut_length, 'travelLength': travel, 'bytes': len(hpgl), 'mode': mode,
            'pressure': cfg['pressure'], 'speed': cfg['speed'], 'passes': passes, 'overcut': overcut, 'order': order,
            'checks': checks, 'duplicates': duplicates, 'pen': {'tip': float(pen.get('tip', 1)), 'fill': pen.get('fill', '')} if pen is not None else None, 'vinyl': math.ceil(height-top), 'settings': cfg}


def resume_job(record, start):
    """HP-GL for a stored job from path number `start` (0-based) onwards."""
    paths = record['paths']
    if not isinstance(start, int) or isinstance(start, bool) or not 0 <= start < len(paths):
        raise ValueError(f'Choose a starting path from 1 to {len(paths)}.')
    hpgl, cut_length, travel = emit(paths[start:], record['settings'])
    return {**{k: record[k] for k in ('width', 'height', 'mode', 'pressure', 'speed', 'passes', 'overcut', 'order', 'vinyl') if k in record},
            'hpgl': hpgl, 'paths': paths[start:], 'pathCount': len(paths)-start, 'openPaths': sum(not p['closed'] and not p.get('weed') for p in paths[start:]),
            'weedLines': 0, 'cutLength': cut_length, 'travelLength': travel, 'bytes': len(hpgl), 'checks': [], 'duplicates': 0, 'settings': record['settings'], 'resumedFrom': start}
