"""
Looks again for the channel's logo in a long recording where pycommflag found none: python -m mskip.secondlook <recording> <folder>

Where whole pictures come more than about a second apart, pycommflag also searches the pictures between them, and it can then
miss a logo that is plain to see. This searches whole pictures only. How a logo is told from the rest of the picture stays
pycommflag's own. A program of its own, so the service can stop it.
"""
import io
import json
import os
import sys
import time
from collections.abc import Iterator
from pathlib import Path

LOGO_AGAIN = "logo-again.json"  # as logo.json, and [] when it isn't found this way either
FIRST = 3600.0  # seconds to search for it, as pycommflag does
EVERY = 0.9  # seconds between the pictures that are looked at, at least
RATE = 25_000_000  # bytes a second. The recordings may be on a network drive, and whoever watches something needs it too


class Slowly(io.RawIOBase):
    """A file that is never read faster than RATE."""

    def __init__(self, path: str, rate: float = RATE):
        self.file, self.rate, self.free = open(path, "rb"), rate, time.monotonic()

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def seek(self, to: int, whence: int = 0) -> int:
        return self.file.seek(to, whence)

    def tell(self) -> int:
        return self.file.tell()

    def read(self, size: int = -1) -> bytes:
        data = self.file.read(size)
        now = time.monotonic()
        # What wasn't used while decoding took longer isn't made up for.
        self.free = max(self.free, now) + len(data) / self.rate
        if self.free - now > 0.05:
            time.sleep(self.free - now)
        return data

    def close(self) -> None:
        self.file.close()
        super().close()


def runs(seen: list[tuple[float, bool]]) -> list[list[float]]:
    """From when to when it was there, going by single pictures."""
    out: list[list[float]] = []
    before = False
    for at, there in seen:
        if there and before:
            out[-1][1] = round(at, 3)
        elif there:
            out.append([round(at, 3), round(at, 3)])
        before = there
    return out


def pictures(video: str, until: float = float("inf")) -> Iterator:
    """The time of each whole picture from where the video begins, as in pycommflag, and the picture."""
    import av

    with Slowly(video) as file, av.open(file) as container:
        stream = container.streams.video[0]
        stream.codec_context.skip_frame = "NONKEY"
        begin = float(stream.start_time * stream.time_base)
        last = -EVERY
        for packet in container.demux(stream):
            try:
                frames = packet.decode()
            except av.error.FFmpegError:
                continue  # bad reception
            for frame in frames:
                if frame.time is None or frame.time - begin < last + EVERY:
                    continue
                last = frame.time - begin
                if last > until:
                    return
                yield last, frame


def look(video: str) -> list[list[float]]:
    import numpy as np
    from pycommflag import logo_finder as finder

    total, shape, count = None, None, 0
    for _, frame in pictures(video, FIRST):
        if total is None:
            shape = (frame.height, frame.width)
            total = np.zeros(shape, np.uint32)
        if (frame.height, frame.width) == shape:
            total += finder._edges(finder._gray(frame))
            count += 1
    logo = finder._analyze(total, count, shape) if count else None
    if not logo:
        return []
    # Ads can come in another size, where the logo's place means nothing.
    return runs([(at, bool((frame.height, frame.width) == shape and finder.check_frame(frame, logo))) for at, frame in pictures(video)])


def run(video: str, folder: Path) -> None:
    found = look(video)
    new = folder / f"{LOGO_AGAIN}.{os.getpid()}.new"
    new.write_text(json.dumps(found))
    os.replace(new, folder / LOGO_AGAIN)


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]))
