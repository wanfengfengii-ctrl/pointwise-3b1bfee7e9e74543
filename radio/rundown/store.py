from dataclasses import asdict, dataclass
import json

from radio.rundown.cue_occurrences import CueOccurrence
from radio.rundown.drafts import RundownDraft, normalize_draft
from radio.transport import encode, transaction


@dataclass(frozen=True)
class FrozenRundown:
    draft: RundownDraft
    occurrences: tuple[CueOccurrence, ...]

    def summary(self):
        return {'program': self.draft.program, 'revision': self.draft.revision,
                'beat_count': len(self.draft.beats),
                'occurrences': [asdict(occurrence) for occurrence in self.occurrences]}


class RundownStore:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        with transaction(self.path) as database:
            database.execute('''
                CREATE TABLE IF NOT EXISTS rundowns (
                    program TEXT NOT NULL,
                    revision TEXT NOT NULL,
                    draft TEXT NOT NULL,
                    occurrences TEXT NOT NULL,
                    PRIMARY KEY (program, revision)
                )
            ''')

    def save(self, database, frozen):
        database.execute('INSERT INTO rundowns VALUES (?, ?, ?, ?)',
                         (frozen.draft.program, frozen.draft.revision, encode(asdict(frozen.draft)),
                          encode([asdict(item) for item in frozen.occurrences])))

    def find(self, database, program, revision):
        row = database.execute('SELECT draft, occurrences FROM rundowns WHERE program = ? AND revision = ?',
                               (program, revision)).fetchone()
        if row is None:
            return None
        draft = normalize_draft(json.loads(row['draft']))
        occurrences = tuple(CueOccurrence.parse(item) for item in json.loads(row['occurrences']))
        return FrozenRundown(draft, occurrences)
