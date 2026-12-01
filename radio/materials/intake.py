from radio.materials.library import Asset
from radio.materials.validation import validate_asset_input
from radio.transport import transaction


def register_asset(library, payload):
    asset = Asset(*validate_asset_input(payload))
    with transaction(library.path) as database:
        return library.insert(database, asset)
