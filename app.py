"""kuttr desktop entry point. Use --serve for browser development."""
from __future__ import annotations
import argparse
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
import secrets
import sys
import threading
import time
from urllib.parse import unquote, urlparse

from bengal.geometry import import_svg, font_catalog, text_artwork, trace_image, validate_paths, weld
from bengal.formats import import_vector
from bengal.cutting import prepare_job, resume_job
from bengal import nest as nesting, ops, strokefont
from bengal.devices import discover, repair_queue, send_raw

ROOT = Path(__file__).resolve().parent
DATA_ROOT = Path(os.environ.get('LOCALAPPDATA', str(ROOT)))
DATA = DATA_ROOT/'kuttr'
LEGACY_DATA = (DATA_ROOT/'PEELRIOT', DATA_ROOT/'BengalCut')
DATA.mkdir(parents=True, exist_ok=True)
logging.basicConfig(filename=DATA/'kuttr.log', level=logging.INFO, format='%(asctime)s %(message)s')
TOKEN = secrets.token_urlsafe(32)
mimetypes.add_type('font/woff2', '.woff2')
JOBS = {}
JOBS_LOCK = threading.Lock()
SEND_LOCK = threading.Lock()
FONTS = None
MATERIALS = ('adhesive', 'removable', 'htv', 'reflective', 'laminate', 'cardstock', 'stencil', 'paper', 'pen')
LIBRARY = ROOT/'library'
LIBRARY_CACHE = {}
ARTWORK = ('.svg', '.pdf', '.ai', '.dxf', '.plt', '.hpgl', '.eps', '.png', '.jpg', '.jpeg', '.webp')
DEFAULT_SETTINGS = {'presets': {}, 'costs': {}, 'scale': {'x': 1, 'y': 1}, 'bladeReset': '', 'watch': '', 'remnants': []}


def read_settings():
    file = DATA/'settings.json'
    try:
        return clean_settings(json.loads(file.read_text('utf-8'))) if file.exists() else json.loads(json.dumps(DEFAULT_SETTINGS))
    except (ValueError, KeyError, TypeError, OSError):
        return json.loads(json.dumps(DEFAULT_SETTINGS))


def ranged(value, low, high, message):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(message)
    return value


def clean_settings(data):
    presets = {}
    for material, values in dict(data.get('presets') or {}).items():
        if material not in MATERIALS or not isinstance(values, dict):
            raise ValueError('Unknown material.')
        entry = {}
        for key, low, high in (('pressure', 10, 400), ('speed', 10, 420)):
            value = values.get(key)
            entry[key] = None if value is None else round(ranged(value, low, high, 'A saved material setting is out of range.'))
        if values.get('passes') is not None:
            entry['passes'] = round(ranged(values['passes'], 1, 5, 'A saved material setting is out of range.'))
        if values.get('overcut') is not None:
            entry['overcut'] = ranged(values['overcut'], 0, 3, 'A saved material setting is out of range.')
        presets[material] = entry
    costs = {}
    for material, value in dict(data.get('costs') or {}).items():
        if material not in MATERIALS:
            raise ValueError('Unknown material.')
        costs[material] = ranged(value, 0, 10000, 'A price per metre must be between 0 and 10000.')
    scale = dict(data.get('scale') or {})
    scale = {axis: ranged(scale.get(axis, 1), 0.9, 1.1, 'A size correction must stay within 10 percent.') for axis in ('x', 'y')}
    remnants = []
    for item in list(data.get('remnants') or [])[:30]:
        remnants.append({'name': str(item.get('name', 'Remnant'))[:60], 'width': ranged(item.get('width'), 10, 600, 'Invalid remnant.'),
                         'height': ranged(item.get('height'), 10, 3000, 'Invalid remnant.'), 'paths': validate_paths(item.get('paths') or [])})
    return {'presets': presets, 'costs': costs, 'scale': scale, 'bladeReset': str(data.get('bladeReset') or '')[:20],
            'watch': str(data.get('watch') or '')[:300], 'remnants': remnants}


def remember(result):
    """Keep a prepared job in memory until it is sent once, or expires."""
    job_id = secrets.token_urlsafe(16)
    with JOBS_LOCK:
        for key in list(JOBS):
            if time.time()-JOBS[key]['created'] > 1800:
                del JOBS[key]
        if len(JOBS) > 100:
            del JOBS[next(iter(JOBS))]
        JOBS[job_id] = {'created': time.time(), 'result': result, 'sent': False}
    return job_id


