from radio.air.receipts import read_receipts


def collect_receipts(air_store, program, start, end):
    return read_receipts(air_store, program, start, end)
