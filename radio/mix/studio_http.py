from dataclasses import asdict

from radio.materials.intake import register_asset
from radio.materials.library import AssetLibrary
from radio.materials.retirement import retire_asset
from radio.mix.loadout import build_frame_package
from radio.mix.preview import preview
from radio.rundown.publication import publish
from radio.rundown.store import RundownStore
from radio.transport import (BusinessError, JsonHandler, create_server, fields, integer,
                             request_json, service_main, unknown_route)


RANGE_FIELDS = ('program', 'revision', 'start', 'end')


def send_loadout(port, payload):
    port = integer(port, 'air_port', 1, 65535)
    try:
        return request_json(f'http://127.0.0.1:{port}', '/load', payload)
    except (OSError, ValueError) as exc:
        raise BusinessError(502, 'air_unavailable', 'Could not obtain an air service response') from exc


class StudioHandler(JsonHandler):
    def route(self, path, payload):
        if path == '/intake':
            return 200, register_asset(self.library, payload).summary()
        if path == '/retire':
            return 200, retire_asset(self.library, payload).summary()
        if path == '/publish':
            return 200, publish(self.rundowns, payload).summary()
        if path not in ('/preview', '/frames', '/loadout'):
            raise unknown_route()
        required = RANGE_FIELDS + ('air_port',) if path == '/loadout' else RANGE_FIELDS
        fields(payload, required)
        selected = tuple(payload[key] for key in RANGE_FIELDS)
        if path == '/preview':
            return 200, {'beats': [asdict(beat) for beat in preview(self.rundowns, *selected)]}
        frames, notice_parts = build_frame_package(self.rundowns, *selected)
        load_request = {'program': payload['program'], 'frames': [frame.payload() for frame in frames]}
        if notice_parts:
            if path == '/loadout':
                raise BusinessError(409, 'notice_loadout',
                                    'Loadout cannot cover notice beats; deliver notice parts from /frames')
            load_request['notice_parts'] = list(notice_parts)
        if path == '/loadout':
            return send_loadout(payload['air_port'], load_request)
        return 200, load_request


def serve_studio(path, port=0):
    library, rundowns = AssetLibrary(path), RundownStore(path)
    library.initialize()
    rundowns.initialize()

    class BoundStudioHandler(StudioHandler):
        pass

    BoundStudioHandler.library = library
    BoundStudioHandler.rundowns = rundowns
    return create_server(BoundStudioHandler, port)


if __name__ == '__main__':
    service_main('Radio studio service', serve_studio, ('database',))
