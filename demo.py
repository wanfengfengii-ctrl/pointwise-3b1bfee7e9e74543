from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from radio.air.http_service import serve_air
from radio.archive.http_service import serve_archive
from radio.mix.studio_http import serve_studio
from radio.transport import request_json, running_server


HOST_SAMPLES = [70, 80, 90, 60, 30]
CUE_SAMPLES = [50]


def post(base, route, payload):
    status, response = request_json(base, route, payload)
    if status != 200:
        raise RuntimeError(f'{route}: HTTP {status}: {response}')
    return response


def seed_studio(base):
    for asset, origin, samples in (('H', 'Morning host', HOST_SAMPLES),
                                   ('C', 'Director cue', CUE_SAMPLES),
                                   ('D', 'Separate cue recording', CUE_SAMPLES)):
        post(base, '/intake', {'asset': asset, 'origin': origin, 'samples': samples})
    beats = []
    for index in range(len(HOST_SAMPLES)):
        separate = index == 4
        beats.append({'beat': index + 1, 'host': {'asset': 'H', 'index': index},
                      'cue': {'asset': 'D' if separate else 'C', 'index': 0},
                      'occurrence': 'Q' if separate else 'P'})
    return post(base, '/publish', {'program': 'S', 'revision': 'R1', 'beats': beats})


def sample_range(start, end):
    return {'program': 'S', 'revision': 'R1', 'start': start, 'end': end}


def receipt_summary(receipt):
    return {'beat': receipt['beat'], 'sequence': receipt['sequence'], 'sound': receipt['sound'],
            'assets': [source['asset'] for source in receipt['sources']],
            'occurrences': [source['occurrence']['label'] for source in receipt['sources']
                            if source['role'] == 'cue']}


def main():
    with TemporaryDirectory(prefix='radio-demo-') as directory, ExitStack() as shift:
        root = Path(directory)
        air_path = root / 'air.sqlite'
        air = shift.enter_context(running_server(serve_air(air_path)))
        archive = shift.enter_context(running_server(serve_archive(root / 'editions.sqlite', air_path)))
        with running_server(serve_studio(root / 'studio.sqlite')) as studio:
            publication = seed_studio(studio)
            occurrences = {entry['label']: entry for entry in publication['occurrences']}
            preview = post(studio, '/preview', sample_range(1, 5))['beats']
            late = post(studio, '/frames', sample_range(4, 5))
            confirmation = post(studio, '/loadout', {**sample_range(1, 3), 'air_port': urlsplit(air).port})
            assert [frame['beat'] for frame in confirmation['loaded']] == [1, 2, 3]
            first = post(air, '/advance', {'program': 'S', 'beat': 1})
        closing = {'program': 'S', 'request_id': 'CLOSE1', 'start': 1, 'end': 5}
        waiting = post(archive, '/seal', closing)
        assert waiting['status'] == 'waiting_for_receipts' and waiting['missing'] == [{'start': 2, 'end': 5}]
        stopped = post(air, '/stop', {'program': 'S', 'occurrence': occurrences['P'], 'request_id': 'REQ1'})
        assert stopped['status'] == 'stopped' and stopped['occurrence'] == occurrences['P']
        post(air, '/load', late)
        receipts = [first] + [post(air, '/advance', {'program': 'S', 'beat': beat}) for beat in range(2, 6)]
        assert post(air, '/advance', {'program': 'S', 'beat': 1}) == first
        edition = post(archive, '/seal', closing)
        issued = post(archive, '/read', {'edition': edition['edition']})
        assert issued['records'] == receipts

        expected_receipts = [
            {'beat': 1, 'sequence': 1, 'sound': 100, 'assets': ['H', 'C'], 'occurrences': ['P']},
            {'beat': 2, 'sequence': 2, 'sound': 80, 'assets': ['H'], 'occurrences': []},
            {'beat': 3, 'sequence': 3, 'sound': 90, 'assets': ['H'], 'occurrences': []},
            {'beat': 4, 'sequence': 4, 'sound': 60, 'assets': ['H'], 'occurrences': []},
            {'beat': 5, 'sequence': 5, 'sound': 80, 'assets': ['H', 'D'], 'occurrences': ['Q']},
        ]
        actual_preview = [beat['sound'] for beat in preview]
        actual_receipts = [receipt_summary(record) for record in receipts]
        archive_receipts = [receipt_summary(record) for record in issued['records']]
        assert actual_preview == [100, 100, 100, 100, 80]
        assert actual_receipts == expected_receipts
        assert archive_receipts == expected_receipts
        evidence = {
            'case_id': 'v5.two_saturated',
            'input': {'host': HOST_SAMPLES, 'cues': [50] * 5, 'stopped': 'P',
                      'loaded_before_stop': [1, 2, 3], 'arrived_after_stop': [4, 5]},
            'expected': {'preview': [100, 100, 100, 100, 80], 'first_plays': expected_receipts},
            'actual': {'preview': actual_preview, 'first_plays': actual_receipts},
            'downstream_expected': expected_receipts,
            'downstream_actual': archive_receipts,
            'code_paths': ['radio/mix/render.py', 'radio/mix/loadout.py', 'radio/air/cue_stop.py',
                           'radio/air/playhead.py', 'radio/archive/seal.py'],
            'oracle': 'Manual integer sums cap the first four preview beats at 100. Removing P leaves 80, 90 and 60 after its acceptance. The earlier play and the separate Q still include their cues.',
        }
        print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
