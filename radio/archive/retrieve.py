from dataclasses import asdict

from radio.transport import BusinessError, fields, integer, transaction


def read_edition(store, payload):
    fields(payload, ('edition',))
    number = integer(payload['edition'], 'edition', 1, (1 << 63) - 1)
    with transaction(store.path, read_only=True) as database:
        edition = store.find_by_number(database, number)
    if edition is None:
        raise BusinessError(404, 'unknown_edition', 'Edition has not been sealed')
    return asdict(edition)
