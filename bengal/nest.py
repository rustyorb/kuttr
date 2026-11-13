"""True-shape nesting on a 1 mm raster. Pure geometry: nothing here touches hardware.

Each part is drawn into a small mask, grown by the spacing, and slid over an
occupancy picture of the sheet; a correlation gives, for every position at once,
how much of the part would land on something already there. The first position
with no overlap, closest to the front edge and then to the origin corner, wins.
Parts therefore tuck into each other's hollows instead of sitting in boxes.
"""
import math
import numpy as np
import cv2
from .geometry import validate_paths

CELL = 1.0


def _mask(paths, pad):
    xs = [p[0] for path in paths for p in path['points']]
    ys = [p[1] for path in paths for p in path['points']]
    x0, y0 = min(xs), min(ys)
    w, h = math.ceil((max(xs)-x0)/CELL)+1+2*pad, math.ceil((max(ys)-y0)/CELL)+1+2*pad
    mask = np.zeros((h, w), np.uint8)
    for path in paths:
        pts = np.array([[round((x-x0)/CELL)+pad, round((y-y0)/CELL)+pad] for x, y in path['points']], np.int32)
        if path['closed']:
            cv2.fillPoly(mask, [pts], 1)
        cv2.polylines(mask, [pts], False, 1)
    return mask, x0, y0


def nest(parts, width, height, gap=3, margin=5, rotate=True, corner='right', blocked=()):
    """parts: [[paths, paths, ...], ...] in sheet coordinates; the path lists of
    one part move together. Returns the same nesting with every part moved (and
    turned in quarter turns when `rotate`) toward the origin corner, plus the
    vinyl length used. `blocked` paths (a remnant's used area) are avoided."""
    if not isinstance(parts, list) or not parts or len(parts) > 300:
        raise ValueError('Select between 1 and 300 objects to nest.')
    gap = max(0, min(50, float(gap)))
    pad = math.ceil(gap/CELL)
    cols, rows = math.floor(width/CELL), math.floor(height/CELL)
    edge = math.ceil(margin/CELL)
    # Frame of the nest: u runs across from the origin corner, v runs up the feed from the front.
    to_frame = (lambda x, y: (width-x, height-y)) if corner == 'right' else (lambda x, y: (x, height-y))
    occupied = np.zeros((rows, cols), np.float32)
    for path in validate_paths(list(blocked)) if blocked else []:
        pts = np.array([[round(u/CELL), round(v/CELL)] for u, v in (to_frame(x, y) for x, y in path['points'])], np.int32)
        cv2.fillPoly(occupied, [pts], 1.0)
    items = []
    for index, part in enumerate(parts):
        clean = [validate_paths(paths) for paths in part]
        framed = [[{'closed': p['closed'], 'points': [list(to_frame(x, y)) for x, y in p['points']]} for p in paths] for paths in clean]
        flat = [p for paths in framed for p in paths]
        xs, ys = [q[0] for p in flat for q in p['points']], [q[1] for p in flat for q in p['points']]
        items.append({'index': index, 'framed': framed, 'size': (max(xs)-min(xs))*(max(ys)-min(ys))})
    placed, top = [None]*len(parts), 0
    for item in sorted(items, key=lambda i: -i['size']):
        best = None
        for turn in range(4 if rotate else 1):
            turned = [[{'closed': p['closed'], 'points': [_turn(q, turn) for q in p['points']]} for p in paths] for paths in item['framed']]
            mask, x0, y0 = _mask([p for paths in turned for p in paths], pad)
            h, w = mask.shape
            low, high_x, high_y = edge-pad, cols-edge+pad-w, rows-edge+pad-h
            if high_x < low or high_y < low:
                continue
            grown = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*pad+1, 2*pad+1))) if pad else mask
            limit = min(rows, max(top+h+2*pad+edge, h+edge+2))
            for reach in (limit, rows):
                view = np.zeros((reach+h, cols+w), np.float32)
                view[:reach, :cols] = occupied[:reach]
                overlap = cv2.filter2D(view, -1, grown.astype(np.float32), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
                window = overlap[max(low, 0):max(max(low, 0), min(high_y, reach-h)+1), max(low, 0):high_x+1]
                free = np.argwhere(window < 0.5)
                if len(free):
                    y, x = free[0]
                    y, x = int(y)+max(low, 0), int(x)+max(low, 0)
                    if best is None or (y+h, x) < best[0]:
                        best = ((y+h, x), turned, mask, x, y, x0, y0)
                    break
                if reach == rows:
                    break
        if best is None:
            raise ValueError('Not everything fits on this sheet. Lengthen the sheet, reduce the spacing or nest fewer objects.')
        _, turned, mask, x, y, x0, y0 = best
        h, w = mask.shape
        y_end, x_end = min(rows, y+h), min(cols, x+w)
        sy, sx = max(0, y), max(0, x)
        occupied[sy:y_end, sx:x_end] = np.maximum(occupied[sy:y_end, sx:x_end], mask[sy-y:y_end-y, sx-x:x_end-x])
        top = max(top, y+h-pad)
        du, dv = (x+pad)*CELL-x0, (y+pad)*CELL-y0
        from_frame = (lambda u, v: [round(width-u, 4), round(height-v, 4)]) if corner == 'right' else (lambda u, v: [round(u, 4), round(height-v, 4)])
        placed[item['index']] = [[{'closed': p['closed'], 'points': [from_frame(u+du, v+dv) for u, v in p['points']]} for p in paths] for paths in turned]
    return {'parts': placed, 'used': round(top*CELL)}


def _turn(point, quarter):
    u, v = point
    return [u, v] if quarter == 0 else [-v, u] if quarter == 1 else [-u, -v] if quarter == 2 else [v, -u]
