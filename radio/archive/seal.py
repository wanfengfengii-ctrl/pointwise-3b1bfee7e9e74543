from dataclasses import asdict

from radio.archive.collect import collect_receipts
from radio.archive.reconcile import reconcile_range
from radio.transport import BusinessError, beat_range, fields, text, transaction


def seal(store, air_store, payload):
    fields(payload, ('program', 'request_id', 'start', 'end'))
    program = text(payload['program'], 'program')
    request_id = text(payload['request_id'], 'request_id')
    start, end = beat_range(payload['start'], payload['end'])
    with transaction(store.path) as database:
        prior = store.find_by_request(database, request_id)
        if prior is not None:
            if (prior.program, prior.start, prior.end) != (program, start, end):
                raise BusinessError(409, 'seal_request_conflict', 'Seal request already has a different range')
            return asdict(prior)
        records = collect_receipts(air_store, program, start, end)
        reconciled = reconcile_range(program, start, end, records)
        if reconciled.missing:
            return {'status': 'waiting_for_receipts', 'program': program, 'request_id': request_id,
                    'start': start, 'end': end,
                    'missing': [{'start': first, 'end': last} for first, last in reconciled.missing]}
        return asdict(store.insert(database, program, request_id, start, end, reconciled.records))
