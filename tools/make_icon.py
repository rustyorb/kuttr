"""Build assets/kuttr.ico from the supplied kuttr app-icon artwork (branding/kuttr, exported from Figma).

The kit ships purpose-drawn 16, 24 and 32 px icons with the diagonal cut kept open; those sizes use
them, larger sizes use the primary cream icon. Nothing is redrawn here.
"""
import io
from pathlib import Path

import pymupdf
from PIL import Image

src = Path('branding/kuttr')
out = Path('assets'); out.mkdir(exist_ok=True)


def render(name, size):
    page = pymupdf.open(src/name)[0]
    pix = page.get_pixmap(matrix=pymupdf.Matrix(size/page.rect.width, size/page.rect.height), alpha=True)
    return Image.open(io.BytesIO(pix.tobytes('png'))).convert('RGBA').resize((size, size), Image.LANCZOS)


small = {16: 'icon-16.svg', 24: 'icon-24.svg', 32: 'icon-32.svg'}
sizes = [16, 24, 32, 48, 64, 128, 256]
images = [render(small.get(s, 'icon-cream.svg'), s) for s in sizes]
images[-1].save(out/'kuttr.ico', sizes=[(s, s) for s in sizes], append_images=images[:-1])
