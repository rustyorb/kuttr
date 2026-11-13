"""All artwork becomes explicit millimetre polylines before it can reach a cutter."""
from __future__ import annotations

import base64
import io
import math
import os
from pathlib import Path as FilePath
import re
import xml.etree.ElementTree as ET

from svgelements import SVG, Path, Shape, Move, Close, Line, Text
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

MAX_POINTS = 150_000
TOLERANCE = 0.025


def bounds(paths):
    points = [p for path in paths for p in path['points']]
    if not points:
        raise ValueError('No cuttable paths were found.')
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def normalize(paths):
    x0, y0, x1, y1 = bounds(paths)
    for path in paths:
        path['points'] = [[round(x-x0, 5), round(y-y0, 5)] for x, y in path['points']]
    return {'paths': paths, 'width': round(max(x1-x0, 0.025), 5), 'height': round(max(y1-y0, 0.025), 5)}


def flatten(path, scale=1.0):
    result, points = [], []

    def xy(p):
        return [p.x*scale, p.y*scale]

    def finish(closed=False):
        nonlocal points
        clean = []
        for point in points:
            if not all(math.isfinite(v) and abs(v) < 1e7 for v in point):
                raise ValueError('Artwork contains invalid coordinates.')
            if not clean or math.dist(clean[-1], point) > 1e-7:
                clean.append(point)
        if len(clean) >= 2:
            result.append({'points': clean, 'closed': closed or math.dist(clean[0], clean[-1]) < 1e-6})
        points = []

    def sample(segment, a, b, pa, pb, depth=0):
        # Quarter points catch S-curves whose midpoint falls directly on the chord.
        fractions = [0.25, 0.5, 0.75]
        probes = [xy(segment.point(a+(b-a)*f)) for f in fractions]
        errors = [math.dist(p, [pa[0]+(pb[0]-pa[0])*f, pa[1]+(pb[1]-pa[1])*f]) for p, f in zip(probes, fractions)]
        if max(errors) <= TOLERANCE:
            points.append(pb)
            return
        if depth >= 18:
            raise ValueError('A curve is too complex. Simplify the artwork before importing.')
        mid = (a+b)/2
        sample(segment, a, mid, pa, probes[1], depth+1)
        sample(segment, mid, b, probes[1], pb, depth+1)
        if len(points) > MAX_POINTS:
            raise ValueError('Artwork is too detailed. Simplify it first.')

    for segment in path:
        if isinstance(segment, Move):
            finish()
            points = [xy(segment.end)]
        elif isinstance(segment, Close):
            if segment.end is not None:
                points.append(xy(segment.end))
            finish(True)
        elif segment.start is not None and segment.end is not None:
            if not points:
                points = [xy(segment.start)]
            if isinstance(segment, Line):
                points.append(xy(segment.end))
            else:
                sample(segment, 0, 1, xy(segment.start), xy(segment.end))
    finish()
    return result


