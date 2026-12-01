from radio.transport import fields, text, transaction


def retire_asset(library, payload):
    fields(payload, ('asset',))
    number = text(payload['asset'], 'asset')
    with transaction(library.path) as database:
        return library.mark_retired(database, number)
