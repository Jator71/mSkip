"""
Finds the commercials: weighs what each program says with the guide times, second by second, and cuts that into breaks.

How far to trust each of them isn't written here. It is learned from the corrected recordings, so nothing derived from
them gets into this repository, and it is tested on shows it hasn't learned from (`held_out`).
"""
import json
from pathlib import Path

import numpy as np

from .breaks import Break, compare, tidy
from .firstpass import CHANCES
from .lessons import Recording

PROGRAMS = ["pycommflag", "livetv", "comskip"]
# A guide time is about right, so what is just outside it counts less than what is this far outside.
RAMP = 60.0
# A show that really ends or begins near its guide time usually has a break there. Without one, it may have run over.
NEAR = 150.0
# An hour of a long game says no more than an hour of something else, but it shouldn't outweigh all other recordings.
MOST = 3600.0
RIDGE = 20.0  # keeps the weights small, because there are few recordings to learn from
# What a change between show and commercials may have to be worth. The best one for the lessons is used.
COSTS = [5.0, 10.0, 20.0, 40.0, 80.0]
SNAP = 12.0  # how far an edge may move to one that a program found, which is on a real cut


def _covered(breaks: list[Break], seconds: int) -> np.ndarray:
    """How much of each second is in a break, from 0 to 1."""
    at = np.arange(seconds, dtype=float)
    out = np.zeros(seconds)
    for start, end in breaks:
        out += np.clip(np.minimum(at + 1, end) - np.maximum(at, start), 0, 1)
    return out


def chances(folder: Path | None, recording: Recording) -> np.ndarray | None:
    """pycommflag's own chance for each second, when the recording is measured. It says how sure it was, its breaks don't."""
    file = folder and folder / CHANCES
    if not file or not file.exists():
        return None
    answer = json.loads(file.read_text())
    if len(answer["times"]) < 2:
        return None
    return np.interp(np.arange(int(np.ceil(recording.length))) + 0.5, answer["times"], answer["chances"])


def _break_near(recording: Recording, at: float) -> bool:
    """Whether a program saw a break at this moment or close to it."""
    return any(start <= at + NEAR and end >= at - NEAR for program in PROGRAMS for start, end in recording.found.get(program, []))


def evidence(recording: Recording, measured: np.ndarray | None = None) -> np.ndarray:
    """A row for each second, with what speaks for a commercial."""
    seconds = int(np.ceil(recording.length))
    votes = np.stack([_covered(recording.found.get(program, []), seconds) for program in PROGRAMS])
    count = votes.sum(axis=0)
    # Without measurements, its breaks stand in for the chance.
    sure = np.clip(measured if measured is not None else 0.1 + 0.8 * votes[0], 0.02, 0.98)
    middle = np.arange(seconds) + 0.5
    start, stop = recording.show
    before, after = np.clip((start - middle) / RAMP, 0, 1), np.clip((middle - stop) / RAMP, 0, 1)
    begins, ends = _break_near(recording, start), _break_near(recording, stop)
    return np.stack([
        np.ones(seconds), *votes, np.log(sure / (1 - sure)), np.clip(count - 1, 0, 1),
        before * begins, before * (not begins), after * ends, after * (not ends),
    ], axis=1)


def learn(lessons: list[tuple[Recording, np.ndarray]]) -> np.ndarray:
    """The weights that explain the corrections best (logistic regression)."""
    rows = np.concatenate([x for _, x in lessons])
    right = np.concatenate([_covered(r.right or [], len(x)) for r, x in lessons])
    worth = np.concatenate([np.full(len(x), min(1.0, MOST / len(x))) for _, x in lessons])
    keep = np.full(rows.shape[1], RIDGE)
    keep[0] = 0.0
    weights = np.zeros(rows.shape[1])
    for _ in range(50):
        chance = 1 / (1 + np.exp(-np.clip(rows @ weights, -30, 30)))
        slope = rows.T @ (worth * (right - chance)) - keep * weights
        bend = (rows * (worth * chance * (1 - chance))[:, None]).T @ rows + np.diag(keep + 1e-6)
        step = np.linalg.solve(bend, slope)
        weights += step
        if np.abs(step).max() < 1e-6:
            break
    return weights


def cut(score: np.ndarray, cost: float) -> list[Break]:
    """The breaks that fit the scores best when every change costs something, so a doubtful moment doesn't split a break."""
    seconds = len(score)
    best = [0.0, 0.0]  # up to here, ending in show or in commercials
    came = np.zeros((seconds, 2), dtype=bool)  # whether it changed at this second
    for i, value in enumerate(score.tolist()):
        show, ads = best
        came[i] = ads - cost > show, show - cost > ads
        best = [max(show, ads - cost), max(ads, show - cost) + value]
    state = int(best[1] > best[0])
    out: list[Break] = []
    end = seconds
    for i in range(seconds - 1, -1, -1):
        if came[i, state] and i > 0:
            if state:
                out.append([float(i), float(end)])
            end, state = i, 1 - state
    if state:
        out.append([0.0, float(end)])
    return out[::-1]


def _snap(recording: Recording, breaks: list[Break]) -> list[Break]:
    """The scores only know whole seconds. The programs found real cuts, so the nearest of their edges is better."""
    known = [recording.found.get(program, []) for program in PROGRAMS]
    sides = [sorted({b[side] for found in known for b in found}) for side in (0, 1)]

    def near(at: float, side: int) -> float:
        closest = min(sides[side], key=lambda edge: abs(edge - at), default=at)
        return closest if abs(closest - at) <= SNAP else at

    return tidy([[near(start, 0), near(end, 1)] for start, end in breaks], recording.length)


class Finder:
    def __init__(self, lessons: list[tuple[Recording, np.ndarray]]):
        self.weights = learn(lessons)
        self.cost = min(COSTS, key=lambda cost: self._wrong(lessons, cost))

    def _wrong(self, lessons: list[tuple[Recording, np.ndarray]], cost: float) -> float:
        return sum(sum(compare(cut(rows @ self.weights, cost), recording.right or [])) for recording, rows in lessons)

    def find(self, recording: Recording, rows: np.ndarray) -> list[Break]:
        return _snap(recording, cut(rows @ self.weights, self.cost))


def held_out(lessons: list[tuple[Recording, np.ndarray]]) -> dict[int, list[Break]]:
    """What it finds in each recording when it has learned only from the other shows. Empty with fewer than three shows."""
    titles = {r.title for r, _ in lessons}
    if len(titles) < 3:
        return {}
    out: dict[int, list[Break]] = {}
    for title in titles:
        finder = Finder([(r, x) for r, x in lessons if r.title != title])
        out |= {r.id: finder.find(r, x) for r, x in lessons if r.title == title}
    return out
