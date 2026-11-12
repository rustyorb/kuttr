"""Compose the README hero from the supplied wordmark, the app's own bundled fonts and a real screenshot.

Run after tools/capture_readme.py:  .venv\\Scripts\\python.exe tools/make_readme_art.py
"""
import io
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT/'docs'/'readme'
W, H = 2100, 900
BLACK, PANEL, RULE, GRAY, WHITE, ORANGE = '#111111', '#1a1a19', '#333330', '#9b9b93', '#f2ede2', '#ff5a00'


def svg(name, width):
    page = pymupdf.open(ROOT/'branding'/'kuttr'/name)[0]
    z = width/page.rect.width
    return Image.open(io.BytesIO(page.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=True).tobytes('png'))).convert('RGBA')


def inter(size, weight):
    f = ImageFont.truetype(str(ROOT/'web/fonts/inter.woff2'), size)
    f.set_variation_by_axes([weight])
    return f


def mono(size, weight=400):
    return ImageFont.truetype(str(ROOT/f'web/fonts/plex-mono-{weight}.woff2'), size)


im = Image.new('RGB', (W, H), BLACK)
d = ImageDraw.Draw(im)
for x in range(0, W, 50):
    d.line([(x, 0), (x, H)], fill=PANEL if x % 250 else '#222221')
for y in range(0, H, 50):
    d.line([(0, y), (W, y)], fill=PANEL if y % 250 else '#222221')

# the real workspace, right, bleeding off the edge
shot = Image.open(OUT/'workspace.png').convert('RGB')
shot = shot.resize((1380, round(1380*shot.height/shot.width)), Image.LANCZOS)
sx, sy = 1010, 150
d.rectangle([sx-1, sy-1, sx+shot.width, sy+shot.height], outline=ORANGE)
im.paste(shot, (sx, sy))
# fade the left of the screenshot into the ground so the type sits on clean black
fade = Image.new('L', (W, H), 0)
fd = ImageDraw.Draw(fade)
for i in range(420):
    fd.line([(sx-2+i, 0), (sx-2+i, H)], fill=round(255*(1-i/420)**1.6))
fd.rectangle([0, 0, sx-2, H], fill=0)
im.paste(Image.new('RGB', (W, H), BLACK), (0, 0), fade)
d = ImageDraw.Draw(im)

d.text((110, 96), 'VINYL & VECTOR STUDIO  /  GCC BENGAL BN-60', font=mono(24, 500), fill=GRAY)
mark = svg('wordmark-dark.svg', 820)
im.paste(mark, (104, 190), mark)
d.rectangle([110, 440, 110+820, 441], fill=ORANGE)
d.text((110, 486), 'Precision tools.', font=inter(76, 500), fill=WHITE)
d.text((110, 578), 'Maker attitude.', font=inter(76, 500), fill=WHITE)
d.text((110, 706), 'Import. Trace. Lay out. Preview. Cut.', font=inter(34, 400), fill=GRAY)
d.text((110, 786), 'LOCAL  ·  NO ACCOUNT  ·  NO DONGLE', font=mono(22), fill=ORANGE)
# origin mark, as on the sheet
d.line([(W-90, H-60), (W-40, H-60)], fill=ORANGE, width=3); d.line([(W-65, H-85), (W-65, H-35)], fill=ORANGE, width=3)
im.save(OUT/'hero.webp', quality=90, method=6)
print('hero', (OUT/'hero.webp').stat().st_size//1024, 'KB')
