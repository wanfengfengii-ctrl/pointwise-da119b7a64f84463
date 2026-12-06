from tests.fixtures import DeskTestCase
from tests.http_client import Request, course_pieces_request, finish_request, receipt_request


class DeliveryTests(DeskTestCase):
    def test_finish_after_missing_hole(self):
        frame = self.claim(self.publish()['release_id'])['frame_id']
        first = self.mark(frame, 'first', [0, 1])
        error = self.expect(finish_request(frame, 'finish'), 409)
        self.assertEqual((error['error'], error['missing']), ('missing_holes', [[1, 4]]))
        self.assertEqual(self.expect(receipt_request(frame, 'first'), 200), first)
        second = self.mark(frame, 'second', [1, 4])
        piece = self.finish(frame)
        self.assertEqual([item['receipt'] for item in piece['sources']], [first, second])
        self.assertEqual([item['actual_sequence'] for item in piece['sources']], [1, 2])
        self.expect(finish_request('unknown-frame', 'finish'), 404)

    def test_reverse_missing(self):
        release = self.publish()
        frame = self.claim(release['release_id'], face='back')['frame_id']
        first = self.mark(frame, 'early', [1, 0])
        rejected = self.expect(finish_request(frame, 'same'), 409)
        self.assertEqual(rejected['missing'], [[0, 1]])
        second = self.mark(frame, 'late', [0, 3])
        piece = self.finish(frame, 'same')
        self.assertEqual((piece['face'], piece['desk_id']), ('back', 'front'))
        self.assertEqual([item['canonical_cell'] for item in piece['sources']], [[1, 4], [0, 1]])
        self.assertEqual([item['desk_cell'] for item in piece['sources']], [[1, 0], [0, 3]])
        self.assertEqual([item['receipt'] for item in piece['sources']], [first, second])

    def test_retry_issuance(self):
        release = self.publish(suggested=[[1, 4], [0, 1]])
        frame = self.claim(release['release_id'])['frame_id']
        request = finish_request(frame, 'original-finish')
        self.assertEqual(self.expect(request, 409)['missing'], [[1, 4], [0, 1]])
        first = self.mark(frame, 'first', [0, 1])
        second = self.mark(frame, 'second', [1, 4])
        piece = self.expect(request, 200)
        self.assertEqual(piece['request_id'], 'original-finish')
        self.assertEqual([row['receipt'] for row in piece['sources']], [first, second])
        self.assertEqual(self.expect(request, 200), piece)
        self.assertEqual(self.expect(finish_request(frame, 'again'), 200), piece)
        self.assertEqual(self.expect(Request('GET', f'/pieces/{piece["piece_id"]}'), 200), piece)

    def test_review_uses_issued_pattern(self):
        original = self.publish()
        frame = self.claim(original['release_id'])['frame_id']
        self.mark(frame, 'one', [1, 4])
        self.mark(frame, 'two', [0, 1])
        piece = self.finish(frame)
        self.publish(suggested=[[1, 4], [0, 1]])
        self.desk.restart()
        piece_id = piece['piece_id']
        self.assertEqual(self.expect(Request('GET', f'/pieces/{piece_id}'), 200), piece)
        review = self.expect(Request('GET', f'/reviews/{piece_id}'), 200)
        self.assertEqual(review, {
            'piece_id': piece_id, 'course_id': 'workshop', 'release_id': original['release_id'],
            'suggested': [[0, 1], [1, 4]], 'actual': [[1, 4], [0, 1]], 'deviations': [1, 2],
        })

    def test_original_piece(self):
        release_id = self.publish()['release_id']
        frame = self.claim(release_id, face='back')['frame_id']
        first = self.mark(frame, 'one', [1, 0])
        second = self.mark(frame, 'two', [0, 3])
        piece = self.finish(frame)
        lookup = Request('GET', f'/pieces/{piece["piece_id"]}')
        self.expect(Request('GET', '/pieces/unknown'), 404)
        self.publish(required=[[0, 0]], suggested=[[0, 0]])
        self.assertEqual(self.expect(lookup, 200), piece)
        self.desk.restart()
        original = self.expect(lookup, 200)
        self.assertEqual(original, piece)
        self.assertEqual(original['release_id'], release_id)
        receipts = [self.expect(receipt_request(frame, key), 200) for key in ('one', 'two')]
        self.assertEqual(receipts, [first, second])
        expected_sources = [
            {'actual_sequence': 1, 'canonical_cell': [1, 4], 'desk_cell': [1, 0], 'receipt': first},
            {'actual_sequence': 2, 'canonical_cell': [0, 1], 'desk_cell': [0, 3], 'receipt': second},
        ]
        self.assertEqual(original['sources'], expected_sources)
        for receipt in receipts:
            self.assertEqual((receipt['desk_id'], receipt['face']), ('front', 'back'))

    def test_review_positions(self):
        self.expect(Request('GET', '/reviews/not-issued'), 404)
        release_id = self.publish()['release_id']
        pieces = []
        for claim_id, cells in [('reverse', [[1, 4], [0, 1]]), ('same', [[0, 1], [1, 4]])]:
            frame = self.claim(release_id, claim_id)['frame_id']
            for sequence, cell in enumerate(cells, 1):
                self.mark(frame, str(sequence), cell)
            pieces.append(self.finish(frame)['piece_id'])
        self.publish(suggested=[[1, 4], [0, 1]])
        self.desk.restart()
        roster = self.expect(course_pieces_request('workshop'), 200)
        self.assertEqual(roster['piece_ids'], pieces)
        self.assertEqual(self.expect(course_pieces_request('other'), 200)['piece_ids'], [])
        reverse, same = [self.expect(Request('GET', f'/reviews/{piece_id}'), 200) for piece_id in pieces]
        self.assertEqual(reverse['deviations'], [1, 2])
        self.assertEqual(same['deviations'], [])
        self.assertEqual(reverse['suggested'], [[0, 1], [1, 4]])
        self.assertEqual(same['suggested'], reverse['suggested'])
        self.assertEqual(reverse['actual'], [[1, 4], [0, 1]])
        self.assertEqual(same['actual'], [[0, 1], [1, 4]])
