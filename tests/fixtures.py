from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from urllib.parse import urlsplit

from demo import sample_range, seed_studio
from radio.air.http_service import serve_air
from radio.archive.http_service import serve_archive
from radio.mix.studio_http import serve_studio
from radio.transport import request_json, running_server


class RadioTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='radio-test-')
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.urls = {}
        self.contexts = {}
        self.services = {
            'studio': (serve_studio, (root / 'studio.sqlite',)),
            'air': (serve_air, (root / 'air.sqlite',)),
            'archive': (serve_archive, (root / 'editions.sqlite', root / 'air.sqlite')),
        }
        for name in self.services:
            self.start_server(name)

    def start_server(self, name):
        factory, paths = self.services[name]
        context = running_server(factory(*paths))
        self.urls[name] = context.__enter__()
        self.contexts[name] = context
        self.addCleanup(self._close_context, name, context)

    def _close_context(self, name, context):
        if self.contexts.get(name) is context:
            del self.contexts[name]
            del self.urls[name]
            context.__exit__(None, None, None)

    def stop_server(self, name):
        self._close_context(name, self.contexts[name])

    def reopen(self, name, times=2):
        for _ in range(times):
            self.stop_server(name)
            self.start_server(name)

    def call(self, service, route, payload, *, status=200, error=None):
        actual_status, response = request_json(self.urls[service], route, payload)
        self.assertEqual(actual_status, status, response)
        if error is not None:
            self.assertEqual(response['error'], error, response)
        return response

    def seed(self):
        publication = seed_studio(self.urls['studio'])
        return {entry['label']: entry for entry in publication['occurrences']}

    def frames(self, start, end):
        return self.call('studio', '/frames', sample_range(start, end))

    def loadout(self, start, end):
        return self.call('studio', '/loadout', {**sample_range(start, end),
                                                 'air_port': urlsplit(self.urls['air']).port})

    def advance(self, beat):
        return self.call('air', '/advance', {'program': 'S', 'beat': beat})

    def stop_payload(self, occurrence, request_id='REQ1'):
        return {'program': 'S', 'occurrence': occurrence, 'request_id': request_id}
