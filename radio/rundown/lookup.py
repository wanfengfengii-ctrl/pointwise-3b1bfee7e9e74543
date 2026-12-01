from radio.transport import BusinessError, beat_range, invalid, text


def get_frozen_range(store, database, program, revision, start, end):
    program, revision = text(program, 'program'), text(revision, 'revision')
    start, end = beat_range(start, end)
    frozen = store.find(database, program, revision)
    if frozen is None:
        raise BusinessError(404, 'unknown_revision', 'Frozen rundown does not exist')
    if end > len(frozen.draft.beats):
        raise invalid('Requested range exceeds the frozen rundown')
    return frozen, frozen.draft.beats[start - 1:end]
