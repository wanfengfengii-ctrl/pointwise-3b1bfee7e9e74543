from dataclasses import dataclass

from radio.rundown.cue_occurrences import CueOccurrence
from radio.transport import BusinessError, fields, invalid, text


@dataclass(frozen=True)
class StopReceipt:
    program: str
    occurrence: CueOccurrence
    request_id: str
    status: str = 'stopped'


def stop(store, payload):
    fields(payload, ('program', 'occurrence', 'request_id'))
    program = text(payload['program'], 'program')
    request_id = text(payload['request_id'], 'request_id')
    occurrence = CueOccurrence.parse(payload['occurrence'])
    if program != occurrence.program:
        raise invalid('Occurrence must belong to the requested program')
    supplied = (program, occurrence.revision, occurrence.label)
    with store.write_transaction() as database:
        row = database.execute('SELECT program, revision, label FROM air_stops WHERE request_id = ?',
                               (request_id,)).fetchone()
        if row is not None:
            if tuple(row) != supplied:
                raise BusinessError(409, 'stop_request_conflict', 'Stop request already has different parameters')
            return StopReceipt(row['program'], CueOccurrence(*row), request_id)
        database.execute('INSERT INTO air_stops (request_id, program, revision, label) VALUES (?, ?, ?, ?)',
                         (request_id, *supplied))
        return StopReceipt(program, occurrence, request_id)


def is_occurrence_stopped(database, occurrence):
    if occurrence is None:
        return False
    row = database.execute('SELECT 1 FROM air_stops WHERE program = ? AND revision = ? AND label = ? LIMIT 1',
                           (occurrence.program, occurrence.revision, occurrence.label)).fetchone()
    return row is not None
