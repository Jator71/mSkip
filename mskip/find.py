"""
Finds the commercials: what pycommflag found, and what is outside the guide times, unless the show may have run over.

The programs don't vote. One that missed the breaks looks the same as one that says the show goes on, so two that fail
on a recording would take away what the third got right. The other two only count where pycommflag can't tell.
After the guide time of something that may run over, two of them have to agree, because there may still be show. Since mHub
retired LiveTV Ad Detector, new recordings only have pycommflag and Comskip, so there it takes both.

In a live event the channel's logo is there all the time, except in breaks. So where it is gone for long, it is halftime,
with a studio between the commercials, or the event is over.

Comskip's breaks only count by themselves where nothing else is near. Everywhere else what only Comskip has was mostly show.

Some internet channels put their commercials in from elsewhere, and the stream's clock shows it. mHub reads those marks.
They are breaks for certain, whatever the programs say, but not always whole ones: the channel may go on with a card of its own.

A model that weighed everything second by second was tried first. It did worse on shows it hadn't seen than these few
rules, because there are too few corrected recordings to learn that much from (2026-12-27). So only how far shows are
from their guide times is learned, from the lessons on the server each time, and nothing of it gets into this repository.
"""
from bisect import bisect_left
from statistics import fmean, median

from .breaks import Break, agreed, tidy
from .lessons import Recording

PROGRAMS = ["pycommflag", "livetv", "comskip"]
EDGE = 5.0  # a break this close to the start or end of the recording reaches it
# pycommflag ends every break after 365 seconds, whatever comes next. So there it doesn't say that the show goes on.
LIMIT = 365.0
# So there its model decides, second by second. It goes on for as long as this many of them look more like commercials than not.
GOES_ON = 20
# Something planned for this long is mostly a live event, and those run over.
LONG = 2.5 * 3600
NEAR = 60.0
# mHub records 3 minutes more than the guide says. Whoever asks for much more expects the show to run over.
EXTRA = 600.0
# A show that starts or ends further than this from its guide time says something about the one before it, or about a game
# that ran over, and nothing about the next recording.
USUAL = 120.0
FEW = 3  # with fewer lessons than this, shows are taken to keep to the guide times
SHOWN = 10.0  # pycommflag also sees a logo for moments where there is none
BACK = 30.0  # when the logo is back only this long, it is still the same pause
PAUSE = 300.0  # longer than the breaks within the play
# A shorter part beside a pause belongs to it when the logo only flashed up in between, as in a preview of the second half.
FLASH = 20.0
PART = 120.0
# Between the last commercials and the leftovers is mostly the end of the credits, or an announcement.
GAP = 45.0
# A break that a program begins or ends this close to a mark is the same one, seen less exactly. It may go on after the mark
# with a card of the channel's own, so there it takes less.
BEFORE_MARK = 45.0
AFTER_MARK = 10.0
# pycommflag often takes a promo or the credits beside a break along. Comskip then has the exact edge, but it also leaves out
# whole commercials. So its edge only counts where what it leaves out is of no length that commercials have, and where the
# model isn't sure of it either.
LEFT_OUT = (5.0, 60.0)
SPOT = 15.0
OFF_SPOT = 1.5
SURE = 0.75
# On some channels pycommflag misses most breaks, and Comskip has them. What only Comskip has is right where the show would
# otherwise go on without a break for this long before and after. Closer to another break it was mostly wrong.
ALONE = 270.0
A_BREAK = 60.0


def pauses(recording: Recording) -> list[Break]:
    """Where the logo is gone for long in an event that has begun. Shows are often without it for minutes, so there it says nothing."""
    if not recording.logo or not may_pause(recording):
        return []
    parts: list[Break] = []
    gone = 0.0
    for shown, hidden in [*(run for run in recording.logo if run[1] - run[0] >= SHOWN), [recording.length, recording.length]]:
        if shown - gone >= PART and gone > recording.show[0]:
            # One of them has to be long by itself, because two ordinary breaks can come close together near the end of a game.
            long = [b - a >= PAUSE for a, b in (*parts[-1:], [gone, shown])]
            if parts and any(long) and gone - parts[-1][1] <= (BACK if all(long) else FLASH):
                parts[-1][1] = shown
            else:
                parts.append([gone, shown])
        gone = hidden
    out = [part for part in parts if part[1] - part[0] >= PAUSE]
    # The logo may also be missed. When no program has a break there, there is nothing to go by.
    return [[a, b] for a, b in out if any(x < b and y > a for program in PROGRAMS for x, y in recording.found.get(program, []))]


def _paused(recording: Recording, pause: Break) -> Break:
    """What to mark of a pause. The logo comes back some time after the play, so it ends with the last break in it."""
    a, b = pause
    if b > recording.show[1]:
        return [a, recording.length]
    ends = [y for program in ("pycommflag", "comskip") for x, y in recording.found.get(program, []) if a < y <= b + EDGE and not (program == "pycommflag" and _cut([x, y]))]
    return [a, max(ends, default=b)]


def _cut(found: Break) -> bool:
    return found[1] - found[0] >= LIMIT - 0.5


def _goes_on(recording: Recording, end: float) -> float:
    """How far a break really goes that pycommflag had to end."""
    chances = [chance for _, chance in recording.chances]
    first = i = bisect_left(recording.chances, (end, 0.0))
    while i + GOES_ON <= len(chances) and fmean(chances[i:i + GOES_ON]) >= 0.5:
        i += 1
    if i == first:
        return end
    while i < len(chances) and chances[i] >= 0.5:
        i += 1
    return recording.chances[i][0] if i < len(chances) else recording.length


