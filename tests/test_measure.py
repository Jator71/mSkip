import contextlib
import gzip
import io
import json
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from mskip import measure
from mskip.firstpass import CHANCES, FEATURES, LOGO, logo
from mskip.lessons import Recording
from mskip.secondlook import LOGO_AGAIN, Slowly, runs


class Ran:
    """A first pass that is over."""

    def __init__(self, returncode, stdout):
        self.returncode, self.stdout = returncode, stdout

    def communicate(self):
        return self.stdout, None


def write(command, breaks=()):
    (Path(command[-1]) / CHANCES).write_text(json.dumps({"file": command[-2], "breaks": list(breaks), "times": [], "chances": []}))


class Measure(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.data)

    def recording(self, id, right=None, there=True, deleted=False):
        file = self.data / f"{id}.ts"
        if there:
            file.touch()
        return Recording(id=id, title=f"Show {id}", channel="A channel", station="", file=str(file), deleted=deleted, length=60, show=[0, 60], right=right, found={})

    def run_all(self, recordings, program, at_once=1):
        with mock.patch("subprocess.Popen", program), contextlib.redirect_stdout(io.StringIO()) as said:
            failed = measure.measure_all(self.data, recordings, at_once)
        return failed, said.getvalue()

    def test_corrected_first_and_once(self):
        recordings = [self.recording(1), self.recording(2, right=[]), self.recording(3, there=False), self.recording(4, deleted=True)]
        seen = []

        def program(command, **_):
            seen.append(Path(command[-2]).stem)
            if len(seen) == 1:
                return Ran(1, stdout="Traceback\nValueError: no picture\n")
            write(command)
            return Ran(0, stdout="")

        failed, said = self.run_all(recordings, program)
        self.assertEqual((failed, seen), (1, ["2", "1"]))
        self.assertIn("ValueError: no picture", said)
        self.assertIn("1 recordings aren't where mHub has them", said)
        self.assertEqual([p.name for p in (self.data / "measurements").iterdir()], ["mhub-1"], "nothing half done stays")
        self.assertEqual(self.run_all(recordings, program)[0], 0)
        self.assertEqual(seen, ["2", "1", "2"])

    def test_several_at_once(self):
        together = threading.Barrier(2, timeout=5)  # it only opens when two run at the same time

        def program(command, **_):
            together.wait()
            if Path(command[-2]).stem == "3":
                return Ran(-9, stdout="")
            write(command)
            return Ran(0, stdout="")

        failed, said = self.run_all([self.recording(id) for id in (1, 2, 3, 4)], program, at_once=2)
        self.assertEqual(failed, 1)
        self.assertIn("3 of 4: Show 3, A channel, failed: it was stopped from outside, most likely because the memory ran out", said)
        self.assertEqual(sorted(p.name for p in (self.data / "measurements").iterdir()), ["mhub-1", "mhub-2", "mhub-4"])

    def test_an_id_that_belongs_to_another_recording_by_now(self):
        def program(command, **_):
            write(command)
            return Ran(0, stdout="")

        first, moved, other = self.recording(1), self.recording(1), self.recording(2)
        moved.file, other.id = str(self.data / "elsewhere" / "1.mkv"), 1
        self.run_all([first], program)
        self.assertIsNotNone(measure.measured(self.data, moved), "converted, or in another folder")
        self.assertIsNone(measure.measured(self.data, other))
        moved.found = {}
        self.assertEqual([r.found for r in measure.complete(self.data, [moved, other])], [{"pycommflag": []}, {}])
        self.run_all([other], program)
        self.assertEqual(measure.measured(self.data, other)["file"], other.file)

    def test_the_logo_from_older_measurements(self):
        event, short, none = self.recording(1), self.recording(2), self.recording(3)
        event.show = none.show = [0, 10800]
        for recording, found in (event, [[1, 2]]), (short, [[1, 2]]), (none, None):
            kept = measure.folder(self.data, recording)
            kept.mkdir(parents=True)
            write([recording.file, str(kept)])
            frames = [[False, at / 2, 0.5] for at in range(10)]
            for i in (2, 3, 4, 9):
                frames[i][0] = True
            with gzip.open(kept / FEATURES, "wt") as file:
                json.dump({"frames_header": ["logo_present", "time", "diff"], "frames": frames, "logo": found}, file)
        measure.complete(self.data, [event, short, none])
        self.assertEqual([r.logo for r in (event, short, none)], [[[1.0, 2.5], [4.5, 4.5]], None, []], "not read where nothing needs it")
        (measure.folder(self.data, event) / FEATURES).unlink()
        self.assertEqual(logo(measure.folder(self.data, event)), [[1.0, 2.5], [4.5, 4.5]], "kept")

    def test_looks_again_for_the_logo_of_an_event(self):
        event, short, seen = self.recording(1), self.recording(2), self.recording(3)
        event.show = seen.show = [0, 10800]
        asked, fails = [], [True]

        def program(command, **_):
            id = int(Path(command[-2]).stem)
            asked.append((command[2], id))
            if command[2] == "mskip.firstpass":
                (Path(command[-1]) / CHANCES).write_text(json.dumps({"file": command[-2], "breaks": [], "times": [], "chances": [], "length": 600 if id == 2 else 10800}))
                (Path(command[-1]) / LOGO).write_text(json.dumps([[5, 6]] if id == 3 else []))
            elif fails.pop() if fails else False:
                return Ran(1, stdout="ValueError: no picture\n")
            else:
                (Path(command[-1]) / LOGO_AGAIN).write_text("[[1, 2]]")
            return Ran(0, stdout="")

        failed, said = self.run_all([event, short, seen], program)
        self.assertEqual(failed, 0, "its breaks can be found without the logo")
        self.assertIn("looking for the logo again failed: ValueError: no picture", said)
        self.assertEqual(asked, [("mskip.firstpass", 1), ("mskip.secondlook", 1), ("mskip.firstpass", 2), ("mskip.firstpass", 3)])
        asked.clear()
        self.run_all([event, short, seen], program)
        self.run_all([event, short, seen], program)
        self.assertEqual(asked, [("mskip.secondlook", 1)], "without measuring again, and only until it worked")
        measure.complete(self.data, [event, short, seen])
        self.assertEqual([r.logo for r in (event, short, seen)], [[[1, 2]], None, [[5, 6]]])

    def test_when_the_logo_was_there(self):
        self.assertEqual(runs([(0, False), (2, True), (4, True), (6, False), (8, True), (10, False)]), [[2, 4], [8, 8]])

    def test_reads_slowly(self):
        file = self.data / "slow"
        file.write_bytes(bytes(range(250)) * 100)
        began = time.monotonic()
        with Slowly(str(file), 100_000) as slow:
            slow.seek(5)
            self.assertEqual(slow.read(3), b"\5\6\7")
            while slow.read(5000):
                pass
        self.assertGreater(time.monotonic() - began, 0.15)

    def test_the_service_was_faster(self):
        recording = self.recording(1)

        def program(command, **_):
            kept = measure.folder(self.data, recording)
            kept.mkdir()
            write([recording.file, str(kept)], [[1, 2]])
            write(command)
            return Ran(0, stdout="")

        self.assertEqual(self.run_all([recording], program)[0], 0)
        self.assertEqual(measure.measured(self.data, recording)["breaks"], [[1, 2]])
        self.assertEqual([p.name for p in (self.data / "measurements").iterdir()], ["mhub-1"])
