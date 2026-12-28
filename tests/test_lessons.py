import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

from mskip import lessons

SCRIPT = Path(lessons.__file__).with_name("mhub-export.js")
# The parts of mHub's tables that the script reads.
TABLES = """
CREATE TABLE shells (id TEXT PRIMARY KEY, station_id TEXT NOT NULL DEFAULT '');
CREATE TABLE recordings (id INTEGER PRIMARY KEY, shell_id TEXT, channel TEXT, title TEXT, code TEXT, start INTEGER, stop INTEGER, started_at INTEGER,
  status TEXT, file TEXT, length REAL, ads_state TEXT, ads TEXT, ads_from TEXT, ads_own TEXT, ads_checked TEXT, jumps TEXT, ads_problem TEXT NOT NULL DEFAULT '');
CREATE TABLE detections (id INTEGER PRIMARY KEY, recording_id INTEGER, program TEXT, state TEXT, ads TEXT);
INSERT INTO shells VALUES ('a', '12345');
INSERT INTO recordings (id, shell_id, channel, title, code, start, stop, started_at, status, file, length, ads_state, ads, ads_from, ads_own, ads_checked, jumps) VALUES
  (1, 'a', 'One', 'Corrected twice', 'S01E02', 100000, 1900000, 40000, 'done', '/recordings/1.ts', 2000, 'done', '[[5,6]]', 'comskip', '[[1,2]]', '[[3,4]]', NULL),
  (2, 'gone', 'Two', 'Corrected in mHub, then deleted', '', 0, 0, 0, 'deleted', '/recordings/2.ts', 10, '', '[[1,2]]', 'comskip', '[]', NULL, '[]'),
  (3, 'a', 'One', 'Not corrected', '', 0, 0, 0, 'done', '/recordings/3.ts', 10, 'failed', '[]', '', NULL, NULL, NULL),
  (4, 'a', 'One', 'Still recording', '', 0, 0, 0, 'recording', '/recordings/4.ts', 0, '', '[]', '', NULL, NULL, NULL);
INSERT INTO detections VALUES (1, 1, 'livetv', 'failed', '[]'), (2, 1, 'livetv', 'done', '[[7,8]]'), (3, 1, 'livetv', 'done', '[[3,4]]'), (4, 1, 'pycommflag', 'waiting', '[]');
"""


class Lessons(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.data)

    def test_export_from_mhub(self):
        one, two, three = self.export("")
        self.assertEqual((one.station, one.show, one.right), ("12345", [60, 1860], [[3, 4]]))
        self.assertEqual(one.found, {"livetv": [[7, 8]], "comskip": [[5, 6]]}, "only the first answer, from before the correction")
        self.assertEqual((two.station, two.deleted, two.right, two.found), ("", True, [], {"comskip": [[1, 2]]}))
        self.assertEqual((three.right, three.found), (None, {}))

    def export(self, change):
        db = sqlite3.connect(self.data / "msuite.db")
        db.executescript(TABLES + change)
        db.close()
        ran = subprocess.run(["node", "-"], input=SCRIPT.read_text(), env={**os.environ, "DATA_DIR": str(self.data)}, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return lessons.read(ran.stdout)

    def test_export_in_the_time_of_the_measurements(self):
        one, two, _ = self.export("""ALTER TABLE recordings ADD COLUMN picture_at TEXT;
            UPDATE recordings SET picture_at = '{"stream":1.5,"shown":2}', ads_checked = '[[0,1.2],[1,5],[10.25,20]]' WHERE id = 1;""")
        self.assertEqual((one.right, one.found), ([[0, 3.5], [8.75, 18.5]], {"livetv": [[5.5, 6.5]], "comskip": [[3.5, 4.5]]}))
        self.assertEqual(two.found, {"comskip": [[1, 2]]}, "not known, so left as it is")

    def test_the_marks_of_the_channel(self):
        one, two, _ = self.export("""ALTER TABLE recordings ADD COLUMN ads_stream TEXT NOT NULL DEFAULT '[]'; ALTER TABLE recordings ADD COLUMN picture_at TEXT;
            UPDATE recordings SET ads_stream = '[[10,20]]', picture_at = '{"stream":1.5,"shown":2}' WHERE id = 1;""")
        self.assertEqual((one.marks, two.marks), ([[8.5, 18.5]], []))
        (self.data / "msuite.db").unlink()
        self.assertEqual(self.export("")[0].marks, [], "an mHub that doesn't know them")

    def test_which_of_two_corrections_counts(self):
        column = "ALTER TABLE recordings ADD COLUMN checked_first INTEGER NOT NULL DEFAULT 0;"
        self.assertEqual(self.export(column)[0].right, [[1, 2]], "the one made in mHub")
        (self.data / "msuite.db").unlink()
        self.assertEqual(self.export(column + "UPDATE recordings SET checked_first = 1;")[0].right, [[3, 4]], "unless mHub says so")
        (self.data / "msuite.db").unlink()
        self.assertEqual(self.export(column + "UPDATE recordings SET ads_own = NULL;")[0].right, [[3, 4]])

    def test_a_failed_export_replaces_nothing(self):
        good = json.dumps({"format": 1, "recordings": []})
        lessons.save(self.data, good)
        for bad in ("", "Error: No such container", '{"format": 2}', "[]"):
            with self.assertRaises(SystemExit):
                lessons.save(self.data, bad)
        self.assertEqual(lessons.load(self.data), [])

    def test_unclear(self):
        self.assertEqual(lessons.unclear(self.data), set())
        (self.data / "unclear.txt").write_text("# doubtful\n12  # full of marketing\n\n7\n")
        self.assertEqual(lessons.unclear(self.data), {7, 12})
