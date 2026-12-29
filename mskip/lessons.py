"""
The recordings someone corrected in mHub, and what each program had found in them.

mhub-export.js reads them from mHub's database, and only what is needed here. They are private: they stay in the data
folder and never go into this repository.
"""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .breaks import Break, tidy

FORMAT = 1


@dataclass
class Recording:
    id: int
    title: str
    channel: str
    station: str  # Gracenote ID, or "" when mHub knows none
    file: str
    deleted: bool
    length: float
    show: Break  # when the show itself runs by the guide, in seconds of the recording
    right: list[Break] | None  # as corrected, or None
    found: dict[str, list[Break]]  # by program
    logo: list[Break] | None = None  # when the channel's logo is in the picture, or None when that isn't known
    marks: list[Break] = field(default_factory=list)  # breaks the stream itself gives away
    chances: list[tuple[float, float]] = field(default_factory=list)  # each second, and how much it looks like commercials to pycommflag's model


def _recording(row: dict) -> Recording:
    length = float(row["length"])
    return Recording(
        id=int(row["id"]), title=row["title"], channel=row["channel"], station=row["station"], file=row["file"], deleted=bool(row["deleted"]),
        length=length, show=[(row["start"] - row["started_at"]) / 1000, (row["stop"] - row["started_at"]) / 1000],
        right=None if row["right"] is None else tidy(row["right"], length),
        found={program: tidy(breaks, length) for program, breaks in row["found"].items()},
        marks=tidy(row.get("marks", []), length))  # not from mHub before 0.37.1


def read(text: str) -> list[Recording]:
    try:
        export = json.loads(text)
    except ValueError:
        raise SystemExit("That isn't what the export script prints. Did mHub's container show an error?")
    if not isinstance(export, dict) or export.get("format") != FORMAT:
        raise SystemExit("These lessons are from another version of mSkip. Export them again.")
    return [_recording(row) for row in export["recordings"]]


def path(data: Path) -> Path:
    return data / "lessons.json"


def save(data: Path, text: str) -> list[Recording]:
    """Replaces the lessons once the new ones could be read. Those from before stay beside them."""
    recordings = read(text)
    data.mkdir(parents=True, exist_ok=True)
    new, now = data / "lessons.new.json", path(data)
    new.write_text(text)
    if now.exists():
        os.replace(now, data / "lessons.previous.json")
    os.replace(new, now)
    return recordings


def load(data: Path) -> list[Recording]:
    if not path(data).exists():
        raise SystemExit(f"There are no lessons in {data} yet. The README says how to export them from mHub.")
    return read(path(data).read_text())


def corrected(recordings: list[Recording], unclear: set[int]) -> list[Recording]:
    """Those that can teach: corrected, and without doubt."""
    return [r for r in recordings if r.right is not None and r.id not in unclear]


def unclear(data: Path) -> set[int]:
    """Recordings whose correction is doubtful, so they neither teach nor test: unclear.txt has an ID per line, and # starts a remark."""
    file = data / "unclear.txt"
    lines = file.read_text().splitlines() if file.exists() else []
    try:
        return {int(text) for line in lines if (text := line.split("#")[0].strip())}
    except ValueError as error:
        raise SystemExit(f"unclear.txt needs one recording's ID per line: {error}")
