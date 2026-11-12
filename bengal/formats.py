"""Vector file readers: PDF, Illustrator (PDF-compatible), DXF and HP-GL.

Every reader ends in geometry.normalize(), so the rest of the app sees the same
millimetre polylines it gets from SVG, text and tracing. Nothing here touches
hardware. Coordinates arrive in three conventions: PDF is top-left, y down
(the editor's own frame); DXF and HP-GL are Cartesian, y up, so those readers
negate y before normalising.
"""
from __future__ import annotations

import base64
import io
import math
import os
import re
import tempfile
import xml.etree.ElementTree as ET

from svgelements import Matrix, Path as SvgPath

from .geometry import MAX_POINTS, TOLERANCE, flatten, normalize

POINT_MM = 25.4/72          # PDF user space is 1/72 inch
XLINK_HREF = '{http://www.w3.org/1999/xlink}href'
HPGL_UNITS_PER_MM = 40      # 0.025 mm, the Bengal's resolution and HP-GL's plotter unit
VECTOR_EXTENSIONS = ('pdf', 'ai', 'dxf', 'plt', 'hpgl', 'hgl')


def import_vector(name, encoded):
    """Dispatch on the file extension. `encoded` is the file as base64."""
    ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > 16_000_000:
        raise ValueError('File is too large (16 MB maximum).')
    if ext in ('pdf', 'ai'):
        return import_pdf(raw, ext)
    if ext == 'dxf':
        return import_dxf(raw)
    if ext in ('plt', 'hpgl', 'hgl'):
        return import_hpgl(raw)
    raise ValueError('Import an SVG, PDF, AI, DXF, PLT, PNG, JPG or WebP file.')


class _Builder:
    """Collects polylines point by point and applies the shared limits."""

    def __init__(self):
        self.paths = []
        self.points = []
        self.count = 0

    def move(self, p):
        self.finish()
        self.points = [self._clean(p)]

    def line(self, p):
        p = self._clean(p)
        if not self.points:
            self.points = [p]
            return
        if math.dist(self.points[-1], p) > 1e-7:
            self.points.append(p)
            self.count += 1
            if self.count > MAX_POINTS:
                raise ValueError('Artwork is too detailed. Simplify it first.')

    def cubic(self, p0, p1, p2, p3, depth=0):
        if depth >= 16 or _flat(p0, p1, p2, p3):
            self.line(p3)
            return
        m01, m12, m23 = _mid(p0, p1), _mid(p1, p2), _mid(p2, p3)
        m012, m123 = _mid(m01, m12), _mid(m12, m23)
        m = _mid(m012, m123)
        self.cubic(p0, m01, m012, m, depth+1)
        self.cubic(m, m123, m23, p3, depth+1)

    def arc(self, center, radius, start_angle, sweep):
        """Append an arc as chords whose sagitta stays within TOLERANCE."""
        if radius <= 0 or sweep == 0:
            return
        step = 2*math.acos(max(-1.0, min(1.0, 1-TOLERANCE/radius))) if radius > TOLERANCE else math.pi/2
        steps = max(4, int(math.ceil(abs(sweep)/max(step, 1e-4))))
        for i in range(1, steps+1):
            a = start_angle+sweep*i/steps
            self.line((center[0]+radius*math.cos(a), center[1]+radius*math.sin(a)))

    def finish(self, closed=False):
        pts = self.points
        self.points = []
        if len(pts) >= 2:
            self.paths.append({'points': pts, 'closed': closed or math.dist(pts[0], pts[-1]) < 1e-6})

    def add(self, paths):
        """Append paths already flattened by geometry.flatten, keeping the point limit."""
        self.finish()
        for path in paths:
            self.count += len(path['points'])
            if self.count > MAX_POINTS:
                raise ValueError('Artwork is too detailed. Simplify it first.')
            self.paths.append(path)

    @staticmethod
    def _clean(p):
        x, y = float(p[0]), float(p[1])
        if not all(math.isfinite(v) and abs(v) < 1e7 for v in (x, y)):
            raise ValueError('Artwork contains invalid coordinates.')
        return [x, y]

    def result(self, empty_message):
        self.finish()
        if not self.paths:
            raise ValueError(empty_message)
        return normalize(self.paths)


def _mid(a, b):
    return ((a[0]+b[0])/2, (a[1]+b[1])/2)


def _flat(p0, p1, p2, p3):
    dx, dy = p3[0]-p0[0], p3[1]-p0[1]
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return all(math.dist(p0, p) <= TOLERANCE for p in (p1, p2))
    return all(abs((p[0]-p0[0])*dy-(p[1]-p0[1])*dx)/length <= TOLERANCE for p in (p1, p2))


