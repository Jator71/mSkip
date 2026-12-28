"""Measures recordings once and keeps that, because it takes longest and the recordings may be deleted later."""
import json
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .breaks import tidy
from .find import may_pause
from .firstpass import CHANCES, FEATURES, LOGO, logo
from .lessons import Recording

AT_ONCE = 2  # pycommflag keeps only one to three processors busy, but one recording can take over 4 GB of memory


def folder(data: Path, recording: Recording) -> Path:
    # Another server's recordings may have the same IDs one day.
    return data / "measurements" / f"mhub-{recording.id}"


def measured(data: Path, recording: Recording) -> dict | None:
    """What is kept of a recording, if it is of this one: after mHub starts over, its IDs belong to other recordings."""
    try:
        kept = json.loads((folder(data, recording) / CHANCES).read_text())
    except FileNotFoundError:
        return None
    # A converted recording keeps its name and its times, but it may be in another folder or format by then.
    return kept if Path(kept["file"]).stem == Path(recording.file).stem else None


def complete(data: Path, recordings: list[Recording]) -> list[Recording]:
    """Adds what only the measurements have: the logo, and pycommflag's breaks where mHub has none from it."""
    for recording in recordings:
        if kept := measured(data, recording):
            recording.found.setdefault("pycommflag", tidy(kept["breaks"], recording.length))
            add_logo(data, recording)
    return recordings


def add_logo(data: Path, recording: Recording) -> None:
    """Only for what has use for it, because older measurements have to be read whole for this once."""
    kept = folder(data, recording)
    if may_pause(recording) and any((kept / name).exists() for name in (LOGO, FEATURES)):
        recording.logo = logo(kept)


def waiting(data: Path, recordings: list[Recording]) -> list[Recording]:
    """What isn't measured yet and still has its file: corrected ones first, because only they can teach or test."""
    left = [r for r in recordings if not r.deleted and Path(r.file).is_file() and measured(data, r) is None]
    return sorted(left, key=lambda r: r.right is None)


def measure(data: Path, recording: Recording, by: str = "", started: Callable[[subprocess.Popen], None] = lambda _: None) -> str | None:
    """
    What went wrong, or None. In a folder of its own first, so whatever stops it, no half measurement counts as done.

    The service and the command may run side by side, and `by` keeps their folders apart. `started` gets the program, to stop it.
    """
    done = folder(data, recording)
    part = done.with_name(f"{done.name}{by}.part")
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    ran = subprocess.Popen([sys.executable, "-m", "mskip.firstpass", recording.file, str(part)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    started(ran)
    said, _ = ran.communicate()
    if ran.returncode != 0:
        shutil.rmtree(part, ignore_errors=True)
        if ran.returncode == -9:
            return "it was stopped from outside, most likely because the memory ran out. Try fewer at once"
        last = [line for line in said.splitlines() if line.strip()][-1:] or [f"it stopped with code {ran.returncode}"]
        return last[0].strip()[:300]
    if measured(data, recording) is not None:
        shutil.rmtree(part)  # the other one was faster
    else:
        shutil.rmtree(done, ignore_errors=True)
        part.rename(done)
    return None


def say(line: str) -> None:
    # In one piece, because print by itself writes the end of the line apart, and another recording's line can get in between.
    print(line + "\n", end="", flush=True)


def measure_all(data: Path, recordings: list[Recording], at_once: int = AT_ONCE) -> int:
    """How many failed. They are tried again the next time."""
    unseen = sum(not r.deleted and not Path(r.file).is_file() for r in recordings)
    if unseen:
        print(f"{unseen} recordings aren't where mHub has them. This container needs the same folders, under the same names", flush=True)
    queue = waiting(data, recordings)
    print(f"{len(queue)} to measure, {at_once} at once", flush=True)

    def one(i: int, recording: Recording) -> bool:
        name = f"{i} of {len(queue)}: {recording.title}, {recording.channel}"
        say(f"{name}, {recording.length / 60:.0f} minutes long")
        began = time.monotonic()
        wrong = measure(data, recording)
        say(f"{name}, " + (f"failed: {wrong}" if wrong else f"measured in {(time.monotonic() - began) / 60:.0f} minutes"))
        return wrong is None

    # Threads are enough, because each only waits for a program of its own.
    with ThreadPoolExecutor(at_once) as pool:
        failed = sum(not good for good in pool.map(one, range(1, len(queue) + 1), queue))
    print(f"Done, {failed} failed" if failed else "Done", flush=True)
    return failed
