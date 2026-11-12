"""Conservative HP-GL generator. No machine writes occur in this module."""
import math
from .geometry import bounds, validate_paths

UNITS_PER_MM = 40  # Bengal manual Appendix A-I: 0.025 mm software resolution.


def number(value, name, low, high):
    try:
        value = float(value)
    except (ValueError, TypeError):
        raise ValueError(f'{name} must be a number.')
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{name} must be between {low:g} and {high:g}.')
    return value


def area(path):
    p = path['points']
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(p, p[1:]+p[:1]))/2) if path['closed'] else 0


def prepare_job(data):
    width = number(data.get('width'), 'Usable width', 10, 600)
    height = number(data.get('height'), 'Usable length', 10, 3000)
    margin = number(data.get('margin', 5), 'Edge margin', 0, 50)
    mode = data.get('mode', 'cut')
    if mode not in ('cut', 'frame'):
        raise ValueError('Unknown job type.')
    pressure = data.get('pressure')
    pressure = None if pressure in (None, '') else round(number(pressure, 'Blade pressure', 10, 400))
    speed = data.get('speed')
    speed = None if speed in (None, '') else round(number(speed, 'Cutting speed', 10, 420))
    paths = validate_paths(data.get('paths', []))
    x0, y0, x1, y1 = bounds(paths)
    if x0 < margin-1e-5 or y0 < margin-1e-5 or x1 > width-margin+1e-5 or y1 > height-margin+1e-5:
        raise ValueError('Artwork extends outside the usable vinyl. Move or resize it inside the dashed margin.')
    if mode == 'frame':
        paths = [{'points': [[x0,y0],[x1,y0],[x1,y1],[x0,y1],[x0,y0]], 'closed': True}]
    elif data.get('weedBox'):
        gap = number(data.get('weedGap', 3), 'Weeding border', 1, 20)
        if x0-gap < margin or y0-gap < margin or x1+gap > width-margin or y1+gap > height-margin:
            raise ValueError('Leave more room around the artwork for the weeding border.')
        paths.append({'points': [[x0-gap,y0-gap],[x1+gap,y0-gap],[x1+gap,y1+gap],[x0-gap,y1+gap],[x0-gap,y0-gap]], 'closed': True})
    # Closed contours nested within another contour have smaller area, so their
    # cuts finish before the outer piece can shift. Stable order for equal areas.
    paths.sort(key=area)
    swap = data.get('swapAxes', True)
    if not isinstance(swap, bool):
        raise ValueError('Invalid axis setting.')
    # No IN or blade-offset commands: those stay as the cutter has them.
    # FS (force, grams) and VS (speed) are sent only when the user asks for them:
    # SignCut's GCC profile pairs FS/VS with the Bengal, PlotCalc lists 10-400 g
    # and speeds 10-420 (420 per axis is the spec's 600 mm/s diagonal, so the
    # unit is taken as mm/s), and VLCD2 sends inline VS to the same firmware.
    # Whether this firmware honours them inside a RAW job is confirmed by a cut.
    commands = ['PA;', 'PU;']
    if mode == 'cut':
        if pressure is not None:
            commands.append(f'FS{pressure};')
        if speed is not None:
            commands.append(f'VS{speed};')
    cut_length = travel = 0.0
    # The cutter's origin is the LOWER-RIGHT corner of the sheet as the operator
    # faces the machine (observed on the BN-60, 2026-11-09): "across" grows to
    # the left and "feed" grows away from the operator. The editor measures x
    # from the left edge and y from the top, so both axes are mirrored here.
    # That is a 90-degree rotation of the editor frame, not a reflection, so
    # lettering keeps its handedness.
    last = (width, height)
    for path in paths:
        points = path['points']
        travel += math.dist(last, points[0])
        transformed = []
        for x, y in points:
            across, feed = round((width-x)*UNITS_PER_MM), round((height-y)*UNITS_PER_MM)
            p = (feed, across) if swap else (across, feed)
            if not transformed or transformed[-1] != p:
                transformed.append(p)
        if len(transformed) < 2:
            continue
        commands.append(f'PU{transformed[0][0]},{transformed[0][1]};')
        action = 'PU' if mode == 'frame' else 'PD'
        for i in range(1, len(transformed), 60):
            commands.append(action+','.join(f'{x},{y}' for x,y in transformed[i:i+60])+';')
        commands.append('PU;')
        cut_length += sum(math.dist(a,b) for a,b in zip(points, points[1:]))
        last = points[-1]
    commands.append('PU0,0;')
    hpgl = '\n'.join(commands)+'\n'
    if len(hpgl.encode('ascii')) > 450_000:
        raise ValueError('Job exceeds the conservative 450 KB transfer limit. Cut fewer copies or simplify the design.')
    return {'hpgl': hpgl, 'paths': paths, 'width': round(x1-x0,2), 'height': round(y1-y0,2),
            'pathCount': len(paths), 'openPaths': sum(not p['closed'] for p in paths),
            'cutLength': round(cut_length), 'travelLength': round(travel), 'bytes': len(hpgl), 'mode': mode,
            'pressure': pressure if mode == 'cut' else None, 'speed': speed if mode == 'cut' else None}