# ---------------------------------------------------------------- PDF / AI

def import_pdf(raw, ext='pdf'):
    import pymupdf
    if b'%PDF' not in raw[:4096]:
        if ext == 'ai':
            raise ValueError('This Illustrator file is not PDF-compatible. Save it again with "Create PDF Compatible File" ticked, or export an SVG.')
        raise ValueError('This is not a PDF file.')
    try:
        doc = pymupdf.open(stream=raw, filetype='pdf')
    except Exception:
        raise ValueError('The PDF could not be opened.')
    with doc:
        if doc.needs_pass:
            raise ValueError('The PDF is password protected. Remove the password first.')
        pages = doc.page_count
        if pages == 0:
            raise ValueError('The PDF has no pages.')
        page = doc[0]
        matrix = page.rotation_matrix
        page_area = abs(page.rect.width*page.rect.height)
        builder = _Builder()
        strokes = False

        def mm(p):
            p = pymupdf.Point(p)*matrix
            return (p.x*POINT_MM, p.y*POINT_MM)

        for drawing in page.get_drawings():
            kind = drawing.get('type') or ''
            rect = drawing.get('rect')
            # A fill covering the whole page is a background, not artwork.
            if 's' not in kind and rect is not None and page_area and abs(rect.width*rect.height) >= 0.98*page_area:
                continue
            if drawing.get('fill_opacity') == 0 and drawing.get('stroke_opacity') == 0:
                continue
            strokes |= 's' in kind
            closed = bool(drawing.get('closePath')) or 'f' in kind
            current = None
            for item in drawing.get('items') or []:
                op = item[0]
                if op in ('re', 'qu'):
                    shape = item[1]
                    corners = (shape.tl, shape.tr, shape.br, shape.bl) if op == 're' else (shape.ul, shape.ur, shape.lr, shape.ll)
                    pts = [mm(c) for c in corners]
                    builder.move(pts[0])
                    for p in pts[1:]:
                        builder.line(p)
                    builder.finish(True)
                    current = None
                elif op in ('l', 'c'):
                    start = mm(item[1])
                    if current is None or math.dist(current, start) > 1e-6:
                        builder.finish(closed)
                        builder.move(start)
                    if op == 'l':
                        current = mm(item[2])
                        builder.line(current)
                    else:
                        current = mm(item[4])
                        builder.cubic(start, mm(item[2]), mm(item[3]), current)
            builder.finish(closed)
        glyphs = _pdf_glyphs(page, builder)
        hidden_text = bool(page.get_text('text').strip()) and not glyphs
        has_images = bool(page.get_images())
    result = builder.result('No vector paths were found in the PDF. If it is a scan or a photo, import the image itself to trace it.')
    warnings = []
    if pages > 1:
        warnings.append(f'Page 1 of {pages} was imported.')
    if glyphs:
        warnings.append('Lettering was outlined from the fonts inside the PDF.')
    if hidden_text:
        warnings.append('Invisible text in the PDF (such as an OCR layer) was skipped.')
    if has_images:
        warnings.append('Placed images in the PDF were skipped. Import the image itself to trace it.')
    if strokes:
        warnings.append('Strokes become a single cut along their centerline. Expand strokes in the source file for thick outlines.')
    result['warnings'] = warnings
    return result


def _pdf_glyphs(page, builder):
    """Lettering as outlines, from the PDF's own fonts.

    MuPDF's SVG device writes each glyph once as <path id="font_…"> and places it
    with <use transform=…>, so subset and embedded fonts come out exactly as drawn.
    Page rotation is already applied in that SVG. Invisible text (render mode 3,
    the usual OCR layer) is not emitted, so scans stay empty.
    """
    try:
        root = ET.fromstring(page.get_svg_image(text_as_path=True))
    except Exception:
        return 0
    defs = {el.get('id'): el.get('d') for el in root.iter()
            if el.tag.split('}')[-1] == 'path' and str(el.get('id') or '').startswith('font_') and el.get('d')}
    if not defs:
        return 0
    count = 0

    def walk(element, matrix):
        nonlocal count
        tag = element.tag.split('}')[-1]
        if tag in ('defs', 'symbol', 'clipPath', 'mask'):
            return
        own = element.get('transform')
        current = Matrix(own)*matrix if own else matrix
        if tag == 'use':
            href = element.get(XLINK_HREF) or element.get('href') or ''
            d = defs.get(href[1:]) if href.startswith('#') else None
            if d is None:
                return
            x, y = float(element.get('x') or 0), float(element.get('y') or 0)
            placed = Matrix(f'translate({x},{y})')*current if (x or y) else current
            glyph = SvgPath(d)*placed
            glyph.reify()
            builder.add(flatten(glyph, POINT_MM))
            count += 1
            return
        for child in element:
            walk(child, current)

    walk(root, Matrix())
    return count


