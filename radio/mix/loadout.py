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


def build_frame_package(store, program, revision, start, end):
    with transaction(store.path, read_only=True) as database:
        frozen, beats = get_frozen_range(store, database, program, revision, start, end)
        library = AssetLibrary(store.path)
        stems = resolve_stems(library, database, frozen, beats)
        notice = frozen.draft.notice
        if notice is None:
            return tuple(LoadFrame(item) for item in stems), ()
        notice_beats = {notice.opening_beat, notice.opening_beat + 1}
        ordinary = tuple(LoadFrame(item) for item in stems if item.beat not in notice_beats)
        return ordinary, _notice_parts(frozen, library, database,
                                       {item.beat: item for item in stems})


def _notice_parts(frozen, library, database, stems_by_beat):
    notice = frozen.draft.notice
    base = {'program': frozen.draft.program, 'revision': frozen.draft.revision,
            'notice_id': notice.notice_id}
    parts = []
    opening = stems_by_beat.get(notice.opening_beat)
    if opening is not None:
        parts.append({**base, 'role': 'opening', 'beat': opening.beat,
                      'host': asdict(opening.host), 'cue': asdict(opening.cue),
                      'occurrence': asdict(opening.occurrence)})
    tail = stems_by_beat.get(notice.opening_beat + 1)
    if tail is not None:
        parts.append({**base, 'role': 'original_tail', 'beat': tail.beat,
                      'host': asdict(tail.host), 'cue': asdict(tail.cue),
                      'occurrence': asdict(tail.occurrence)})
        reference = notice.withdrawal_tail
        asset = library.get(database, reference.asset)
        if asset is None:
            raise RuntimeError('Frozen rundown lost a referenced asset')
        withdrawal = SourceSample(asset.asset, asset.origin, reference.index,
                                  asset.samples[reference.index])
        parts.append({**base, 'role': 'withdrawal_tail', 'beat': tail.beat,
                      'cue': asdict(withdrawal)})
    return tuple(parts)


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