def log_job(result, name, printer, material='', project=None):
    # A record of what was handed to the queue: one summary line for the history
    # list and the whole job (paths, HP-GL, the design) for opening or sending
    # again. Never raises: a logging problem must not make a delivered job look
    # like a failed one and invite a second cut.
    try:
        job_id = time.strftime('%Y%m%d-%H%M%S-')+secrets.token_hex(3)
        price = read_settings()['costs'].get(material)
        vinyl = result.get('vinyl', 0)
        entry = {'id': job_id, 'time': time.strftime('%Y-%m-%d %H:%M'), 'name': name, 'mode': result['mode'], 'width': result['width'], 'height': result['height'],
                 'paths': result['pathCount'], 'cutLength': result['cutLength'], 'pressure': result['pressure'], 'speed': result['speed'], 'printer': printer,
                 'material': material if material in MATERIALS else '', 'vinyl': vinyl, 'cost': round(price*vinyl/1000, 2) if price else None,
                 'resumedFrom': result.get('resumedFrom')}
        folder = DATA/'jobs'
        folder.mkdir(exist_ok=True)
        (folder/(job_id+'.json')).write_text(json.dumps({**entry, 'result': result, 'project': project if isinstance(project, dict) else None}), 'utf-8')
        for old in sorted(folder.glob('*.json'))[:-200]:
            old.unlink()
        with open(DATA/'history.jsonl', 'a', encoding='utf-8') as file:
            file.write(json.dumps(entry)+'\n')
    except Exception:
        logging.exception('Job history was not written')


def read_history():
    file = DATA/'history.jsonl'
    if not file.exists():
        return []
    rows = []
    for line in file.read_text('utf-8').splitlines()[-300:]:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        row['stored'] = bool(row.get('id')) and (DATA/'jobs'/(str(row['id'])+'.json')).exists()
        rows.append(row)
    return rows[::-1]


def read_job(job_id):
    if not isinstance(job_id, str) or not re.fullmatch(r'[0-9a-f-]{10,40}', job_id):
        raise ValueError('That job is not in the history.')
    file = DATA/'jobs'/(job_id+'.json')
    if not file.exists():
        raise ValueError('That job is no longer stored. Open the project and prepare it again.')
    return json.loads(file.read_text('utf-8'))


def library_packs():
    if 'packs' not in LIBRARY_CACHE:
        packs = {}
        for file in sorted(LIBRARY.glob('*.zip')) if LIBRARY.is_dir() else []:
            try:
                archive = zipfile.ZipFile(file)
                info = json.loads(archive.read('pack.json'))
                packs[str(info['id'])] = (archive, info, {n[:-4] for n in archive.namelist() if n.endswith('.svg')})
            except Exception:
                logging.exception('Library pack could not be read: %s', file.name)
        LIBRARY_CACHE['packs'] = packs
    return LIBRARY_CACHE['packs']


def my_library():
    """The owner's own shelf: loose SVG files in %LOCALAPPDATA%\\kuttr\\library. Files copied
    there by hand count too, as long as the name is plain enough to put in a link."""
    folder = DATA/'library'
    folder.mkdir(exist_ok=True)
    return folder, sorted(f.stem for f in folder.glob('*.svg') if re.fullmatch(r"[\w .,()&'+-]{1,80}", f.stem))


def library_index():
    packs = library_packs()
    _, mine = my_library()
    own = {'id': 'mine', 'title': 'My artwork', 'licence': 'your own files', 'credit': 'you', 'source': str(DATA/'library'), 'count': len(mine)}
    return {'packs': [own]+[info for _, info, _ in packs.values()], 'items': {'mine': mine, **{key: sorted(names) for key, (_, _, names) in packs.items()}}}


