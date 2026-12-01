import json

from radio.air.notice import registered_notice_span
from radio.mix.loadout import freeze_load_frame
from radio.transport import BusinessError, encode, fields, invalid, text


def load(store, payload):
    fields(payload, ('program', 'frames'))
    program = text(payload['program'], 'program')
    if type(payload['frames']) is not list or not payload['frames']:
        raise invalid('frames must be a nonempty array')
    frames = [freeze_load_frame(program, wire) for wire in payload['frames']]
    if len({frame.stems.beat for frame in frames}) != len(frames):
        raise invalid('Each beat may appear only once in one load request')

    loaded = []
    with store.write_transaction() as database:
        notice_span = registered_notice_span(database, program)
        for frame in frames:
            beat = frame.stems.beat
            if notice_span is not None and beat in notice_span:
                raise BusinessError(409, 'notice_beat',
                                    'Beat is reserved for an accepted notice', beat=beat)
            document = encode(frame.payload())
            old = database.execute('SELECT frame, confirmation FROM air_frames WHERE program = ? AND beat = ?',
                                   (program, beat)).fetchone()
            if old is not None:
                if old['frame'] != document:
                    raise BusinessError(409, 'frame_conflict', 'Beat already has a different frame', beat=beat)
                loaded.append(json.loads(old['confirmation']))
                continue
            confirmation = frame.confirmation()
            database.execute('INSERT INTO air_frames VALUES (?, ?, ?, ?)',
                             (program, beat, document, encode(confirmation)))
            loaded.append(confirmation)
    return {'program': program, 'loaded': loaded}


def get_loaded_frame(database, program, beat):
    row = database.execute('SELECT frame FROM air_frames WHERE program = ? AND beat = ?',
                           (program, beat)).fetchone()
    if row is None:
        return None
    return freeze_load_frame(program, json.loads(row['frame']))
