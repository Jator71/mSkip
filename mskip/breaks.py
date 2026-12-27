"""Breaks are lists of [from, to] in seconds, in order and without overlaps. What isn't a break is show."""

Break = list[float]


def tidy(breaks: list[Break], length: float) -> list[Break]:
    """In order, joined where they overlap, and inside the recording."""
    out: list[Break] = []
    for start, end in sorted(breaks):
        start, end = max(0.0, start), min(end, length)
        if end <= start:
            continue
        if out and start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return out


def total(breaks: list[Break]) -> float:
    return sum(end - start for start, end in breaks)


def agreed(answers: list[list[Break]], least: int) -> list[Break]:
    """Where at least this many of the answers have a break. Each answer has to be tidy."""
    # Starts go before ends at the same moment, so breaks that touch stay one.
    changes = sorted(((at, step) for breaks in answers for start, end in breaks for at, step in ((start, 1), (end, -1))), key=lambda c: (c[0], -c[1]))
    out: list[Break] = []
    count, since = 0, 0.0
    for at, step in changes:
        before, count = count, count + step
        if before < least <= count:
            since = at
        elif count < least <= before and at > since:
            out.append([since, at])
    return out


def compare(found: list[Break], right: list[Break]) -> tuple[float, float]:
    """Seconds of commercials that were missed, and seconds of the show wrongly marked. mHub counts the same way."""
    both = total(agreed([found, right], 2))
    return max(0.0, total(right) - both), max(0.0, total(found) - both)