# ---------------------------------------------------------------- DXF

TEXT_ENTITIES = {'TEXT', 'MTEXT', 'ATTRIB', 'ATTDEF'}
CONTAINER_ENTITIES = {'INSERT', 'DIMENSION', 'LEADER', 'MLEADER', 'MULTILEADER', 'ACAD_TABLE', 'MLINE'}
IGNORED_ENTITIES = {'POINT', 'VIEWPORT', 'IMAGE', 'WIPEOUT', 'XLINE', 'RAY', 'ACAD_PROXY_ENTITY', 'LIGHT', 'MESH', '3DSOLID', 'REGION', 'BODY', 'SURFACE', 'OLE2FRAME', 'UNDERLAY', 'PDFUNDERLAY', 'DWFUNDERLAY', 'DGNUNDERLAY'}


def import_dxf(raw):
    import ezdxf
    from ezdxf import path as ezpath
    from ezdxf import recover, units
    try:
        if raw.startswith(b'AutoCAD Binary DXF'):
            handle, temp = tempfile.mkstemp(suffix='.dxf')
            try:
                with os.fdopen(handle, 'wb') as f:
                    f.write(raw)
                doc = ezdxf.readfile(temp)
            finally:
                os.unlink(temp)
        else:
            doc, _auditor = recover.read(io.BytesIO(raw))
    except Exception:
        raise ValueError('The DXF could not be read. Save it again as an AutoCAD R2010 or later DXF.')
    scale = units.conversion_factor(doc.units, units.MM) if doc.units else 1.0
    warnings = []
    if not doc.units:
        warnings.append('The DXF declares no units; its numbers were read as millimetres.')
    from ezdxf.addons import MTextExplode, text2path
    builder = _Builder()
    skipped = set()
    text_outlined = 0
    text_skipped = False
    text_block = None
    layers = doc.layers

    def hidden(entity):
        try:
            if entity.dxf.get('invisible', 0):
                return True
            layer = layers.get(entity.dxf.layer)
            return layer.is_off() or layer.is_frozen()
        except Exception:
            return False

    def emit(whole):
        for sub in whole.sub_paths():
            pts = list(sub.flattening(TOLERANCE/scale))
            if not pts:
                continue
            builder.move((pts[0].x*scale, -pts[0].y*scale))
            for v in pts[1:]:
                builder.line((v.x*scale, -v.y*scale))
            builder.finish(sub.is_closed)

    def text_outlines(entity):
        """ezdxf outlines TEXT/ATTRIB with the style's font (closest installed match);
        MTEXT is first exploded into TEXT lines inside a scratch block of the same
        document, so its styles still resolve."""
        nonlocal text_block
        targets = [entity]
        if entity.dxftype() == 'MTEXT':
            if text_block is None:
                text_block = doc.blocks.new('KUTTR_MTEXT_SCRATCH')
            before = {e.dxf.handle for e in text_block}
            with MTextExplode(text_block) as exploder:
                exploder.explode(entity, destroy=False)
            targets = [e for e in text_block if e.dxf.handle not in before]
        out = []
        for target in targets:
            if target.dxftype() in ('TEXT', 'ATTRIB', 'ATTDEF'):
                out.extend(text2path.make_paths_from_entity(target))
            else:
                try:
                    out.append(ezpath.make_path(target))
                except (TypeError, ValueError):
                    pass
        return out

    def consume(entity, depth=0):
        nonlocal text_outlined, text_skipped
        kind = entity.dxftype()
        if hidden(entity):
            return
        if kind in TEXT_ENTITIES:
            try:
                outlined = text_outlines(entity)
            except Exception:
                text_skipped = True
                return
            for whole in outlined:
                emit(whole)
            text_outlined += 1
            return
        if kind in CONTAINER_ENTITIES:
            if depth > 8:
                return
            try:
                for part in entity.virtual_entities():
                    consume(part, depth+1)
            except Exception:
                skipped.add(kind)
            return
        if kind in IGNORED_ENTITIES:
            skipped.add(kind)
            return
        try:
            whole = ezpath.make_path(entity)
        except (TypeError, ValueError, AttributeError):
            skipped.add(kind)
            return
        emit(whole)

    for entity in list(doc.modelspace()):
        consume(entity)
    result = builder.result('No cuttable geometry was found in the DXF model space.')
    if text_outlined:
        warnings.append('Text was outlined with the closest installed fonts to the DXF styles. Check it against the original.')
    if text_skipped:
        warnings.append('Some text in the DXF could not be outlined and was skipped. Explode it to outlines in your CAD program.')
    if skipped:
        warnings.append('Skipped unsupported DXF entities: '+', '.join(sorted(skipped))+'.')
    result['warnings'] = warnings
    return result


