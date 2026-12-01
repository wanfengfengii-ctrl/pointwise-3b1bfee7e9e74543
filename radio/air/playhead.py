from dataclasses import asdict

from radio.air.buffer import get_loaded_frame
from radio.air.cue_stop import is_occurrence_stopped
from radio.air.notice import advance_notice, load_parts, notice_span_of
from radio.air.receipts import get_receipt, record_first_play
from radio.mix.render import render_beat
from radio.transport import BusinessError, beat_number, fields, text


def advance(store, payload):
    fields(payload, ('program', 'beat'))
    program = text(payload['program'], 'program')
    beat = beat_number(payload['beat'])
    with store.write_transaction() as database:
        receipt = get_receipt(database, program, beat)
        if receipt is not None:
            return asdict(receipt)
        head = database.execute('SELECT next_beat FROM air_heads WHERE program = ?', (program,)).fetchone()
        next_beat = head['next_beat'] if head is not None else 1
        if beat != next_beat:
            raise BusinessError(409, 'not_next_beat', 'Requested beat is not next', next_beat=next_beat)
        parts = load_parts(database, program)
        if parts and beat in notice_span_of(parts):
            outcome = advance_notice(database, program, beat, parts)
            if isinstance(outcome, dict):
                return outcome
            rendered = outcome
        else:
            frame = get_loaded_frame(database, program, beat)
            if frame is None:
                return {'status': 'waiting_for_load', 'program': program, 'beat': beat}
            stopped = is_occurrence_stopped(database, frame.stems.occurrence)
            rendered = render_beat(frame.stems, include_cue=not stopped)
        receipt = record_first_play(database, rendered)
        database.execute('''
            INSERT INTO air_heads (program, next_beat) VALUES (?, ?)
            ON CONFLICT(program) DO UPDATE SET next_beat = excluded.next_beat
        ''', (program, beat + 1))
        return asdict(receipt)
