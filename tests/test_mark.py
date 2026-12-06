from tests.fixtures import DISCONNECTED, DeskTestCase
from tests.http_client import mark_request, receipt_request


class MarkTests(DeskTestCase):
    def test_rejected_mark_keeps_sequence(self):
        frame = self.claim(self.publish()['release_id'])['frame_id']
        self.assertEqual(self.expect(mark_request(frame, 'wrong', 'front', [0, 2]), 422)['error'], 'outside_pattern')
        self.expect(receipt_request(frame, 'wrong'), 404)
        receipt = self.mark(frame, 'right', [0, 1])
        self.assertEqual(receipt['actual_sequence'], 1)
        self.assertEqual(receipt['canonical_cell'], [0, 1])

    def test_sparse_grid(self):
        frame = self.claim(self.publish()['release_id'], face='back')['frame_id']
        for request_id, cell in [('outside', [0, 5]), ('empty', [0, 2]), ('boolean', [0, True])]:
            with self.subTest(cell=cell):
                self.expect(mark_request(frame, request_id, 'front', cell), 422)
                self.expect(receipt_request(frame, request_id), 404)
        mark = self.mark(frame, 'right', [0, 3])
        self.assertEqual((mark['actual_sequence'], mark['canonical_cell']), (1, [0, 1]))

    def test_sequence_scope(self):
        release_id = self.publish()['release_id']
        first = self.claim(release_id, 'first')['frame_id']
        second = self.claim(release_id, 'second')['frame_id']
        self.assertEqual(self.mark(first, 'mark', [0, 1])['actual_sequence'], 1)
        self.expect(mark_request(second, 'bad', 'front', [0, 2]), 422)
        self.expect(receipt_request(second, 'bad'), 404)
        self.assertEqual(self.mark(second, 'mark', [0, 1])['actual_sequence'], 1)
        self.assertEqual(self.mark(first, 'next', [1, 4])['actual_sequence'], 2)
        self.assertEqual(self.mark(second, 'next', [1, 4])['actual_sequence'], 2)

    def test_replay_after_lost_reply(self):
        frame = self.claim(self.publish()['release_id'])['frame_id']
        request = mark_request(frame, 'lost', 'front', [0, 1])
        self.desk.drop_reply(frame, 'lost')
        with self.assertRaises(DISCONNECTED):
            self.desk.deliver(request)
        self.desk.wait_dropped(frame, 'lost')
        first = self.expect(receipt_request(frame, 'lost'), 200)
        self.desk.restart()
        self.assertEqual(self.expect(request, 200), first)
        changed = self.expect(mark_request(frame, 'lost', 'front', [1, 4]), 409)
        self.assertEqual(changed['error'], 'receipt_conflict')
        occupied = self.expect(mark_request(frame, 'duplicate', 'front', [0, 1]), 409)
        self.assertEqual(occupied['error'], 'occupied_hole')
        self.expect(receipt_request(frame, 'duplicate'), 404)
        second = self.mark(frame, 'next', [1, 4])
        self.assertEqual((first['actual_sequence'], second['actual_sequence']), (1, 2))
        self.assertEqual(self.expect(receipt_request(frame, 'lost'), 200), first)

    def test_receipt_lookup(self):
        frame = self.claim(self.publish()['release_id'])['frame_id']
        request_id = '纸单/一'
        lookup = receipt_request(frame, request_id)
        self.expect(lookup, 404)
        receipt = self.mark(frame, request_id, [0, 1])
        self.assertEqual(self.expect(lookup, 200), receipt)
        self.desk.restart()
        self.assertEqual(self.expect(lookup, 200), receipt)
        self.assertEqual(self.mark(frame, request_id, [0, 1]), receipt)
        self.assertEqual(self.expect(mark_request(frame, request_id, 'front', [0, True]), 409)['error'], 'receipt_conflict')
        self.expect(receipt_request('unknown-frame', request_id), 404)

    def test_commit_gate(self):
        frame = self.claim(self.publish()['release_id'])['frame_id']
        request = mark_request(frame, 'pending', 'front', [0, 1])
        self.desk.arm_pause(frame, 'pending')
        self.desk.drop_reply(frame, 'pending')
        pending = self.desk.begin_delivery(request)
        try:
            self.desk.wait_paused(frame, 'pending')
            self.expect(receipt_request(frame, 'pending'), 404)
        finally:
            self.desk.release_mark(frame, 'pending')
        with self.assertRaises(DISCONNECTED):
            pending.result(timeout=10)
        self.desk.wait_dropped(frame, 'pending')
        original = self.expect(receipt_request(frame, 'pending'), 200)
        self.assertEqual((original['canonical_cell'], original['actual_sequence']), ([0, 1], 1))
        self.desk.restart()
        self.assertEqual(self.expect(receipt_request(frame, 'pending'), 200), original)
        self.assertEqual(self.expect(request, 200), original)

    def test_wrong_desk(self):
        frame = self.claim(self.publish()['release_id'])['frame_id']
        rejected = self.expect(mark_request(frame, 'wrong', 'back', [0, 1]), 409)
        self.assertEqual(rejected['error'], 'wrong_desk')
        self.expect(receipt_request(frame, 'wrong'), 404)
        self.assertEqual(self.mark(frame, 'right', [0, 1])['actual_sequence'], 1)
        self.expect(mark_request('unknown', 'missing', 'front', [0, 1]), 404)

    def test_competing_first_marks(self):
        frame = self.claim(self.publish()['release_id'])['frame_id']
        requests = [mark_request(frame, key, 'front', [0, 1]) for key in ('one', 'two')]
        pending = [self.desk.begin_delivery(request) for request in requests]
        responses = [result.result(timeout=10) for result in pending]
        self.assertEqual(sorted(status for status, _ in responses), [200, 409])
        for request, (status, body) in zip(requests, responses):
            request_id = request.body['request_id']
            if status == 200:
                self.assertEqual(body['actual_sequence'], 1)
                self.assertEqual(self.expect(receipt_request(frame, request_id), 200), body)
            else:
                self.assertEqual(body['error'], 'occupied_hole')
                self.expect(receipt_request(frame, request_id), 404)
        self.assertEqual(self.mark(frame, 'other-hole', [1, 4])['actual_sequence'], 2)
