"""
What someone can go by who corrects a recording's breaks, taken from the measurements: where it looks like commercials,
where the channel's logo, black pictures and silence are, and the places where a commercial may well begin or end.

The places are for a list that is split again and again, so they come with the best one first. Each is the first picture
after a cut or after black. It counts most when the model sees something else after it than before it, and also when it is
black or silent there. Changing these numbers a little, or a lot, hardly changed how many corrected breaks were
found that way (2026-12-28), so they are round ones.
"""
import gzip
import json
import os
from bisect import bisect_left
from itertools import accumulate
from pathlib import Path

from .breaks import Break
from .firstpass import CHANCES, FEATURES
from .secondlook import LOGO_AGAIN

CLUES = "clues.json"
FORMAT = 1  # raise it with any change here, so that kept clues are made again
AROUND = 20  # how many seconds the model's chances are compared, before and after a place
DARK = 0.3  # what black counts for, and silence too. The model counts for up to 1, and a cut for up to CUT
CUT = 0.1
STRONG = 30.0  # pycommflag's measure of how different two pictures are. Few cuts are above this
BY = 0.3  # seconds between a cut and the black or the silence that belongs to it
QUIET = 0.01  # of the loudest moment in the recording
APART = 5.0  # places are at least this far apart, because no commercial is shorter
MOST = 500


def runs(times: list[float], on: list[bool], join: float = 0.0, least: float = 0.0) -> list[Break]:
    """From when to when something was so. `join` closes short gaps, and what is then shorter than `least` is left out."""
    found: list[Break] = []
    was = False
    for at, now in zip(times, on):
        if was:
            found[-1][1] = at
        if now and not was:
            if found and at - found[-1][1] <= join:
                found[-1][1] = at
            else:
                found.append([at, at])
        was = now
    return [run for run in found if run[1] - run[0] >= least]


def _near(found: list[Break], at: float) -> bool:
    i = bisect_left(found, [at + BY])
    return i > 0 and found[i - 1][1] >= at - BY


def places(cuts: list[tuple[float, float]], chances: list[tuple[float, float]], black: list[Break], quiet: list[Break]) -> list[float]:
    """Where to split, the best place first. `cuts` are times with how different the picture is from the one before."""
    seconds = [at for at, _ in chances]
    sums = [0.0, *accumulate(chance for _, chance in chances)]

    def mean(a: int, b: int) -> float:
        return (sums[b] - sums[a]) / max(b - a, 1)

    def worth(at: float, difference: float) -> float:
        i = bisect_left(seconds, at)
        change = abs(mean(i, min(i + AROUND, len(seconds))) - mean(max(i - AROUND, 0), i))
        return change + DARK * _near(black, at) + DARK * _near(quiet, at) + CUT * min(difference / STRONG, 1)

    chosen: list[float] = []  # in order, to look only at the neighbors
    best: list[float] = []
    for _, at in sorted(((worth(at, difference), at) for at, difference in cuts), reverse=True):
        i = bisect_left(chosen, at)
        if all(abs(at - other) >= APART for other in chosen[max(i - 1, 0):i + 1]):
            chosen.insert(i, at)
            best.append(at)
            if len(best) == MOST:
                break
    return best


def make(features: dict, kept: dict) -> dict:
    """From pycommflag's features and what its model made of them."""
    column = {name: i for i, name in enumerate(features["frames_header"])}
    frames = features["frames"]
    times = [round(frame[column["time"]], 3) for frame in frames]
    chances = list(zip(kept["times"], kept["chances"]))
    black = runs(times, [bool(frame[column["is_blank"]]) for frame in frames])
    # Without any sound, everything would be silent and say nothing.
    volumes = [frame[column["fvol"]] for frame in frames]
    quiet = runs(times, [volume < QUIET for volume in volumes]) if any(volumes) else []
    # The strongest cuts, one in two seconds, and the first picture after each black.
    most = sorted(((frame[column["diff"]], at) for frame, at in zip(frames, times)), reverse=True)[:int(times[-1] / 2) + 1] if times else []
    cuts = {**{end: 0.0 for _, end in black}, **{at: difference for difference, at in most}}
    return {
        "format": FORMAT,
        "likely": runs(kept["times"], [chance >= 0.5 for chance in kept["chances"]], least=2),
        # None when this channel has no logo that pycommflag knows how to find.
        "logo": runs(times, [bool(frame[column["logo_present"]]) for frame in frames], join=1, least=2) if features["logo"] else None,
        "black": black,
        "quiet": [run for run in quiet if run[1] - run[0] >= BY],
        "places": places([(at, difference) for at, difference in sorted(cuts.items()) if at > 0], chances, black, quiet),
    }


def clues(folder: Path) -> dict:
    """The clues of a measured recording, with the logo from the second look where the first found none. That one may come later, so it isn't kept with the rest."""
    made = _kept(folder)
    again = folder / LOGO_AGAIN
    if made["logo"] is None and again.exists():
        made["logo"] = json.loads(again.read_text()) or None
    return made


def _kept(folder: Path) -> dict:
    """Made once, also from older measurements, because reading the features takes seconds."""
    kept = folder / CLUES
    if kept.exists() and (made := json.loads(kept.read_text()))["format"] == FORMAT:
        return made
    with gzip.open(folder / FEATURES, "rt") as file:
        features = json.load(file)
    made = make(features, json.loads((folder / CHANCES).read_text()))
    new = folder / f"{CLUES}.{os.getpid()}.new"
    new.write_text(json.dumps(made))
    os.replace(new, kept)
    return made
