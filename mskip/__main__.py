import argparse
import os
import sys
from pathlib import Path

from . import VERSION, find, lessons, measure, score, serve


def main() -> int:
    parser = argparse.ArgumentParser(prog="mskip", description="Will find commercials in recordings and learn from corrections. So far it prepares that.")
    parser.add_argument("--version", action="version", version=f"mSkip {VERSION}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("export-script", help="print the script that reads the lessons inside mHub's container")
    commands.add_parser("save-lessons", help="save what that script printed, from standard input")
    commands.add_parser("score", help="compare what each program found with the corrections")
    measuring = commands.add_parser("measure", help="measure every recording that isn't measured yet, and keep the measurements")
    measuring.add_argument("--at-once", type=int, choices=range(1, 17), default=measure.AT_ONCE, metavar="N", help="how many recordings at the same time, %(default)s if not given. Each needs about 5 GB of memory")
    commands.add_parser("serve", help="answer mHub, which asks about each recording that has finished")
    options = parser.parse_args()
    command = options.command
    data = Path(os.environ.get("DATA_DIR", "/data"))
    if command == "export-script":
        print(Path(__file__).with_name("mhub-export.js").read_text(), end="")
    elif command == "save-lessons":
        saved = lessons.save(data, sys.stdin.read())
        print(f"{len(saved)} recordings saved, {sum(r.right is not None for r in saved)} of them corrected")
    elif command == "score":
        recordings, unclear = score.as_new(measure.complete(data, lessons.load(data))), lessons.unclear(data)
        print(score.report(recordings, unclear, find.held_out(score.usable(recordings, unclear), lessons.corrected(recordings, unclear))))
    elif command == "measure":
        return 1 if measure.measure_all(data, lessons.load(data), options.at_once) else 0
    elif command == "serve":
        serve.serve(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
