import argparse
import os
import sys
from pathlib import Path

from . import find, lessons, measure, score


def main() -> int:
    parser = argparse.ArgumentParser(prog="mskip", description="Will find commercials in recordings and learn from corrections. So far it prepares that.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("export-script", help="print the script that reads the lessons inside mHub's container")
    commands.add_parser("save-lessons", help="save what that script printed, from standard input")
    commands.add_parser("score", help="compare what each program found with the corrections")
    commands.add_parser("measure", help="measure every recording that isn't measured yet, and keep the measurements")
    command = parser.parse_args().command
    data = Path(os.environ.get("DATA_DIR", "/data"))
    if command == "export-script":
        print(Path(__file__).with_name("mhub-export.js").read_text(), end="")
    elif command == "save-lessons":
        saved = lessons.save(data, sys.stdin.read())
        print(f"{len(saved)} recordings saved, {sum(r.right is not None for r in saved)} of them corrected")
    elif command == "score":
        recordings, unclear = lessons.load(data), lessons.unclear(data)
        good = score.usable(recordings, unclear)
        chances = {r.id: find.chances(measure.folder(data, r), r) for r in good}
        found = find.held_out([(r, find.evidence(r, chances[r.id])) for r in good])
        print(score.report(recordings, unclear, found))
        print(f"\n{sum(c is not None for c in chances.values())} of these {len(good)} are measured. mSkip uses pycommflag's breaks for the others.")
    elif command == "measure":
        return 1 if measure.measure_all(data, lessons.load(data)) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
