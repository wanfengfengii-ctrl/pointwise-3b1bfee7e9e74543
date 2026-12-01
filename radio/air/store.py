from radio.transport import transaction


class AirStore:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        with self.write_transaction() as database:
            database.execute('''
                CREATE TABLE IF NOT EXISTS air_frames (
                    program TEXT NOT NULL,
                    beat INTEGER NOT NULL,
                    frame TEXT NOT NULL,
                    confirmation TEXT NOT NULL,
                    PRIMARY KEY (program, beat)
                )
            ''')
            database.execute('''
                CREATE TABLE IF NOT EXISTS air_heads (
                    program TEXT PRIMARY KEY,
                    next_beat INTEGER NOT NULL
                )
            ''')
            database.execute('''
                CREATE TABLE IF NOT EXISTS air_stops (
                    request_id TEXT PRIMARY KEY,
                    program TEXT NOT NULL,
                    revision TEXT NOT NULL,
                    label TEXT NOT NULL
                )
            ''')
            database.execute('''
                CREATE TABLE IF NOT EXISTS air_notice_parts (
                    program TEXT NOT NULL,
                    role TEXT NOT NULL,
                    beat INTEGER NOT NULL,
                    part TEXT NOT NULL,
                    confirmation TEXT NOT NULL,
                    PRIMARY KEY (program, role)
                )
            ''')
            database.execute('''
                CREATE INDEX IF NOT EXISTS air_stops_occurrence
                ON air_stops (program, revision, label)
            ''')
            database.execute('''
                CREATE TABLE IF NOT EXISTS air_receipts (
                    sequence INTEGER PRIMARY KEY,
                    program TEXT NOT NULL,
                    beat INTEGER NOT NULL,
                    revision TEXT NOT NULL,
                    sound INTEGER NOT NULL CHECK (sound BETWEEN -100 AND 100),
                    sources TEXT NOT NULL,
                    UNIQUE (program, beat)
                )
            ''')

    def write_transaction(self):
        return transaction(self.path)

    def read_snapshot(self):
        return transaction(self.path, read_only=True)