def import_svg(source, catalog=None):
    if len(source) > 8_000_000:
        raise ValueError('SVG is too large (8 MB maximum).')
    if '<!ENTITY' in source.upper() or '<!DOCTYPE' in source.upper():
        raise ValueError('Re-save this SVG without its document type or entity declarations.')
    root = ET.fromstring(source)
    if root.tag.split('}')[-1] != 'svg':
        raise ValueError('This is not an SVG document.')
    unsupported = {'image': 'This SVG contains an image. Import the PNG or JPG to trace it instead.',
                   'clipPath': 'Apply clipping paths before importing.',
                   'mask': 'Apply masks before importing.',
                   'filter': 'Remove visual effects before importing.',
                   'foreignObject': 'This SVG contains embedded content that cannot be cut.',
                   'script': 'Scripts are not supported in cutting artwork.'}
    for element in root.iter():
        tag = element.tag.split('}')[-1]
        if tag in unsupported:
            raise ValueError(unsupported[tag])
        for key, value in element.attrib.items():
            if key.split('}')[-1].lower().startswith('on'):
                raise ValueError('Interactive SVG content is not supported.')
            if key.split('}')[-1] in ('href', 'src') and not value.startswith('#'):
                raise ValueError('SVG references must be contained within the file.')
            if key in ('marker-start', 'marker-mid', 'marker-end') or 'url(' in value:
                raise ValueError('Expand markers, patterns, and linked effects into paths first.')
    svg = SVG.parse(io.StringIO(source), reify=True, ppi=96)
    paths = []
    tinted = []
    stroke_notice = False
    finder, text_runs = None, 0
    for element in svg.elements():
        if isinstance(element, Text):
            if not str(element.text or '').strip() or _svg_hidden(element):
                continue
            finder = finder or FontFinder(catalog)
            made = _svg_text_paths(element, finder)
            paths.extend(made)
            tinted.append((_svg_color(element), made))
            text_runs += 1
            if sum(len(x['points']) for x in paths) > MAX_POINTS:
                raise ValueError('Artwork is too detailed. Simplify it first.')
            continue
        if isinstance(element, Shape):
            if _svg_hidden(element):
                continue
            p = Path(element)
            p.reify()
            made = flatten(p, 25.4/96)
            paths.extend(made)
            tinted.append((_svg_color(element), made))
            stroke_notice |= element.stroke.value is not None
            if sum(len(x['points']) for x in paths) > MAX_POINTS:
                raise ValueError('Artwork is too detailed. Simplify it first.')
    colors = list(dict.fromkeys(color for color, made in tinted if made))
    x0, y0, _, _ = bounds(paths)
    layers = []
    if 2 <= len(colors) <= 12:
        for color in colors:
            own = [{'points': [list(q) for q in path['points']], 'closed': path['closed']} for c, made in tinted if c == color for path in made]
            lx, ly, _, _ = bounds(own)
            layers.append({**normalize(own), 'color': color, 'dx': round(lx-x0, 5), 'dy': round(ly-y0, 5)})
    result = normalize(paths)
    if layers:
        result['layers'] = layers
    result['warnings'] = ['Strokes become a single cut along their centerline. Expand strokes in the source file for thick outlines.'] if stroke_notice else []
    if text_runs:
        result['warnings'].append('Lettering was outlined with the installed fonts named in the file.')
        result['warnings'].extend(finder.warnings())
        finder.close()
    return result


