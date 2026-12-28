"""How far each program is from the corrections, and how simple ways to combine them would have done."""
from collections.abc import Callable
from dataclasses import replace

from .breaks import Break, agreed, compare, tidy
from .find import EDGE
from .lessons import Recording, corrected

NAMES = {"pycommflag": "pycommflag", "comskip": "Comskip"}
# mHub no longer asks LiveTV Ad Detector (0.35.0). find.py still uses what it said about older recordings, but the score
# leaves it out, because it has to say what a new recording can expect.
RETIRED = "livetv"


def _agreed(recording: Recording, least: int) -> list[Break]:
    return agreed([recording.found[program] for program in NAMES], least)


def with_guide(recording: Recording, breaks: list[Break]) -> list[Break]:
    """Adds what the guide says is another show, before and after this one."""
    start, stop = recording.show
    return tidy([*breaks, [0.0, start], [stop, recording.length]], recording.length)


# Nothing here is learned, so these are fair on every recording. mSkip has to do better than the best of them.
RULES: dict[str, Callable[[Recording], list[Break]]] = {
    **{name: (lambda r, program=program: r.found[program]) for program, name in NAMES.items()},
    "Either of the two": lambda r: _agreed(r, 1),
    "Both": lambda r: _agreed(r, 2),
}
RULES |= {f"{name} + guide times": (lambda r, rule=rule: with_guide(r, rule(r))) for name, rule in RULES.items()}


def missed_at_edges(found: list[Break], right: list[Break], length: float) -> float:
    """The part of what was missed that is in the breaks at the very start and end, mostly leftovers of other shows."""
    edges = [b for b in right if b[0] <= EDGE or b[1] >= length - EDGE]
    return compare(found, edges)[0]


def clock(seconds: float) -> str:
    minutes, rest = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{rest:02}" if hours else f"{minutes}:{rest:02}"


def _table(head: list[str], rows: list[list[str]]) -> str:
    widths = [max(len(row[i]) for row in [head, *rows]) for i in range(len(head))]
    lines = [head, ["-" * width for width in widths], *rows]
    return "\n".join("  ".join(cell.rjust(width) if i else cell.ljust(width) for i, (cell, width) in enumerate(zip(line, widths))).rstrip() for line in lines)


MSKIP = "mSkip, on shows it hadn't seen"


def as_new(recordings: list[Recording]) -> list[Recording]:
    """The recordings with only what mSkip would know of them today."""
    return [replace(r, found={program: breaks for program, breaks in r.found.items() if program != RETIRED}) for r in recordings]


def usable(recordings: list[Recording], unclear: set[int]) -> list[Recording]:
    """Those that can teach and test: corrected without doubt, and every program has looked at them."""
    return [r for r in corrected(recordings, unclear) if all(program in r.found for program in NAMES)]


def report(recordings: list[Recording], unclear: set[int], mskip: dict[int, list[Break]] | None = None) -> str:
    """`mskip` is what mSkip found, by recording: for all usable ones, or empty when there are too few lessons."""
    judged = [r for r in recordings if r.right is not None]
    if not judged:
        return "Nobody has corrected a recording yet, so there is nothing to compare with."
    out: list[str] = []
    rules = {**RULES, **({MSKIP: lambda r: mskip[r.id]} if mskip else {})}
    good = {r.id for r in usable(recordings, unclear)}
    sums = {name: [0.0, 0.0, 0.0] for name in rules}
    best, counted = 0.0, 0
    for r in judged:
        results = {program: compare(breaks, r.right) for program, breaks in r.found.items()}
        lacking = [name for program, name in NAMES.items() if program not in results]
        why = "left out as unclear" if r.id in unclear else f"left out, no answer from {' and '.join(lacking)}" if lacking else ""
        shown = {NAMES.get(program, program): result for program, result in results.items()}
        if r.id in good:
            # What the guide times change, which only helps when the show kept to them.
            shown |= {name: compare(rules[name](r), r.right) for name in ("Both", "Both + guide times", MSKIP) if name in rules}
        rows = [[name, clock(missed), clock(wrong), clock(missed + wrong)] for name, (missed, wrong) in shown.items()]
        out.append(f"{r.id}: {r.title}, {r.channel}{f' ({why})' if why else ''}\n{_table(['', 'Missed', 'Wrong', 'Total'], rows)}")
        if r.id not in good:
            continue
        counted += 1
        best += min(sum(results[program]) for program in NAMES)
        for name, rule in rules.items():
            found = rule(r)
            sums[name] = [a + b for a, b in zip(sums[name], [*compare(found, r.right), missed_at_edges(found, r.right, r.length)])]
    if counted:
        rows = [[name, clock(missed), clock(edges), clock(wrong), clock(missed + wrong)] for name, (missed, wrong, edges) in sorted(sums.items(), key=lambda item: item[1][0] + item[1][1])]
        rows.append(["The best program, picked per recording", "", "", "", clock(best)])
        out.append(f"All {counted} together, the best first\n{_table(['', 'Missed', 'of it at start/end', 'Wrong', 'Total'], rows)}")
    return "\n\n".join(out)
