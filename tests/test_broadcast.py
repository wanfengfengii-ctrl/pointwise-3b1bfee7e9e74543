from copy import deepcopy

from demo import receipt_summary, sample_range
from tests.fixtures import RadioTest


class BroadcastTests(RadioTest):
    def test_full_frame_collision_keeps_first_loaded_frame(self):
        self.seed()
        old = self.frames(1, 1)
        first = self.call('air', '/load', old)
        self.assertEqual(first, {'program': 'S', 'loaded': [{'program': 'S', 'revision': 'R1', 'beat': 1}]})
        self.assertEqual(self.call('air', '/load', old), first)

        self.call('studio', '/publish', {'program': 'S', 'revision': 'R2', 'beats': [
            {'beat': 1, 'host': {'asset': 'H', 'index': 1},
             'cue': {'asset': 'D', 'index': 0}, 'occurrence': 'P'}]})
        later = self.call('studio', '/frames', {**sample_range(1, 1), 'revision': 'R2'})
        original_preview = self.call('studio', '/preview', sample_range(1, 1))['beats'][0]
        other_preview = self.call('studio', '/preview', {**sample_range(1, 1), 'revision': 'R2'})['beats'][0]
        self.assertEqual((original_preview['sound'], other_preview['sound']), (100, 100))
        self.call('air', '/load', later, status=409, error='frame_conflict')

        changed = deepcopy(old)
        changed['frames'][0]['host']['sample'] = 71
        self.call('air', '/load', changed, status=409, error='frame_conflict')
        receipt = self.advance(1)
        self.assertEqual(receipt['revision'], 'R1')
        self.assertEqual(receipt['sound'], 100)
        self.assertEqual(receipt['sources'], original_preview['sources'])

    def test_gap_and_replay_head(self):
        self.seed()
        self.loadout(2, 2)
        before = self.call('air', '/advance', {'program': 'S', 'beat': 2}, status=409, error='not_next_beat')
        self.assertEqual(before['next_beat'], 1)
        self.assertEqual(self.advance(1), {'status': 'waiting_for_load', 'program': 'S', 'beat': 1})
        for beat in (1, 2):
            self.call('air', '/receipt', {'program': 'S', 'beat': beat}, status=404, error='unknown_receipt')
        self.loadout(1, 1)
        first = self.advance(1)
        self.assertEqual((first['beat'], first['sound'], first['sequence']), (1, 100, 1))
        self.assertEqual(self.advance(1), first)
        self.assertEqual(self.call('air', '/receipt', {'program': 'S', 'beat': 1}), first)
        second = self.advance(2)
        self.assertEqual((second['beat'], second['sound'], second['sequence']), (2, 100, 2))

    def test_load_batch_rolls_back_on_late_conflict(self):
        self.seed()
        self.loadout(2, 2)
        changed = self.frames(1, 2)
        changed['frames'][1]['cue']['sample'] = 51
        self.call('air', '/load', changed, status=409, error='frame_conflict')
        self.assertEqual(self.advance(1)['status'], 'waiting_for_load')
        self.loadout(1, 1)
        self.assertEqual(self.advance(1)['sequence'], 1)
        self.assertEqual(self.advance(2)['sequence'], 2)

    def test_stop_after_first_play_two_saturated_and_late_frame(self):
        occurrences = self.seed()
        preview = self.call('studio', '/preview', sample_range(1, 5))['beats']
        self.assertEqual([item['sound'] for item in preview], [100, 100, 100, 100, 80])
        queued = self.loadout(1, 3)
        self.assertEqual([entry['beat'] for entry in queued['loaded']], [1, 2, 3])
        self.assertEqual(self.call('air', '/load', self.frames(1, 3)), queued)
        late = self.frames(4, 5)
        first = self.advance(1)
        self.assertEqual(receipt_summary(first), {'beat': 1, 'sequence': 1, 'sound': 100,
                                                   'assets': ['H', 'C'], 'occurrences': ['P']})
        self.stop_server('studio')
        stopped = self.call('air', '/stop', self.stop_payload(occurrences['P']))
        self.assertEqual(stopped, {**self.stop_payload(occurrences['P']), 'status': 'stopped'})
        self.assertEqual(self.call('air', '/load', late)['loaded'], [
            {'program': 'S', 'revision': 'R1', 'beat': 4}, {'program': 'S', 'revision': 'R1', 'beat': 5}])
        for beat, expected_sound in ((2, 80), (3, 90), (4, 60)):
            with self.subTest(beat=beat):
                record = self.advance(beat)
                self.assertEqual((record['sound'], record['sequence']), (expected_sound, beat))
                self.assertEqual(record['sources'], [{'role': 'host', 'asset': 'H', 'origin': 'Morning host',
                                                      'index': beat - 1}])
                self.assertEqual(self.call('air', '/receipt', {'program': 'S', 'beat': beat}), record)
        self.assertEqual(receipt_summary(self.advance(5)), {'beat': 5, 'sequence': 5, 'sound': 80,
                                                            'assets': ['H', 'D'], 'occurrences': ['Q']})
        self.assertEqual(self.advance(1), first)

    def test_stop_replay_restart_initialize_and_exact_occurrence(self):
        occurrences = self.seed()
        self.loadout(1, 5)
        old = self.advance(1)
        stop_request = self.stop_payload(occurrences['P'])
        stop_receipt = self.call('air', '/stop', stop_request)
        self.reopen('air')
        self.assertEqual(self.call('air', '/stop', stop_request), stop_receipt)
        self.call('air', '/stop', self.stop_payload(occurrences['Q']), status=409, error='stop_request_conflict')
        other = {'program': 'T', 'revision': 'R1', 'label': 'P'}
        self.call('air', '/stop', self.stop_payload(other, 'OTHER'), status=400, error='invalid_input')
        self.call('air', '/stop', {'program': 'T', 'occurrence': other, 'request_id': 'REQ1'},
                  status=409, error='stop_request_conflict')
        self.assertEqual(self.call('air', '/stop', stop_request), stop_receipt)
        self.assertEqual(self.advance(1), old)
        self.assertEqual([self.advance(beat)['sound'] for beat in (2, 3, 4)], [80, 90, 60])
        distinct = self.advance(5)
        self.assertEqual(distinct['sound'], 80)
        self.assertEqual(distinct['sources'][1]['occurrence'], occurrences['Q'])

    def test_stop_before_arrival_and_cue_scope_validation(self):
        self.call('studio', '/intake', {'asset': 'H', 'origin': 'Host', 'samples': [-130]})
        self.call('studio', '/intake', {'asset': 'C', 'origin': 'Cue', 'samples': [60]})
        publication = self.call('studio', '/publish', {'program': 'S', 'revision': 'R1', 'beats': [
            {'beat': 1, 'host': {'asset': 'H', 'index': 0},
             'cue': {'asset': 'C', 'index': 0}, 'occurrence': 'P'}]})
        frame = self.frames(1, 1)
        misplaced = deepcopy(frame)
        misplaced['frames'][0]['occurrence']['revision'] = 'R2'
        self.call('air', '/load', misplaced, status=400, error='invalid_input')
        self.assertEqual(self.advance(1)['status'], 'waiting_for_load')
        self.stop_server('studio')
        self.call('air', '/stop', self.stop_payload(publication['occurrences'][0]))
        self.call('air', '/load', frame)
        receipt = self.advance(1)
        self.assertEqual(receipt['sound'], -100)
        self.assertEqual(receipt['sources'], [{'role': 'host', 'asset': 'H', 'origin': 'Host', 'index': 0}])
