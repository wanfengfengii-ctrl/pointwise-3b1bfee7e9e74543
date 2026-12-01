import argparse
from contextlib import ExitStack
from http import HTTPStatus
from pathlib import Path
import signal
from tempfile import TemporaryDirectory

from radio.air.http_service import AirHandler
from radio.air.store import AirStore
from radio.archive.http_service import ArchiveHandler
from radio.archive.store import EditionStore
from radio.materials.library import AssetLibrary
from radio.mix.studio_http import StudioHandler
from radio.rundown.store import RundownStore
from radio.transport import JsonHandler, create_server, unknown_route


class RadioHandler(JsonHandler):
    services = {'studio': StudioHandler, 'air': AirHandler, 'archive': ArchiveHandler}

    def do_GET(self):
        if self.path != '/ready':
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        body = b'{"ready":true}'
        self.send_response(HTTPStatus.OK)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def route(self, path, payload):
        service, separator, rest = path.lstrip('/').partition('/')
        handler = self.services.get(service)
        if handler is None or not separator:
            raise unknown_route()
        return handler.route(self, '/' + rest, payload)


def _terminate(signum, frame):
    raise SystemExit(0)


def main():
    parser = argparse.ArgumentParser(description='Serve the radio desk API')
    parser.add_argument('--host', choices=('127.0.0.1',), default='127.0.0.1')
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--state', type=Path)
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, _terminate)
    with ExitStack() as session:
        root = args.state or Path(session.enter_context(TemporaryDirectory(prefix='radio-api-')))
        root.mkdir(parents=True, exist_ok=True)
        studio_db, air_db, editions_db = (root / name for name in ('studio.sqlite', 'air.sqlite', 'editions.sqlite'))

        class BoundRadioHandler(RadioHandler):
            library = AssetLibrary(studio_db)
            rundowns = RundownStore(studio_db)
            store = air_store = AirStore(air_db)
            editions = EditionStore(editions_db)

        for store in (BoundRadioHandler.library, BoundRadioHandler.rundowns,
                      BoundRadioHandler.store, BoundRadioHandler.editions):
            store.initialize()
        server = session.enter_context(create_server(BoundRadioHandler, args.port))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
