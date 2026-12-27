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
        db = sqlite3.connect(self.data / "msuite.db")
        db.executescript(TABLES)
        db.close()
        ran = subprocess.run(["node", "-"], input=SCRIPT.read_text(), env={**os.environ, "DATA_DIR": str(self.data)}, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        one, two, three = lessons.read(ran.stdout)
        self.assertEqual((one.station, one.show, one.right), ("12345", [60, 1860], [[3, 4]]))
        self.assertEqual(one.found, {"livetv": [[7, 8]], "comskip": [[5, 6]]}, "only the first answer, from before the correction")
        self.assertEqual((two.station, two.deleted, two.right, two.found), ("", True, [], {"comskip": [[1, 2]]}))
        self.assertEqual((three.right, three.found), (None, {}))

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
