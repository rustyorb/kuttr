"""Download the openly licensed SVG packs kuttr's library browses.

Run with the system Python:  python -I tools/fetch_library.py [pack ...]

Each pack is fetched from its publisher's own release (the npm registry, or the
project's GitHub archive), filtered to filled single-colour artwork (a blade
cuts outlines, so stroke-only icon sets are left out), and repacked as
library/<pack>.zip with the publisher's licence file inside. Nothing is
extracted to disk and nothing downloaded is executed. The zips are build
inputs, not source: they are gitignored and this script reproduces them.
"""
import io
import json
import re
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT/'library'
AGENT = {'User-Agent': 'kuttr-library-fetch'}

# id: (title, licence, credit, source kind, source, member pattern -> name)
PACKS = {
    'game-icons': ('Game-icons.net', 'CC BY 3.0', 'Lorc, Delapouite and contributors, game-icons.net',
                   'zip', 'https://codeload.github.com/game-icons/icons/zip/refs/heads/master', r'^[^/]+/([a-z0-9-]+)/([a-z0-9-]+)\.svg$'),
    'material-design': ('Material Design Icons', 'Apache-2.0', 'Pictogrammers and contributors',
                        'npm', '@mdi/svg', r'^package/svg/([a-z0-9-]+)\.svg$'),
    'font-awesome': ('Font Awesome Free (solid)', 'CC BY 4.0', 'Fonticons, Inc., fontawesome.com',
                     'npm', '@fortawesome/fontawesome-free', r'^package/svgs/solid/([a-z0-9-]+)\.svg$'),
    'bootstrap': ('Bootstrap Icons', 'MIT', 'The Bootstrap Authors',
                  'npm', 'bootstrap-icons', r'^package/icons/([a-z0-9-]+)\.svg$'),
    'phosphor': ('Phosphor Icons (fill)', 'MIT', 'Phosphor Icons',
                 'npm', '@phosphor-icons/core', r'^package/assets/fill/([a-z0-9-]+)-fill\.svg$'),
    'tabler': ('Tabler Icons (filled)', 'MIT', 'Paweł Kuna and contributors',
               'npm', '@tabler/icons', r'^package/icons/filled/([a-z0-9-]+)\.svg$'),
    'maki': ('Maki map symbols', 'CC0-1.0', 'Mapbox',
             'npm', '@mapbox/maki', r'^package/icons/([a-z0-9-]+)\.svg$'),
}
LICENCE_FILES = re.compile(r'(^|/)(licen[sc]e[^/]*|copying[^/]*)$', re.I)
UNSAFE = re.compile(rb'<script|<!DOCTYPE|<!ENTITY|<foreignObject|\son[a-z]+\s*=|href\s*=\s*["\'](?!#)', re.I)


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120) as response:
        return response.read()


def members(kind, source):
    """Yield (path, bytes) for every regular file in the publisher's archive, read in memory."""
    if kind == 'npm':
        meta = json.loads(get(f'https://registry.npmjs.org/{source.replace("/", "%2F")}/latest'))
        version, url = meta['version'], meta['dist']['tarball']
        if not url.startswith('https://registry.npmjs.org/'):
            raise SystemExit(f'Unexpected tarball host for {source}: {url}')
        archive = tarfile.open(fileobj=io.BytesIO(get(url)), mode='r:gz')
        yield version, None
        for item in archive:
            if item.isfile() and item.size < 400_000:
                yield item.name, archive.extractfile(item).read()
    else:
        archive = zipfile.ZipFile(io.BytesIO(get(source)))
        yield 'master', None
        for item in archive.infolist():
            if not item.is_dir() and item.file_size < 400_000:
                yield item.filename, archive.read(item)


def clean(pack, data):
    if UNSAFE.search(data):
        return None
    if pack == 'game-icons':
        # Each file is a black square with the drawing in white on top. Drop the
        # square and let the drawing take the default fill, so it imports as the shape itself.
        data = re.sub(rb'<path d="M0 0h512v512H0z"[^>]*/>', b'', data).replace(b' fill="#fff"', b'')
    if pack == 'tabler':
        data = re.sub(rb'<path stroke="none" d="M0 0h24v24H0z" fill="none"\s*/>', b'', data)
    return data


def build(pack):
    title, licence, credit, kind, source, pattern = PACKS[pack]
    pattern, files, notes, version = re.compile(pattern), {}, {}, ''
    for name, data in members(kind, source):
        if data is None:
            version = name
            continue
        match = pattern.match(name)
        if match:
            groups = match.groups()
            key = groups[-1] if groups[-1] not in files else f'{groups[-1]}-{groups[0]}'
            data = clean(pack, data)
            if data and key not in files:
                files[key] = data
        elif LICENCE_FILES.search(name) and name.count('/') <= 1:
            notes[name.split('/')[-1]] = data
    if len(files) < 50:
        raise SystemExit(f'{pack}: only {len(files)} files matched; the publisher changed its layout.')
    OUT.mkdir(exist_ok=True)
    target = OUT/f'{pack}.zip'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as out:
        out.writestr('pack.json', json.dumps({'id': pack, 'title': title, 'licence': licence, 'credit': credit, 'source': source, 'version': version, 'count': len(files)}, ensure_ascii=False))
        for name, data in notes.items():
            out.writestr('LICENSE-'+name, data)
        for key in sorted(files):
            out.writestr(key+'.svg', files[key])
    print(f'{pack}: {len(files)} files, {target.stat().st_size//1024} KB, version {version}, licence files: {sorted(notes) or "none found"}', flush=True)


if __name__ == '__main__':
    for pack in sys.argv[1:] or PACKS:
        try:
            build(pack)
        except Exception as error:  # one publisher being down must not stop the others
            print(f'{pack}: FAILED: {error}', flush=True)
