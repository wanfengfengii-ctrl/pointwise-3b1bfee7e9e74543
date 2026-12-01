from dataclasses import dataclass
import json

from radio.transport import beat_range, encode, text


@dataclass(frozen=True)
class AirReceipt:
    program: str
    revision: str
    beat: int
    sound: int
    sources: tuple[dict, ...]
    sequence: int
    status: str = 'aired'


def _from_row(row):
    return AirReceipt(row['program'], row['revision'], row['beat'], row['sound'],
                      tuple(json.loads(row['sources'])), row['sequence'])


def get_receipt(database, program, beat):
    row = database.execute('SELECT * FROM air_receipts WHERE program = ? AND beat = ?',
                           (program, beat)).fetchone()
    return _from_row(row) if row is not None else None


def record_first_play(database, rendered):
    cursor = database.execute('''
        INSERT INTO air_receipts (program, beat, revision, sound, sources)
        VALUES (?, ?, ?, ?, ?)
    ''', (rendered.program, rendered.beat, rendered.revision, rendered.sound, encode(rendered.sources)))
    return AirReceipt(rendered.program, rendered.revision, rendered.beat, rendered.sound,
                      rendered.sources, cursor.lastrowid)


def read_receipts(store, program, start, end):
    program = text(program, 'program')
    start, end = beat_range(start, end)
    with store.read_snapshot() as database:
        rows = database.execute('''
            SELECT * FROM air_receipts
            WHERE program = ? AND beat BETWEEN ? AND ? ORDER BY sequence
        ''', (program, start, end))
        return tuple(_from_row(row) for row in rows)
