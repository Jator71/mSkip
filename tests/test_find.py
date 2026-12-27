import json
import random
import tempfile
import unittest
from pathlib import Path

import numpy as np

from mskip.breaks import agreed, compare, tidy, total
from mskip.find import RAMP, Finder, chances, cut, evidence, held_out
from mskip.firstpass import CHANCES
from mskip.lessons import Recording
from mskip.score import MSKIP, report


def made_up(id: int, late: float = 0.0) -> Recording:
    """An hour with a minute or two of other shows around it. Its programs err like the real ones: one misses, one marks too much, one misses whole breaks."""
    dice = random.Random(id)
    length, start = 3900.0, 120.0
    stop = 3720.0
    ends = stop + late
    middle = [[at + dice.uniform(-60, 60), at + dice.uniform(120, 200)] for at in (700, 1400, 2100, 2800)]
    # At the end of a show there are ads, and then the next one.
    right = tidy([[0, start], *middle, [ends - 60, length]], length)
    found = {
        "pycommflag": tidy([[a + dice.uniform(0, 30), b] for a, b in middle] + [[ends - 60, ends + 20]], length),
        "livetv": tidy([[a - dice.uniform(0, 80), b + dice.uniform(0, 40)] for a, b in middle] + [[ends - 70, ends + 30]] + [[at, at + 90] for at in [dice.uniform(300, 500)]], length),
        "comskip": tidy([b for b in middle if dice.random() < 0.6], length),
    }
    return Recording(id=id, title=f"Show {id}", channel="A channel", station="", file="", deleted=False, length=length, show=[start, stop], right=right, found=found)


def wrong(found, r):
    return sum(compare(found, r.right))


class Find(unittest.TestCase):
    def test_cut(self):
        score = np.array([2.0] * 30 + [-1.0] * 50 + [1.0] * 40 + [-1.0] * 3 + [1.0] * 40 + [-1.0] * 60)
        self.assertEqual(cut(score, 10), [[0, 30], [80, 163]], "three doubtful seconds don't split a break")
        self.assertEqual(cut(np.full(20, -1.0), 10), [])
        self.assertEqual(cut(np.full(20, 1.0), 10), [[0, 20]])
        self.assertEqual(cut(np.array([-1.0] * 50 + [1.0] * 5 + [-1.0] * 50), 10), [], "too little to be a break")

    def test_better_than_the_programs_on_unseen_shows(self):
        recordings = [made_up(id) for id in range(1, 9)]
        found = held_out([(r, evidence(r)) for r in recordings])
        ours = sum(wrong(found[r.id], r) for r in recordings)
        for program in ("pycommflag", "livetv", "comskip"):
            self.assertLess(ours, sum(wrong(r.found[program], r) for r in recordings) / 2, program)
        self.assertLess(ours, sum(wrong(agreed(list(r.found.values()), 2), r) for r in recordings))
        self.assertIn(MSKIP, report(recordings, set(), found))

    def test_a_show_that_ran_over(self):
        # Most shows keep to the guide, some run four minutes over.
        recordings = [made_up(id, late=240 if id % 4 == 0 else 0) for id in range(1, 13)]
        found = held_out([(r, evidence(r)) for r in recordings])
        late = [r for r in recordings if r.id % 4 == 0]
        self.assertTrue(late)
        for r in late:
            self.assertFalse(evidence(r)[-1][8], "no break near the guide's end")
            blindly = tidy([*r.found["pycommflag"], [r.show[1], r.length]], r.length)
            self.assertLess(compare(found[r.id], r.right)[1], compare(blindly, r.right)[1])

    def test_the_guide_counts_more_further_out(self):
        rows = evidence(made_up(1))
        self.assertEqual(rows[200][6:].tolist(), [0, 0, 0, 0])
        self.assertEqual(rows[3720 + int(RAMP) + 5][8], 1)
        self.assertLess(rows[3725][8], 0.2)

    def test_measured_chances(self):
        r = made_up(1)
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            self.assertIsNone(chances(folder, r))
            (folder / CHANCES).write_text(json.dumps({"times": [0, 3900], "chances": [0, 1]}))
            measured = chances(folder, r)
        self.assertEqual(len(measured), 3900)
        self.assertAlmostEqual(measured[1950], 0.5, places=2)
        self.assertEqual(evidence(r, measured).shape, evidence(r).shape)

    def test_too_few_shows(self):
        self.assertEqual(held_out([(made_up(1), evidence(made_up(1)))]), {})

    def test_edges_come_from_the_programs(self):
        recordings = [made_up(id) for id in range(1, 6)]
        lessons = [(r, evidence(r)) for r in recordings]
        found = Finder(lessons[1:]).find(*lessons[0])
        edges = {e for breaks in recordings[0].found.values() for b in breaks for e in b}
        inside = [b for b in found if b[0] > 200 and b[1] < 3500]
        self.assertGreaterEqual(len(inside), 4)
        self.assertTrue(all(edge in edges for b in inside for edge in b))
        self.assertGreater(total(found), 0)