# ---------------------------------------------------------------- HP-GL

_HPGL_TOKEN = re.compile(r'([A-Za-z]{2})([^A-Za-z;]*);?')
_HPGL_NUMBER = re.compile(r'[-+]?\d*\.?\d+')
_HPGL_LABEL = re.compile(r'LB[^\x03]*\x03')
_DEVICE_CONTROL = re.compile(r'\x1b\.(?:[@HIMNT][^:]*:|.)|\x1b%[-+]?\d*[A-Za-z]|\x1bE|@PJL[^\r\n]*')


def import_hpgl(raw):
    text = raw.decode('latin-1')
    if text.lstrip().startswith(';:'):
        raise ValueError('DM/PL files are not supported. Export HP-GL (PLT) instead.')
    text, labels = _HPGL_LABEL.subn('', text)
    text = _DEVICE_CONTROL.sub('', text)
    builder = _Builder()
    pos = (0.0, 0.0)
    pen_down = False
    relative = False

    def mm(p):
        return (p[0]/HPGL_UNITS_PER_MM, -p[1]/HPGL_UNITS_PER_MM)

    def travel(nums):
        nonlocal pos
        if len(nums) % 2:
            raise ValueError('The HP-GL file has an incomplete coordinate pair.')
        for x, y in zip(nums[0::2], nums[1::2]):
            target = (pos[0]+x, pos[1]+y) if relative else (x, y)
            if pen_down:
                if not builder.points:
                    builder.move(mm(pos))
                builder.line(mm(target))
            pos = target

    for match in _HPGL_TOKEN.finditer(text):
        cmd = match.group(1).upper()
        nums = [float(n) for n in _HPGL_NUMBER.findall(match.group(2))]
        if cmd in ('IN', 'DF'):
            builder.finish()
            pen_down, relative = False, False
        elif cmd == 'PA':
            relative = False
            travel(nums)
        elif cmd == 'PR':
            relative = True
            travel(nums)
        elif cmd == 'PU':
            builder.finish()
            pen_down = False
            travel(nums)
        elif cmd == 'PD':
            pen_down = True
            if not builder.points:
                builder.move(mm(pos))
            travel(nums)
        elif cmd in ('AA', 'AR'):
            if len(nums) < 3:
                raise ValueError('The HP-GL file has an incomplete arc command.')
            center = (pos[0]+nums[0], pos[1]+nums[1]) if cmd == 'AR' else (nums[0], nums[1])
            radius = math.dist(pos, center)
            start = math.atan2(pos[1]-center[1], pos[0]-center[0])
            sweep = math.radians(nums[2])
            end = (center[0]+radius*math.cos(start+sweep), center[1]+radius*math.sin(start+sweep))
            if pen_down and radius > 0:
                if not builder.points:
                    builder.move(mm(pos))
                # Arc in plotter space; mm() flips y, so flip the sweep too.
                builder.arc(mm(center), radius/HPGL_UNITS_PER_MM, -start, -sweep)
            pos = end
        elif cmd == 'CI':
            if not nums:
                raise ValueError('The HP-GL file has a circle without a radius.')
            radius = abs(nums[0])
            builder.finish()
            if radius > 0:
                builder.move(mm((pos[0]+radius, pos[1])))
                builder.arc(mm(pos), radius/HPGL_UNITS_PER_MM, 0, -2*math.pi)
                builder.finish(True)
            if pen_down:
                builder.move(mm(pos))
        elif cmd == 'SC':
            raise ValueError('This HP-GL file uses user scaling (SC). Export it in plotter units instead.')
        elif cmd == 'PE':
            raise ValueError('Polyline-encoded HP-GL (PE) is not supported. Export plain PU/PD moves instead.')
        # SP, VS, FS, LT, IP, IW, PG, OH and the rest carry no geometry.
    result = builder.result('No pen-down moves were found in the HP-GL file.')
    result['warnings'] = ['Text labels in the HP-GL file were skipped.'] if labels else []
    return result
