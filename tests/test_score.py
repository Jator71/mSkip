import unittest

from mskip.lessons import Recording
from mskip.score import RULES, clock, missed_at_edges, report


def recording(id=1, right=None, **found):
    return Recording(id=id, title="A show", channel="A channel", station="", file="/recordings/a.ts", deleted=False, length=1000, show=[60, 900], right=right, found=found)


RIGHT = [[0, 60], [300, 420], [900, 1000]]
THREE = {"pycommflag": [[300, 400]], "livetv": [[0, 60], [290, 420]], "comskip": [[500, 560]]}


class Score(unittest.TestCase):
    def test_clock(self):
        self.assertEqual([clock(0), clock(59.6), clock(3599.7), clock(4752)], ["0:00", "1:00", "1:00:00", "1:19:12"])

    def test_edges(self):
        self.assertEqual(missed_at_edges([[300, 400]], RIGHT, 1000), 160)
        self.assertEqual(missed_at_edges([[0, 20], [950, 1000]], RIGHT, 1000), 90)

    def test_rules(self):
        r = recording(right=RIGHT, **THREE)
        self.assertEqual(RULES["Two of the three"](r), [[300, 400]])
        self.assertEqual(RULES["pycommflag + guide times"](r), [[0, 60], [300, 400], [900, 1000]])

    def test_report(self):
        text = report([recording(1, RIGHT, **THREE), recording(2, RIGHT, pycommflag=[]), recording(3, RIGHT, **THREE), recording(4, None, **THREE)], {3})
        self.assertIn("All 1 together", text)
        self.assertIn("2: A show, A channel (left out, no answer from LiveTV Ad Detector and Comskip)", text)
        self.assertIn("3: A show, A channel (left out as unclear)", text)
        self.assertNotIn("4: A show", text)
        self.assertRegex(text, r"\npycommflag \+ guide times +0:20 +0:00 +0:00 +0:20\n")
        self.assertRegex(text, r"\npycommflag +3:00 +2:40 +0:00 +3:00\n")
        self.assertRegex(text, r"\nThe best program, picked per recording +1:50$")

    def test_nothing_corrected(self):
        self.assertIn("Nobody has corrected", report([recording()], set()))
