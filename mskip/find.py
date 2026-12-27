"""
Finds the commercials: what pycommflag found, and what is outside the guide times when the show kept to them.

The programs don't vote. One that missed the breaks looks the same as one that says the show goes on, so two that fail
on a recording would take away what the third got right. The other two only count where pycommflag can't tell.

A model that weighed everything second by second was tried first. It did worse on shows it hadn't seen than these few
rules, because there are too few corrected recordings to learn that much from (2026-12-27). So only how far shows are
from their guide times is learned, from the lessons on the server each time, and nothing of it gets into this repository.
"""
from statistics import median

from .breaks import Break, tidy
from .lessons import Recording

PROGRAMS = ["pycommflag", "livetv", "comskip"]
EDGE = 5.0  # a break this close to the start or end of the recording reaches it
# pycommflag ends every break after 365 seconds, whatever comes next. So there it doesn't say that the show goes on.
LIMIT = 365.0
# Something planned for this long is mostly a live event, and those run over.
LONG = 2.5 * 3600
NEAR = 60.0
FEW = 3  # with fewer lessons than this, shows are taken to keep to the guide times


def leading(recording: Recording) -> list[Break]:
    """pycommflag's breaks. One that was cut at its limit goes on as long as another program's break does."""
    others = [b for program in PROGRAMS if program != "pycommflag" for b in recording.found.get(program, [])]
    whole = []
    for start, end in recording.found["pycommflag"]:
        if end - start >= LIMIT - 0.5:
            end = max([end, *(b for a, b in others if a < end < b)])
        whole.append([start, end])
    return tidy(whole, recording.length)


def shifts(lessons: list[Recording]) -> tuple[float, float]:
    """How many seconds after their guide times shows really start and end, going by the corrections."""
    starts = [r.right[0][1] - r.show[0] for r in lessons if r.right and r.show[0] > EDGE and r.right[0][0] <= EDGE]
    ends = [r.right[-1][0] - r.show[1] for r in lessons if r.right and r.show[1] < r.length - EDGE and r.right[-1][1] >= r.length - EDGE]
    return tuple(median(found) if len(found) >= FEW else 0.0 for found in (starts, ends))


def _kept(recording: Recording, at: float) -> bool:
    """Whether the show seems to have kept to this guide time. For a long event, a program has to have seen a break there."""
    start, stop = recording.show
    return stop - start < LONG or any(a <= at + NEAR and b >= at - NEAR for program in PROGRAMS for a, b in recording.found.get(program, []))


def find(recording: Recording, shift: tuple[float, float]) -> list[Break]:
    """Needs pycommflag's breaks. Without another program's, it is as if that one had found nothing."""
    start, stop = recording.show
    breaks = leading(recording)
    if start > 0 and _kept(recording, start):
        breaks.append([0.0, start + shift[0]])
    if stop < recording.length and _kept(recording, stop):
        breaks.append([stop + shift[1], recording.length])
    return tidy(breaks, recording.length)


def others(recording: Recording, lessons: list[Recording]) -> list[Recording]:
    """The lessons from other shows. The same show would make it look better than it is on a new one."""
    return [lesson for lesson in lessons if lesson.title != recording.title]


def held_out(recordings: list[Recording], lessons: list[Recording]) -> dict[int, list[Break]]:
    """What it finds in each recording when it has learned only from other shows."""
    return {r.id: find(r, shifts(others(r, lessons))) for r in recordings}
