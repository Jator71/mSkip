"""
Finds the commercials: where two of the three programs agree, and outside the guide times when the show kept to them.

A model that weighed everything second by second was tried first. It did worse on shows it hadn't seen than these few
rules, because there are too few corrected recordings to learn that much from (2026-12-27). So only how far shows are
from their guide times is learned, from the lessons on the server each time, and nothing of it gets into this repository.
"""
from statistics import median

from .breaks import Break, agreed, tidy
from .lessons import Recording

PROGRAMS = ["pycommflag", "livetv", "comskip"]
EDGE = 5.0  # a break this close to the start or end of the recording reaches it
# pycommflag ends every break after 365 seconds, whatever comes next. So there it doesn't say that the show goes on.
LIMIT = 365.0
# Something planned for this long is mostly a live event, and those run over.
LONG = 2.5 * 3600
NEAR = 60.0
FEW = 3  # with fewer lessons than this, shows are taken to keep to the guide times


def answers(recording: Recording) -> list[list[Break]]:
    """What the programs found. A break that pycommflag cut at its limit goes on as long as another program's does."""
    others = [recording.found[program] for program in PROGRAMS if program != "pycommflag"]
    whole = []
    for start, end in recording.found["pycommflag"]:
        if end - start >= LIMIT - 0.5:
            end = max([end, *(b for found in others for a, b in found if a < end < b)])
        whole.append([start, end])
    return [tidy(whole, recording.length), *others]


def shifts(lessons: list[Recording]) -> tuple[float, float]:
    """How many seconds after their guide times shows really start and end, going by the corrections."""
    starts = [r.right[0][1] - r.show[0] for r in lessons if r.right and r.show[0] > EDGE and r.right[0][0] <= EDGE]
    ends = [r.right[-1][0] - r.show[1] for r in lessons if r.right and r.show[1] < r.length - EDGE and r.right[-1][1] >= r.length - EDGE]
    return tuple(median(found) if len(found) >= FEW else 0.0 for found in (starts, ends))


def _kept(recording: Recording, at: float) -> bool:
    """Whether the show seems to have kept to this guide time. For a long event, a program has to have seen a break there."""
    start, stop = recording.show
    return stop - start < LONG or any(a <= at + NEAR and b >= at - NEAR for program in PROGRAMS for a, b in recording.found[program])


def find(recording: Recording, shift: tuple[float, float]) -> list[Break]:
    start, stop = recording.show
    breaks = agreed(answers(recording), 2)
    if start > 0 and _kept(recording, start):
        breaks.append([0.0, start + shift[0]])
    if stop < recording.length and _kept(recording, stop):
        breaks.append([stop + shift[1], recording.length])
    return tidy(breaks, recording.length)


def held_out(lessons: list[Recording]) -> dict[int, list[Break]]:
    """What it finds in each recording when it has learned only from the other shows."""
    return {r.id: find(r, shifts([other for other in lessons if other.title != r.title])) for r in lessons}
