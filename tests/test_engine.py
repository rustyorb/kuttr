import json
import math
import subprocess
import sys
from pathlib import Path
import pytest
from bengal import nest, ops
from bengal.cutting import prepare_job, resume_job
from bengal.geometry import import_svg


def square(x, y, size, **extra):
    return {'points': [[x, y], [x+size, y], [x+size, y+size], [x, y+size]], 'closed': True, **extra}


def job(paths, **extra):
    return prepare_job({'paths': paths, 'width': 200, 'height': 200, **extra})


def moves(hpgl):
    return [line for line in hpgl.splitlines() if line.startswith('PD')]


def test_travel_order_keeps_holes_first_and_shortens_travel():
    paths = [square(150, 150, 30), square(10, 10, 30), square(155, 155, 5), square(100, 150, 30)]
    classic, fast = job(paths), job(paths, order='travel')
    assert fast['travelLength'] < classic['travelLength']
    spans = [(min(p[0] for p in path['points']), max(p[0] for p in path['points'])) for path in fast['paths']]
    assert spans.index((155, 160)) < spans.index((150, 180))
    assert spans[-1] == (10, 40)
    # A closed shape starts at the point nearest the blade, here the corner next to the origin.
    assert fast['paths'][0]['points'][0] == [160, 160]


def test_listed_order_follows_the_list_but_never_cuts_a_surround_first():
    result = job([square(10, 10, 60), square(20, 20, 10), square(120, 120, 20)], order='listed')
    assert [p['points'][0] for p in result['paths']] == [[20, 20], [10, 10], [120, 120]]


def test_bands_work_up_the_feed():
    result = job([square(10, 10, 20), square(150, 150, 20), square(10, 150, 20)], order='bands')
    assert [min(p[1] for p in path['points']) for path in result['paths']] == [150, 150, 10]


def test_overcut_and_passes_lengthen_the_cut():
    plain = job([square(50, 50, 40)])
    assert job([square(50, 50, 40)], overcut=2)['cutLength'] == plain['cutLength']+2
    assert job([square(50, 50, 40)], passes=3)['cutLength'] == plain['cutLength']*3
    line = [{'points': [[20, 20], [60, 20]], 'closed': False}]
    twice = job(line, passes=2)
    assert twice['cutLength'] == 80 and twice['hpgl'].count('PD') == 1


def test_per_path_pressure_changes_and_is_restored():
    result = job([square(20, 20, 10, pressure=120), square(100, 100, 10)], pressure=80, speed=300, order='listed')
    lines = result['hpgl'].splitlines()
    assert lines[:4] == ['PA;', 'PU;', 'FS80;', 'VS300;']
    assert [l for l in lines if l.startswith('FS')] == ['FS80;', 'FS120;', 'FS80;']
    with pytest.raises(ValueError, match='whole job'):
        job([square(20, 20, 10, pressure=120)])
    # A boundary trace never carries force or speed.
    assert 'FS' not in job([square(20, 20, 10, pressure=120)], pressure=80, mode='frame')['hpgl']


def test_scale_correction_stretches_one_axis():
    plain, wide = job([square(100, 100, 50)], swapAxes=False), job([square(100, 100, 50)], swapAxes=False, scaleX=1.02)
    assert 'PU4000,4000;' in plain['hpgl'] and 'PU4080,4000;' in wide['hpgl']
    with pytest.raises(ValueError, match='Width scale'):
        job([square(100, 100, 50)], scaleX=1.5)


def test_duplicates_removed_only_when_asked_and_preflight_reports():
    twin = [square(20, 20, 30), square(20, 20, 30), square(100, 100, 0.4)]
    assert job(twin)['pathCount'] == 3 and job(twin)['checks'] == []
    result = job(twin, dedupe=True, preflight=True)
    assert result['pathCount'] == 2 and result['duplicates'] == 1
    text = ' '.join(c['text'] for c in result['checks'])
    assert '1 duplicate path removed' in text and 'smaller than 1 mm' in text
    bow = [{'points': [[20, 20], [60, 60], [60, 20], [20, 60]], 'closed': True}]
    assert any('crosses itself' in c['text'] for c in job(bow, preflight=True)['checks'])


def test_weed_boxes_refuse_to_cut_through_artwork():
    paths = [square(20, 20, 30), square(100, 100, 30)]
    result = job(paths, weedBoxes=[[17, 17, 53, 53], [97, 97, 133, 133]])
    assert result['pathCount'] == 4 and result['weedLines'] == 0
    with pytest.raises(ValueError, match='cut through artwork'):
        job(paths, weedBoxes=[[17, 17, 110, 110]])
    with pytest.raises(ValueError, match='more room'):
        job(paths, weedBoxes=[[1, 1, 53, 53]])


