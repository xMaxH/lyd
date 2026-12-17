import hashlib
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import documents
import platform_app
from speech import render

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
TOKEN = secrets.token_urlsafe(24)
MAX = 160 * 1024**2
last = time.monotonic()
closed = threading.Event()
pdf = None
ocr_lock = threading.Lock()


def read_initial(file):
    kind=file.suffix.lower()[1:]
    if kind not in ('pdf','epub','txt') or not file.is_file():
        raise ValueError('Choose a PDF, EPUB or TXT file.')
    limit=12_000_000 if kind=='txt' else MAX
    if file.stat().st_size<=limit:
        with file.open('rb') as stream:
            data=stream.read(limit+1)
        if len(data)<=limit:
            return kind,data
    raise ValueError('TXT exceeds 12 MB.' if kind=='txt' else 'Choose a file under 160 MB.')


class LocalServer(ThreadingHTTPServer):
    # Wait for in-flight speech and PDF requests before Python unloads native
    # libraries. A daemon worker can otherwise be inside cuDNN during exit.
    daemon_threads=False

    def __init__(self,*args):
        self.slots=threading.BoundedSemaphore(12)
        self.upload=threading.BoundedSemaphore(1)
        super().__init__(*args)

    def process_request(self,request,address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        try:
            request.settimeout(12)
            super().process_request(request,address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self,request,address):
        try:
            super().process_request_thread(request,address)
        finally:
            self.slots.release()


class Reader(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, mime='application/json', code=200):
        if not isinstance(data, bytes):
            data=json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host') != self.server.host:
            return self.send_error(403)
        files={'/':('index.html','text/html; charset=utf-8'),'/ui.js':('ui.js','text/javascript'),'/pdf-viewer.js':('pdf-viewer.js','text/javascript'),'/reading-time.js':('reading-time.js','text/javascript'),'/style.css':('style.css','text/css'),'/icon.svg':('icon.svg','image/svg+xml')}
        files.update({'/'+p.as_posix():(p,'audio/wav') for p in Path('samples').glob('*.wav')})
        if self.path not in files:
            return self.send_error(404)
        name,mime=files[self.path]
        content=Path(name).read_bytes()
        if name=='index.html' and Path('voices/en_US-lessac-medium.onnx').exists():
            content=content.replace(b'<!-- extra voices -->',b'<optgroup label="English"><option value="lessac">English - Lessac</option><option value="ryan">English - Ryan</option></optgroup>')
        self.send(content,mime)

    def do_POST(self):
        global last,pdf
        if (self.headers.get('Host') != self.server.host or self.headers.get('X-Lyd') != TOKEN
            or self.headers.get('Origin') != 'http://'+self.server.host):
            return self.send_error(403)
        route=self.path[1:]
        if route not in ('ping','close','initial','device','speech','pdf-image','pdf-words','ocr','pdf','txt','epub'):
            return self.send_error(404)
        heavy=route in ('initial','pdf','txt','epub')
        if heavy and not self.server.upload.acquire(False):
            return self.send('A document is already loading.',code=429)
        try:
            last=time.monotonic()
            size=int(self.headers.get('Content-Length',0))
            if not 0 <= size <= (MAX if route in ('pdf','epub') else 12_000_000 if route=='txt' else 16384):
                raise ValueError('Request too large. TXT files are limited to 12 MB.')
            data=self.rfile.read(size)
            if len(data)!=size:
                raise ValueError('Incomplete upload.')
            if route=='close':
                closed.set()
                return self.send({})
            if route=='ping':
                closed.clear()
                return self.send({})
            if route=='device':
                from speech import device_info
                return self.send(device_info(**json.loads(data)))
            if route=='speech':
                return self.send(render(**json.loads(data)))
            if route in ('ocr','pdf-words','pdf-image'):
                key,page=json.loads(data)
                current=pdf
                if not current or current[0]!=key:
                    raise ValueError('Reopen the PDF to load this page.')
                if route=='pdf-image':
                    return self.send(documents.pdf_image(current[1],page),'image/png')
                if route=='pdf-words':
                    return self.send(documents.pdf_words(current[1],page))
                with ocr_lock:
                    return self.send(documents.ocr_words(current[1],page))
            if route=='initial':
                if not self.server.initial:
                    return self.send(None)
                file=self.server.initial
                route,data=read_initial(file)
                name=file.name
            else:
                name=''
            sections=documents.read(route,data)
            if not sections:
                raise ValueError('No readable text found.')
            key=hashlib.sha256(data).hexdigest()
            pdf=(key,data) if route=='pdf' else None
            return self.send(dict(key=key,sections=sections,name=name,kind=route))
        except (BrokenPipeError,ConnectionResetError):
            pass
        except ValueError as exc:
            self.send(str(exc),code=400)
        except Exception as exc:
            print(type(exc).__name__,file=sys.stderr)
            self.send('Could not process this file or passage. Try another one.',code=422)
        finally:
            if heavy:
                self.server.upload.release()


def make_server(initial=None):
    try:
        server=LocalServer(('127.0.0.1',48623),Reader)
    except OSError:
        server=LocalServer(('127.0.0.1',0),Reader)
    server.initial=initial
    server.host='127.0.0.1:'+str(server.server_port)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server


def start(initial=None):
    return 'http://'+make_server(initial).host+'/#'+TOKEN


def wait_for_window(browser):
    # A successful early exit can mean another Chromium process accepted
    # this window. In that case the page, not the launcher, owns the session.
    while True:
        status = browser.poll()
        if status is not None and (status != 0 or time.monotonic()-last >= 100):
            return
        if closed.wait(1):
            # Reloading also sends pagehide. Give the replacement page time
            # to cancel this close before releasing the localhost port.
            time.sleep(1)
            if closed.is_set():
                return


def main(initial=None):
    server = make_server(initial)
    # Only the owner can read the launch file. Chromium's arguments contain
    # its path, never the credential. Fragments are not sent over HTTP.
    private = tempfile.TemporaryDirectory(prefix='lyd-')
    entry = Path(private.name,'open.html')
    url = 'http://'+server.host+'/#'+TOKEN
    entry.write_text('<meta name="referrer" content="no-referrer"><script>location.replace('+json.dumps(url)+')</script>', encoding='utf-8')
    try:
        browser = subprocess.Popen([
            platform_app.browser_path(), '--app='+entry.as_uri(), '--class=Lyd', '--disable-background-networking',
            '--disable-sync', '--disable-background-mode', '--no-first-run',
            '--no-default-browser-check',
            '--user-data-dir='+str(platform_app.profile()),
        ])
        wait_for_window(browser)
    finally:
        private.cleanup()
        server.shutdown()
        server.server_close()

    # A second window may still be using the same profile. Allow Chromium
    # to finish on its own before the service that started it exits.
    status = browser.wait()
    return status if status >= 0 else 128 - status


if __name__=='__main__':
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv)>1 else None))
