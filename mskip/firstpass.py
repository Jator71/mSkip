"""
pycommflag's first pass over one recording, with everything it measured kept: python -m mskip.firstpass <recording> <folder>

pycommflag itself is used as it is. This is a program of its own, because TensorFlow only gives its memory back when it ends.
"""
import json
import os
import sys
from pathlib import Path

FEATURES = "features.json.gz"  # pycommflag's feature log: what it saw and heard in every frame
CHANCES = "chances.json"  # what its model makes of that: the chance of a commercial, second by second


def run(video: str, folder: Path) -> None:
    from pycommflag import neural, processor
    from pycommflag.options import get_options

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


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]))