def font_catalog():
    folders = [FilePath(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts',
               FilePath(os.environ.get('LOCALAPPDATA', '.'))/'Microsoft/Windows/Fonts']
    catalog = []
    for folder in folders:
        if not folder.exists():
            continue
        for file in sorted(folder.iterdir()):
            if file.suffix.lower() not in ('.ttf', '.otf'):
                continue
            try:
                with TTFont(file, lazy=True) as font:
                    name = font['name'].getDebugName(4) or file.stem
                catalog.append({'id': str(len(catalog)), 'name': name, 'path': str(file)})
            except Exception:
                continue
    return catalog


def text_artwork(text, font_path, height=30, spacing=0):
    if not text.strip() or len(text) > 300:
        raise ValueError('Enter between 1 and 300 characters.')
    if not math.isfinite(height) or not 1 <= height <= 600:
        raise ValueError('Letter height must be between 1 and 600 mm.')
    with TTFont(font_path) as font:
        cmap = font.getBestCmap()
        missing = sorted(set(c for c in text if c != '\n' and ord(c) not in cmap))
        if missing:
            raise ValueError('This font is missing these characters: ' + ' '.join(missing))
        glyphs = font.getGlyphSet()
        units = font['head'].unitsPerEm
        x, y = 0, 0
        all_paths = []
        kern = {}
        if 'kern' in font:
            for table in font['kern'].kernTables:
                kern.update(getattr(table, 'kernTable', {}))
        previous = None
        for character in text:
            if character == '\n':
                x, y, previous = 0, y + units*1.25, None
                continue
            name = cmap[ord(character)]
            x += kern.get((previous, name), 0)
            pen = SVGPathPen(glyphs)
            glyphs[name].draw(TransformPen(pen, (1, 0, 0, -1, x, y)))
            # Normalize em to requested height, then normalize ink height below.
            all_paths.extend(flatten(Path(pen.getCommands()), height/units))
            x += glyphs[name].width + spacing*units/height
            previous = name
    result = normalize(all_paths)
    factor = height/result['height']
    for path in result['paths']:
        path['points'] = [[x*factor, y*factor] for x, y in path['points']]
    result = normalize(result['paths'])
    result['warnings'] = []
    return result


GENERIC_FAMILIES = {'serif': 'Times New Roman', 'sans-serif': 'Arial', 'sans serif': 'Arial', 'sans': 'Arial', 'monospace': 'Courier New',
                    'cursive': 'Segoe Script', 'fantasy': 'Impact', 'system-ui': 'Segoe UI', 'ui-sans-serif': 'Segoe UI',
                    'ui-serif': 'Times New Roman', 'ui-monospace': 'Consolas', 'helvetica': 'Arial', 'times': 'Times New Roman',
                    'courier': 'Courier New'}
_CATALOG = None


def cached_catalog():
    global _CATALOG
    if _CATALOG is None:
        _CATALOG = font_catalog()
    return _CATALOG


def _font_key(name):
    key = re.sub(r'[^a-z0-9]', '', str(name).lower())
    return re.sub(r'(mt|ps|std|pro|regular|normal|roman)$', '', key)


def _length(value, em=16.0):
    """A CSS length as a number of user units; em-relative values scale with the font size."""
    if value in (None, '', 'normal'):
        return 0.0
    match = re.match(r'\s*([-+]?\d*\.?\d+)\s*([a-z%]*)', str(value))
    if not match:
        return 0.0
    number, unit = float(match.group(1)), match.group(2)
    return number*em if unit == 'em' else number


class FontFinder:
    """Matches CSS-style font names to installed fonts and outlines text with them.

    Substitutions and missing characters are collected so the import can report them.
    """

    def __init__(self, catalog=None):
        self.catalog = cached_catalog() if catalog is None else catalog
        self.by_key = {}
        for entry in self.catalog:
            self.by_key.setdefault(_font_key(entry['name']), entry)
        self.fonts = {}
        self.substituted = {}
        self.missing_chars = set()

    def find(self, families, bold=False, italic=False):
        """The installed font path for the first family that exists, else a substitute."""
        wanted = []
        for family in families:
            family = str(family).strip().strip('\'"')
            if family:
                wanted.append(GENERIC_FAMILIES.get(family.lower(), family))
        styles = (['Bold Italic', 'BoldItalic'] if bold and italic else ['Bold'] if bold else ['Italic'] if italic else []) + ['']
        for family in wanted:
            for style in styles:
                hit = self.by_key.get(_font_key(f'{family} {style}'))
                if hit:
                    return hit['path']
            base = _font_key(family)
            prefixed = sorted((k for k in self.by_key if k.startswith(base) and base), key=len)
            if prefixed:
                return self.by_key[prefixed[0]]['path']
        fallback = None
        for style in styles:
            fallback = self.by_key.get(_font_key(f'Arial {style}'))
            if fallback:
                break
        fallback = fallback or (self.catalog[0] if self.catalog else None)
        if fallback is None:
            raise ValueError('No installed fonts were found to outline the text with.')
        self.substituted[', '.join(wanted) or 'unnamed font'] = fallback['name']
        return fallback['path']

    def font(self, path):
        if path not in self.fonts:
            font = TTFont(path)
            kern = {}
            if 'kern' in font:
                for table in font['kern'].kernTables:
                    kern.update(getattr(table, 'kernTable', {}))
            self.fonts[path] = (font, font.getBestCmap(), font.getGlyphSet(), font['head'].unitsPerEm, kern)
        return self.fonts[path]

    def close(self):
        for font, *_ in self.fonts.values():
            font.close()
        self.fonts.clear()

    def outline(self, text, path, size, to_mm, origin=(0.0, 0.0), spacing=0.0, anchor='start'):
        """Glyph outlines in millimetres.

        size, spacing and origin are in the file's user units; to_mm is the affine
        (a, b, c, d, e, f) taking user units to millimetres (x' = ax + cy + e). The
        font-units → user-units → mm chain is composed into one matrix for the pen.
        """
        font, cmap, glyphs, units, kern = self.font(path)
        scale = size/units
        names, positions, x, previous = [], [], 0.0, None
        for character in text:
            name = cmap.get(ord(character))
            if name is None and character.isspace():
                name = cmap.get(32)
            if name is None:
                self.missing_chars.add(character)
                names.append(None)
                positions.append(x)
                x += size*0.5
                previous = None
                continue
            x += kern.get((previous, name), 0)*scale
            names.append(name)
            positions.append(x)
            x += glyphs[name].width*scale+spacing
            previous = name
        shift = -x/2 if anchor == 'middle' else -x if anchor == 'end' else 0.0
        a, b, c, d, e, f = to_mm
        paths = []
        for name, gx in zip(names, positions):
            if name is None:
                continue
            ox, oy = origin[0]+shift+gx, origin[1]
            pen = SVGPathPen(glyphs)
            glyphs[name].draw(TransformPen(pen, (a*scale, b*scale, -c*scale, -d*scale, a*ox+c*oy+e, b*ox+d*oy+f)))
            paths.extend(flatten(Path(pen.getCommands()), 1.0))
        return paths

    def warnings(self):
        out = []
        if self.substituted:
            out.append('Fonts not installed here were substituted: ' + '; '.join(f'{want} → {got}' for want, got in sorted(self.substituted.items())) + '. Install the font or outline the text in the source file for an exact match.')
        if self.missing_chars:
            out.append('Characters missing from the font were left out: ' + ' '.join(sorted(self.missing_chars)) + '.')
        return out


def _svg_color(element):
    for paint in (getattr(element, 'fill', None), getattr(element, 'stroke', None)):
        value = getattr(paint, 'hex', None) if paint is not None and getattr(paint, 'value', None) is not None else None
        if value:
            return value[:7].lower()
    return '#000000'


def _svg_hidden(element):
    values = element.values
    return (str(values.get('visibility', '')).lower() in ('hidden', 'collapse')
            or str(values.get('display', '')).lower() == 'none'
            or str(values.get('opacity', '1')) in ('0', '0.0'))


def _svg_text_paths(element, finder):
    text = ' '.join(str(element.text).split())
    families = str(element.font_family or 'sans-serif').split(',')
    weight = str(element.font_weight or '').lower()
    bold = weight in ('bold', 'bolder') or (weight.isdigit() and int(weight) >= 600)
    italic = str(element.values.get('font-style', '')).lower() in ('italic', 'oblique')
    size = float(element.font_size or 16)
    spacing = _length(element.values.get('letter-spacing'), size)
    m, k = element.transform, 25.4/96
    to_mm = (m.a*k, m.b*k, m.c*k, m.d*k, m.e*k, m.f*k)
    anchor = str(element.anchor or 'start')
    font_path = finder.find(families, bold, italic)
    return finder.outline(text, font_path, size, to_mm, (float(element.x or 0), float(element.y or 0)), spacing, anchor)


def trace_image(encoded, threshold=128, invert=False, width=100, detail=0.25, source='auto', smooth=1.0, speck=1.0, colors=1, skip_background=True):
    """Raster to polylines. One color gives a silhouette; more give one layer per color.

    threshold None means Otsu's automatic choice. source: 'dark' (ink is vinyl),
    'light', 'alpha' (opaque pixels are vinyl) or 'auto', which picks 'alpha' for a
    PNG with a transparent background. smooth is a Gaussian sigma in pixels applied
    to the mask before contouring, so pixel stairs become sub-pixel curves. speck is
    the smallest feature kept, in millimetres.
    """
    import cv2
    import numpy as np
    from PIL import Image
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > 16_000_000:
        raise ValueError('Image is too large (16 MB maximum).')
    colors = int(colors)
    if not 1 <= colors <= 6:
        raise ValueError('Trace between 1 and 6 colors.')
    if not math.isfinite(width) or not 1 <= width <= 600:
        raise ValueError('Trace width must be between 1 and 600 mm.')
    if threshold is not None and not 0 <= threshold <= 255:
        raise ValueError('Invalid tracing settings.')
    if not (0.01 <= detail <= 2 and 0 <= smooth <= 6 and 0 <= speck <= 20):
        raise ValueError('Invalid tracing settings.')
    if source not in ('auto', 'dark', 'light', 'alpha'):
        raise ValueError('Invalid tracing settings.')
    with Image.open(io.BytesIO(raw)) as im:
        if im.width*im.height > 30_000_000:
            raise ValueError('Image exceeds 30 megapixels.')
        im = im.convert('RGBA')
        im.thumbnail((2400, 2400) if colors == 1 else (1400, 1400))
        rgba = np.array(im)
    alpha = rgba[:, :, 3]
    opaque = alpha >= 128
    transparent_share = float(1-opaque.mean())
    if source == 'auto':
        source = 'alpha' if colors == 1 and transparent_share >= 0.05 else ('light' if invert else 'dark')
    cover = alpha[:, :, None].astype(np.float32)/255.0
    paper = (rgba[:, :, :3].astype(np.float32)*cover+255.0*(1-cover)).astype(np.uint8)
    scale = width/rgba.shape[1]
    warnings = []
    used = threshold
    if colors == 1:
        if source == 'alpha':
            mask = opaque.astype(np.uint8)*255
        else:
            gray = cv2.cvtColor(paper, cv2.COLOR_RGB2GRAY)
            if used is None:
                # Otsu finds the split; the midpoint of the two class means is the value to show
                # (Otsu alone reports 0 on a pure two-level image, where every split is equal).
                otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY+cv2.THRESH_OTSU)[0]
                dark, light = gray[gray <= otsu], gray[gray > otsu]
                used = int(round((float(dark.mean())+float(light.mean()))/2)) if dark.size and light.size else int(otsu)
            mask = cv2.threshold(gray, used, 255, cv2.THRESH_BINARY if source == 'light' else cv2.THRESH_BINARY_INV)[1]
            if source == 'light':
                mask[~opaque] = 0
        layers = [(None, mask)]
        warnings.append('Trace is a one-color silhouette. Inspect small details before cutting.')
    else:
        labels, centers, background = _quantize(paper, opaque, colors, skip_background)
        layers = [('#%02x%02x%02x' % tuple(min(255, max(0, int(round(float(c))))) for c in center), (labels == k).astype(np.uint8)*255)
                  for k, center in enumerate(centers) if k != background]
        if background is not None:
            warnings.append('The background color was left uncut.')
    traced = []
    for color, mask in layers:
        paths = _mask_paths(mask, scale, detail, smooth, speck)
        if paths:
            traced.append((color, paths))
    if not traced:
        raise ValueError('Nothing was found to trace. Try another threshold, source or color count.')
    everything = [path for _, paths in traced for path in paths]
    x0, y0, x1, y1 = bounds(everything)
    result = {'width': round(max(x1-x0, 0.025), 5), 'height': round(max(y1-y0, 0.025), 5), 'warnings': warnings, 'threshold': used, 'source': source}
    if colors == 1:
        result['paths'] = normalize(everything)['paths']
        return result
    result['layers'] = []
    for color, paths in traced:
        lx, ly = bounds(paths)[:2]
        part = normalize(paths)
        result['layers'].append({'color': color, 'paths': part['paths'], 'width': part['width'], 'height': part['height'], 'dx': round(lx-x0, 5), 'dy': round(ly-y0, 5)})
    result['paths'] = [{'points': [[round(x+layer['dx'], 5), round(y+layer['dy'], 5)] for x, y in path['points']], 'closed': True}
                       for layer in result['layers'] for path in layer['paths']]
    warnings.append(f"Traced {len(result['layers'])} color layers as separate objects. Arrange or weld them before cutting.")
    return result


