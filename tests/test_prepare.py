from tests.fixtures import DeskTestCase, lesson
from tests.http_client import Request


class TemplateBenchTests(DeskTestCase):
    def test_frozen_guidance(self):
        first = self.publish()
        claim = self.claim(first['release_id'])
        second = self.publish(suggested=[[1, 4], [0, 1]])
        self.assertNotEqual(first['release_id'], second['release_id'])
        self.assertEqual(claim['release_id'], first['release_id'])
        self.assertEqual(self.claim(first['release_id']), claim)
        self.assertEqual([item['desk_cell'] for item in claim['guidance']], [[0, 1], [1, 4]])
        latest = self.claim(second['release_id'], 'latest')
        self.assertEqual([item['desk_cell'] for item in latest['guidance']], [[1, 4], [0, 1]])

    def test_invalid_order(self):
        bad = self.expect(Request('POST', '/releases', lesson(suggested=[[0, 1], [0, 1]])), 422)
        self.assertEqual(bad['error'], 'invalid_draft')
        self.assertNotIn('release_id', bad)
        valid = self.publish()
        claim = self.claim(valid['release_id'])
        self.assertEqual([item['canonical_cell'] for item in claim['guidance']], [[0, 1], [1, 4]])

    def test_grid_and_required(self):
        examples = (
            {'width': 0}, {'height': True}, {'height': -1},
            {'required': [[0, 1], [1, 5]]}, {'required': [[0, 1.0], [1, 4]]},
            {'required': []}, {'required': [[0, 1], [0, 1]]},
        )
        for changes in examples:
            with self.subTest(changes=changes):
                error = self.expect(Request('POST', '/releases', lesson(**changes)), 422)
                self.assertEqual(error['error'], 'invalid_draft')
                self.assertNotIn('release_id', error)
        self.assertEqual(self.publish()['required'], [[0, 1], [1, 4]])

    def test_reverse_mount(self):
        release = self.publish()
        claim = self.claim(release['release_id'], face='back')
        self.assertEqual(claim['face'], 'back')
        self.assertEqual(claim['guidance'], [
            {'canonical_cell': [0, 1], 'desk_cell': [0, 3]},
            {'canonical_cell': [1, 4], 'desk_cell': [1, 0]},
        ])

    def test_mirror_edges(self):
        holes = [[1, 0], [0, 4], [0, 1]]
        release = self.publish(required=holes, suggested=holes)
        claim = self.claim(release['release_id'], face='back')
        self.assertEqual([item['canonical_cell'] for item in claim['guidance']], holes)
        self.assertEqual([item['desk_cell'] for item in claim['guidance']], [[1, 4], [0, 0], [0, 3]])

    def test_replay_old_claim(self):
        first = self.publish()
        old = self.claim(first['release_id'], face='back')
        latest = self.publish(required=[[0, 0]], suggested=[[0, 0]])
        self.desk.restart()
        same = self.claim(first['release_id'], face='back')
        self.assertEqual(same, old)
        self.assertEqual([item['desk_cell'] for item in same['guidance']], [[0, 3], [1, 0]])
        new = self.claim(latest['release_id'], 'new', 'back')
        self.assertEqual(new['guidance'], [{'canonical_cell': [0, 0], 'desk_cell': [0, 4]}])

    def test_claim_errors(self):
        release = self.publish()
        body = {
            'release_id': 'missing-release', 'claim_id': 'same', 'desk_id': 'front', 'face': 'front',
        }
        self.expect(Request('POST', '/frames', body), 404)
        claim = self.claim(release['release_id'], 'same')
        changed = dict(body, release_id=release['release_id'], face='back')
        self.assertEqual(self.expect(Request('POST', '/frames', changed), 409)['error'], 'claim_conflict')
        changed = dict(changed, release_id='missing-release', face='front')
        self.expect(Request('POST', '/frames', changed), 409)
        self.expect(Request('POST', '/frames', dict(changed, claim_id='wrong', desk_id='back')), 409)
        self.assertEqual(self.claim(release['release_id'], 'same'), claim)

    def test_independent_desks(self):
        back = self.start_desk('back')
        front_release, back_release = self.publish(), self.publish(desk=back)
        foreign = Request('POST', '/frames', {
            'release_id': front_release['release_id'], 'claim_id': 'foreign',
            'desk_id': 'back', 'face': 'back',
        })
        self.expect(foreign, 404, desk=back)
        first = self.claim(front_release['release_id'])
        second = self.claim(back_release['release_id'], face='back', desk=back)
        self.assertNotEqual(first['frame_id'], second['frame_id'])
        for desk in (self.desk, back):
            self.publish(desk=desk, required=[[0, 0]], suggested=[[0, 0]])
        self.assertEqual(self.claim(first['release_id']), first)
        self.assertEqual(self.claim(second['release_id'], face='back', desk=back), second)
        self.assertEqual([step['desk_cell'] for step in first['guidance']], [[0, 1], [1, 4]])
        self.assertEqual([step['desk_cell'] for step in second['guidance']], [[0, 3], [1, 0]])
