from tests.fixtures import RadioTest


class ArchiveTests(RadioTest):
    def closing(self, start=1, end=2, request_id='CLOSE1'):
        return {'program': 'S', 'start': start, 'end': end, 'request_id': request_id}

    def test_seal_waits_for_real_receipts_and_uses_actual_sources(self):
        occurrences = self.seed()
        self.loadout(1, 2)
        first = self.advance(1)
        request = self.closing()
        waiting = self.call('archive', '/seal', request)
        self.assertEqual(waiting, {**request, 'status': 'waiting_for_receipts', 'missing': [{'start': 2, 'end': 2}]})
        self.call('archive', '/read', {'edition': 1}, status=404, error='unknown_edition')
        self.call('air', '/receipt', {'program': 'S', 'beat': 2}, status=404, error='unknown_receipt')
        self.call('air', '/stop', self.stop_payload(occurrences['P']))
        second = self.advance(2)
        self.assertEqual((first['sound'], second['sound']), (100, 80))
        self.assertEqual([source['asset'] for source in first['sources']], ['H', 'C'])
        self.assertEqual(second['sources'], [{'role': 'host', 'asset': 'H', 'origin': 'Morning host', 'index': 1}])
        edition = self.call('archive', '/seal', request)
        self.assertEqual(edition, {**request, 'edition': 1, 'status': 'sealed', 'records': [first, second]})
        self.assertEqual([record['sequence'] for record in edition['records']], [1, 2])
        self.assertEqual(self.call('archive', '/seal', request), edition)
        self.call('archive', '/seal', self.closing(end=1), status=409, error='seal_request_conflict')

    def test_read_original_after_new_rundown_and_restart_initialize(self):
        self.seed()
        self.loadout(1, 1)
        first = self.advance(1)
        request = self.closing(end=1)
        original = self.call('archive', '/seal', request)
        self.call('studio', '/intake', {'asset': 'NEW', 'origin': 'Evening replacement', 'samples': [-40]})
        self.call('studio', '/publish', {'program': 'S', 'revision': 'R2', 'beats': [
            {'beat': 1, 'host': {'asset': 'NEW', 'index': 0}}]})
        preview = self.call('studio', '/preview', {'program': 'S', 'revision': 'R2', 'start': 1, 'end': 1})
        self.assertEqual(preview['beats'][0]['sound'], -40)
        self.reopen('archive')
        self.reopen('air')
        self.stop_server('studio')
        self.call('archive', '/read', {'edition': 2}, status=404, error='unknown_edition')
        result = self.call('archive', '/read', {'edition': original['edition']})
        self.assertEqual(result, original)
        self.assertEqual(result['records'], [first])
        self.assertEqual(first['sequence'], 1)
        self.assertEqual(first['revision'], 'R1')
        self.assertEqual(self.call('archive', '/seal', request), original)

    def test_reconciliation_uses_only_requested_program_and_range(self):
        self.seed()
        self.loadout(1, 3)
        self.advance(1)
        self.advance(2)
        foreign = self.frames(3, 3)['frames'][0]
        foreign.update(program='T', beat=1, cue=None, occurrence=None)
        self.call('air', '/load', {'program': 'T', 'frames': [foreign]})
        other = self.call('air', '/advance', {'program': 'T', 'beat': 1})
        self.assertEqual(other['sequence'], 3)
        request = self.closing(start=2, end=4)
        waiting = self.call('archive', '/seal', request)
        self.assertEqual(waiting['missing'], [{'start': 3, 'end': 4}])
        third = self.advance(3)
        self.assertEqual(third['sequence'], 4)
        self.assertEqual(self.call('archive', '/seal', request)['missing'], [{'start': 4, 'end': 4}])
        sealed = self.call('archive', '/seal', self.closing(2, 3, 'CLOSE2'))
        self.assertEqual([(record['program'], record['beat'], record['sequence']) for record in sealed['records']],
                         [('S', 2, 2), ('S', 3, 4)])
