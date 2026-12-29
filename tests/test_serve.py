import contextlib
import io
import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from subprocess import Popen
from unittest import mock

from mskip import VERSION, lessons, serve

# Stands in for the first pass: a file named slow takes long, and a bad one fails.
PASS = """
import json, sys, time
from pathlib import Path
file, folder = sys.argv[1:]
if "slow" in file: time.sleep(60)
if "bad" in file: sys.exit("ValueError: no picture")
(Path(folder) / "chances.json").write_text(json.dumps({"file": file, "breaks": [[600, 750]], "times": [], "chances": []}))
"""


def row(id, title, file, right=None, **found):
    return dict(id=id, title=title, channel="A channel", station="", file=file, deleted=False, start=60_000, stop=1_860_000, started_at=0, length=1920, right=right, found=found)


class Serve(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.data)
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        self.ran = []

        def program(command, **options):
            self.ran.append(Path(command[-2]).stem)
            return Popen([sys.executable, "-c", PASS, *command[-2:]], **options)

        patch = mock.patch("mskip.measure.subprocess.Popen", program)
        patch.start()
        self.addCleanup(patch.stop)
        self.server = serve.server(serve.Service(self.data), 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, body=None):
        request = urllib.request.Request(f"http://127.0.0.1:{self.server.server_port}{path}", method=method, data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:
                return answer.status, json.load(answer)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.load(error)

    def file(self, name):
        (self.data / name).touch()
        return str(self.data / name)

    def until(self, job, *states):
        for _ in range(400):
            answer = self.ask("GET", f"/jobs/{job}")[1]
            if answer["state"] in states:
                return answer
            time.sleep(0.02)
        self.fail(answer)

    def measure(self, id, file):
        return self.ask("POST", "/jobs", {"id": id, "file": file})[1]["id"]

    def test_measures_once_and_finds(self):
        file = self.file("a.ts")
        self.assertEqual(self.ask("GET", "/version"), (200, {"application": "mskip", "api": 1, "version": VERSION}))
        recordings = [row(1, "New", file, livetv=[[600, 760]]), *(row(id, f"Show {id}", "", [[0, 80], [1870, 1920]]) for id in (2, 3, 4, 5)), row(6, "New", "", [[0, 500]])]
        asked = {"id": 1, "lessons": {"format": 1, "recordings": recordings}}
        self.assertEqual(self.ask("POST", "/find", asked)[0], 409, "not measured yet")
        self.until(self.measure(1, file), "done")
        (self.data / "unclear.txt").write_text("5")
        self.assertEqual(self.ask("POST", "/find", asked), (200, {"breaks": [[0, 80], [600, 750], [1870, 1920]], "learned": 3}), "neither from the same show nor from an unclear one")
        self.assertEqual(len(lessons.load(self.data)), 6, "kept for the score")
        Path(file).unlink()
        self.until(self.measure(1, file), "done")
        self.assertEqual(self.ran, ["a"], "once, also when the recording is gone")

    def test_clues(self):
        file = self.file("a.ts")
        asked = {"id": 1, "file": file}
        self.assertEqual(self.ask("POST", "/clues", asked)[0], 409, "not measured yet")
        self.until(self.measure(1, file), "done")
        with mock.patch("mskip.clues.clues", lambda folder: {"folder": folder.name}):
            self.assertEqual(self.ask("POST", "/clues", asked), (200, {"folder": "mhub-1"}))
            self.assertEqual(self.ask("POST", "/clues", {"id": 1, "file": "/other.ts"})[0], 409, "that was another recording")

    def test_what_goes_wrong(self):
        self.assertEqual(self.until(self.measure(1, self.file("bad.ts")), "failed")["problem"], "ValueError: no picture")
        self.assertIn("doesn't see", self.ask("POST", "/jobs", {"id": 1, "file": "/none.ts"})[1]["error"])
        for path, body, status in [("/jobs", {"id": "../1", "file": "x"}, 400), ("/jobs", [], 400), ("/find", {"id": 1, "lessons": {"format": 2}}, 400), ("/find", {"id": 1, "lessons": {"format": 1, "recordings": [{}]}}, 400),
                                   ("/find", {"id": 1, "lessons": {"format": 1, "recordings": []}}, 404), ("/other", {}, 404)]:
            self.assertEqual(self.ask("POST", path, body)[0], status, (path, body))
        self.assertEqual(self.ask("GET", "/jobs/none")[0], 404)

    def test_stopping_gives_the_next_one_its_turn(self):
        slow, waits = self.measure(1, self.file("slow.ts")), self.measure(2, self.file("slow2.ts"))
        next = self.measure(3, self.file("b.ts"))
        self.until(slow, "running")
        self.assertEqual(self.ask("GET", f"/jobs/{next}")[1]["state"], "waiting")
        self.ask("DELETE", f"/jobs/{waits}")
        self.ask("DELETE", f"/jobs/{slow}")
        self.until(next, "done")
        self.assertEqual(self.ran, ["slow", "b"])
        self.assertEqual([p.name for p in (self.data / "measurements").iterdir()], ["mhub-3"])
