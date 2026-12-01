from dataclasses import asdict, dataclass
import json

from radio.air.cue_stop import is_occurrence_stopped
from radio.air.receipts import get_receipt
from radio.mix.render import RenderedBeat, clamp_sample
from radio.mix.stems import SourceSample
from radio.rundown.cue_occurrences import CueOccurrence
from radio.transport import BusinessError, beat_number, encode, fields, invalid, text


# 全台公布的一种收尾口径：开口须双尾备妥，尾拍按首播时的停用状态播原尾或撤告尾。
NOTICE_POLICY = 'switch'
OPENING = 'opening'
ORIGINAL_TAIL = 'original_tail'
WITHDRAWAL_TAIL = 'withdrawal_tail'
ROLES = (OPENING, ORIGINAL_TAIL, WITHDRAWAL_TAIL)
TAIL_ROLES = (ORIGINAL_TAIL, WITHDRAWAL_TAIL)


@dataclass(frozen=True)
class NoticePart:
    program: str
    revision: str
    notice_id: str
    role: str
    beat: int
    host: SourceSample | None
    cue: SourceSample
    occurrence: CueOccurrence | None

    @classmethod
    def parse(cls, program, payload):
        fields(payload, ('program', 'revision', 'notice_id', 'role', 'beat', 'cue'),
               ('host', 'occurrence'))
        if text(payload['program'], 'part.program') != program:
            raise invalid('Part program does not match the notice-load request')
        revision = text(payload['revision'], 'part.revision')
        notice_id = text(payload['notice_id'], 'part.notice_id')
        role = text(payload['role'], 'part.role')
        if role not in ROLES:
            raise invalid('Unknown notice part role')
        beat = beat_number(payload['beat'])
        if role != OPENING and beat < 2:
            raise invalid('A notice tail beat must follow its opening beat')
        cue = SourceSample.parse(payload['cue'])
        host, occurrence = payload.get('host'), payload.get('occurrence')
        if role == WITHDRAWAL_TAIL:
            if host is not None or occurrence is not None:
                raise invalid('A withdrawal tail carries no host or occurrence')
            return cls(program, revision, notice_id, role, beat, None, cue, None)
        if host is None or occurrence is None:
            raise invalid('This notice part must carry its host and occurrence')
        host = SourceSample.parse(host)
        occurrence = CueOccurrence.parse(occurrence)
        return cls(program, revision, notice_id, role, beat, host, cue, occurrence)

    def opening_beat(self):
        return self.beat if self.role == OPENING else self.beat - 1


def _required_tail_roles():
    return (ORIGINAL_TAIL,) if NOTICE_POLICY == 'original' else TAIL_ROLES


def notice_ready(parts):
    return OPENING in parts and all(role in parts for role in _required_tail_roles())


def notice_span_of(parts):
    opening = next(iter(parts.values())).opening_beat()
    return opening, opening + 1


def load_parts(database, program):
    rows = database.execute('SELECT part FROM air_notice_parts WHERE program = ?',
                            (program,)).fetchall()
    parts = (NoticePart.parse(program, json.loads(row['part'])) for row in rows)
    return {part.role: part for part in parts}


def registered_notice_span(database, program):
    row = database.execute('SELECT role, beat FROM air_notice_parts WHERE program = ? LIMIT 1',
                           (program,)).fetchone()
    if row is None:
        return None
    opening = row['beat'] if row['role'] == OPENING else row['beat'] - 1
    return opening, opening + 1


def _check_compatible(part, other):
    if (part.revision, part.notice_id) != (other.revision, other.notice_id):
        raise BusinessError(409, 'notice_conflict', 'Part belongs to a different notice')
    if part.opening_beat() != other.opening_beat():
        raise BusinessError(409, 'notice_conflict', 'Part beats do not match the accepted notice')
    if part.occurrence is not None and other.occurrence is not None:
        if part.occurrence.label != other.occurrence.label:
            raise BusinessError(409, 'notice_conflict',
                                'Part occurrence does not match the accepted notice')
        if part.cue.asset != other.cue.asset:
            raise BusinessError(409, 'notice_conflict',
                                'Part provenance does not match the accepted notice')


def notice_load(store, payload):
    fields(payload, ('program', 'part'))
    program = text(payload['program'], 'program')
    part = NoticePart.parse(program, payload['part'])
    with store.write_transaction() as database:
        stored = load_parts(database, program)
        for other in stored.values():
            _check_compatible(part, other)
        if part.role in stored:
            if stored[part.role] != part:
                raise BusinessError(409, 'notice_conflict',
                                    'Notice role already holds a different part')
            row = database.execute('''
                SELECT confirmation FROM air_notice_parts WHERE program = ? AND role = ?
            ''', (program, part.role)).fetchone()
            return {'confirmation': json.loads(row['confirmation']), 'policy': NOTICE_POLICY,
                    'ready': notice_ready(stored)}
        for notice_beat in (part.opening_beat(), part.opening_beat() + 1):
            row = database.execute('SELECT 1 FROM air_frames WHERE program = ? AND beat = ?',
                                   (program, notice_beat)).fetchone()
            if row is not None:
                raise BusinessError(409, 'notice_beat',
                                    'An ordinary frame already occupies a notice beat',
                                    beat=notice_beat)
        confirmation = {'program': program, 'revision': part.revision,
                        'notice_id': part.notice_id, 'role': part.role}
        database.execute('INSERT INTO air_notice_parts VALUES (?, ?, ?, ?, ?)',
                         (program, part.role, part.beat, encode(asdict(part)),
                          encode(confirmation)))
        stored[part.role] = part
        return {'confirmation': confirmation, 'policy': NOTICE_POLICY,
                'ready': notice_ready(stored)}


def _render_notice(part, sentence, role, occurrence):
    total = part.host.sample
    sources = [part.host.provenance('host')]
    if sentence is not None:
        total += sentence.sample
        entry = {**sentence.provenance('cue'), 'notice_id': part.notice_id, 'notice_role': role}
        if occurrence is not None:
            entry['occurrence'] = asdict(occurrence)
        sources.append(entry)
    return RenderedBeat(part.program, part.revision, part.beat, clamp_sample(total),
                        tuple(sources))


def _waiting(status, program, beat):
    return {'status': status, 'program': program, 'beat': beat}


def advance_notice(database, program, beat, parts):
    opening_beat = next(iter(parts.values())).opening_beat()
    if beat == opening_beat:
        opening = parts.get(OPENING)
        if opening is None:
            return _waiting('waiting_for_load', program, beat)
        if is_occurrence_stopped(database, opening.occurrence):
            return _render_notice(opening, None, None, None)
        if not notice_ready(parts):
            return _waiting('waiting_for_notice', program, beat)
        return _render_notice(opening, opening.cue, OPENING, opening.occurrence)
    tail = parts.get(ORIGINAL_TAIL)
    receipt = get_receipt(database, program, opening_beat)
    opened = (receipt is not None
              and any(source.get('notice_role') == OPENING for source in receipt.sources))
    if not opened:
        if tail is None:
            return _waiting('waiting_for_load', program, beat)
        return _render_notice(tail, None, None, None)
    if NOTICE_POLICY == 'switch' and is_occurrence_stopped(database, tail.occurrence):
        return _render_notice(tail, parts[WITHDRAWAL_TAIL].cue, WITHDRAWAL_TAIL, None)
    return _render_notice(tail, tail.cue, ORIGINAL_TAIL, tail.occurrence)
