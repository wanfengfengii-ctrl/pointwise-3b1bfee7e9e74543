from radio.materials.library import AssetLibrary
from radio.mix.render import render_beat
from radio.mix.stems import resolve_stems
from radio.rundown.lookup import get_frozen_range
from radio.transport import transaction


def preview(store, program, revision, start, end):
    with transaction(store.path, read_only=True) as database:
        frozen, beats = get_frozen_range(store, database, program, revision, start, end)
        stems = resolve_stems(AssetLibrary(store.path), database, frozen, beats)
        return tuple(render_beat(beat) for beat in stems)
