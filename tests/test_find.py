import unittest

from mskip.find import find, held_out, shifts
from mskip.lessons import Recording
from mskip.score import MSKIP, report

MIDDLE = [[600, 750], [1200, 1400]]


def show(id=1, title=None, guide=(60, 1860), length=1920, right=None, **found):
    found = {"pycommflag": MIDDLE, "livetv": MIDDLE, "comskip": [], **found}
    return Recording(id=id, title=title or f"Show {id}", channel="A channel", station="", file="", deleted=False, length=length, show=list(guide), right=right, found=found)


class Find(unittest.TestCase):
    def test_pycommflag_leads_and_the_guide_times_are_shifted(self):
        self.assertEqual(find(show(livetv=[], comskip=[]), (20, 10)), [[0, 80], *MIDDLE, [1870, 1920]], "the others missed them")
        self.assertEqual(find(show(livetv=[[300, 400]], comskip=[[300, 400]]), (20, 10)), [[0, 80], *MIDDLE, [1870, 1920]], "no vote")

    def test_no_time_around_the_show(self):
        self.assertEqual(find(show(guide=(-5, 1990)), (20, 10)), MIDDLE)

    def test_a_break_longer_than_pycommflag_allows(self):
        found = dict(pycommflag=[[600, 965]], livetv=[[590, 1800]])
        self.assertEqual(find(show(guide=(0, 1920), **found), (0, 0)), [[600, 1800]])
        found["pycommflag"] = [[600, 900]]
        self.assertEqual(find(show(guide=(0, 1920), **found), (0, 0)), [[600, 900]], "it ended by itself")

    def test_without_the_other_programs(self):
        alone = show(pycommflag=[[600, 965]])
        del alone.found["livetv"], alone.found["comskip"]
        self.assertEqual(find(alone, (0, 0)), [[0, 60], [600, 965], [1860, 1920]])

    def test_a_long_event_may_run_over(self):
        event = dict(guide=(60, 12660), length=14400)
        self.assertEqual(find(show(**event), (20, 10)), MIDDLE)
        # An ordinary break right at the guide time, then the game goes on. It ends at 13800, and only one program says so before 13900.
        found = dict(pycommflag=[*MIDDLE, [12640, 12700]], comskip=[[0, 30], [12640, 12700], [13900, 14400]], livetv=[[12650, 12700], [13800, 14390]])
        self.assertEqual(find(show(**event, **found), (20, 10)), [[0, 80], *MIDDLE, [12640, 12700], [13900, 14390]])

    def test_recorded_much_longer_because_it_may_run_over(self):
        self.assertEqual(find(show(length=1860 + 500), (0, 0))[-1], [1860, 2360])
        self.assertEqual(find(show(length=1860 + 1800), (0, 0)), [[0, 60], *MIDDLE])

    def test_shifts(self):
        lessons = [show(id, right=[[0, 60 + late], *MIDDLE, [1860 + late / 2, 1920]]) for id, late in enumerate([10, 20, 60])]
        self.assertEqual(shifts(lessons), (20, 10))
        self.assertEqual(shifts([*lessons[:2], show(9, right=MIDDLE), show(8, right=[])]), (0, 0), "too few to learn from")

    def test_never_learns_from_the_same_show(self):
        # The odd ones share a title. With them it would learn 50.
        odd = [show(id, title="Odd", right=[[0, 110], *MIDDLE]) for id in (1, 2, 3, 4)]
        others = [show(id, right=[[0, 70], *MIDDLE]) for id in (5, 6, 7)]
        found = held_out([*odd, *others], [*odd, *others])
        self.assertEqual(found[1][0], [0, 70])
        self.assertIn(MSKIP, report([*odd, *others], set(), found))
