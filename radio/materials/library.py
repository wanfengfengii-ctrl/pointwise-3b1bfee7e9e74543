from dataclasses import dataclass
import json

from radio.transport import BusinessError, encode, transaction


@dataclass(frozen=True)
class Asset:
    asset: str
    origin: str
    samples: tuple[int, ...]
    retired: bool = False

    def summary(self):
        return {'asset': self.asset, 'origin': self.origin,
                'sample_count': len(self.samples), 'retired': self.retired}


class AssetLibrary:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        with transaction(self.path) as database:
            database.execute('''
                CREATE TABLE IF NOT EXISTS assets (
                    asset TEXT PRIMARY KEY,
                    origin TEXT NOT NULL,
                    samples TEXT NOT NULL,
                    retired INTEGER NOT NULL DEFAULT 0 CHECK (retired IN (0, 1))
                )
            ''')

    def insert(self, database, asset):
        old = self.get(database, asset.asset)
        if old is not None:
            if (old.origin, old.samples) != (asset.origin, asset.samples):
                raise BusinessError(409, 'asset_conflict', 'Asset number already has different content')
            return old
        database.execute('INSERT INTO assets (asset, origin, samples) VALUES (?, ?, ?)',
                         (asset.asset, asset.origin, encode(asset.samples)))
        return asset

    def get(self, database, number):
        row = database.execute('SELECT * FROM assets WHERE asset = ?', (number,)).fetchone()
        if row is None:
            return None
        return Asset(row['asset'], row['origin'], tuple(json.loads(row['samples'])),
                     bool(row['retired']))

    def require_referenceable(self, database, number):
        asset = self.get(database, number)
        if asset is None:
            raise BusinessError(404, 'unknown_asset', 'Asset does not exist', asset=number)
        if asset.retired:
            raise BusinessError(409, 'retired_asset', 'Asset is closed to new references', asset=number)
        return asset

    def mark_retired(self, database, number):
        updated = database.execute('UPDATE assets SET retired = 1 WHERE asset = ?', (number,))
        if updated.rowcount == 0:
            raise BusinessError(404, 'unknown_asset', 'Asset does not exist', asset=number)
        return self.get(database, number)
