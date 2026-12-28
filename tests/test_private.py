"""This repository is public. Nothing that comes from recordings may get into it."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
ALLOWED = {".py", ".js", ".md", ".txt", ".yml", ".sh", ""}


class Private(unittest.TestCase):
    def test_only_code_and_text(self):
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertTrue(files)
        self.assertEqual([f for f in files if Path(f).suffix not in ALLOWED and Path(f).name not in (".gitignore", ".dockerignore")], [])
