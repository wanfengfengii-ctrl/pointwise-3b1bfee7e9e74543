from urllib.parse import urlsplit

import radio.air.notice as notice_desk
from tests.fixtures import RadioTest


class NoticeTests(RadioTest):
    def setUp(self):
        super().setUp()
        for asset, origin, samples in (('H', '主持底声', [0, 0]), ('C', '原通告录音', [20, 30]),
                                       ('D', '另一份通告录音', [20, 30]), ('W', '撤告录音', [30])):
            self.call('studio', '/intake', {'asset': asset, 'origin': origin, 'samples': samples})

    def notice(self, **overrides):
        return {'notice_id': 'N1', 'opening_beat': 1, 'occurrence': 'P',
                'withdrawal_tail': {'asset': 'W', 'index': 0}, **overrides}

    def publish(self, program='S', revision='R1', notice='default', cue='C', **expect):
        payload = {'program': program, 'revision': revision,
                   'beats': [dict(beat=index + 1, host={'asset': 'H', 'index': index},
                                  cue={'asset': cue, 'index': index}, occurrence='P')
                             for index in range(2)]}
        if notice == 'default':
            notice = self.notice()
        if notice is not None:
            payload['notice'] = notice
        return self.call('studio', '/publish', payload, **expect)

    def parts(self, beat, program='S', revision='R1'):
        exported = self.call('studio', '/frames', {'program': program, 'revision': revision,
                                                   'start': beat, 'end': beat})
        self.assertEqual(exported['frames'], [])
        return {part['role']: part for part in exported['notice_parts']}

    def receive(self, part, program='S', **expect):
        return self.call('air', '/notice-load', {'program': program, 'part': part}, **expect)

    def play(self, beat, program='S'):
        return self.call('air', '/advance', {'program': program, 'beat': beat})

    def silence(self, program='S', revision='R1'):
        occurrence = {'program': program, 'revision': revision, 'label': 'P'}
        return self.call('air', '/stop', {'program': program, 'occurrence': occurrence,
                                          'request_id': 'STOP1'})

    def notice_sources(self, receipt):
        return [source for source in receipt['sources'] if 'notice_id' in source]

    def test_publish_notice_identity_and_validation(self):
        issued = self.publish()
        self.assertEqual(issued['notice_id'], 'N1')
        self.assertEqual(self.publish(), issued)
        self.publish(notice=self.notice(notice_id='N2'), status=409, error='revision_conflict')
        self.publish(revision='R2', status=409, error='notice_conflict')
        self.assertNotIn('notice_id', self.publish(revision='R3', notice=None))
        for revision, notice, status, error in (
            ('R4', self.notice(opening_beat=2), 400, 'invalid_input'),
            ('R5', self.notice(occurrence='Q'), 400, 'invalid_input'),
            ('R6', self.notice(withdrawal_tail={'asset': 'C', 'index': 0}), 400, 'invalid_input'),
            ('R7', self.notice(withdrawal_tail={'asset': 'ABSENT', 'index': 0}), 404, 'unknown_asset'),
            ('R8', self.notice(withdrawal_tail={'asset': 'W', 'index': 1}), 400, 'invalid_input'),
        ):
            with self.subTest(revision=revision):
                self.publish(program='T', revision=revision, notice=notice,
                             status=status, error=error)
        self.call('studio', '/retire', {'asset': 'W'})
        self.publish(program='T', revision='R9', status=409, error='retired_asset')

    def test_frames_deliver_parts_and_loadout_conflicts(self):
        self.publish()
        opening = self.parts(1)['opening']
        self.assertEqual({key: opening[key] for key in ('program', 'revision', 'notice_id', 'role')},
                         {'program': 'S', 'revision': 'R1', 'notice_id': 'N1', 'role': 'opening'})
        self.assertEqual(opening['host'], {'asset': 'H', 'origin': '主持底声', 'index': 0, 'sample': 0})
        self.assertEqual(opening['cue'], {'asset': 'C', 'origin': '原通告录音', 'index': 0, 'sample': 20})
        self.assertEqual(opening['occurrence'], {'program': 'S', 'revision': 'R1', 'label': 'P'})
        tails = self.parts(2)
        self.assertEqual(set(tails), {'original_tail', 'withdrawal_tail'})
        self.assertEqual(tails['original_tail']['cue']['index'], 1)
        self.assertEqual(tails['withdrawal_tail']['cue'],
                         {'asset': 'W', 'origin': '撤告录音', 'index': 0, 'sample': 30})
        self.assertNotIn('host', tails['withdrawal_tail'])
        preview = self.call('studio', '/preview', {'program': 'S', 'revision': 'R1',
                                                   'start': 1, 'end': 2})
        self.assertEqual([beat['sound'] for beat in preview['beats']], [20, 30])
        self.call('studio', '/loadout', {'program': 'S', 'revision': 'R1', 'start': 1, 'end': 2,
                                         'air_port': urlsplit(self.urls['air']).port},
                  status=409, error='notice_loadout')

    def test_notice_load_confirmation_conflicts_and_beat_reservation(self):
        self.publish()
        opening, tails = self.parts(1)['opening'], self.parts(2)
        first = self.receive(tails['withdrawal_tail'])
        self.assertEqual(first['confirmation'], {'program': 'S', 'revision': 'R1',
                                                 'notice_id': 'N1', 'role': 'withdrawal_tail'})
        self.assertEqual(first['policy'], notice_desk.NOTICE_POLICY)
        self.assertFalse(first['ready'])
        self.assertEqual(self.receive(tails['withdrawal_tail'])['confirmation'],
                         first['confirmation'])
        ordinary = self.call('studio', '/frames', {'program': 'S', 'revision': 'R1',
                                                   'start': 1, 'end': 1})
        self.assertEqual(ordinary['frames'], [])
        foreign = self.call('studio', '/publish', {'program': 'S', 'revision': 'R0', 'beats': [
            dict(beat=index + 1, host={'asset': 'H', 'index': index},
                 cue={'asset': 'C', 'index': index}, occurrence='P') for index in range(2)]})
        self.assertNotIn('notice_id', foreign)
        frames = self.call('studio', '/frames', {'program': 'S', 'revision': 'R0',
                                                 'start': 1, 'end': 2})
        self.call('air', '/load', frames, status=409, error='notice_beat')
        self.receive({**opening, 'revision': 'R2'}, status=409, error='notice_conflict')
        self.receive({**tails['original_tail'], 'beat': 3}, status=409, error='notice_conflict')
        self.receive({**tails['original_tail'], 'role': 'sideways'}, status=400,
                     error='invalid_input')
        accepted = self.receive(opening)
        self.assertFalse(accepted['ready'])
        self.receive({**tails['original_tail'], 'cue': dict(tails['original_tail']['cue'],
                                                            asset='D', origin='另一份通告录音')},
                     status=409, error='notice_conflict')
        self.receive({**opening, 'cue': dict(opening['cue'], sample=21)},
                     status=409, error='notice_conflict')
        accepted = self.receive(tails['original_tail'])
        self.assertTrue(accepted['ready'])

    def test_ordinary_frame_blocks_notice_part(self):
        self.publish(notice=None)
        frames = self.call('studio', '/frames', {'program': 'S', 'revision': 'R1',
                                                 'start': 1, 'end': 2})
        self.call('air', '/load', frames)
        self.publish(program='T')
        opening = self.parts(1, program='T')['opening']
        self.receive(opening, status=400, error='invalid_input')
        self.call('studio', '/publish', {'program': 'S', 'revision': 'R2', 'beats': [
            dict(beat=index + 1, host={'asset': 'H', 'index': index},
                 cue={'asset': 'C', 'index': index}, occurrence='P') for index in range(2)],
            'notice': self.notice(notice_id='N2')})
        part = self.parts(1, revision='R2')['opening']
        self.receive(part, status=409, error='notice_beat')
        self.assertEqual(self.play(1)['sound'], 20)

    def run_notice_flow(self):
        occurrence = self.publish()['occurrences'][0]
        opening, tails = self.parts(1)['opening'], self.parts(2)
        first = self.receive(opening)
        policy = first['policy']
        self.assertFalse(first['ready'])
        self.assertEqual(self.play(1), {'status': 'waiting_for_notice', 'program': 'S', 'beat': 1})
        self.call('air', '/receipt', {'program': 'S', 'beat': 1}, status=404,
                  error='unknown_receipt')
        self.receive(tails['original_tail'])
        if policy == 'switch':
            self.assertEqual(self.play(1)['status'], 'waiting_for_notice')
            self.assertTrue(self.receive(tails['withdrawal_tail'])['ready'])
        start = self.play(1)
        self.assertEqual(start['sound'], 20)
        self.assertEqual([(source['notice_role'], source['asset'], source['index'])
                          for source in self.notice_sources(start)], [('opening', 'C', 0)])
        self.call('air', '/stop', {'program': 'S', 'occurrence': occurrence, 'request_id': 'REQ9'})
        self.reopen('air', times=1)
        self.assertEqual(self.receive(opening)['confirmation'], first['confirmation'])
        self.assertEqual(self.play(1), start)
        end = self.play(2)
        self.assertEqual(end['sound'], 30)
        expected_role = 'original_tail' if policy == 'original' else 'withdrawal_tail'
        expected_asset = 'C' if policy == 'original' else 'W'
        self.assertEqual([(source['notice_role'], source['asset'], source['index'])
                          for source in self.notice_sources(end)],
                         [(expected_role, expected_asset, 1 if policy == 'original' else 0)])
        edition = self.call('archive', '/seal', {'program': 'S', 'request_id': 'CLOSE1',
                                                 'start': 1, 'end': 2})
        self.assertEqual(edition['records'], [start, end])
        return policy

    def test_notice_flow_with_station_policy(self):
        self.assertEqual(self.run_notice_flow(), notice_desk.NOTICE_POLICY)

    def test_notice_flow_with_original_policy(self):
        saved = notice_desk.NOTICE_POLICY
        notice_desk.NOTICE_POLICY = 'original'
        try:
            self.assertEqual(self.run_notice_flow(), 'original')
        finally:
            notice_desk.NOTICE_POLICY = saved

    def test_stopped_before_open_plays_host_only(self):
        self.publish()
        self.silence()
        tails = self.parts(2)
        self.receive(tails['original_tail'])
        self.receive(self.parts(1)['opening'])
        for beat in (1, 2):
            receipt = self.play(beat)
            self.assertEqual(receipt['sound'], 0)
            self.assertEqual([source['asset'] for source in receipt['sources']], ['H'])
