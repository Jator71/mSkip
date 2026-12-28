import gzip
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from mskip import clues

HEADER = ["time", "logo_present", "is_blank", "diff", "fvol"]


def measurement(logo=True):
    """Ten minutes with four pictures a second: commercials from 200 to 320, with black and silence before and after, and a cut every 10 seconds."""
    frames = []
    for i in range(2400):
        at = i / 4
        dark = 199.5 <= at < 200 or 319.5 <= at < 320
        frames.append([at, int(logo and not 199.5 <= at < 320), int(dark), 40.0 if at % 10 == 0 else 1.0, 0.0 if dark else 0.5])
    kept = {"file": "a.ts", "times": [s + 0.5 for s in range(600)], "chances": [0.9 if 200 <= s < 320 else 0.1 for s in range(600)]}
    return {"frames_header": HEADER, "frames": frames, "logo": [1] if logo else None}, kept


class Clues(unittest.TestCase):
    def test_what_there_is(self):
        made = clues.make(*measurement())
        self.assertEqual(made["black"], [[199.5, 200.0], [319.5, 320.0]])
        self.assertEqual(made["quiet"], made["black"])
        self.assertEqual(made["logo"], [[0.0, 199.5], [320.0, 599.75]])
        self.assertEqual(made["likely"], [[200.5, 320.5]])

    def test_the_best_places_come_first(self):
        places = clues.make(*measurement())["places"]
        self.assertEqual(sorted(places[:2]), [200.0, 320.0])
        self.assertTrue(all(abs(a - b) >= clues.APART for i, a in enumerate(places) for b in places[:i]))
        self.assertIn(410.0, places, "also cuts within the show, for whoever splits on")

    def test_without_logo_or_sound(self):
        features, kept = measurement(logo=False)
        for frame in features["frames"]:
            frame[4] = 0.0
        made = clues.make(features, kept)
        self.assertIsNone(made["logo"])
        self.assertEqual(made["quiet"], [])
        self.assertEqual(sorted(made["places"][:2]), [200.0, 320.0])

    def test_nothing_measured(self):
        made = clues.make({"frames_header": HEADER, "frames": [], "logo": None}, {"times": [], "chances": []})
        self.assertEqual((made["likely"], made["places"]), ([], []))

    def test_short_gaps_are_closed(self):
        times = [float(i) for i in range(10)]
        on = [i in (1, 2, 4, 5, 9) for i in range(10)]
        self.assertEqual(clues.runs(times, on), [[1, 3], [4, 6], [9, 9]])
        self.assertEqual(clues.runs(times, on, join=1, least=2), [[1, 6]])

    def test_made_once_until_the_format_changes(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        features, kept = measurement()
        (folder / "chances.json").write_text(json.dumps(kept))
        with gzip.open(folder / "features.json.gz", "wt") as file:
            json.dump(features, file)
        made = clues.clues(folder)
        (folder / "features.json.gz").unlink()
        self.assertEqual(clues.clues(folder), made)
        (folder / clues.CLUES).write_text(json.dumps({**made, "logo": None}))
        self.assertIsNone(clues.clues(folder)["logo"])
        (folder / "logo-again.json").write_text("[[3, 90]]")
        self.assertEqual(clues.clues(folder)["logo"], [[3, 90]], "found by looking again")
        (folder / clues.CLUES).write_text(json.dumps({"format": 0}))
        with self.assertRaises(FileNotFoundError):
            clues.clues(folder)
