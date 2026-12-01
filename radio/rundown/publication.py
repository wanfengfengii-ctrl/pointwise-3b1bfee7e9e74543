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
        if draft.notice is not None and store.program_has_notice(database, draft.program):
            raise BusinessError(409, 'notice_conflict', 'Program already has a published notice')
        assets = {}
        for beat in draft.beats:
            for reference in (beat.host, beat.cue):
                if reference is None:
                    continue
                if reference.asset not in assets:
                    assets[reference.asset] = library.require_referenceable(database, reference.asset)
                if reference.index >= len(assets[reference.asset].samples):
                    raise invalid(f'Beat {beat.beat} references a sample outside its asset')
        if draft.notice is not None:
            notice = draft.notice
            reference = notice.withdrawal_tail
            if reference.asset not in assets:
                assets[reference.asset] = library.require_referenceable(database, reference.asset)
            if reference.index >= len(assets[reference.asset].samples):
                raise invalid('The notice withdrawal tail references a sample outside its asset')
            cue_assets = {beat.occurrence: beat.cue.asset for beat in draft.beats
                          if beat.cue is not None}
            if reference.asset == cue_assets[notice.occurrence]:
                raise invalid('The notice withdrawal tail must be independent of the occurrence')
        frozen = FrozenRundown(draft, occurrences)
        store.save(database, frozen)
        return frozen
