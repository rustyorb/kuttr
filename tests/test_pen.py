"""Sharpie / pen drawing: fills, the half-tip inset, and the job rules around them."""
import pytest
from shapely.geometry import LineString, Polygon

from bengal.cutting import prepare_job
from bengal.pen import ink


def square(x, y, size, piece=None):
    path = {'points': [[x, y], [x+size, y], [x+size, y+size], [x, y+size], [x, y]], 'closed': True}
    if piece is not None:
        path['piece'] = piece
    return path


def job(paths, **extra):
    return {'width': 200, 'height': 200, 'paths': paths, 'order': 'travel', **extra}


def strokes(result):
    return [p for p in result['paths'] if p.get('ink')]


def test_outline_mode_draws_exactly_what_a_cut_would():
    plain = prepare_job(job([square(20, 20, 40)]))
    pen = prepare_job(job([square(20, 20, 40, piece=0)], pen={'tip': 1, 'fill': ''}))
    assert pen['hpgl'] == plain['hpgl']
    assert all('piece' not in p for p in pen['paths'])


def test_fill_stays_half_a_tip_inside_the_artwork():
    result = prepare_job(job([square(20, 20, 40, piece=0)], pen={'tip': 1.2, 'fill': 'fill'}))
    inner = Polygon(square(20, 20, 40)['points']).buffer(-0.6+0.01)
    lines = strokes(result)
    assert lines and all(inner.covers(LineString(p['points'])) for p in lines)
    assert result['openPaths'] == 0


def test_a_hole_is_left_empty_and_filled_round_in_few_strokes():
    paths = [square(20, 20, 60, piece=0), square(40, 40, 20, piece=0)]
    result = prepare_job(job(paths, pen={'tip': 1, 'fill': 'fill'}))
    lines = strokes(result)
    # No stroke, and no pen-down link between strokes, enters the hole.
    assert not any(LineString(p['points']).intersects(Polygon(square(40.4, 40.4, 19.2)['points'])) for p in lines)
    assert len(lines) <= 4


def test_objects_fill_on_their_own_so_one_on_top_of_another_is_not_a_hole():
    paths = [square(20, 20, 60, piece=0), square(40, 40, 20, piece=1)]
    result = prepare_job(job(paths, pen={'tip': 1, 'fill': 'fill'}))
    middle = Polygon(square(45, 45, 10)['points'])
    assert any(LineString(p['points']).intersects(middle) for p in strokes(result))


def test_both_adds_an_outline_pulled_in_by_half_a_tip():
    result = prepare_job(job([square(20, 20, 40, piece=0)], pen={'tip': 2, 'fill': 'both'}))
    rings = [p for p in result['paths'] if p['closed']]
    assert len(rings) == 1
    xs = [x for x, _ in rings[0]['points']]
    assert min(xs) == pytest.approx(21, abs=0.05) and max(xs) == pytest.approx(59, abs=0.05)


def test_a_shape_thinner_than_the_tip_is_drawn_as_a_line_and_said_so():
    paths, notes = ink([{'points': [[0, 0], [30, 0], [30, 0.6], [0, 0.6], [0, 0]], 'closed': True, 'piece': 0}], 1, 'fill')
    assert len(paths) == 1 and paths[0]['closed']
    assert any('thinner than the 1 mm pen tip' in n['text'] for n in notes)


def test_open_lines_are_drawn_as_lines_even_when_filling():
    line = {'points': [[10, 10], [80, 10]], 'closed': False, 'piece': 0}
    paths, _ = ink([line], 1, 'fill')
    assert paths == [{'points': [[10, 10], [80, 10]], 'closed': False}]


@pytest.mark.parametrize('pen,message', [({'tip': 0.1, 'fill': 'fill'}, 'Pen tip width'), ({'tip': 1, 'fill': 'paint'}, 'Unknown pen fill')])
def test_bad_pen_settings_are_refused(pen, message):
    with pytest.raises(ValueError, match=message):
        prepare_job(job([square(20, 20, 40, piece=0)], pen=pen))


def test_a_boundary_trace_ignores_the_pen():
    result = prepare_job(job([square(20, 20, 40, piece=0)], mode='frame', pen={'tip': 1, 'fill': 'fill'}))
    assert result['pathCount'] == 1 and result['pen'] is None


def test_without_a_pen_piece_numbers_never_reach_the_job():
    result = prepare_job(job([square(20, 20, 40, piece=3)]))
    assert all('piece' not in p for p in result['paths'])