def test_resume_starts_at_a_path_boundary():
    first = job([square(20, 20, 10), square(60, 60, 10), square(120, 120, 10)], order='listed', pressure=75)
    rest = resume_job(first, 2)
    assert rest['pathCount'] == 1 and rest['resumedFrom'] == 2 and rest['hpgl'].startswith('PA;\nPU;\nFS75;')
    assert moves(rest['hpgl']) == moves(first['hpgl'])[2:]
    with pytest.raises(ValueError, match='from 1 to 3'):
        resume_job(first, 3)


def test_dash_bridges_tile_keepout_and_qr():
    dashed = ops.dash([{'points': [[0, 0], [100, 0]], 'closed': False}], 8, 2)
    assert len(dashed['paths']) == 10 and dashed['paths'][1]['points'][0][0] == pytest.approx(10)
    ring = [square(0, 0, 40), square(10, 10, 20)]
    tied = ops.bridges([ring], 2)
    assert tied['bridges'] == 1 and len(tied['paths']) == 1
    with pytest.raises(ValueError, match='no bridges'):
        ops.bridges([[square(0, 0, 40)]], 2)
    panels = ops.tile([[square(0, 0, 100)]], 60, 3000, 10)
    assert (panels['cols'], panels['rows']) == (2, 1)
    assert [(p['x'], p['width']) for p in panels['panels']] == [(0, 55), (45, 55)]
    with pytest.raises(ValueError, match='already fits'):
        ops.tile([[square(0, 0, 100)]], 200, 3000, 10)
    assert ops.keepout([[square(10, 10, 20)]], 3)['width'] == pytest.approx(26, abs=0.5)
    code = ops.qr('https://example.com', 42)
    assert code['modules'] == 25 and code['width'] == pytest.approx(42) and code['height'] == pytest.approx(42)


def overlap_free(parts):
    from shapely.geometry import Polygon
    shapes = [Polygon(p[0][0]['points']) for p in parts]
    return all(a.distance(b) >= 1.9 for i, a in enumerate(shapes) for b in shapes[i+1:])


def test_nest_tucks_shapes_together_and_respects_blocked_areas():
    ell = [[30, 30], [90, 30], [90, 50], [50, 50], [50, 90], [30, 90]]
    parts = [[[{'points': ell, 'closed': True}]], [[square(120, 120, 30)]], [[square(10, 150, 20)]]]
    result = nest.nest(parts, 200, 300, gap=3, rotate=True)
    xs = [q[0] for p in result['parts'] for q in p[0][0]['points']]
    ys = [q[1] for p in result['parts'] for q in p[0][0]['points']]
    assert max(xs) <= 195 and min(xs) >= 5 and max(ys) <= 295
    assert overlap_free(result['parts'])
    # The 30 mm square sits in the L's hollow, so the nest is shorter than stacking boxes would be.
    assert result['used'] <= 70
    blocked = nest.nest([[[square(10, 10, 30)]]], 200, 300, blocked=[square(100, 200, 100)])
    assert max(q[0] for q in blocked['parts'][0][0][0]['points']) <= 97
    with pytest.raises(ValueError, match='fits'):
        nest.nest([[[square(0, 0, 150)]], [[square(0, 0, 150)]]], 200, 200)


def test_svg_fills_become_color_layers():
    art = import_svg('<svg xmlns="http://www.w3.org/2000/svg"><rect width="10" height="10" fill="#ff0000"/><rect x="20" width="10" height="10" fill="blue"/></svg>')
    assert [l['color'] for l in art['layers']] == ['#ff0000', '#0000ff'] and art['layers'][1]['dx'] > 5
    assert 'layers' not in import_svg('<svg xmlns="http://www.w3.org/2000/svg"><rect width="10" height="10"/></svg>')


def test_library_packs_import_cleanly():
    import zipfile
    packs = sorted((Path(__file__).parent.parent/'library').glob('*.zip'))
    if not packs:
        pytest.skip('Library packs are not downloaded; run tools/fetch_library.py')
    for pack in packs:
        archive = zipfile.ZipFile(pack)
        names = [n for n in archive.namelist() if n.endswith('.svg')]
        assert json.loads(archive.read('pack.json'))['licence'] and any(n.startswith('LICENSE-') for n in archive.namelist())
        for name in names[::max(1, len(names)//12)]:
            art = import_svg(archive.read(name).decode('utf-8'))
            assert art['paths'] and art['width'] > 0, (pack.name, name)


def test_command_line_convert_writes_hpgl_and_a_report(tmp_path):
    source = tmp_path/'tag.svg'
    source.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="20mm" viewBox="0 0 40 20"><rect width="40" height="20"/></svg>')
    root = Path(__file__).parent.parent
    done = subprocess.run([sys.executable, str(root/'app.py'), '--convert', str(source), '--pressure', '75'], capture_output=True, text=True, cwd=root, env={**__import__('os').environ, 'LOCALAPPDATA': str(tmp_path)})
    assert done.returncode == 0, done.stderr
    report = json.loads((tmp_path/'tag.json').read_text())
    assert (report['width'], report['height'], report['paths']) == (40, 20, 1)
    assert (tmp_path/'tag.plt').read_text().startswith('PA;\nPU;\nFS75;')
