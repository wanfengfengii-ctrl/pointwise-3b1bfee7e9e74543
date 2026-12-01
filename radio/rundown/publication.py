from radio.materials.library import AssetLibrary
from radio.rundown.cue_occurrences import bind_occurrences
from radio.rundown.drafts import normalize_draft
from radio.rundown.store import FrozenRundown
from radio.transport import BusinessError, invalid, transaction


def publish(store, payload):
    draft = normalize_draft(payload)
    library = AssetLibrary(store.path)
    with transaction(store.path) as database:
        old = store.find(database, draft.program, draft.revision)
        if old is not None:
            if old.draft != draft:
                raise BusinessError(409, 'revision_conflict', 'Revision already names a different rundown')
            return old
        occurrences = bind_occurrences(draft)
        assets = {}
        for beat in draft.beats:
            for reference in (beat.host, beat.cue):
                if reference is None:
                    continue
                if reference.asset not in assets:
                    assets[reference.asset] = library.require_referenceable(database, reference.asset)
                if reference.index >= len(assets[reference.asset].samples):
                    raise invalid(f'Beat {beat.beat} references a sample outside its asset')
        frozen = FrozenRundown(draft, occurrences)
        store.save(database, frozen)
        return frozen
