from dataclasses import dataclass

from radio.transport import MAX_BEAT, beat_number, fields, integer, invalid, text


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
class NoticeDraft:
    notice_id: str
    opening_beat: int
    occurrence: str
    withdrawal_tail: SourceRef

    @classmethod
    def parse(cls, payload):
        fields(payload, ('notice_id', 'opening_beat', 'occurrence', 'withdrawal_tail'))
        return cls(text(payload['notice_id'], 'notice.notice_id'),
                   integer(payload['opening_beat'], 'notice.opening_beat', 1, MAX_BEAT),
                   text(payload['occurrence'], 'notice.occurrence'),
                   SourceRef.parse(payload['withdrawal_tail']))


@dataclass(frozen=True)
class RundownDraft:
    program: str
    revision: str
    beats: tuple[BeatDraft, ...]
    notice: NoticeDraft | None = None


def normalize_draft(payload):
    fields(payload, ('program', 'revision', 'beats'), ('notice',))
    program = text(payload['program'], 'program')
    revision = text(payload['revision'], 'revision')
    if type(payload['beats']) is not list or not payload['beats']:
        raise invalid('beats must be a nonempty array')
    beats = sorted((BeatDraft.parse(item) for item in payload['beats']), key=lambda item: item.beat)
    if any(item.beat != position for position, item in enumerate(beats, 1)):
        raise invalid('A rundown must contain each beat from 1 through its length exactly once')
    notice = None
    if payload.get('notice') is not None:
        notice = NoticeDraft.parse(payload['notice'])
        if notice.opening_beat >= len(beats):
            raise invalid('A notice opening beat must be followed by its tail beat in the rundown')
        for beat in (beats[notice.opening_beat - 1], beats[notice.opening_beat]):
            if beat.cue is None or beat.occurrence != notice.occurrence:
                raise invalid('Notice beats must carry the named cue occurrence on adjacent beats')
    return RundownDraft(program, revision, tuple(beats), notice)
