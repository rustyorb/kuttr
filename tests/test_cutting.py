import base64
import io
import math
import pytest
from bengal.geometry import import_svg, text_artwork, trace_image, weld, bounds
from bengal.cutting import prepare_job


def square(x=10,y=10,size=20):
    return {'points':[[x,y],[x+size,y],[x+size,y+size],[x,y+size],[x,y]],'closed':True}


def job(paths=None,**kwargs):
    return prepare_job({'paths':paths or [square()], 'width':100,'height':100,**kwargs})


def test_physical_svg_units_and_nested_transform():
    art=import_svg('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100"><g transform="translate(10,20) scale(2)"><rect width="20" height="10"/></g></svg>')
    assert art['width']==pytest.approx(40,abs=.001)
    assert art['height']==pytest.approx(20,abs=.001)
    assert art['paths'][0]['closed']


def test_bezier_and_arc_have_real_intermediate_points():
    art=import_svg('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 C0 100 100 -100 100 0 A20 20 0 0 1 140 0"/></svg>')
    assert len(art['paths'][0]['points'])>30
    assert not art['paths'][0]['closed']
    assert art['height']>10


@pytest.mark.parametrize('element',['<image href="x.png"/>','<clipPath/>','<script/>','<mask/>'])
def test_unsupported_svg_is_rejected_not_silently_cut(element):
    with pytest.raises(ValueError):import_svg('<svg>'+element+'</svg>')


def test_hidden_shapes_are_not_cut():
    art=import_svg('<svg><rect width="10" height="10"/><rect width="1000" height="1000" display="none"/><g visibility="hidden"><circle r="100"/></g></svg>')
    assert art['width']==pytest.approx(10*25.4/96,abs=.001)
    assert len(art['paths'])==1


def test_true_scale_and_default_gcc_axis_mapping():
    result=job()
    # Origin is the lower-right corner: feed=100-10=90mm, across=100-10=90mm.
    assert 'PU3600,3600;' in result['hpgl']
    assert 'PD3600,2800,2800,2800,2800,3600,3600,3600;' in result['hpgl']
    assert result['hpgl'].endswith('PU0,0;\n')


def test_origin_is_lower_right_corner():
    # A square hugging the right edge sits near across=0; the same square at the left edge is far from it.
    right=job([square(75,70,20)])['hpgl']
    assert 'PU1200,1000;' in right # feed=30mm, across=25mm
    assert '400,200' in right      # the (95,90) corner: feed=10mm, across=5mm
    left=job([square(5,70,20)])['hpgl']
    assert 'PU1200,3800;' in left  # same feed, across=95mm


def test_no_pressure_offset_or_speed_override():
    hpgl=job()['hpgl']
    assert all(s not in hpgl for s in ['FS','VS','IN','OF'])


def test_pressure_is_optional_and_only_for_cutting():
    assert job(pressure='')['pressure'] is None
    result=job(pressure=60)
    assert 'FS60;' in result['hpgl'] and result['pressure']==60
    assert result['hpgl'].index('FS60;')<result['hpgl'].index('PD')
    assert 'FS' not in job(pressure=60,mode='frame')['hpgl']
    assert all(s not in result['hpgl'] for s in ['VS','IN','OF'])
    for bad in [5,401,'soft']:
        with pytest.raises(ValueError):job(pressure=bad)


def test_speed_is_optional_and_only_for_cutting():
    assert job(speed='')['speed'] is None
    result=job(pressure=60,speed=200)
    assert 'FS60;\nVS200;\nPU' in result['hpgl'] and result['speed']==200
    assert 'VS' not in job(speed=200,mode='frame')['hpgl']
    for bad in [5,421,'fast']:
        with pytest.raises(ValueError):job(speed=bad)


def test_standard_axes_and_blade_up_frame():
    result=job(swapAxes=False,mode='frame',height=200)
    assert 'PU3600,7600;' in result['hpgl'] # across=90mm first, then feed=190mm
    assert 'PD' not in result['hpgl']
    assert 'PU7600,3600;' in job(mode='frame',height=200)['hpgl']


def test_inner_contours_are_first():
    result=job([square(10,10,50),square(15,15,10)])
    assert result['paths'][0]['points'][0]==[15,15]


@pytest.mark.parametrize('bad',[square(-1),square(90),square(3),{'points':[[10,10],[math.nan,20]],'closed':False}])
def test_unsafe_geometry_rejected(bad):
    with pytest.raises(ValueError):job([bad])


def test_weeding_box_obeys_margin_and_is_last():
    result=job(weedBox=True)
    assert result['pathCount']==2
    assert result['paths'][-1]['points'][0]==[7,7]
    with pytest.raises(ValueError):job([square(6)],weedBox=True)


def test_weld_removes_overlapping_edges_and_preserves_holes():
    result=weld([[square(0,0,30),square(10,10,5)], [square(20,0,30)]])
    assert result['width']==50
    assert len(result['paths'])==2


def test_weld_overlapping_contours_in_one_text_object():
    result=weld([[square(0,0,30),square(20,0,30)]])
    assert len(result['paths'])==1
    assert result['width']==50


def test_text_outlines_have_counters_and_requested_height():
    result=text_artwork('B O','C:/Windows/Fonts/arialbd.ttf',30)
    assert result['height']==pytest.approx(30,abs=.01)
    assert len(result['paths'])>=5
    assert all(p['closed'] for p in result['paths'])


def test_trace_keeps_hole():
    from PIL import Image,ImageDraw
    im=Image.new('RGB',(100,100),'white');d=ImageDraw.Draw(im)
    d.rectangle((10,10,90,90),fill='black');d.rectangle((30,30,70,70),fill='white')
    buffer=io.BytesIO();im.save(buffer,format='PNG')
    result=trace_image(base64.b64encode(buffer.getvalue()).decode(),width=100)
    assert len(result['paths'])==2
    assert all(p['closed'] for p in result['paths'])


def test_invalid_dimensions():
    for value in [0,601,float('inf')]:
        with pytest.raises(ValueError):job(width=value)
