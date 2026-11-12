"""Text inside imported SVG, PDF and DXF files becomes cut outlines."""
import io

import pytest

from bengal.formats import import_dxf, import_pdf
from bengal.geometry import font_catalog, import_svg

CATALOG = None


def catalog():
    global CATALOG
    if CATALOG is None:
        CATALOG = font_catalog()
    return CATALOG


def svg(body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="100mm" viewBox="0 0 200 100">{body}</svg>'


def span(paths, axis):
    values = [p[axis] for path in paths for p in path['points']]
    return min(values), max(values)


# ---------------------------------------------------------------- SVG

def test_svg_text_is_outlined_at_its_font_size_with_the_named_font():
    result = import_svg(svg('<text x="10" y="50" font-family="Arial" font-size="20">H</text>'), catalog())
    assert len(result['paths']) == 1
    assert result['height'] == pytest.approx(20*0.716, abs=0.3)      # Arial's cap height is 0.716 em
    assert any(w.startswith('Lettering was outlined') for w in result['warnings'])
    assert not any('substituted' in w for w in result['warnings'])


def test_svg_text_anchor_and_transform_are_honoured():
    centred = import_svg(svg('<rect x="0" y="0" width="1" height="1"/><text x="100" y="50" text-anchor="middle" font-family="Arial" font-size="10">HH</text>'), catalog())
    letters = centred['paths'][1:]
    x0, x1 = span(letters, 0)
    assert (x0+x1)/2 == pytest.approx(100, abs=0.5)
    rotated = import_svg(svg('<text x="100" y="50" transform="rotate(90 100 50)" font-family="Arial" font-size="10">HHHH</text>'), catalog())
    assert rotated['height'] > rotated['width']*2


def test_svg_bold_and_tspans_and_unknown_fonts():
    bold = import_svg(svg('<text x="10" y="50" font-family="Arial" font-weight="bold" font-size="20">H</text>'), catalog())
    regular = import_svg(svg('<text x="10" y="50" font-family="Arial" font-size="20">H</text>'), catalog())
    assert bold['width'] > regular['width']
    runs = import_svg(svg('<text x="10" y="30" font-family="Arial" font-size="10">A<tspan x="10" y="60">B</tspan></text>'), catalog())
    assert runs['height'] > 30                                         # two baselines 30 mm apart
    unknown = import_svg(svg('<text x="10" y="50" font-family="NoSuchFontXYZ" font-size="20">A</text>'), catalog())
    assert unknown['paths']
    assert any('substituted' in w and 'NoSuchFontXYZ' in w for w in unknown['warnings'])


# ---------------------------------------------------------------- PDF

def make_text_pdf(rotation=0):
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page(width=200, height=100)
    page.insert_text((20, 60), 'SALE', fontsize=36, fontname='helv')
    page.set_rotation(rotation)
    return doc.tobytes()


def test_pdf_lettering_is_outlined_from_the_fonts_in_the_file():
    result = import_pdf(make_text_pdf())
    assert len(result['paths']) >= 5                                   # S, A with its counter, L, E
    assert result['height'] == pytest.approx(36*0.73*25.4/72, abs=0.8)
    assert result['width'] > result['height']*3
    assert any('outlined from the fonts' in w for w in result['warnings'])
    assert not any('skipped' in w for w in result['warnings'])


def test_pdf_page_rotation_turns_the_lettering_too():
    result = import_pdf(make_text_pdf(rotation=90))
    assert result['height'] > result['width']*3


# ---------------------------------------------------------------- DXF

def make_text_dxf(with_mtext=False):
    import ezdxf
    from ezdxf import units
    doc = ezdxf.new('R2010')
    doc.units = units.MM
    msp = doc.modelspace()
    msp.add_text('SALE', dxfattribs={'insert': (0, 0), 'height': 10})
    if with_mtext:
        msp.add_mtext('A\\PB', dxfattribs={'insert': (0, 40), 'char_height': 5})
    buffer = io.StringIO()
    doc.write(buffer)
    return buffer.getvalue().encode()


def test_dxf_text_is_outlined_at_its_cap_height():
    result = import_dxf(make_text_dxf())
    assert len(result['paths']) >= 5
    assert result['height'] == pytest.approx(10, abs=0.8)               # DXF text height is the cap height
    assert any('outlined' in w for w in result['warnings'])


def test_dxf_mtext_is_exploded_into_lines_and_outlined():
    single = import_dxf(make_text_dxf())
    both = import_dxf(make_text_dxf(with_mtext=True))
    assert len(both['paths']) > len(single['paths'])
    assert both['height'] > 35                                          # the MTEXT hangs from y = 40, the TEXT sits at 0
