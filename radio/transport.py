import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


MAX_BEAT = (1 << 63) - 2
MAX_BODY = 1024 * 1024


class BusinessError(Exception):
    def __init__(self, status, code, message, **details):
        super().__init__(message)
        self.status = status
        self.body = {'error': code, 'message': message, **details}


def invalid(message):
    return BusinessError(400, 'invalid_input', message)


def fields(value, required, optional=()):
    if type(value) is not dict:
        raise invalid('Expected a JSON object')
    keys = set(value)
    required = set(required)
    if required - keys or keys - required - set(optional):
        raise invalid('Missing or unexpected fields')
    return value


def text(value, name):
    if type(value) is not str or not value.strip():
        raise invalid(f'{name} must be a nonempty string')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise invalid(f'{name} must contain valid Unicode') from exc
    return value


def integer(value, name, minimum=None, maximum=None):
    if type(value) is not int:
        raise invalid(f'{name} must be an integer')
    if minimum is not None and value < minimum:
        raise invalid(f'{name} is below its minimum')
    if maximum is not None and value > maximum:
        raise invalid(f'{name} is above its maximum')
    return value


def beat_number(value):
    return integer(value, 'beat', 1, MAX_BEAT)


def beat_range(start, end):
    start, end = beat_number(start), beat_number(end)
    if start > end:
        raise invalid('start must precede or equal end')
    return start, end


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _reject_constant(value):
    raise ValueError(f'Invalid JSON constant {value}')


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON field {key}')
        result[key] = value
    return result


@contextmanager
def transaction(path, *, read_only=False):
    target = Path(path).resolve().as_uri() + '?mode=ro' if read_only else path
    database = sqlite3.connect(target, uri=read_only, isolation_level=None, timeout=5)
    database.row_factory = sqlite3.Row
    try:
        database.execute('BEGIN' if read_only else 'BEGIN IMMEDIATE')
        yield database
        database.commit()
    except BaseException:
        database.rollback()
        raise
    finally:
        database.close()


class JsonHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def do_POST(self):
        try:
            payload = self._read_json()
            status, response = self.route(self.path, payload)
        except BusinessError as exc:
            status, response = exc.status, exc.body
        body = encode(response).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        try:
            length = int(self.headers.get('Content-Length', ''))
            if not 0 < length <= MAX_BODY or self.headers.get('Transfer-Encoding'):
                raise ValueError('Unsupported body framing or size')
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError('Incomplete request body')
            return json.loads(body.decode('utf-8'), parse_constant=_reject_constant,
                              object_pairs_hook=_unique_object)
        except (ValueError, RecursionError) as exc:
            raise invalid('Expected a valid UTF-8 JSON request body') from exc


def unknown_route():
    return BusinessError(404, 'unknown_route', 'No POST endpoint at this path')


def create_server(handler, port):
    return ThreadingHTTPServer(('127.0.0.1', port), handler)


def request_json(base, path, payload):
    request = Request(base + path, encode(payload).encode('utf-8'), method='POST',
                      headers={'Content-Type': 'application/json'})
    opener = build_opener(ProxyHandler({}))
    try:
        response = opener.open(request, timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        return response.code, json.load(response)


@contextmanager
def running_server(server):
    thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.025})
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_address[1]}'
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def service_main(description, factory, paths):
    parser = argparse.ArgumentParser(description=description)
    for name in paths:
        parser.add_argument(name, type=Path)
    parser.add_argument('--port', type=int, required=True)
    args = parser.parse_args()
    with factory(*(getattr(args, name) for name in paths), port=args.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
