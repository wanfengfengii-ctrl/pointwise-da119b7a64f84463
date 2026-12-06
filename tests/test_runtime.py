import json

from tests.fixtures import DISCONNECTED, ROOT, DeskTestCase
from tests.http_client import Request, course_pieces_request, finish_request, frame_path, mark_request, receipt_request


class RuntimeTests(DeskTestCase):
    def test_sample_workday(self):
        prepare, execute, deliver = [
            json.loads((ROOT / 'samples' / f'{step}.json').read_text(encoding='utf-8'))
            for step in ('prepare', 'execute', 'deliver')
        ]
        back = self.start_desk('back')
        desks = {'front': self.desk, 'back': back}
        expected = {
            'front': {
                'guidance': [[0, 1], [1, 4]], 'missing': [[1, 4]],
                'canonical': [[0, 1], [1, 4]], 'sequences': [1, 2],
            },
            'back': {
                'guidance': [[0, 3], [1, 0]], 'missing': [[0, 1]],
                'canonical': [[1, 4], [0, 1]], 'sequences': [1, 2],
            },
        }
        downstream_expected = {
            'front': {'canonical': [[0, 1], [1, 4]], 'desk': [[0, 1], [1, 4]], 'deviations': []},
            'back': {'canonical': [[1, 4], [0, 1]], 'desk': [[1, 0], [0, 3]], 'deviations': [1, 2]},
        }
        actual = {}
        downstream = {}
        for claim_body in prepare['claims']:
            desk_id = claim_body['desk_id']
            desk = desks[desk_id]
            pattern = self.expect(Request('POST', '/releases', prepare['release']), 201, desk=desk)
            claim = self.expect(Request('POST', '/frames', dict(
                claim_body, release_id=pattern['release_id'],
            )), 201, desk=desk)
            self.assertEqual(claim['face'], claim_body['face'])
            frame = claim['frame_id']
            marks = [Request('POST', frame_path(frame, 'marks'), body) for body in execute[desk_id]]
            finish = Request('POST', frame_path(frame, 'finish'), deliver[desk_id])
            first = self.expect(marks[0], 200, desk=desk)
            missing = self.expect(finish, 409, desk=desk)
            second = self.expect(marks[1], 200, desk=desk)
            receipts = [first, second]
            piece = self.expect(finish, 200, desk=desk)
            piece_id = piece['piece_id']
            roster = self.expect(course_pieces_request(prepare['release']['course_id']), 200, desk=desk)
            self.assertEqual(roster['piece_ids'], [piece_id])
            self.assertEqual(piece['release_id'], pattern['release_id'])
            self.assertEqual([row['receipt'] for row in piece['sources']], receipts)
            for receipt in receipts:
                lookup = receipt_request(frame, receipt['request_id'])
                self.assertEqual(self.expect(lookup, 200, desk=desk), receipt)
                self.assertEqual((receipt['desk_id'], receipt['face']), (desk_id, claim_body['face']))
            review = self.expect(Request('GET', f'/reviews/{piece_id}'), 200, desk=desk)
            self.assertEqual(review['suggested'], [[0, 1], [1, 4]])
            self.assertEqual(review['actual'], downstream_expected[desk_id]['canonical'])
            self.assertEqual(self.expect(Request('GET', f'/pieces/{piece_id}'), 200, desk=desk), piece)
            actual[desk_id] = {
                'guidance': [step['desk_cell'] for step in claim['guidance']],
                'missing': missing['missing'],
                'canonical': [receipt['canonical_cell'] for receipt in receipts],
                'sequences': [receipt['actual_sequence'] for receipt in receipts],
            }
            downstream[desk_id] = {
                'canonical': [row['canonical_cell'] for row in piece['sources']],
                'desk': [row['desk_cell'] for row in piece['sources']],
                'deviations': review['deviations'],
            }
        self.assertEqual(actual, expected)
        self.assertEqual(downstream, downstream_expected)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 't7.reverse_missing',
            'input': {'prepare': prepare, 'execute': execute, 'deliver': deliver},
            'expected': expected,
            'actual': actual,
            'downstream_expected': downstream_expected,
            'downstream_actual': downstream,
            'code_paths': [
                'app/bench/guidance.py', 'app/bench/mounts.py', 'app/marks/recording.py',
                'app/finish/inspection.py', 'app/finish/provenance.py', 'app/review/sequence.py',
            ],
            'oracle': 'At width five, front columns 1 and 4 appear at back columns 3 and 0. Back does the second suggested hole first, leaving [0,1] and reversing both review positions. Front uses the suggested order.',
        }, sort_keys=True), flush=True)

    def test_restart_init(self):
        course_id = '木作练习'
        release = self.publish(course_id=course_id)
        claim = self.claim(release['release_id'], face='back')
        frame = claim['frame_id']
        first = self.mark(frame, 'first', [1, 0])
        self.mark(frame, 'second', [0, 3])
        piece = self.finish(frame)
        piece_id = piece['piece_id']
        review_request = Request('GET', f'/reviews/{piece_id}')
        review = self.expect(review_request, 200)
        self.assertEqual(review['deviations'], [1, 2])
        latest = self.publish(course_id=course_id, required=[[0, 0]], suggested=[[0, 0]])
        for _ in range(2):
            self.desk.restart()
            self.assertEqual(self.claim(release['release_id'], face='back'), claim)
            self.assertEqual(self.expect(receipt_request(frame, 'first'), 200), first)
            self.assertEqual(self.expect(Request('GET', f'/pieces/{piece_id}'), 200), piece)
            self.assertEqual(self.expect(review_request, 200), review)
        self.assertEqual(self.expect(course_pieces_request(course_id), 200)['piece_ids'], [piece_id])
        next_frame = self.claim(latest['release_id'], 'next', 'back')['frame_id']
        mark = self.mark(next_frame, 'one', [0, 4])
        self.assertEqual(mark['canonical_cell'], [0, 0])
        self.assertEqual(mark['actual_sequence'], 1)
        next_piece = self.finish(next_frame)
        self.assertEqual(next_piece['release_id'], latest['release_id'])
        self.assertEqual(self.expect(course_pieces_request(course_id), 200)['piece_ids'], [
            piece_id, next_piece['piece_id'],
        ])

    def test_stopped_request_can_be_redelivered(self):
        frame = self.claim(self.publish()['release_id'])['frame_id']
        original = mark_request(frame, 'held', 'front', [0, 1])
        self.desk.arm_pause(frame, 'held')
        pending = self.desk.begin_delivery(original)
        self.desk.wait_paused(frame, 'held')
        self.expect(receipt_request(frame, 'held'), 404)
        process = self.desk.process
        self.desk.stop()
        self.assertIsNotNone(process.poll())
        with self.assertRaises(DISCONNECTED):
            pending.result(timeout=10)
        self.desk.start()
        self.expect(receipt_request(frame, 'held'), 404)
        self.desk.release_mark(frame, 'held')
        recorded = self.expect(original, 200)
        self.assertEqual((recorded['actual_sequence'], recorded['desk_cell']), (1, [0, 1]))
        self.assertEqual(self.expect(receipt_request(frame, 'held'), 200), recorded)
