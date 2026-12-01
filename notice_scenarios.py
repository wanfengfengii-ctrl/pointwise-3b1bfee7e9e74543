import argparse
import json
import unittest

from tests.fixtures import RadioTest


class NoticeScenario(RadioTest):
    def publish(self, program, revision='R1', *, protected=True, original='C', service='studio'):
        for asset, origin, samples in (
            ('H', '主持底声', [0, 0]), ('C', '原通告录音', [20, 30]),
            ('D', '另一份通告录音', [20, 30]), ('W', '撤告录音', [30]),
        ):
            self.call(service, '/intake', dict(asset=asset, origin=origin, samples=samples))
        payload = {
            'program': program, 'revision': revision,
            'beats': [dict(beat=i + 1, host=dict(asset='H', index=i),
                           cue=dict(asset=original, index=i), occurrence='P') for i in range(2)],
        }
        if protected:
            payload['notice'] = dict(notice_id='N1', opening_beat=1, occurrence='P',
                                     withdrawal_tail=dict(asset='W', index=0))
        result = self.call(service, '/publish', payload)
        if protected:
            self.assertEqual(result['notice_id'], 'N1')
        return result['occurrences'][0]

    def export(self, program, start, end, revision='R1', service='studio'):
        return self.call(service, '/frames', dict(program=program, revision=revision, start=start, end=end))

    def play(self, program, beat):
        return self.call('air', '/advance', dict(program=program, beat=beat))

    def silence(self, occurrence):
        return self.call('air', '/stop', dict(program=occurrence['program'], occurrence=occurrence,
                                             request_id='stop-' + occurrence['program']))

    def receive(self, program, part, **expect):
        return self.call('air', '/notice-load', dict(program=program, part=part), **expect)

    def part_at(self, program, beat, service='studio', revision='R1'):
        exported = self.export(program, beat, beat, revision, service)
        self.assertEqual(exported['frames'], [])
        return {part['role']: part for part in exported['notice_parts']}

    def baseline(self):
        observations = {}
        for program, batched, stop_first in (
            ('early', False, False), ('batch', True, False), ('prestop', True, True),
        ):
            occurrence = self.publish(program, protected=False)
            if stop_first:
                self.silence(occurrence)
            if batched:
                initial = self.play(program, 1)
                self.call('air', '/load', self.export(program, 1, 2))
                opening = self.play(program, 1)
            else:
                self.call('air', '/load', self.export(program, 1, 1))
                initial = opening = self.play(program, 1)
                self.call('air', '/load', self.export(program, 2, 2))
            self.silence(occurrence)
            tail = self.play(program, 2)
            observations[program] = [initial['status'], opening['sound'], tail['sound'],
                                     [source['asset'] for source in tail['sources']]]
        self.assertEqual(observations, {
            'early': ['aired', 20, 0, ['H']],
            'batch': ['waiting_for_load', 20, 0, ['H']],
            'prestop': ['waiting_for_load', 0, 0, ['H']],
        })
        self.call('air', '/notice-load', {}, status=404, error='unknown_route')
        print(json.dumps(observations, sort_keys=True))

    def assert_notice_source(self, receipt, role, asset):
        sources = [source for source in receipt['sources'] if source.get('notice_id') == 'N1']
        self.assertEqual([(source['notice_role'], source['asset'], source['index']) for source in sources],
                         [(role, asset, 1 if role == 'original_tail' else 0)])

    def feature_after_open(self):
        self.publish('S', revision='R0', protected=False)
        ordinary = self.export('S', 1, 2, revision='R0')
        occurrence = self.publish('S')
        opening = self.part_at('S', 1)['opening']
        tails = self.part_at('S', 2)
        first = self.receive('S', opening)
        self.assertFalse(first['ready'])
        policy = first['policy']
        self.assertIn(policy, ('original', 'switch'))
        self.assertEqual(self.play('S', 1)['status'], 'waiting_for_notice')
        self.call('air', '/receipt', dict(program='S', beat=1), status=404)
        self.call('air', '/load', ordinary, status=409)

        factory, paths = self.services['studio']
        self.services['alternate'] = (factory, (paths[0].with_name('alternate.sqlite'),))
        self.start_server('alternate')
        self.publish('S', service='alternate', original='D')
        wrong_tail = self.part_at('S', 2, service='alternate')['original_tail']
        self.receive('S', wrong_tail, status=409)
        self.receive('S', {**tails['original_tail'], 'revision': 'R2'}, status=409)
        self.assertEqual(self.play('S', 1)['status'], 'waiting_for_notice')

        self.stop_server('studio')
        self.stop_server('alternate')
        accepted = self.receive('S', tails['original_tail'])
        self.assertEqual(accepted['ready'], policy == 'original')
        if policy == 'switch':
            self.assertEqual(self.play('S', 1)['status'], 'waiting_for_notice')
            self.assertTrue(self.receive('S', tails['withdrawal_tail'])['ready'])
        start = self.play('S', 1)
        self.assertEqual(start['sound'], 20)
        self.assert_notice_source(start, 'opening', 'C')
        self.silence(occurrence)
        self.reopen('air', times=1)
        self.assertEqual(self.receive('S', opening)['confirmation'], first['confirmation'])
        self.assertEqual(self.play('S', 1), start)
        close = dict(program='S', request_id='close-S', start=1, end=2)
        missing = self.call('archive', '/seal', close)
        self.assertEqual(missing['missing'], [dict(start=2, end=2)])
        end = self.play('S', 2)
        self.assertEqual(end['sound'], 30)
        if policy == 'original':
            self.assert_notice_source(end, 'original_tail', 'C')
        else:
            self.assert_notice_source(end, 'withdrawal_tail', 'W')
        self.assertEqual(self.call('air', '/receipt', dict(program='S', beat=2)), end)
        self.assertEqual(self.play('S', 2), end)
        edition = self.call('archive', '/seal', close)
        self.assertEqual(edition['records'], [start, end])
        self.reopen('archive', times=1)
        self.assertEqual(self.call('archive', '/read', dict(edition=edition['edition'])), edition)
        print(json.dumps(dict(policy=policy, records=edition['records']), ensure_ascii=False))

    def feature_before_open(self):
        occurrence = self.publish('T')
        self.silence(occurrence)
        tails = self.part_at('T', 2)
        self.receive('T', tails['original_tail'])
        opening = self.part_at('T', 1)['opening']
        self.receive('T', opening)
        for beat in (1, 2):
            receipt = self.play('T', beat)
            self.assertEqual(receipt['sound'], 0)
            self.assertEqual([source['asset'] for source in receipt['sources']], ['H'])


def main():
    parser = argparse.ArgumentParser(description='两拍通告的本地请求演练')
    parser.add_argument('mode', choices=('baseline', 'feature'))
    mode = parser.parse_args().mode
    cases = ('baseline',) if mode == 'baseline' else ('feature_after_open', 'feature_before_open')
    suite = unittest.TestSuite(NoticeScenario(case) for case in cases)
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
