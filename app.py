"""kuttr desktop entry point. Use --serve for browser development."""
from __future__ import annotations
import argparse
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import mimetypes
import os
from pathlib import Path
import secrets
import sys
import threading
import time
from urllib.parse import urlparse

from bengal.geometry import import_svg, font_catalog, text_artwork, trace_image, weld
from bengal.formats import import_vector
from bengal.cutting import prepare_job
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
                return self.respond({'token': TOKEN, 'version': '0.2.0', 'name': 'kuttr'})
            if path.startswith('/api/') and self.headers.get('X-Kuttr-Token') != TOKEN:
                return self.respond({'error': 'Reload the app to reconnect.'}, 403)
            if path == '/api/devices':
                return self.respond(discover())
            if path == '/api/fonts':
                if FONTS is None:
                    FONTS = font_catalog()
                return self.respond([{'id':f['id'], 'name':f['name']} for f in FONTS])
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
                return self.respond(import_vector(str(data.get('name', '')), data['data']))
            if path == '/api/text':
                global FONTS
                if FONTS is None:
                    FONTS = font_catalog()
                font = next((f for f in FONTS if f['id'] == str(data['font'])), None)
                if font is None:
                    raise ValueError('Choose an installed font.')
                return self.respond(text_artwork(data['text'], font['path'], float(data.get('height',30)), float(data.get('spacing',0))))
            if path == '/api/trace':
                threshold = data.get('threshold', 128)
                threshold = None if threshold in (None, '', 'auto') else int(threshold)
                return self.respond(trace_image(data['image'], threshold, bool(data.get('invert', False)), float(data.get('width', 100)), float(data.get('detail', 0.25)),
                                                str(data.get('source', 'auto')), float(data.get('smooth', 1)), float(data.get('speck', 1)), int(data.get('colors', 1)), bool(data.get('skipBackground', True))))
            if path == '/api/weld':
                return self.respond(weld(data['groups']))
            if path == '/api/prepare':
                result = prepare_job(data)
                job_id = secrets.token_urlsafe(16)
                with JOBS_LOCK:
                    for key in list(JOBS):
                        if time.time()-JOBS[key]['created'] > 1800:
                            del JOBS[key]
                    if len(JOBS) > 100:
                        del JOBS[next(iter(JOBS))]
                    JOBS[job_id] = {'created': time.time(), 'result': result, 'sent': False}
                return self.respond({**result, 'id': job_id})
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
    args = parser.parse_args()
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
