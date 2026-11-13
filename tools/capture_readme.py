"""Record the README media from a real run of the app. Never calls the hardware send endpoint.

Run with a Python that has Playwright (the project venv does not):
    python tools/capture_readme.py
It starts its own server on port 8769 with a throwaway data folder, so the user's autosave is untouched,
drives the real UI, and writes screenshots plus screencast frames; the venv then builds the GIF.
"""
import base64, json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT/'docs'/'readme'; OUT.mkdir(parents=True, exist_ok=True)
VENV = ROOT/'.venv'/'Scripts'/'python.exe'
work = Path(tempfile.mkdtemp(prefix='kuttr-readme-'))
frames = work/'frames'; frames.mkdir()
URL = 'http://127.0.0.1:8769'

# a raster to trace: the kit's sticker, rendered by the venv's PyMuPDF
sticker = work/'kuttr-sticker.png'
subprocess.run([str(VENV), '-c', "import pymupdf,sys;p=pymupdf.open(sys.argv[1])[0];p.get_pixmap(matrix=pymupdf.Matrix(4,4),alpha=False).save(sys.argv[2])",
                str(ROOT/'branding/kuttr/sticker.svg'), str(sticker)], check=True)

server = subprocess.Popen([str(VENV), 'app.py', '--serve', '--port', '8769'], cwd=ROOT, env={**os.environ, 'LOCALAPPDATA': str(work)},
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(60):
        try:
            urllib.request.urlopen(URL, timeout=1); break
        except OSError:
            time.sleep(0.5)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 900}, device_scale_factor=1.5)
        page.route('**/api/send', lambda route: route.abort())
        errors = []; page.on('pageerror', lambda e: errors.append(str(e)))
        cdp = page.context.new_cdp_session(page); n = [0]

        def on_frame(ev):
            (frames/f'{n[0]:05d}.jpg').write_bytes(base64.b64decode(ev['data'])); n[0] += 1
            cdp.send('Page.screencastFrameAck', {'sessionId': ev['sessionId']})
        cdp.on('Page.screencastFrame', on_frame)

        def beat(s=0.9): page.wait_for_timeout(int(s*1000))
        def field(sel, value):
            page.locator(sel).fill(str(value)); page.locator(sel).press('Tab'); beat(0.5)
        def shot(name): page.screenshot(path=str(OUT/name))

        page.goto(URL)
        expect(page.locator('#objectCount')).to_have_text('1', timeout=30000)
        page.evaluate('document.fonts.ready')
        # an empty sheet to start from
        page.keyboard.press('Control+a'); page.keyboard.press('Delete'); beat(0.4)
        page.locator('#projectName').fill('shop window lettering'); page.locator('#projectName').press('Tab')
        cdp.send('Page.startScreencast', {'format': 'jpeg', 'quality': 80, 'maxWidth': 960, 'maxHeight': 600, 'everyNthFrame': 1})
        beat(1.2)
        # 1. a real vector file through the real file input
        page.locator('#fileInput').set_input_files(str(ROOT/'branding/kuttr/wordmark-white.svg'))
        expect(page.locator('#objectCount')).to_have_text('1', timeout=30000); beat()
        field('#objectWidth', 300); field('#objectX', 140); field('#objectY', 60); beat()
        # 2. lettering outlined from an installed font
        page.locator('#addText').click(); beat(0.6)
        page.locator('#textContent').fill('made to cut'); beat(0.6)
        page.locator('#createText').click()
        expect(page.locator('#dialog')).not_to_be_visible(timeout=30000)
        field('#objectWidth', 220); field('#objectX', 180); field('#objectY', 170); beat()
        # 3. a shape, repeated
        page.locator('#addShape').click(); beat(0.5)
        page.locator('[data-shape="star"]').click(); beat(0.5)
        page.locator('#createShape').click(); beat(0.5)
        field('#objectWidth', 30); field('#objectX', 40); field('#objectY', 240); beat(0.4)
        page.locator('#repeat').click(); beat(0.8)
        shot('copies.png')
        page.locator('#makeCopies').click(); beat()
        beat(0.6); shot('workspace.png')
        # 4. the cut preview
        page.locator('#preview').click()
        expect(page.locator('#dialog')).to_be_visible(); beat(2.5)
        shot('cut-preview.png'); beat(1.5)
        page.locator('#closeDialog').click(); beat(0.8)
        cdp.send('Page.stopScreencast')
        # stills outside the timelapse
        page.locator('#connection').click()
        expect(page.locator('#refreshDevices')).to_be_enabled(timeout=30000); beat(0.5)
        shot('connection.png')
        page.locator('#closeDialog').click()
        page.locator('#fileInput').set_input_files(str(sticker))
        expect(page.locator('#dialog')).to_be_visible(timeout=30000); beat(2.5)
        shot('trace.png')
        page.locator('#closeDialog').click()
        assert not errors, errors
        browser.close()
finally:
    server.terminate()

gif = r"""
import sys
from pathlib import Path
from PIL import Image
src, out = Path(sys.argv[1]), Path(sys.argv[2])
files = sorted(src.glob('*.jpg'))
step = max(1, len(files)//110)
imgs = [Image.open(f).convert('RGB').resize((840, 525), Image.LANCZOS) for f in files[::step]]
sheet = Image.new('RGB', (840, 525*min(len(imgs), 8)))
for i, im in enumerate(imgs[::max(1, len(imgs)//8)][:8]): sheet.paste(im, (0, 525*i))
pal = sheet.quantize(colors=96, dither=Image.Dither.NONE)
q = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in imgs]
q[0].save(out, save_all=True, append_images=q[1:], duration=[110]*(len(q)-1)+[2200], loop=0, optimize=True)
print(len(files), 'frames ->', len(q), 'in gif', out.stat().st_size//1024, 'KB')
"""
subprocess.run([str(VENV), '-c', gif, str(frames), str(OUT/'timelapse.gif')], check=True)
print('PASS: README media recorded from a real run. No hardware job submitted.', work)
