from demo import sample_range
from tests.fixtures import RadioTest


class PrepareTests(RadioTest):
    def register(self, asset, samples, origin=None, **expectation):
        return self.call('studio', '/intake', {'asset': asset, 'origin': origin or asset, 'samples': samples},
                         **expectation)

    def publish(self, beats, revision='R1', **expectation):
        return self.call('studio', '/publish', {'program': 'S', 'revision': revision, 'beats': beats},
                         **expectation)

    def preview(self, start, end, revision='R1', **expectation):
        return self.call('studio', '/preview', {**sample_range(start, end), 'revision': revision},
                         **expectation)

    def host(self, beat, asset='H', index=0):
        return {'beat': beat, 'host': {'asset': asset, 'index': index}}

    def with_cue(self, beat, asset='C', label='P', index=0):
        return {**beat, 'cue': {'asset': asset, 'index': index}, 'occurrence': label}

    def test_preview_saturated_mix_and_provenance(self):
        occurrences = self.seed()
        preview = self.preview(2, 2)['beats']
        self.assertEqual(preview, [{'program': 'S', 'revision': 'R1', 'beat': 2, 'sound': 100,
                                    'sources': [{'role': 'host', 'asset': 'H', 'origin': 'Morning host', 'index': 1},
                                                {'role': 'cue', 'asset': 'C', 'origin': 'Director cue', 'index': 0,
                                                 'occurrence': occurrences['P']}]}])

    def test_asset_identity(self):
        self.assertEqual(self.register('H', [80], 'Host take')['asset'], 'H')
        self.assertEqual(self.register('J', [80], 'Second take')['asset'], 'J')
        self.publish([self.host(1), self.host(2, 'J')])
        beats = self.preview(1, 2)['beats']
        self.assertEqual([beat['sound'] for beat in beats], [80, 80])
        self.assertEqual([(beat['sources'][0]['asset'], beat['sources'][0]['origin']) for beat in beats],
                         [('H', 'Host take'), ('J', 'Second take')])

    def test_intake_validation_and_conflict(self):
        self.register('H', [80])
        for samples in ([], [True], [2.5], ['80']):
            with self.subTest(samples=samples):
                self.register('H', samples, status=400, error='invalid_input')
        self.register('H', [81], status=409, error='asset_conflict')
        self.register('H', [80], 'Different origin', status=409, error='asset_conflict')
        self.publish([self.host(1)])
        self.assertEqual(self.preview(1, 1)['beats'][0]['sound'], 80)

    def test_occurrence_identity_and_binding(self):
        self.register('H', [80])
        self.register('C', [50])
        self.register('D', [50])
        beats = [self.with_cue(self.host(1)), self.with_cue(self.host(2)),
                 self.with_cue(self.host(3), label='Q')]
        frozen = self.publish(beats)
        expected = [{'program': 'S', 'revision': 'R1', 'label': label} for label in ('P', 'Q')]
        self.assertEqual(frozen['occurrences'], expected)
        sources = [beat['sources'][1] for beat in self.preview(1, 3)['beats']]
        self.assertEqual([source['occurrence'] for source in sources], [expected[0], expected[0], expected[1]])
        self.assertEqual([source['asset'] for source in sources], ['C', 'C', 'C'])
        self.publish([beats[0], self.with_cue(self.host(2), asset='D')], revision='R2',
                     status=400, error='invalid_input')
        self.preview(1, 1, 'R2', status=404, error='unknown_revision')

    def test_mix_edges_and_optional_cue(self):
        self.register('H', [120, -120, 80, -120, 20, 20])
        self.register('C', [-50, 50, 0])
        self.publish([self.with_cue(self.host(1, index=0)), self.with_cue(self.host(2, index=1), index=1),
                      self.with_cue(self.host(3, index=2), index=1), self.host(4, index=3),
                      self.with_cue(self.host(5, index=4), index=2), self.host(6, index=5)])
        result = self.preview(1, 6)
        self.assertEqual([beat['sound'] for beat in result['beats']], [70, -70, 100, -100, 20, 20])
        self.assertEqual([len(beat['sources']) for beat in result['beats']], [2, 2, 2, 1, 2, 1])
        self.assertEqual(result['beats'][4]['sources'][1]['occurrence']['label'], 'P')
        self.assertEqual(self.preview(1, 6), result)
        for start, end in ((0, 1), (3, 2), (1, 7), (True, 1)):
            with self.subTest(start=start, end=end):
                self.preview(start, end, status=400, error='invalid_input')

    def test_atomic_publish_preserves_frozen_rundown(self):
        self.register('H', [80, 30])
        self.publish([self.host(1)])
        original = self.preview(1, 1)
        self.publish([self.host(1), self.host(2, 'ABSENT')], 'R2', status=404, error='unknown_asset')
        self.preview(1, 1, 'R2', status=404, error='unknown_revision')
        self.publish([self.host(1), self.host(2, index=2)], 'R3', status=400, error='invalid_input')
        self.preview(1, 1, 'R3', status=404, error='unknown_revision')
        self.publish([self.host(1, index=1)], status=409, error='revision_conflict')
        self.assertEqual(self.preview(1, 1), original)

    def test_retired_source_and_restart_initialize(self):
        self.register('H', [80])
        draft = [self.host(1)]
        issued = self.publish(draft)
        original = self.preview(1, 1)
        retired = self.call('studio', '/retire', {'asset': 'H'})
        self.assertTrue(retired['retired'])
        self.assertEqual(self.call('studio', '/retire', {'asset': 'H'}), retired)
        self.call('studio', '/retire', {'asset': 'ABSENT'}, status=404, error='unknown_asset')
        self.register('J', [40])
        self.reopen('studio')
        self.assertEqual(self.publish(draft), issued)
        self.assertEqual(self.preview(1, 1), original)
        self.assertEqual(self.register('H', [80]), retired)
        self.publish(draft, 'R2', status=409, error='retired_asset')
        self.publish([self.host(1, 'J')], 'R3')
        self.assertEqual(self.preview(1, 1, 'R3')['beats'][0]['sound'], 40)
