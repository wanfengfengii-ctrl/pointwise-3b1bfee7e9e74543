from pathlib import Path

from radio.air.store import AirStore
from radio.archive.retrieve import read_edition
from radio.archive.seal import seal
from radio.archive.store import EditionStore
from radio.transport import JsonHandler, create_server, service_main, unknown_route


class ArchiveHandler(JsonHandler):
    def route(self, path, payload):
        if path == '/seal':
            return 200, seal(self.editions, self.air_store, payload)
        if path == '/read':
            return 200, read_edition(self.editions, payload)
        raise unknown_route()


def serve_archive(path, air_path, port=0):
    edition_path, receipt_path = Path(path).resolve(), Path(air_path).resolve()
    if edition_path == receipt_path or (edition_path.exists() and receipt_path.exists()
                                        and edition_path.samefile(receipt_path)):
        raise ValueError('The edition and air databases must use separate files')
    editions = EditionStore(path)
    editions.initialize()

    class BoundArchiveHandler(ArchiveHandler):
        pass

    BoundArchiveHandler.editions = editions
    BoundArchiveHandler.air_store = AirStore(air_path)
    return create_server(BoundArchiveHandler, port)


if __name__ == '__main__':
    service_main('Radio shift archive service', serve_archive, ('database', 'air_database'))
