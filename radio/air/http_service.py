from dataclasses import asdict

from radio.air.buffer import load
from radio.air.cue_stop import stop
from radio.air.notice import notice_load
from radio.air.playhead import advance
from radio.air.receipts import get_receipt
from radio.air.store import AirStore
from radio.transport import (BusinessError, JsonHandler, beat_number, create_server, fields,
                             service_main, text, unknown_route)


class AirHandler(JsonHandler):
    def route(self, path, payload):
        if path == '/load':
            return 200, load(self.store, payload)
        if path == '/notice-load':
            return 200, notice_load(self.store, payload)
        if path == '/advance':
            return 200, advance(self.store, payload)
        if path == '/stop':
            return 200, asdict(stop(self.store, payload))
        if path == '/receipt':
            fields(payload, ('program', 'beat'))
            program, beat = text(payload['program'], 'program'), beat_number(payload['beat'])
            with self.store.read_snapshot() as database:
                receipt = get_receipt(database, program, beat)
            if receipt is None:
                raise BusinessError(404, 'unknown_receipt', 'Beat has no first-play receipt')
            return 200, asdict(receipt)
        raise unknown_route()


def serve_air(path, port=0):
    store = AirStore(path)
    store.initialize()

    class BoundAirHandler(AirHandler):
        pass

    BoundAirHandler.store = store
    return create_server(BoundAirHandler, port)


if __name__ == '__main__':
    service_main('Delayed air service', serve_air, ('database',))
