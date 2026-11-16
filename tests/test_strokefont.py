"""Single-line (Hershey) lettering for the pen."""
import pytest

from bengal import strokefont
from bengal.cutting import prepare_job


def test_every_bundled_face_parses_with_all_printable_ascii():
    assert len(strokefont.catalog()) == len(strokefont.FACES)
    for key, _ in strokefont.FACES:
        glyphs = strokefont.face(key)
        assert set(glyphs) == {chr(c) for c in range(32, 127)}
        assert glyphs[' '][2] == []          # a space draws nothing
        assert glyphs['A'][2]                # a letter draws something


def test_the_licence_and_acknowledgement_travel_with_the_fonts():
    text = (strokefont.FOLDER/'LICENSE-Hershey.txt').read_text(encoding='utf-8')
    assert 'National Bureau of Standards' in text and 'James Hurt' in text


def test_parse_reads_a_known_glyph():
    # Exclamation mark from futural: left -5, right 5; a stroke, pen up, a dot.
    [(left, right, strokes)] = strokefont.parse('12345  9MWRFRT RRYQZR[SZRY')
    assert (left, right) == (-5, 5)
    assert strokes == [[(0, -12), (0, 2)], [(0, 7), (-1, 8), (0, 9), (1, 8), (0, 7)]]


def test_lettering_is_open_lines_at_the_asked_height():
    result = strokefont.line_text('Hello O', 'line:futural', 40)
    assert result['height'] == pytest.approx(40)
    assert result['paths'] and not any(p['closed'] for p in result['paths'])


def test_spacing_widens_and_a_new_line_goes_below():
    plain = strokefont.line_text('AAAA', 'line:timesr', 20)
    wide = strokefont.line_text('AAAA', 'line:timesr', 20, spacing=5)
    assert wide['width'] == pytest.approx(plain['width']+15, abs=0.5)
    # Height is the whole block, so two lines share it: one A on top, one below.
    two = strokefont.line_text('A\nA', 'line:timesr', 20)
    ys = [y for p in two['paths'] for _, y in p['points']]
    assert two['height'] == pytest.approx(20) and min(ys) == pytest.approx(0) and max(ys) == pytest.approx(20)
    assert not any(8 < y < 12 for y in ys)  # the gap between the lines


@pytest.mark.parametrize('text,font,message', [('  ', 'line:futural', 'Enter between'), ('café', 'line:futural', 'Missing: é'), ('A', 'line:nope', 'Choose an installed font')])
def test_refusals_are_plain_sentences(text, font, message):
    with pytest.raises(ValueError, match=message):
        strokefont.line_text(text, font)


def test_a_filled_pen_job_still_draws_single_line_letters_as_lines():
    art = strokefont.line_text('kuttr O', 'line:futural', 30)
    paths = [{'points': [[x+20, y+20] for x, y in p['points']], 'closed': False, 'piece': 0} for p in art['paths']]
    job = prepare_job({'width': 200, 'height': 100, 'paths': paths, 'order': 'travel', 'pen': {'tip': 1, 'fill': 'fill'}})
    assert not any(p.get('ink') for p in job['paths'])
    assert job['pathCount'] == len(paths)
