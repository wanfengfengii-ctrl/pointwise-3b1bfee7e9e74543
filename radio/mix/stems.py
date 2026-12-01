from dataclasses import dataclass

from radio.rundown.cue_occurrences import CueOccurrence
from radio.transport import fields, integer, text


@dataclass(frozen=True)
class SourceSample:
    asset: str
    origin: str
    index: int
    sample: int

    @classmethod
    def parse(cls, payload):
        fields(payload, ('asset', 'origin', 'index', 'sample'))
        return cls(text(payload['asset'], 'asset'), text(payload['origin'], 'origin'),
                   integer(payload['index'], 'index', 0), integer(payload['sample'], 'sample'))

    def provenance(self, role):
        return {'role': role, 'asset': self.asset, 'origin': self.origin, 'index': self.index}


@dataclass(frozen=True)
class BeatStems:
    program: str
    revision: str
    beat: int
    host: SourceSample
    cue: SourceSample | None
    occurrence: CueOccurrence | None


def resolve_stems(library, database, frozen, beats):
    assets = {}
    occurrences = {occurrence.label: occurrence for occurrence in frozen.occurrences}

    def resolve(reference):
        if reference.asset not in assets:
            asset = library.get(database, reference.asset)
            if asset is None:
                raise RuntimeError('Frozen rundown lost a referenced asset')
            assets[reference.asset] = asset
        asset = assets[reference.asset]
        return SourceSample(asset.asset, asset.origin, reference.index, asset.samples[reference.index])

    return tuple(
        BeatStems(frozen.draft.program, frozen.draft.revision, beat.beat, resolve(beat.host),
                  resolve(beat.cue) if beat.cue is not None else None,
                  occurrences[beat.occurrence] if beat.occurrence is not None else None)
        for beat in beats
    )
