import contextlib
import io
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest import mock

from mskip import measure
from mskip.firstpass import CHANCES
from mskip.lessons import Recording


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
        with mock.patch("subprocess.run", program), contextlib.redirect_stdout(io.StringIO()) as said:
            failed = measure.measure_all(self.data, recordings, at_once)
        return failed, said.getvalue()

    def test_corrected_first_and_once(self):
        recordings = [self.recording(1), self.recording(2, right=[]), self.recording(3, there=False), self.recording(4, deleted=True)]
        seen = []

        def program(command, **_):
            seen.append(Path(command[-2]).stem)
            if len(seen) == 1:
                return CompletedProcess(command, 1, stdout="Traceback\nValueError: no picture\n")
            (Path(command[-1]) / CHANCES).write_text("{}")
            return CompletedProcess(command, 0, stdout="")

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
                return CompletedProcess(command, -9, stdout="")
            (Path(command[-1]) / CHANCES).write_text("{}")
            return CompletedProcess(command, 0, stdout="")

        failed, said = self.run_all([self.recording(id) for id in (1, 2, 3, 4)], program, at_once=2)
        self.assertEqual(failed, 1)
        self.assertIn("3 of 4: Show 3, A channel, failed: it was stopped from outside, most likely because the memory ran out", said)
        self.assertEqual(sorted(p.name for p in (self.data / "measurements").iterdir()), ["mhub-1", "mhub-2", "mhub-4"])
