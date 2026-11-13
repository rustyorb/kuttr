"""End-to-end checks. Never calls the hardware send endpoint."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import json
import os

OUT=Path('test-results');OUT.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':1440,'height':940})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    # Keep test projects out of the user's actual autosave.
    page.route('**/api/project',lambda route:route.fulfill(status=200,content_type='application/json',body='null' if route.request.method=='GET' else '{"saved":true}'))
    page.route('**/api/send',lambda route:route.abort())
    page.goto(os.environ.get('KUTTR_TEST_URL','http://127.0.0.1:8766'))
    expect(page).to_have_title('kuttr')
    expect(page.locator('.brand img.wordmark')).to_have_attribute('alt','kuttr')
    expect(page.locator('#objectCount')).to_have_text('1',timeout=30000)
    expect(page.locator('#preview')).to_be_enabled()
    page.screenshot(path=str(OUT/'first-launch.png'))
    page.locator('#addText').click()
    page.locator('#textContent').fill('kuttr')
    page.locator('#createText').click()
    expect(page.locator('#dialog')).not_to_be_visible(timeout=30000)
    expect(page.locator('#objectCount')).to_have_text('2')
    page.locator('#objectWidth').fill('100')
    page.locator('#objectWidth').press('Tab')
    expect(page.locator('#objectWidth')).to_have_value('100')
    page.locator('#rotate').click()
    page.locator('#undo').click()
    expect(page.locator('#objectWidth')).to_have_value('100')
    page.locator('#addShape').click()
    page.locator('[data-shape="ellipse"]').click();page.locator('#createShape').click()
    expect(page.locator('#objectCount')).to_have_text('3')
    page.locator('#objectX').fill('50');page.locator('#objectX').press('Tab')
    page.locator('#objectY').fill('30');page.locator('#objectY').press('Tab')
    page.locator('#repeat').click()
    page.locator('#makeCopies').click()
    expect(page.locator('#objectCount')).to_have_text('4')
    page.locator('#delete').click()
    expect(page.locator('#objectCount')).to_have_text('2')
    page.locator('#material').select_option('htv')
    expect(page.locator('#mirrorJob')).to_be_checked()
    page.locator('#preview').click()
    expect(page.locator('#dialog')).to_be_visible()
    expect(page.locator('#sendCut')).to_be_disabled()
    expect(page.locator('.dialog-intro').first).to_contain_text('mirrored')
    page.screenshot(path=str(OUT/'cut-preview.png'))
    page.locator('#closeDialog').click()
    page.locator('#connection').click()
    expect(page.locator('#refreshDevices')).to_be_enabled(timeout=30000)
    page.screenshot(path=str(OUT/'connection.png'))
    page.locator('#closeDialog').click()
    page.locator('#material').select_option('adhesive')
    # Move a selected object out of bounds; the actual cut must become unavailable.
    page.locator('.object-row').first.click()
    page.locator('#objectX').fill('-10');page.locator('#objectX').press('Tab')
    expect(page.locator('#preview')).to_be_disabled()
    page.locator('#undo').click()
    expect(page.locator('#preview')).to_be_enabled()
    # Confirm SVG import and exact physical units through the real file input.
    svg=b'<svg xmlns="http://www.w3.org/2000/svg" width="25.4mm" height="25.4mm" viewBox="0 0 100 100"><circle cx="50" cy="50" r="50"/></svg>'
    page.locator('#fileInput').set_input_files({'name':'inch-circle.svg','mimeType':'image/svg+xml','buffer':svg})
    expect(page.locator('#objectWidth')).to_have_value('25.4',timeout=30000)
    # Save has the full editable geometry and opens again as a project.
    with page.expect_download() as dl:
        page.locator('#saveProject').click()
    assert dl.value.suggested_filename.endswith('.kuttr')
    dest=OUT/'browser-roundtrip.kuttr';dl.value.save_as(dest)
    data=json.loads(dest.read_text('utf-8'))
    assert data['format']=='kuttr'
    assert len(data['objects'])==3
    page.locator('#fileInput').set_input_files(str(dest))
    expect(page.locator('#objectCount')).to_have_text('3')
    # Older editable files must open and save under the new format.
    data['format']='bengal-cut'
    data['name']='Existing Bengal design'
    page.locator('#fileInput').set_input_files({'name':'legacy.bengal','mimeType':'application/json','buffer':json.dumps(data).encode()})
    expect(page.locator('#projectName')).to_have_value('Existing Bengal design')
    expect(page.locator('#objectCount')).to_have_text('3')
    with page.expect_download() as migrated:
        page.locator('#saveProject').click()
    converted=json.loads(Path(migrated.value.path()).read_text('utf-8'))
    assert converted['format']=='kuttr' and len(converted['objects'])==3
    # Existing paper projects must prepare blade-up jobs through both entry points.
    page.locator('#fileInput').set_input_files('test-jobs/letter-paper-check.kuttr')
    expect(page.locator('#preview')).to_have_text('Preview paper test')
    with page.expect_response('**/api/prepare') as paper_preview:
        page.locator('#preview').click()
    assert 'PD' not in paper_preview.value.json()['hpgl']
    expect(page.locator('#sendCut')).to_have_text('Trace boundary')
    expect(page.locator('#sendCut')).to_be_disabled()
    page.locator('#closeDialog').click()
    page.locator('#export').click()
    with page.expect_download() as paper_file:
        page.locator('#exportHpgl').click()
    assert 'PD' not in Path(paper_file.value.path()).read_text('ascii')
    page.locator('#closeDialog').click()
    page.locator('#material').select_option('pen')
    with page.expect_response('**/api/prepare') as pen_preview:
        page.locator('#preview').click()
    assert 'PD' in pen_preview.value.json()['hpgl']
    expect(page.get_by_label('Pen installed, paper loaded, origin set.')).not_to_be_checked()
    expect(page.locator('#sendCut')).to_have_text('Draw with pen')
    expect(page.locator('#sendCut')).to_be_disabled()
    page.locator('#closeDialog').click()
    page.set_viewport_size({'width':1100,'height':760})
    page.screenshot(path=str(OUT/'compact.png'))
    assert not errors, errors
    print('PASS: lettering, exact size, rotate/undo, shapes, copies, delete, HTV mirror, preview, no accidental send, device scan, out-of-bounds block, SVG import, project roundtrip, compact layout.')
    browser.close()