def _extra(recording: Recording, start: float, end: float) -> bool:
    """Whether this part at the edge of a break is only pycommflag's, and no commercial."""
    if not LEFT_OUT[0] <= end - start <= LEFT_OUT[1] or abs((end - start + SPOT / 2) % SPOT - SPOT / 2) < OFF_SPOT:
        return False
    seconds = [chance for at, chance in recording.chances if start <= at < end]
    return bool(seconds) and fmean(seconds) < SURE


def exact(recording: Recording, breaks: list[Break]) -> list[Break]:
    """The breaks without what Comskip leaves out at their edges, where that is no commercial."""
    out = []
    for start, end in breaks:
        inside = [b for b in recording.found.get("comskip", []) if b[0] < end and b[1] > start]
        if inside:
            first, last = inside[0][0], inside[-1][1]
            if _extra(recording, start, first):
                start = first
            if _extra(recording, last, end):
                end = last
        out.append([start, end])
    return out


def leading(recording: Recording, known: list[Break]) -> list[Break]:
    """pycommflag's breaks. One that was cut at its limit goes on as long as another program's break does, unless the logo says how long."""
    others = [b for program in PROGRAMS if program != "pycommflag" for b in recording.found.get(program, [])]
    whole = []
    for start, end in recording.found["pycommflag"]:
        if _cut([start, end]) and not any(a <= end and start <= b for a, b in known):
            end = max([_goes_on(recording, end), *(b for a, b in others if a < end < b)])
        whole.append([start, end])
    return tidy(whole, recording.length)


def alone(recording: Recording, breaks: list[Break]) -> list[Break]:
    """
    Comskip's breaks that are far from all others. A channel that gives its breaks away has no more than those, and in an
    event the logo says more. Without any other break within the recording, the channel may have none at all.
    """
    if recording.marks or may_pause(recording) or not any(a > EDGE and b < recording.length - EDGE for a, b in breaks):
        return []
    return [
        [a, b] for a, b in recording.found.get("comskip", [])
        if b - a >= A_BREAK and a >= ALONE and b <= recording.length - ALONE and all(y + ALONE <= a or x - ALONE >= b for x, y in breaks)
    ]


def marked(recording: Recording, breaks: list[Break]) -> list[Break]:
    """The breaks with the channel's marks in them, and with their exact times where a break begins or ends near one."""
    out = [list(mark) for mark in recording.marks]
    for start, end in breaks:
        for first, last in recording.marks:
            if start < last and end > first:
                start = first if first - BEFORE_MARK <= start else start
                end = last if end <= last + AFTER_MARK else end
        out.append([start, end])
    return tidy(out, recording.length)


def _begins(recording: Recording, late: float) -> float:
    """
    When the show begins. A break from the start of the recording that ends soon after the guide time ends with the show before,
    so that is exact. Otherwise it is as late as shows mostly are.
    """
    start = recording.show[0]
    ends = [b for program in ("pycommflag", "comskip") for a, b in recording.found.get(program, []) if a <= EDGE and start <= b <= start + USUAL]
    return max(ends, default=start + late)


def shifts(lessons: list[Recording]) -> tuple[float, float]:
    """How many seconds after their guide times shows really start and end, going by the corrections. An overrun teaches nothing."""
    starts = [r.right[0][1] - r.show[0] for r in lessons if r.right and r.show[0] > EDGE and r.right[0][0] <= EDGE]
    ends = [r.right[-1][0] - r.show[1] for r in lessons if r.right and r.show[1] < r.length - EDGE and r.right[-1][1] >= r.length - EDGE]
    usual = ([late for late in found if abs(late) <= USUAL] for found in (starts, ends))
    return tuple(median(found) if len(found) >= FEW else 0.0 for found in usual)


def may_pause(recording: Recording) -> bool:
    """Whether it is long enough for a live event, which can have a halftime and run over."""
    return recording.show[1] - recording.show[0] >= LONG


def _seen(recording: Recording, at: float) -> bool:
    """Whether a program has a break at this time."""
    return any(a <= at + NEAR and b >= at - NEAR for program in PROGRAMS for a, b in recording.found.get(program, []))


def find(recording: Recording, shift: tuple[float, float]) -> list[Break]:
    """Needs pycommflag's breaks. Without another program's, it is as if that one had found nothing."""
    start, stop = recording.show
    away = pauses(recording)
    breaks = [*marked(recording, exact(recording, leading(recording, away))), *(_paused(recording, pause) for pause in away)]
    if start > 0 and not may_pause(recording):
        breaks.append([0.0, _begins(recording, shift[0])])
    elif start > 0 and _seen(recording, start):
        breaks.append([0.0, start + shift[0]])
    if stop < recording.length:
        if may_pause(recording) or recording.length - stop > EXTRA:
            # A break near the guide time proves nothing: a game has breaks until it is over.
            both = agreed([tidy(recording.found.get(program, []), recording.length) for program in PROGRAMS], 2)
            breaks += [[max(a, stop), b] for a, b in both if b > stop]
        else:
            breaks.append([stop + shift[1], recording.length])
            breaks = tidy(breaks, recording.length)
            if len(breaks) > 1 and breaks[-1][0] - breaks[-2][1] <= GAP:
                breaks[-2:] = [[breaks[-2][0], breaks[-1][1]]]
    breaks = tidy(breaks, recording.length)
    return tidy([*breaks, *alone(recording, breaks)], recording.length)


def others(recording: Recording, lessons: list[Recording]) -> list[Recording]:
    """The lessons from other shows. The same show would make it look better than it is on a new one."""
    return [lesson for lesson in lessons if lesson.title != recording.title]


def held_out(recordings: list[Recording], lessons: list[Recording]) -> dict[int, list[Break]]:
    """What it finds in each recording when it has learned only from other shows."""
    return {r.id: find(r, shifts(others(r, lessons))) for r in recordings}
