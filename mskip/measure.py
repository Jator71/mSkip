"""Measures recordings once and keeps that, because it takes longest and the recordings may be deleted later."""
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .firstpass import CHANCES
from .lessons import Recording


def folder(data: Path, recording: Recording) -> Path:
    # Another server's recordings may have the same IDs one day.
    return data / "measurements" / f"mhub-{recording.id}"


def waiting(data: Path, recordings: list[Recording]) -> list[Recording]:
    """What isn't measured yet and still has its file: corrected ones first, because only they can teach or test."""
    left = [r for r in recordings if not r.deleted and not (folder(data, r) / CHANCES).exists() and Path(r.file).is_file()]
    return sorted(left, key=lambda r: r.right is None)


def measure(data: Path, recording: Recording) -> bool:
    """In a folder of its own first, so whatever stops it, no half measurement counts as done."""
    done = folder(data, recording)
    part = done.with_name(f"{done.name}.part")
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    ran = subprocess.run([sys.executable, "-m", "mskip.firstpass", recording.file, str(part)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    if ran.returncode != 0:
        shutil.rmtree(part, ignore_errors=True)
        last = [line for line in ran.stdout.splitlines() if line.strip()][-1:] or [f"it stopped with code {ran.returncode}"]
        print(f"  failed: {last[0].strip()[:300]}", flush=True)
        return False
    part.rename(done)
    return True


def measure_all(data: Path, recordings: list[Recording]) -> int:
    """How many failed. They are tried again the next time."""
    unseen = sum(not r.deleted and not Path(r.file).is_file() for r in recordings)
    if unseen:
        print(f"{unseen} recordings aren't where mHub has them. This container needs the same folders, under the same names", flush=True)
    queue = waiting(data, recordings)
    print(f"{len(queue)} to measure, one after the other", flush=True)
    failed = 0
    for i, recording in enumerate(queue, 1):
        print(f"{i} of {len(queue)}: {recording.title}, {recording.channel}, {recording.length / 60:.0f} minutes long", flush=True)
        began = time.monotonic()
        if measure(data, recording):
            print(f"  measured in {(time.monotonic() - began) / 60:.0f} minutes", flush=True)
        else:
            failed += 1
    print(f"Done, {failed} failed" if failed else "Done", flush=True)
    return failed
