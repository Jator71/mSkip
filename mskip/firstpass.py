"""
pycommflag's first pass over one recording, with everything it measured kept: python -m mskip.firstpass <recording> <folder>

pycommflag itself is used as it is. This is a program of its own, because TensorFlow only gives its memory back when it ends.
"""
import gzip
import json
import os
import sys
from pathlib import Path

FEATURES = "features.json.gz"  # pycommflag's feature log: what it saw and heard in every frame
LOGO = "logo.json"  # when it saw the channel's logo. It is also in the features, but those take seconds to read
CHANCES = "chances.json"  # what its model makes of that: the chance of a commercial, second by second


def logo(folder: Path) -> list[list[float]]:
    """From when to when the logo was in the picture. Empty when it found none on this channel. Made once from the features, also from older ones."""
    kept = folder / LOGO
    if kept.exists():
        return json.loads(kept.read_text())
    with gzip.open(folder / FEATURES, "rt") as file:
        features = json.load(file)
    runs: list[list[float]] = []
    if features["logo"]:
        time, seen = (features["frames_header"].index(name) for name in ("time", "logo_present"))
        shown = False
        for frame in features["frames"]:
            if frame[seen] and not shown:
                runs.append([round(frame[time], 3), round(frame[time], 3)])
            elif shown:
                runs[-1][1] = round(frame[time], 3)
            shown = bool(frame[seen])
    new = folder / f"{LOGO}.{os.getpid()}.new"
    new.write_text(json.dumps(runs))
    os.replace(new, kept)
    return runs


def run(video: str, folder: Path) -> None:
    from pycommflag import neural, processor
    from pycommflag.options import get_options

    from .clues import clues

    opts = get_options().parse_args(["-f", video, "-q", "--no-download"])
    log = str(folder / FEATURES)
    # The same steps as its own command, which only keeps the breaks.
    processor.process_video(video, log, opts)
    features = processor.read_feature_log(log)
    predicted = neural.raw_predict(features, opts)
    times = [float(at) for at, _ in predicted]
    chances = [float(chance) for _, chance in predicted]
    tags = neural.post_predict(features, chances, times, opts) if predicted else []
    answer = {
        "format": 1, "pycommflag": os.environ.get("PYCOMMFLAG_VERSION", ""), "file": video, "length": features["duration"],
        "times": [round(at, 3) for at in times], "chances": [round(chance, 4) for chance in chances],
        "breaks": [[round(float(start), 3), round(float(end), 3)] for _, (start, end) in tags],
    }
    (folder / CHANCES).write_text(json.dumps(answer))
    logo(folder)
    clues(folder)


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]))