def _mask_paths(mask, scale, detail, smooth, speck):
    """Contours of a binary mask in millimetres.

    Softening blurs the mask, then upsamples the grey ramp with bilinear
    interpolation before thresholding, so the 50 % iso-line is sampled between
    source pixels and pixel stairs become curves. Large images need no upsampling.
    """
    import cv2
    h, w = mask.shape
    factor = int(max(1, min(4, round(2000/max(h, w))))) if smooth > 0 else 1
    pad = 2+int(math.ceil(3*smooth))
    mask = cv2.copyMakeBorder(mask, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
    if smooth > 0:
        mask = cv2.GaussianBlur(mask, (0, 0), smooth)
        if factor > 1:
            mask = cv2.resize(mask, None, fx=factor, fy=factor, interpolation=cv2.INTER_LINEAR)
        mask = cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)[1]
    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    px = scale/factor                                   # millimetres per contour pixel
    min_area = max(4.0*factor*factor, (speck/px)**2)
    paths = []
    for contour in contours:
        if abs(cv2.contourArea(contour)) < min_area:
            continue
        simplified = cv2.approxPolyDP(contour, max(0.25, detail/px), True)
        pts = [[((float(p[0][0])+0.5)/factor-0.5-pad)*scale, ((float(p[0][1])+0.5)/factor-0.5-pad)*scale] for p in simplified]
        if len(pts) >= 3:
            paths.append({'points': pts+[pts[0]], 'closed': True})
    return paths