def svg_text(art):
    """Cut paths -> a small SVG at true size in millimetres."""
    def d(paths):
        return ' '.join('M'+'L'.join(f'{x:.3f},{y:.3f}' for x, y in p['points'])+('Z' if p['closed'] else '') for p in paths)
    closed, open_ = [p for p in art['paths'] if p['closed']], [p for p in art['paths'] if not p['closed']]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{art["width"]:.3f}mm" height="{art["height"]:.3f}mm" viewBox="0 0 {art["width"]:.3f} {art["height"]:.3f}">'
            + (f'<path d="{d(closed)}" fill="#000" fill-rule="evenodd"/>' if closed else '')
            + (f'<path d="{d(open_)}" fill="none" stroke="#000" stroke-width="0.3"/>' if open_ else '') + '</svg>')


def shelve(name, text):
    folder, taken = my_library()
    stem = re.sub(r"[^\w .,()&'+-]", ' ', Path(str(name)).stem).strip()[:70] or 'Artwork'
    final, n = stem, 2
    while final.lower() in {t.lower() for t in taken}:
        final, n = f'{stem} {n}', n+1
    (folder/(final+'.svg')).write_text(text, 'utf-8')
    return {'name': final}


def add_to_library(name, encoded):
    """Any vector file kuttr can open goes on the shelf. An SVG is kept as it is
    once the importer accepts it; other formats are stored as the cut paths they
    import to, so what is on the shelf is exactly what lands on the sheet."""
    name = str(name)
    kind = name.lower().rsplit('.', 1)[-1]
    if kind == 'svg':
        text = base64.b64decode(encoded).decode('utf-8-sig')
        import_svg(text)
        return shelve(name, text)
    if kind in ('eps', 'ps'):
        return shelve(name, svg_text(import_vector('converted.pdf', eps_to_pdf(encoded))))
    if kind in ('pdf', 'ai', 'dxf', 'plt', 'hpgl', 'hgl'):
        return shelve(name, svg_text(import_vector(name, encoded)))
    raise ValueError('The library takes SVG, PDF, AI, EPS, DXF and PLT files. Trace a picture onto the sheet first, then save the selection.')


def remove_from_library(name):
    folder, mine = my_library()
    if name not in mine:
        raise ValueError('That piece is not on your shelf.')
    (folder/(name+'.svg')).unlink()
    return {'removed': name}


def library_file(path):
    parts = unquote(path).split('/')
    packs = library_packs()
    if len(parts) == 4 and parts[2] == 'mine' and parts[3].endswith('.svg'):
        folder, mine = my_library()
        if parts[3][:-4] not in mine:
            raise ValueError('That artwork is not in the library.')
        return (folder/parts[3]).read_bytes()
    if len(parts) != 4 or parts[2] not in packs or not parts[3].endswith('.svg') or parts[3][:-4] not in packs[parts[2]][2]:
        raise ValueError('That artwork is not in the library.')
    with JOBS_LOCK:  # ZipFile objects are not safe to read from several threads at once
        return packs[parts[2]][0].read(parts[3])


def take_from_inbox():
    """Hand the app the oldest artwork file waiting in the watch folder, then
    move it into an 'imported' folder beside it so it is taken only once."""
    folder = read_settings()['watch']
    if not folder or not Path(folder).is_dir():
        return {'file': None}
    waiting = sorted((f for f in Path(folder).iterdir() if f.is_file() and f.suffix.lower() in ARTWORK and time.time()-f.stat().st_mtime > 1.5 and f.stat().st_size <= 16_000_000), key=lambda f: f.stat().st_mtime)
    if not waiting:
        return {'file': None}
    file = waiting[0]
    data = base64.b64encode(file.read_bytes()).decode()
    done = Path(folder)/'imported'
    done.mkdir(exist_ok=True)
    target = done/file.name
    if target.exists():
        target = done/f'{file.stem}-{time.strftime("%H%M%S")}{file.suffix}'
    file.replace(target)
    return {'file': {'name': file.name, 'data': data}}


