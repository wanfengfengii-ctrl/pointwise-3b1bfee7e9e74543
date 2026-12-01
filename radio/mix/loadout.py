from dataclasses import asdict, dataclass

from radio.materials.library import AssetLibrary
from radio.mix.stems import BeatStems, SourceSample, resolve_stems
from radio.rundown.cue_occurrences import CueOccurrence
from radio.rundown.lookup import get_frozen_range
from radio.transport import beat_number, fields, invalid, text, transaction


@dataclass(frozen=True)
class LoadFrame:
    stems: BeatStems

    def payload(self):
        return asdict(self.stems)

    def confirmation(self):
        return {'program': self.stems.program, 'revision': self.stems.revision, 'beat': self.stems.beat}


def build_load_frames(store, program, revision, start, end):
    with transaction(store.path, read_only=True) as database:
        frozen, beats = get_frozen_range(store, database, program, revision, start, end)
        return tuple(LoadFrame(stems) for stems in resolve_stems(AssetLibrary(store.path), database,
                                                                 frozen, beats))


def freeze_load_frame(program, payload):
    fields(payload, ('program', 'revision', 'beat', 'host'), ('cue', 'occurrence'))
    frame_program = text(payload['program'], 'frame.program')
    revision = text(payload['revision'], 'revision')
    if frame_program != program:
        raise invalid('Frame program does not match the load request')
    cue_data = payload.get('cue')
    occurrence_data = payload.get('occurrence')
    if (cue_data is None) != (occurrence_data is None):
        raise invalid('cue and occurrence must be supplied together')
    cue = None
    occurrence = None
    if cue_data is not None:
        cue = SourceSample.parse(cue_data)
        occurrence = CueOccurrence.parse(occurrence_data)
        if (occurrence.program, occurrence.revision) != (program, revision):
            raise invalid('Occurrence must belong to the frame program and revision')
    return LoadFrame(BeatStems(program, revision, beat_number(payload['beat']),
                               SourceSample.parse(payload['host']), cue, occurrence))
