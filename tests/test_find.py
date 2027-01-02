import unittest

from mskip.find import find, held_out, shifts
from mskip.lessons import Recording
from mskip.score import MSKIP, report

MIDDLE = [[600, 750], [1200, 1400]]


def show(id=1, title=None, guide=(60, 1860), length=1920, right=None, logo=None, marks=(), chances=(), **found):
    found = {"pycommflag": MIDDLE, "livetv": MIDDLE, "comskip": [], **found}
    return Recording(id=id, title=title or f"Show {id}", channel="A channel", station="", file="", deleted=False, length=length, show=list(guide), right=right, found=found, logo=logo, marks=marks, chances=list(chances))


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

    def test_halftime_is_where_the_logo_is_gone(self):
        event = dict(guide=(60, 12660), length=12660, comskip=[[5500, 5700]])
        halftime = dict(pycommflag=[[0, 80], [600, 750], [5010, 5150], [5500, 5710]], livetv=[[5000, 5900]])
        play = [[80, 600], [750, 5000]]
        self.assertEqual(find(show(**event, **halftime, logo=[*play, [5800, 12660]]), (20, 0))[2:], [[5000, 5710]], "until the last break in it")
        self.assertEqual(find(show(**event, **halftime, logo=[*play, [5250, 5268], [5520, 5538], [5800, 12660]]), (20, 0))[2:], [[5010, 5150], [5500, 5710]], "the parts are too short")
        self.assertEqual(find(show(**event, **halftime, logo=[*play, [5200, 5204], [5800, 12660]]), (20, 0))[2:], [[5000, 5710]], "a moment of logo doesn't count")
        self.assertEqual(find(show(**event, **{**halftime, "pycommflag": [[5010, 5375]]}, logo=[[80, 5000], [5800, 12660]]), (20, 0)), [[5000, 5700]], "not as far as the others say")
        self.assertEqual(find(show(**event, **halftime, logo=[[60, 8000], [9000, 12660]]), (20, 0))[2:], [[5010, 5150], [5500, 5710]], "no program has a break where it is gone")
        for logo in ([], None):
            self.assertEqual(find(show(**event, **halftime, logo=logo), (20, 0))[2:], [[5010, 5150], [5500, 5710]], "no logo found, or not known")
        self.assertEqual(find(show(length=1860, logo=[[80, 700], [1500, 1860]]), (20, 0)), [[0, 80], *MIDDLE], "an ordinary show can do without it")

    def test_two_halves_of_halftime(self):
        event = show(guide=(60, 12660), length=12660, pycommflag=[[5000, 5100]], livetv=[], comskip=[[5600, 5690]], logo=[[60, 5000], [5400, 5418], [5760, 12660]])
        self.assertEqual(find(event, (0, 0)), [[5000, 5690]], "joined when both are long")
        event.logo[2] = [5700, 12660]
        self.assertEqual(find(event, (0, 0)), [[5000, 5690]], "also when the logo flashed up in the middle of it")
        event.logo[1] = [5400, 5425]
        self.assertEqual(find(event, (0, 0)), [[5000, 5100]], "but not when it was back for longer")
        event.logo[1:] = [[5290, 5308], [5600, 12660]]
        self.assertEqual(find(event, (0, 0)), [[5000, 5100]], "ordinary breaks aren't")

    def test_what_only_comskip_has(self):
        late = [3000, 3120]
        def found(**more):
            return find(show(**{"guide": (0, 4000), "length": 4000, "livetv": [], "comskip": [late], **more}), (0, 0))
        self.assertEqual(found(), [*MIDDLE, late], "nothing else is near")
        self.assertEqual(found(comskip=[[1600, 1720], late]), [*MIDDLE, late], "too soon after another break")
        self.assertEqual(found(comskip=[[3000, 3030]]), MIDDLE, "too short")
        self.assertEqual(found(pycommflag=[], guide=(60, 3900)), [[0, 60], [3900, 4000]], "no other break than the leftovers, so maybe a channel without any")
        self.assertEqual(found(comskip=[[100, 220], [3800, 3920]]), MIDDLE, "too close to the start and the end")
        self.assertEqual(found(marks=[[700, 750]]), MIDDLE, "the channel gives its breaks away")
        self.assertEqual(found(guide=(0, 12000), length=12000), MIDDLE, "not in an event")

    def test_an_event_is_over_when_the_logo_stays_away(self):
        event = dict(guide=(60, 12660), length=14400, pycommflag=[*MIDDLE, [12100, 12200]], comskip=[])
        self.assertEqual(find(show(**event, logo=[[0, 12000]]), (0, 0)), [*MIDDLE, [12000, 14400]], "before the guide says")
        self.assertEqual(find(show(**{**event, "comskip": [[13010, 13200]]}, logo=[[0, 13000], [14300, 14400]]), (0, 0)), [*MIDDLE, [12100, 12200], [13000, 14400]], "or after, also when the next show has the logo")

    def test_a_short_gap_before_the_leftovers(self):
        self.assertEqual(find(show(pycommflag=[[600, 750], [1700, 1830]]), (0, 0))[1:], [[600, 750], [1700, 1920]])
        self.assertEqual(find(show(pycommflag=[[600, 750], [1700, 1800]]), (0, 0))[1:], [[600, 750], [1700, 1800], [1860, 1920]])

    def test_recorded_much_longer_because_it_may_run_over(self):
        self.assertEqual(find(show(length=1860 + 500), (0, 0))[-1], [1860, 2360])
        self.assertEqual(find(show(length=1860 + 1800), (0, 0)), [[0, 60], *MIDDLE])

    def test_the_marks_of_the_channel(self):
        none = dict(guide=(0, 1920), livetv=[], comskip=[])
        def breaks(found, *marks):
            return find(show(**none, pycommflag=found, marks=marks), (0, 0))
        self.assertEqual(breaks([], [600, 720]), [[600, 720]], "no program has to see it")
        self.assertEqual(breaks([[560, 725]], [600, 720]), [[600, 720]], "they are more exact, and what comes before is mostly the credits")
        self.assertEqual(breaks([[605, 715]], [600, 720]), [[600, 720]])
        self.assertEqual(breaks([[540, 780]], [600, 720]), [[540, 780]], "but a break may be longer")
        self.assertEqual(breaks([[605, 900]], [600, 720], [780, 900]), [[600, 900]])
        self.assertEqual(breaks([[300, 400]], [600, 720]), [[300, 400], [600, 720]])

    def test_a_break_that_pycommflag_had_to_end(self):
        def last(until, length=1920, breaks=([600, 965],), **more):
            chances = [(at + 0.5, 0.9 if 600 <= at < until else 0.1) for at in range(length)]
            return find(show(guide=(0, length), length=length, livetv=[], pycommflag=breaks, chances=chances, **more), (0, 0))[-1]
        self.assertEqual(last(1200), [600, 1200.5], "the model still sees commercials")
        self.assertEqual(last(1920), [600, 1920], "to the end of the recording")
        self.assertEqual(last(965), [600, 965])
        self.assertEqual(last(1200, comskip=[[900, 1300]]), [600, 1300], "or Comskip does")
        self.assertEqual(last(1200, breaks=([600, 900],)), [600, 900], "it ended by itself")

    def test_what_comskip_leaves_out_beside_a_break(self):
        def found(comskip, chance=0.4):
            chances = [(at + 0.5, chance) for at in range(1920)]
            return find(show(guide=(0, 1920), livetv=[], pycommflag=[[600, 800]], comskip=[comskip], chances=chances), (0, 0))
        self.assertEqual(found([620, 780]), [[620, 780]], "a promo, or the credits")
        self.assertEqual(found([630, 755]), [[600, 800]], "commercials are as long as this")
        self.assertEqual(found([620, 780], 0.9), [[600, 800]], "the model is sure of it")
        self.assertEqual(found([670, 798]), [[600, 800]], "too much, and too little")
        self.assertEqual(found([590, 820]), [[600, 800]], "only what is inside")
        self.assertEqual(find(show(guide=(0, 1920), livetv=[], pycommflag=[[600, 800]], comskip=[[620, 780]]), (0, 0)), [[600, 800]], "nothing is known of the model")

    def test_the_show_begins_where_a_break_from_the_start_ends(self):
        def first(**found):
            return find(show(**found), (20, 0))[0]
        self.assertEqual(first(comskip=[[0, 68]]), [0, 68], "earlier than usual")
        self.assertEqual(first(comskip=[[0, 115]]), [0, 115])
        self.assertEqual(first(comskip=[[0, 68]], pycommflag=[[2, 70], *MIDDLE]), [0, 70])
        for other in ([0, 40], [0, 200], [30, 70]):
            self.assertEqual(first(comskip=[other]), [0, 80], "that isn't where the show before ends")

    def test_shifts(self):
        lessons = [show(id, right=[[0, 60 + late], *MIDDLE, [1860 + late / 2, 1920]]) for id, late in enumerate([10, 20, 60])]
        self.assertEqual(shifts(lessons), (20, 10))
        self.assertEqual(shifts([*lessons[:2], show(9, right=MIDDLE), show(8, right=[])]), (0, 0), "too few to learn from")
        overruns = [show(id, right=[[0, 400], *MIDDLE, [1500, 1920]]) for id in range(10, 15)]
        self.assertEqual(shifts([*lessons, *overruns]), (20, 10), "nothing to learn from an overrun")

    def test_never_learns_from_the_same_show(self):
        # The odd ones share a title. With them it would learn 50.
        odd = [show(id, title="Odd", right=[[0, 110], *MIDDLE]) for id in (1, 2, 3, 4)]
        others = [show(id, right=[[0, 70], *MIDDLE]) for id in (5, 6, 7)]
        found = held_out([*odd, *others], [*odd, *others])
        self.assertEqual(found[1][0], [0, 70])
        self.assertIn(MSKIP, report([*odd, *others], set(), found))
