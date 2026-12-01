from dataclasses import asdict, dataclass
import json

from radio.air.receipts import AirReceipt
from radio.transport import encode, transaction


@dataclass(frozen=True)
class SealedEdition:
    edition: int
    program: str
    request_id: str
    start: int
    end: int
    records: tuple[AirReceipt, ...]
    status: str = 'sealed'


def _edition_from_row(row):
    if row is None:
        return None
    receipts = []
    for document in json.loads(row['records']):
        document['sources'] = tuple(document['sources'])
        receipts.append(AirReceipt(**document))
    return SealedEdition(row['edition'], row['program'], row['request_id'], row['start_beat'],
                         row['end_beat'], tuple(receipts))


class EditionStore:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        with transaction(self.path) as database:
            database.execute('''
                CREATE TABLE IF NOT EXISTS editions (
                    edition INTEGER PRIMARY KEY,
                    request_id TEXT NOT NULL UNIQUE,
                    program TEXT NOT NULL,
                    start_beat INTEGER NOT NULL,
                    end_beat INTEGER NOT NULL,
                    records TEXT NOT NULL
                )
            ''')

    def insert(self, database, program, request_id, start, end, records):
        cursor = database.execute('''
            INSERT INTO editions (request_id, program, start_beat, end_beat, records)
            VALUES (?, ?, ?, ?, ?)
        ''', (request_id, program, start, end, encode([asdict(record) for record in records])))
        return SealedEdition(cursor.lastrowid, program, request_id, start, end, records)

    def find_by_number(self, database, edition):
        row = database.execute('SELECT * FROM editions WHERE edition = ?', (edition,)).fetchone()
        return _edition_from_row(row)

    def find_by_request(self, database, request_id):
        row = database.execute('SELECT * FROM editions WHERE request_id = ?', (request_id,)).fetchone()
        return _edition_from_row(row)