def _quantize(rgb, opaque, colors, skip_background):
    """k-means in RGB over opaque pixels; the cluster owning most of the border is the background."""
    import cv2
    import numpy as np
    pixels = rgb[opaque].astype(np.float32)
    if len(pixels) < colors*10:
        raise ValueError('The image is too transparent to trace in colors.')
    rng = np.random.default_rng(7)
    sample = pixels[rng.choice(len(pixels), min(len(pixels), 60_000), replace=False)]
    criteria = (cv2.TERM_CRITERIA_EPS+cv2.TERM_CRITERIA_MAX_ITER, 25, 0.5)
    _, _, centers = cv2.kmeans(sample, colors, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    centers = centers[np.argsort(centers.sum(axis=1))]          # dark to light, so layer order is stable
    flat = rgb.reshape(-1, 3).astype(np.float32)
    labels = np.full(flat.shape[0], -1, dtype=np.int32)
    best = np.full(flat.shape[0], np.inf, dtype=np.float32)
    for k, center in enumerate(centers):
        distance = ((flat-center)**2).sum(axis=1)
        closer = distance < best
        labels[closer] = k
        best[closer] = distance[closer]
    labels = labels.reshape(rgb.shape[:2])
    labels[~opaque] = -1
    background = None
    if skip_background and opaque.mean() > 0.95:
        border = np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
        border = border[border >= 0]
        if len(border):
            counts = np.bincount(border, minlength=len(centers))
            if counts.max() >= 0.5*len(border):
                background = int(counts.argmax())
    return labels, centers, background


def validate_paths(paths, keep=()):
    if not isinstance(paths, list) or len(paths) > 10_000:
        raise ValueError('Invalid or excessive path count.')
    count = 0
    clean = []
    for path in paths:
        points = path.get('points', [])
        if len(points) < 2:
            continue
        count += len(points)
        if count > MAX_POINTS:
            raise ValueError('This job has too many points. Simplify the artwork.')
        result = []
        for point in points:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise ValueError('Invalid path point.')
            x, y = map(float, point)
            if not all(math.isfinite(v) and abs(v) < 1e7 for v in (x, y)):
                raise ValueError('Invalid path coordinates.')
            if not result or math.dist(result[-1], (x, y)) > 1e-7:
                result.append([x, y])
        closed = bool(path.get('closed'))
        if closed and result and math.dist(result[0], result[-1]) > 1e-7:
            result.append(result[0][:])
        if len(result) >= 2:
            clean.append({'points': result, 'closed': closed, **{key: path[key] for key in keep if key in path}})
    if not clean:
        raise ValueError('Add artwork before preparing a cut.')
    return clean


def weld(groups):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    shapes = []
    for paths in groups:
        paths = validate_paths(paths)
        if any(not p['closed'] for p in paths):
            raise ValueError('Weld needs closed shapes. Close or remove open paths first.')
        # Containment identifies counters. Intersecting glyph outlines must be
        # united, not XORed (XOR would punch holes in overlapping script text).
        rings = [Polygon(p['points']) for p in paths]
        if any(not p.is_valid for p in rings):
            raise ValueError('A shape crosses itself. Simplify it before welding.')
        parents = []
        for i, ring in enumerate(rings):
            containers = [j for j, other in enumerate(rings) if j != i and other.area > ring.area and other.contains(ring)]
            parents.append(min(containers, key=lambda j: rings[j].area) if containers else None)
        depths = []
        for i in range(len(rings)):
            depth, parent = 0, parents[i]
            while parent is not None:
                depth += 1
                parent = parents[parent]
            depths.append(depth)
        for i, ring in enumerate(rings):
            if depths[i] % 2 == 0:
                holes = [rings[j] for j, parent in enumerate(parents) if parent == i]
                shapes.append(ring.difference(unary_union(holes)) if holes else ring)
    result = unary_union(shapes)
    polygons = [result] if result.geom_type == 'Polygon' else list(result.geoms)
    paths = []
    for polygon in polygons:
        if polygon.geom_type != 'Polygon':
            continue
        for ring in [polygon.exterior, *polygon.interiors]:
            paths.append({'points': [list(p) for p in ring.coords], 'closed': True})
    x, y, _, _ = bounds(paths)
    return {**normalize(paths), 'x': x, 'y': y}
