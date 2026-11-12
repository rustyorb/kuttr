"""Raster tracing: automatic threshold, transparency, speck removal and color layers."""
import base64
import io

import pytest
from PIL import Image, ImageDraw

from bengal.geometry import trace_image


def png(im):
    buffer = io.BytesIO()
    im.save(buffer, 'PNG')
    return base64.b64encode(buffer.getvalue()).decode()


def test_silhouette_with_automatic_threshold_at_physical_scale():
    im = Image.new('RGB', (400, 200), 'white')
    ImageDraw.Draw(im).rectangle([100, 50, 299, 149], fill='black')
    result = trace_image(png(im), threshold=None, width=100, smooth=0)
    assert result['source'] == 'dark' and 0 < result['threshold'] < 255
    assert result['width'] == pytest.approx(50, abs=0.5)
    assert result['height'] == pytest.approx(25, abs=0.5)
    assert len(result['paths']) == 1 and result['paths'][0]['closed']
    assert 'layers' not in result


def test_transparent_png_traces_its_opaque_pixels_automatically():
    im = Image.new('RGBA', (400, 200), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([100, 0, 299, 199], fill=(255, 255, 255, 255))   # a white logo on nothing
    result = trace_image(png(im), threshold=None, width=100, smooth=0)
    assert result['source'] == 'alpha'
    assert result['width'] == pytest.approx(50, abs=0.5)
    assert result['height'] == pytest.approx(50, abs=0.5)


def test_softening_rounds_pixel_stairs():
    im = Image.new('RGB', (400, 400), 'white')
    ImageDraw.Draw(im).ellipse([50, 50, 349, 349], fill='black')
    rough = trace_image(png(im), threshold=128, width=100, smooth=0, detail=0.05)
    soft = trace_image(png(im), threshold=128, width=100, smooth=1.5, detail=0.05)
    assert len(soft['paths'][0]['points']) < len(rough['paths'][0]['points'])
    assert soft['width'] == pytest.approx(rough['width'], abs=0.5)


def test_color_layers_skip_the_background_and_stay_aligned():
    im = Image.new('RGB', (400, 200), 'white')
    draw = ImageDraw.Draw(im)
    draw.rectangle([20, 20, 179, 179], fill=(220, 30, 30))
    draw.ellipse([220, 20, 379, 179], fill=(30, 60, 220))
    result = trace_image(png(im), width=100, colors=3, smooth=0)
    assert len(result['layers']) == 2
    assert 'The background color was left uncut.' in result['warnings']
    red, blue = sorted(result['layers'], key=lambda layer: layer['dx'])
    assert int(red['color'][1:3], 16) > int(red['color'][5:7], 16)
    assert int(blue['color'][5:7], 16) > int(blue['color'][1:3], 16)
    assert red['dx'] == 0 and blue['dx'] == pytest.approx(50, abs=0.6)
    assert result['width'] == pytest.approx(90, abs=0.6)
    assert len(result['paths']) == 2                                    # combined outline for the preview


def test_specks_are_dropped_unless_asked_for():
    im = Image.new('RGB', (400, 200), 'white')
    draw = ImageDraw.Draw(im)
    draw.rectangle([50, 50, 149, 149], fill='black')
    draw.rectangle([300, 100, 303, 103], fill='black')                   # a 4 × 4 px fleck, 1 mm at 100 mm wide
    kept = trace_image(png(im), threshold=128, width=100, speck=0, smooth=0)
    dropped = trace_image(png(im), threshold=128, width=100, speck=1.5, smooth=0)
    assert len(kept['paths']) == 2
    assert len(dropped['paths']) == 1


def test_bad_settings_and_empty_results_are_named():
    blank = png(Image.new('RGB', (40, 40), 'white'))
    with pytest.raises(ValueError, match='between 1 and 6'):
        trace_image(blank, colors=9)
    with pytest.raises(ValueError, match='Nothing was found'):
        trace_image(blank, threshold=128, width=10, smooth=0)
