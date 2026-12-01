from dataclasses import dataclass

from radio.rundown.drafts import RundownDraft
from radio.transport import fields, invalid, text


@dataclass(frozen=True)
class CueOccurrence:
    program: str
    revision: str
    label: str

    @classmethod
    def parse(cls, payload):
        fields(payload, ('program', 'revision', 'label'))
        return cls(text(payload['program'], 'occurrence.program'),
                   text(payload['revision'], 'occurrence.revision'),
                   text(payload['label'], 'occurrence.label'))


def bind_occurrences(draft: RundownDraft):
    assets_by_label = {}
    for beat in draft.beats:
        if beat.cue is None:
            continue
        label = beat.occurrence
        previous = assets_by_label.setdefault(label, beat.cue.asset)
        if previous != beat.cue.asset:
            raise invalid('One cue occurrence cannot refer to different assets')
    return tuple(CueOccurrence(draft.program, draft.revision, label) for label in assets_by_label)
