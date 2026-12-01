from radio.transport import fields, integer, invalid, text


def validate_asset_input(payload):
    fields(payload, ('asset', 'origin', 'samples'))
    asset = text(payload['asset'], 'asset')
    origin = text(payload['origin'], 'origin')
    samples = payload['samples']
    if type(samples) is not list or not samples:
        raise invalid('samples must be a nonempty array')
    return asset, origin, tuple(integer(sample, 'sample') for sample in samples)
