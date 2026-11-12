"""PDF, AI, DXF and HP-GL readers: physical scale, orientation, and what gets skipped."""
import base64
import io
import math

import pytest

from bengal.formats import import_dxf, import_hpgl, import_pdf, import_vector


def b64(raw):
    return base64.b64encode(raw).decode()


def extent(path, axis):
    values = [p[axis] for p in path['points']]
    return min(values), max(values)


# ---------------------------------------------------------------- PDF / AI

def make_pdf():
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page(width=200, height=100)
    shape = page.new_shape()
    shape.draw_rect(page.rect)                       # white page background, must be dropped
    shape.finish(color=None, fill=(1, 1, 1))
    shape.draw_rect(pymupdf.Rect(72, 36, 144, 72))   # 1 in × 0.5 in stroked rectangle
    shape.finish(color=(0, 0, 0), width=1)
    shape.draw_circle(pymupdf.Point(36, 72), 18)     # filled circle, 0.5 in across
    shape.finish(color=None, fill=(0, 0, 0))
    shape.commit()
    data = doc.tobytes()
    doc.close()
    return data


def test_pdf_shapes_arrive_at_physical_scale_without_the_background():
    result = import_pdf(make_pdf())
    assert result['width'] == pytest.approx(44.45, abs=0.05)
    assert result['height'] == pytest.approx(19.05, abs=0.05)
    assert len(result['paths']) == 2 and all(p['closed'] for p in result['paths'])
    assert not any('Text' in w or 'Lettering' in w for w in result['warnings'])
    assert any(w.startswith('Strokes become') for w in result['warnings'])
    circle = min(result['paths'], key=lambda p: extent(p, 0)[0])
    x0, x1 = extent(circle, 0)
    y0, y1 = extent(circle, 1)
    cx, cy, r = (x0+x1)/2, (y0+y1)/2, 18*25.4/72
    assert len(circle['points']) > 16
    assert all(abs(math.dist((cx, cy), p)-r) < 0.03 for p in circle['points'])


def test_multi_page_pdf_imports_the_first_page_and_says_so():
    import pymupdf
    doc = pymupdf.open()
    for n in range(3):
        page = doc.new_page(width=100, height=100)
        shape = page.new_shape()
        shape.draw_rect(pymupdf.Rect(10, 10, 10+36*(n+1), 46))
        shape.finish(color=(0, 0, 0))
        shape.commit()
    result = import_pdf(doc.tobytes())
    assert result['width'] == pytest.approx(12.7, abs=0.05)
    assert 'Page 1 of 3 was imported.' in result['warnings']


def test_illustrator_file_without_pdf_stream_is_refused_with_the_fix():
    with pytest.raises(ValueError, match='PDF-compatible'):
        import_vector('logo.ai', b64(b'%!PS-Adobe-3.0\n%%Creator: Adobe Illustrator\n'))
    with pytest.raises(ValueError, match='not a PDF'):
        import_vector('logo.pdf', b64(b'plain text'))


# ---------------------------------------------------------------- DXF

def make_dxf():
    import ezdxf
    from ezdxf import units
    doc = ezdxf.new('R2010')
    doc.units = units.IN
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True)     # 2 in × 1 in
    block = doc.blocks.new('MARK')
    block.add_circle((0, 0), 0.25)
    msp.add_blockref('MARK', (3, 0.25))                                   # sits in the lower half
    doc.layers.add('HIDDEN').off()
    msp.add_line((0, -5), (1, -5), dxfattribs={'layer': 'HIDDEN'})
    return doc


def test_dxf_units_blocks_text_hidden_layers_and_y_up():
    buffer = io.StringIO()
    make_dxf().write(buffer)
    result = import_dxf(buffer.getvalue().encode())
    assert result['width'] == pytest.approx(3.25*25.4, abs=0.05)
    assert result['height'] == pytest.approx(25.4, abs=0.05)
    assert len(result['paths']) == 2
    assert not any('Text' in w for w in result['warnings'])
    circle = max(result['paths'], key=lambda p: extent(p, 0)[0])
    assert extent(circle, 1)[0] == pytest.approx(12.7, abs=0.05)   # DXF y up: low y lands low on the sheet


def test_binary_dxf_is_read_too(tmp_path):
    target = tmp_path/'shape.dxf'
    make_dxf().saveas(target, fmt='bin')
    raw = target.read_bytes()
    assert raw.startswith(b'AutoCAD Binary DXF')
    result = import_dxf(raw)
    assert result['width'] == pytest.approx(3.25*25.4, abs=0.05)


def test_unitless_dxf_is_read_as_millimetres_with_a_warning():
    import ezdxf
    doc = ezdxf.new('R2010')
    doc.units = 0                       # ezdxf.new() defaults to metres; force 'unitless'
    doc.modelspace().add_circle((0, 0), 10)
    buffer = io.StringIO()
    doc.write(buffer)
    result = import_dxf(buffer.getvalue().encode())
    assert result['width'] == pytest.approx(20, abs=0.05)
    assert any('no units' in w for w in result['warnings'])


# ---------------------------------------------------------------- HP-GL

def test_hpgl_square_in_plotter_units():
    result = import_hpgl(b'IN;SP1;PA;PU400,400;PD1200,400,1200,800,400,800,400,400;PU;SP0;')
    assert (result['width'], result['height']) == (20, 10)
    assert len(result['paths']) == 1 and result['paths'][0]['closed']
    assert result['warnings'] == []


def test_hpgl_relative_moves_and_y_up():
    result = import_hpgl(b'IN;PU0,0;PR;PD0,400;PU;PA;PU800,0;PD800,100;')
    assert (result['width'], result['height']) == (20, 10)
    first = result['paths'][0]['points']
    assert first[0][1] > first[1][1]


def test_hpgl_circle_arc_and_labels():
    result = import_hpgl(b'IN;PA;PU1000,1000;CI400;PU2000,2000;LBhello\x03PU;')
    assert result['width'] == pytest.approx(20, abs=0.03)
    assert result['height'] == pytest.approx(20, abs=0.03)
    assert result['paths'][0]['closed']
    assert result['warnings'] == ['Text labels in the HP-GL file were skipped.']
    arc = import_hpgl(b'IN;PA;PU400,0;PD;AA0,0,90;PU;')
    assert arc['width'] == pytest.approx(10, abs=0.03)
    assert arc['height'] == pytest.approx(10, abs=0.03)


def test_hpgl_written_by_the_generator_reimports_at_size():
    from bengal.cutting import prepare_job
    job = prepare_job({'paths': [{'points': [[10, 10], [30, 10], [30, 20], [10, 20]], 'closed': True}],
                       'width': 100, 'height': 100, 'material': 'adhesive'})
    result = import_hpgl(job['hpgl'].encode())
    assert (result['width'], result['height']) == (10, 20)   # swapped axes: feed first


def test_unsupported_hpgl_dialects_are_named():
    with pytest.raises(ValueError, match='scaling'):
        import_hpgl(b'IN;SC0,100,0,100;PU0,0;PD10,10;')
    with pytest.raises(ValueError, match='DM/PL'):
        import_hpgl(b';:HAEC1 L0 U0,0 D100,100;')
    with pytest.raises(ValueError, match='Import an SVG'):
        import_vector('thing.xyz', b64(b'abc'))
    with pytest.raises(ValueError, match='No pen-down'):
        import_hpgl(b'IN;PU0,0;PU100,100;')