def eps_to_pdf(encoded):
    """EPS is PostScript: reading it needs Ghostscript. Used only when the user has it installed."""
    tool = shutil.which('gswin64c') or shutil.which('gswin32c') or shutil.which('gs')
    if not tool:
        found = sorted(Path(os.environ.get('ProgramFiles', 'C:/Program Files')).glob('gs/*/bin/gswin64c.exe'))
        tool = str(found[-1]) if found else None
    if not tool:
        raise ValueError('EPS files need Ghostscript, which is not installed on this computer. Save the artwork as PDF or SVG instead, or install Ghostscript and try again.')
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder)/'in.eps', Path(folder)/'out.pdf'
        source.write_bytes(base64.b64decode(encoded))
        done = subprocess.run([tool, '-dSAFER', '-dBATCH', '-dNOPAUSE', '-dQUIET', '-dEPSCrop', '-sDEVICE=pdfwrite', f'-sOutputFile={target}', str(source)],
                              capture_output=True, timeout=60, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if done.returncode or not target.exists():
            raise ValueError('Ghostscript could not read this EPS file.')
        return base64.b64encode(target.read_bytes()).decode()


def convert(args):
    """kuttr --convert art.svg --output art.plt : artwork in, HP-GL and a preflight report out. Sends nothing."""
    source = Path(args.convert)
    if source.suffix.lower() == '.svg':
        art = import_svg(source.read_text('utf-8'))
    else:
        art = import_vector(source.name, base64.b64encode(source.read_bytes()).decode())
    height = args.height or min(3000, max(10, art['height']+10))
    x, y = args.width-5-art['width'], height-5-art['height']
    paths = [{'closed': p['closed'], 'points': [[px+x, py+y] for px, py in p['points']]} for p in art['paths']]
    job = prepare_job({'paths': paths, 'width': args.width, 'height': height, 'pressure': args.pressure, 'speed': args.speed, 'order': 'travel', 'dedupe': True, 'preflight': True})
    target = Path(args.output) if args.output else source.with_suffix('.plt')
    target.write_text(job['hpgl'], 'ascii')
    report = {'output': str(target), 'width': job['width'], 'height': job['height'], 'paths': job['pathCount'], 'cutLength': job['cutLength'],
              'travelLength': job['travelLength'], 'vinyl': job['vinyl'], 'bytes': job['bytes'], 'checks': job['checks'], 'warnings': art.get('warnings', [])}
    target.with_suffix('.json').write_text(json.dumps(report, indent=2), 'utf-8')
    print(json.dumps(report, indent=2))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        logging.info(fmt, *args)

    def respond(self, content, status=200, kind='application/json; charset=utf-8'):
        payload = json.dumps(content, allow_nan=False).encode('utf-8') if kind.startswith('application/json') else content
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def valid_host(self):
        return self.headers.get('Host') == f'127.0.0.1:{self.server.server_port}'

    def do_GET(self):
        global FONTS
        if not self.valid_host():
            return self.respond({'error': 'Local access only.'}, 403)
        path = urlparse(self.path).path
        try:
            if path == '/api/bootstrap':
                return self.respond({'token': TOKEN, 'version': '0.4.0', 'name': 'kuttr'})
            if path.startswith('/api/') and self.headers.get('X-Kuttr-Token') != TOKEN:
                return self.respond({'error': 'Reload the app to reconnect.'}, 403)
            if path == '/api/devices':
                return self.respond(discover())
            if path == '/api/fonts':
                if FONTS is None:
                    FONTS = font_catalog()
                return self.respond(strokefont.catalog()+[{'id':f['id'], 'name':f['name']} for f in FONTS])
            if path == '/api/settings':
                return self.respond(read_settings())
            if path == '/api/history':
                return self.respond(read_history())
            if path == '/api/library':
                return self.respond(library_index())
            if path.startswith('/library/'):
                return self.respond(library_file(path), kind='image/svg+xml')
            if path == '/api/project':
                file = next((d/'autosave.json' for d in (DATA, *LEGACY_DATA) if (d/'autosave.json').exists()), DATA/'autosave.json')
                return self.respond(json.loads(file.read_text('utf-8')) if file.exists() else None)
            if path == '/manual':
                file = ROOT/'Manual_bengal_en.pdf'
            else:
                relative = 'index.html' if path == '/' else path.lstrip('/')
                file = (ROOT/'web'/relative).resolve()
                if not file.is_relative_to((ROOT/'web').resolve()):
                    return self.respond({'error': 'Not found.'}, 404)
            if not file.is_file():
                return self.respond({'error': 'Not found.'}, 404)
            return self.respond(file.read_bytes(), kind=mimetypes.guess_type(str(file))[0] or 'application/octet-stream')
        except Exception as exc:
            logging.exception('Read failed')
            return self.respond({'error': str(exc)}, 500)

    def do_POST(self):
        if not self.valid_host() or self.headers.get('X-Kuttr-Token') != TOKEN:
            return self.respond({'error': 'Reload the app to reconnect.'}, 403)
        origin = self.headers.get('Origin')
        if origin and origin != f'http://127.0.0.1:{self.server.server_port}':
            return self.respond({'error': 'Requests must come from this app.'}, 403)
        if not self.headers.get('Content-Type', '').startswith('application/json'):
            return self.respond({'error': 'Expected JSON.'}, 415)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 24_000_000:
                return self.respond({'error': 'File exceeds the size limit.'}, 413)
            data = json.loads(self.rfile.read(size))
            path = urlparse(self.path).path
            if path == '/api/import/svg':
                return self.respond(import_svg(data['svg']))
            if path == '/api/import/vector':
                name = str(data.get('name', ''))
                if name.lower().endswith(('.eps', '.ps')):
                    return self.respond(import_vector('converted.pdf', eps_to_pdf(data['data'])))
                return self.respond(import_vector(name, data['data']))
            if path == '/api/text':
                global FONTS
                if FONTS is None:
                    FONTS = font_catalog()
                if str(data['font']).startswith(strokefont.PREFIX):
                    result = strokefont.line_text(data['text'], data['font'], float(data.get('height',30)), float(data.get('spacing',0)))
                else:
                    font = next((f for f in FONTS if f['id'] == str(data['font'])), None)
                    if font is None:
                        raise ValueError('Choose an installed font.')
                    result = text_artwork(data['text'], font['path'], float(data.get('height',30)), float(data.get('spacing',0)))
                if data.get('bend'):
                    result = {**ops.bend(result['paths'], data['bend']), 'warnings': []}
                return self.respond(result)
            if path == '/api/trace':
                threshold = data.get('threshold', 128)
                threshold = None if threshold in (None, '', 'auto') else int(threshold)
                return self.respond(trace_image(data['image'], threshold, bool(data.get('invert', False)), float(data.get('width', 100)), float(data.get('detail', 0.25)),
                                                str(data.get('source', 'auto')), float(data.get('smooth', 1)), float(data.get('speck', 1)), int(data.get('colors', 1)), bool(data.get('skipBackground', True))))
            if path == '/api/weld':
                return self.respond(weld(data['groups']))
            if path == '/api/boolean':
                return self.respond(ops.boolean(data['groups'], data.get('op')))
            if path == '/api/offset':
                return self.respond(ops.offset(data['groups'], data.get('distance'), str(data.get('join', 'round'))))
            if path == '/api/split':
                return self.respond(ops.split(data['paths']))
            if path == '/api/simplify':
                return self.respond(ops.simplify(data['paths'], data.get('tolerance')))
            if path == '/api/hatch':
                return self.respond(ops.hatch(data['groups'], data.get('spacing'), data.get('angle', 45)))
            if path == '/api/dash':
                return self.respond(ops.dash(data['paths'], data.get('cut'), data.get('gap')))
            if path == '/api/bridges':
                return self.respond(ops.bridges(data['groups'], data.get('width')))
            if path == '/api/tile':
                return self.respond(ops.tile(data['groups'], data.get('panelWidth'), data.get('panelHeight'), data.get('overlap', 10)))
            if path == '/api/keepout':
                return self.respond(ops.keepout(data['groups'], data.get('gap', 3)))
            if path == '/api/qr':
                return self.respond(ops.qr(data.get('text', ''), data.get('size', 40)))
            if path == '/api/nest':
                return self.respond(nesting.nest(data['parts'], float(data['width']), float(data['height']), data.get('gap', 3), 5, bool(data.get('rotate', True)),
                                                 'left' if data.get('corner') == 'left' else 'right', data.get('blocked') or ()))
            if path == '/api/library/add':
                return self.respond(add_to_library(data.get('name', ''), data['data']))
            if path == '/api/library/save':
                from bengal.geometry import normalize
                return self.respond(shelve(str(data.get('name') or 'Artwork')+'.svg', svg_text(normalize(validate_paths(data['paths'])))))
            if path == '/api/library/remove':
                return self.respond(remove_from_library(data.get('name')))
            if path == '/api/library/open':
                os.startfile(my_library()[0])
                return self.respond({'opened': True})
            if path == '/api/job':
                return self.respond(read_job(data.get('id')))
            if path == '/api/resend':
                record = read_job(data.get('id'))
                result = resume_job(record['result'], data.get('start', 0))
                return self.respond({**result, 'id': remember(result), 'name': record.get('name', '')})
            if path == '/api/inbox':
                return self.respond(take_from_inbox())
            if path == '/api/settings':
                settings = clean_settings({**read_settings(), **data})
                temporary = DATA/(secrets.token_hex(8)+'.tmp')
                temporary.write_text(json.dumps(settings), 'utf-8')
                os.replace(temporary, DATA/'settings.json')
                return self.respond(settings)
            if path == '/api/prepare':
                result = prepare_job(data)
                return self.respond({**result, 'id': remember(result)})
            if path == '/api/send':
                if data.get('confirmed') is not True:
                    raise ValueError('Confirm that the material and cutter are ready.')
                if not SEND_LOCK.acquire(blocking=False):
                    raise ValueError('Another job is being sent. Wait for it to finish.')
                try:
                    with JOBS_LOCK:
                        job = JOBS.get(data.get('id'))
                        if not job or time.time()-job['created'] > 1800:
                            raise ValueError('Preview this job again before sending.')
                        if job['sent']:
                            raise ValueError('This job was already submitted. Prepare it again for another copy.')
                        # Reserve once. On a partial failure never automatically retry a cut.
                        job['sent'] = True
                    result = send_raw(data['printer'], job['result']['hpgl'].encode('ascii'), 'kuttr — '+job['result']['mode'])
                    log_job(job['result'], str(data.get('name', ''))[:100], str(data['printer']), str(data.get('material', ''))[:20], data.get('project'))
                    return self.respond(result)
                finally:
                    SEND_LOCK.release()
            if path == '/api/repair':
                # Moves the queue to the port Windows maps to the cutter now. Never sends.
                if not SEND_LOCK.acquire(blocking=False):
                    raise ValueError('A job is being sent. Wait for it to finish.')
                try:
                    return self.respond(repair_queue(str(data.get('printer', ''))))
                finally:
                    SEND_LOCK.release()
            if path == '/api/project':
                if data.get('format') not in ('kuttr', 'peelriot', 'bengal-cut') or data.get('version') != 1:
                    raise ValueError('Invalid project file.')
                data = {**data, 'format': 'kuttr'}
                temporary = DATA/(secrets.token_hex(8)+'.tmp')
                temporary.write_text(json.dumps(data, allow_nan=False), 'utf-8')
                os.replace(temporary, DATA/'autosave.json')
                return self.respond({'saved': True})
            return self.respond({'error': 'Not found.'}, 404)
        except (ValueError, KeyError, TypeError) as exc:
            return self.respond({'error': str(exc)}, 400)
        except Exception as exc:
            logging.exception('Action failed')
            return self.respond({'error': str(exc)}, 500)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--serve', action='store_true')
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--convert', metavar='FILE', help='turn an SVG, PDF, AI, DXF or PLT into cutter HP-GL without opening the window')
    parser.add_argument('--output', metavar='FILE.plt')
    parser.add_argument('--width', type=float, default=600)
    parser.add_argument('--height', type=float)
    parser.add_argument('--pressure', type=int)
    parser.add_argument('--speed', type=int)
    args = parser.parse_args()
    if args.convert:
        return convert(args)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.daemon_threads = True
    url = f'http://127.0.0.1:{server.server_port}'
    if args.serve:
        print(url, flush=True)
        server.serve_forever()
        return
    import webview
    threading.Thread(target=server.serve_forever, daemon=True).start()
    webview.settings['ALLOW_DOWNLOADS'] = True
    webview.create_window('kuttr', url, width=1440, height=940, min_size=(1050,720), background_color='#111111')
    try:
        webview.start(gui='edgechromium', private_mode=False, storage_path=str(DATA/'webview'))
    finally:
        server.shutdown()


if __name__ == '__main__':
    try:
        main()
    except Exception:
        logging.exception('kuttr could not start')
        if os.name == 'nt':
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f'kuttr could not start. Details: {DATA / "kuttr.log"}', 'kuttr', 16)
        raise
