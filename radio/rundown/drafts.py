from dataclasses import dataclass

from radio.transport import beat_number, fields, integer, invalid, text


@dataclass(frozen=True)
class SourceRef:
    asset: str
    index: int

    @classmethod
    def parse(cls, payload):
        fields(payload, ('asset', 'index'))
        return cls(text(payload['asset'], 'asset'), integer(payload['index'], 'index', 0))


@dataclass(frozen=True)
class BeatDraft:
    beat: int
    host: SourceRef
    cue: SourceRef | None
    occurrence: str | None

    @classmethod
    def parse(cls, payload):
        fields(payload, ('beat', 'host'), ('cue', 'occurrence'))
        cue = payload.get('cue')
        occurrence = payload.get('occurrence')
        if (cue is None) != (occurrence is None):
            raise invalid('cue and occurrence must be supplied together')
        return cls(beat_number(payload['beat']), SourceRef.parse(payload['host']),
                   SourceRef.parse(cue) if cue is not None else None,
                   text(occurrence, 'occurrence') if occurrence is not None else None)


@dataclass(frozen=True)
class RundownDraft:
    program: str
    revision: str
    beats: tuple[BeatDraft, ...]


def normalize_draft(payload):
    fields(payload, ('program', 'revision', 'beats'))
    program = text(payload['program'], 'program')
    revision = text(payload['revision'], 'revision')
    if type(payload['beats']) is not list or not payload['beats']:
        raise invalid('beats must be a nonempty array')
    beats = sorted((BeatDraft.parse(item) for item in payload['beats']), key=lambda item: item.beat)
    if any(item.beat != position for position, item in enumerate(beats, 1)):
        raise invalid('A rundown must contain each beat from 1 through its length exactly once')
    return RundownDraft(program, revision, tuple(beats))
