"""Single-line lettering for the pen: Hershey stroke fonts -> open mm polylines.

An outline font describes the edge of each letter, so a pen draws hollow
letters. A stroke font describes the centre line the pen follows, so each
letter is drawn once. The Hershey fonts (1967, U.S. National Bureau of
Standards; licence and acknowledgements in linefonts/LICENSE-Hershey.txt) are
stored in James Hurt's .jhf format, one glyph per printable ASCII character:

    NNNNN CCC LR xy xy " R" xy ...

five characters of glyph number, three of vertex count (the left/right pair
included), then pairs of characters, each coordinate being ord(c) - ord('R').
The first pair is the glyph's left and right edge; " R" lifts the pen. y grows
downwards, like the editor. Pure: reads its own data files, touches nothing else.
"""
import math
from pathlib import Path

from .geometry import normalize

FOLDER = Path(__file__).parent/'linefonts'
FACES = (  # file, the name shown in the font list
    ('futural', 'Single line · Sans'),
    ('futuram', 'Single line · Sans bold'),
    ('timesr', 'Single line · Times'),
    ('timesi', 'Single line · Times italic'),
    ('timesrb', 'Single line · Times bold'),
    ('scripts', 'Single line · Script'),
    ('scriptc', 'Single line · Script bold'),
    ('cursive', 'Single line · Cursive'),
    ('gothiceng', 'Single line · Gothic English'),
    ('gothicger', 'Single line · Gothic German'),
    ('gothicita', 'Single line · Gothic Italian'),
)
PREFIX = 'line:'
LINE_GAP = 32  # font units from one baseline to the next (the fonts are about 32 units tall)
_CACHE = {}


def catalog():
    """Font-list entries for the faces that are present."""
    return [{'id': PREFIX+key, 'name': name, 'line': True} for key, name in FACES if (FOLDER/f'{key}.jhf').exists()]


def parse(data):
    """.jhf text -> list of (left, right, strokes) in file order."""
    text = data.replace('\r', '').replace('\n', '')
    glyphs, i = [], 0
    while i+8 <= len(text):
        count = int(text[i+5:i+8])
        body = text[i+8:i+8+count*2]
        if len(body) != count*2:
            raise ValueError('A single-line font file is damaged.')
        pairs = [body[k:k+2] for k in range(0, len(body), 2)]
        left, right = ord(pairs[0][0])-82, ord(pairs[0][1])-82
        strokes, current = [], []
        for pair in pairs[1:]:
            if pair == ' R':
                if len(current) >= 2:
                    strokes.append(current)
                current = []
            else:
                current.append((ord(pair[0])-82, ord(pair[1])-82))
        if len(current) >= 2:
            strokes.append(current)
        glyphs.append((left, right, strokes))
        i += 8+count*2
    return glyphs


def face(key):
    if key not in _CACHE:
        if key not in dict(FACES):
            raise ValueError('Choose an installed font.')
        glyphs = parse((FOLDER/f'{key}.jhf').read_text(encoding='ascii'))
        if len(glyphs) < 95:
            raise ValueError('A single-line font file is incomplete.')
        _CACHE[key] = {chr(32+n): glyph for n, glyph in enumerate(glyphs[:95])}
    return _CACHE[key]


def line_text(text, font_id, height=30, spacing=0):
    """Same contract as geometry.text_artwork: ink height = `height` mm, every path open."""
    if not isinstance(text, str) or not text.strip() or len(text) > 300:
        raise ValueError('Enter between 1 and 300 characters.')
    if not math.isfinite(height) or not 1 <= height <= 600:
        raise ValueError('Letter height must be between 1 and 600 mm.')
    glyphs = face(str(font_id)[len(PREFIX):])
    missing = sorted(set(c for c in text if c != '\n' and c not in glyphs))
    if missing:
        raise ValueError('Single-line fonts have plain English letters, digits and punctuation only. Missing: ' + ' '.join(missing))
    # Spacing arrives in mm. The result is scaled so its ink is `height` tall,
    # so measure that ink in font units first and convert the gap with it.
    ys = [py for c in text if c != '\n' for stroke in glyphs[c][2] for _, py in stroke]
    lines = text.strip('\n').count('\n')
    ink = (max(ys)-min(ys)+lines*LINE_GAP) if ys else 1
    gap = spacing*max(ink, 1)/height
    paths, x, y = [], 0.0, 0.0
    for character in text:
        if character == '\n':
            x, y = 0.0, y+LINE_GAP
            continue
        left, right, strokes = glyphs[character]
        for stroke in strokes:
            paths.append({'points': [[x+px-left, y+py] for px, py in stroke], 'closed': False})
        x += right-left+gap
    if not paths:
        raise ValueError('Enter some letters to draw, not only spaces.')
    result = normalize(paths)
    factor = height/max(result['height'], 1e-6)
    result = normalize([{'points': [[px*factor, py*factor] for px, py in p['points']], 'closed': False} for p in result['paths']])
    for path in result['paths']:
        path['closed'] = False  # a looped letter (O) is still one pen line, never a shape to fill
    result['warnings'] = []
    return result
