import math
import pytest
from bengal import ops
from bengal.cutting import prepare_job


def square(x, y, size):
    return {'points': [[x, y], [x+size, y], [x+size, y+size], [x, y+size]], 'closed': True}


def area(result):
    from shapely.geometry import Polygon
    total = 0
    for path in result['paths']:
        ring = Polygon(path['points'])
        inside = sum(Polygon(o['points']).contains(ring) for o in result['paths'] if o is not path)
        total += ring.area * (-1 if inside % 2 else 1)
    return total


def test_subtract_intersect_exclude_areas():
    a, b = [square(0, 0, 20)], [square(10, 10, 20)]
    assert area(ops.boolean([a, b], 'subtract')) == pytest.approx(300)
    assert area(ops.boolean([a, b], 'intersect')) == pytest.approx(100)
    assert area(ops.boolean([a, b], 'exclude')) == pytest.approx(600)
    assert ops.boolean([a, b], 'intersect')['x'] == 10


def test_boolean_refuses_what_it_cannot_do():
    with pytest.raises(ValueError, match='do not overlap'):
        ops.boolean([[square(0, 0, 5)], [square(50, 50, 5)]], 'intersect')
    with pytest.raises(ValueError, match='two or more'):
        ops.boolean([[square(0, 0, 5)]], 'subtract')
    with pytest.raises(ValueError, match='Open lines'):
        ops.boolean([[square(0, 0, 5)], [{'points': [[0, 0], [9, 9]], 'closed': False}]], 'subtract')


def test_offset_grows_shrinks_and_keeps_holes():
    grown = ops.offset([[square(10, 10, 20)]], 2, 'mitre')
    assert (grown['width'], grown['height'], grown['x'], grown['y']) == (24, 24, 8, 8)
    assert area(ops.offset([[square(10, 10, 20)]], -2)) == pytest.approx(256)
    donut = ops.offset([[square(0, 0, 40), square(10, 10, 20)]], 1, 'mitre')
    assert len(donut['paths']) == 2 and area(donut) == pytest.approx(42*42-18*18)
    with pytest.raises(ValueError, match='smaller distance'):
        ops.offset([[square(0, 0, 4)]], -3)


def test_offset_turns_a_line_into_a_stroke():
    stroke = ops.offset([[{'points': [[0, 0], [30, 0]], 'closed': False}]], 2)
    assert stroke['paths'][0]['closed'] and stroke['width'] == pytest.approx(34) and stroke['height'] == pytest.approx(4)


def test_split_keeps_holes_with_their_outline():
    result = ops.split([square(0, 0, 20), square(5, 5, 5), square(40, 0, 10)])
    assert [len(o['paths']) for o in result['objects']] == [2, 1]
    assert [o['x'] for o in result['objects']] == [0, 40]
    with pytest.raises(ValueError, match='single piece'):
        ops.split([square(0, 0, 20)])


def test_simplify_drops_points_inside_the_tolerance():
    circle = {'points': [[50+50*math.cos(i*math.pi/180), 50+50*math.sin(i*math.pi/180)] for i in range(360)], 'closed': True}
    result = ops.simplify([circle], 0.2)
    assert result['before'] == 361 and result['after'] < 80
    assert result['width'] == pytest.approx(100, abs=0.5)


def test_hatch_lines_stay_inside_and_alternate():
    result = ops.hatch([[square(0, 0, 20)]], 2, 0)
    assert len(result['paths']) == 10 and all(not p['closed'] for p in result['paths'])
    assert result['paths'][0]['points'][0][0] < result['paths'][0]['points'][1][0]
    assert result['paths'][1]['points'][0][0] > result['paths'][1]['points'][1][0]
    assert result['width'] == pytest.approx(20) and result['height'] == pytest.approx(18)


def test_bend_wraps_the_width_around_the_arc():
    bar = [{'points': [[0, 0], [100, 0], [100, 10], [0, 10]], 'closed': True}]
    half = ops.bend(bar, 180)
    radius = 100/math.pi
    assert half['width'] == pytest.approx(2*(radius+10), abs=0.1)
    assert half['height'] == pytest.approx(radius+10, abs=0.1)
    assert ops.bend(bar, 0)['width'] == 100
    smile = ops.bend(bar, -180)
    assert smile['width'] == pytest.approx(2*radius, abs=0.1)


def job(**extra):
    return {'paths': [square(20, 20, 10), square(20, 50, 10), square(60, 20, 10)], 'width': 100, 'height': 100, 'weedBox': True, **extra}


def test_weed_lines_only_run_through_clear_bands():
    plain = prepare_job(job())
    assert plain['weedLines'] == 0 and plain['pathCount'] == 4
    rows = prepare_job(job(weedLines='h'))
    lines = [p for p in rows['paths'] if p.get('weed') and not p.get('box')]
    assert [sorted(l['points']) for l in lines] == [[[17, 40], [73, 40]]]
    assert rows['openPaths'] == 0 and rows['weedLines'] == 1
    assert prepare_job(job(weedLines='both'))['weedLines'] == 2
    # Without the border there is nothing to weed against, so no lines either.
    assert prepare_job({**job(weedLines='both'), 'weedBox': False})['weedLines'] == 0
    with pytest.raises(ValueError, match='weeding line'):
        prepare_job(job(weedLines='diagonal'))
