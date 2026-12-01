from dataclasses import asdict, dataclass

from radio.mix.stems import BeatStems


@dataclass(frozen=True)
class RenderedBeat:
    program: str
    revision: str
    beat: int
    sound: int
    sources: tuple[dict, ...]


def clamp_sample(value):
    return max(-100, min(100, value))


def render_beat(stems: BeatStems, *, include_cue=True):
    total = stems.host.sample
    sources = [stems.host.provenance('host')]
    if include_cue and stems.cue is not None:
        total += stems.cue.sample
        sources.append({**stems.cue.provenance('cue'), 'occurrence': asdict(stems.occurrence)})
    return RenderedBeat(stems.program, stems.revision, stems.beat, clamp_sample(total), tuple(sources))
