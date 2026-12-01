from dataclasses import dataclass

from radio.air.receipts import AirReceipt
from radio.transport import beat_range


@dataclass(frozen=True)
class CoverageResult:
    records: tuple[AirReceipt, ...]
    missing: tuple[tuple[int, int], ...]


def reconcile_range(program, start, end, receipts):
    start, end = beat_range(start, end)
    by_beat = {}
    sequences = set()
    for receipt in receipts:
        if receipt.program != program or not start <= receipt.beat <= end or receipt.status != 'aired':
            raise RuntimeError('Archive received a receipt outside the requested scope')
        if receipt.beat in by_beat or receipt.sequence in sequences:
            raise RuntimeError('Archive received more than one first-play identity')
        by_beat[receipt.beat] = receipt
        sequences.add(receipt.sequence)

    missing = []
    next_expected = start
    for beat in sorted(by_beat):
        if beat > next_expected:
            missing.append((next_expected, beat - 1))
        next_expected = beat + 1
    if next_expected <= end:
        missing.append((next_expected, end))
    records = tuple(sorted(by_beat.values(), key=lambda receipt: receipt.sequence))
    return CoverageResult(records, tuple(missing))
