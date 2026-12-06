"""Exercise the V1 business sample and both fault controls."""
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from tests.fixtures import DISCONNECTED, DeskTestCase
from tests.http_client import Request, course_pieces_request, finish_request
from tests.pair_fixture import COURSE_ID, DeskLink, seed_frame


class PairBaselineTest(DeskTestCase):
    def test_paused_delivery_then_lost_reply_and_reopen(self):
        back = self.start_desk("back")
        front_id, front_receipt = seed_frame(self.desk, "front")
        back_id, back_receipt = seed_frame(back, "back")
        self.assertEqual(front_receipt["canonical_cell"], [0, 0])
        self.assertEqual(back_receipt["canonical_cell"], [0, 0])
        self.assertEqual(back_receipt["desk_cell"], [0, 1])
        front_piece = self.expect(finish_request(front_id, "ordinary-front"), 200)
        self.assertEqual([row["receipt"] for row in front_piece["sources"]], [front_receipt])

        finish_back = finish_request(back_id, "ordinary-back")
        roster = course_pieces_request(COURSE_ID)
        with DeskLink(back.port) as link, ThreadPoolExecutor(max_workers=1) as executor:
            reached, resume = link.pause_deliveries()
            dropped = link.drop_next_reply()
            pending = executor.submit(finish_back.send, link.port)
            try:
                self.assertTrue(reached.wait(5), "request did not reach the link")
                self.assertEqual(self.expect(roster, 200, desk=back)["piece_ids"], [])
                self.assertFalse(dropped.done())
            finally:
                resume.set()
            self.assertEqual(dropped.result(timeout=5), 200)
            with self.assertRaises(DISCONNECTED):
                pending.result(timeout=5)

            committed = self.expect(roster, 200, desk=back)["piece_ids"]
            self.assertEqual(len(committed), 1)
            self.assertNotEqual(committed[0], front_piece["piece_id"])
            lookup = Request("GET", "/pieces/" + quote(committed[0], safe=""))
            original = self.expect(lookup, 200, desk=back)
            self.assertEqual([row["receipt"] for row in original["sources"]], [back_receipt])

            back.restart()
            link.set_target(back.port)
            self.assertEqual(lookup.send(link.port), (200, original))
            self.assertEqual(finish_back.send(link.port), (200, original))
            self.assertEqual(roster.send(link.port), (200, {"course_id": COURSE_ID, "piece_ids": committed}))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PairBaselineTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        print("PAIR_BASELINE_OK")
    sys.exit(0 if result.wasSuccessful() else 1)
