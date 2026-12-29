"""
Answers mHub, which asks about each recording that has finished: python -m mskip serve

    GET /version       says that this is mSkip
    POST /jobs         {"id", "file"}: measures a recording. One after the other, because each takes several processor cores
    GET /jobs/<job>    its "state": waiting, running, done or failed, with the "problem"
    DELETE /jobs/<job> nobody waits for it any more
    POST /find         {"id", "lessons"}: the breaks of a measured recording, and from how many corrected ones it has learned
    POST /clues        {"id", "file"}: what to go by when correcting a measured recording, see clues.py

`lessons` are all of mHub's recordings, in the form mhub-export.js prints. Finding takes no time, so mHub asks for it last,
when the other programs have mostly answered too. Nothing here waits for them, and nothing is written but mSkip's own data.
"""
import json
import os
import subprocess
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Queue

from . import VERSION, clues, find, lessons, measure
from .lessons import Recording

API = 1
PORT = 8767
KEEP = 100  # finished jobs that can still be asked about
LIMIT = 100_000_000  # bytes in a request; the lessons are far smaller


class Problem(Exception):
    def __init__(self, status: int, text: str):
        super().__init__(text)
        self.status = status


class Service:
    def __init__(self, data: Path):
        self.data = data
        self.jobs: dict[str, dict] = {}
        self.queue: Queue[dict] = Queue()
        self.lock = threading.Lock()
        self.reading = threading.Lock()  # one at a time, because the features of a long recording take much memory

    def add(self, asked: dict) -> dict:
        recording = _recording(asked)
        job = {"recording": recording, "state": "waiting", "problem": "", "process": None, "gone": False}
        there = Path(recording.file).is_file()
        if measure.measured(self.data, recording) is not None and not (there and measure.to_look_again(self.data, recording)):
            job["state"] = "done"
        elif not there:
            raise Problem(400, f"it doesn't see {recording.file}")
        key = uuid.uuid4().hex
        with self.lock:
            for old in [k for k, j in self.jobs.items() if j["state"] in ("done", "failed")][:-KEEP]:
                del self.jobs[old]
            self.jobs[key] = job
        if job["state"] == "waiting":
            self.queue.put(job)
        return {"id": key}

    def look(self, key: str) -> dict:
        with self.lock:
            if key not in self.jobs:
                raise Problem(404, "there is no such job")
            return {name: self.jobs[key][name] for name in ("state", "problem")}

    def drop(self, key: str) -> dict:
        with self.lock:
            if job := self.jobs.pop(key, None):
                job["gone"] = True
                if job["process"]:
                    job["process"].kill()
        return {}

    def work(self) -> None:
        while True:
            job = self.queue.get()
            try:
                self._measure(job)
            except Exception as error:  # the next recordings still get their turn
                job.update(state="failed", problem=str(error)[:300])

    def _measure(self, job: dict) -> None:
        def started(process: subprocess.Popen) -> None:
            with self.lock:
                job["process"] = process
                if job["gone"]:
                    process.kill()

        if job["gone"]:
            return
        job["state"] = "running"
        file = job["recording"].file
        wrong = measure.measure(self.data, job["recording"], ".service", started)
        with self.lock:
            job["process"] = None
        if job["gone"]:
            return
        measure.say(f"{file}: {f'failed: {wrong}' if wrong else 'measured'}")
        job.update(state="failed", problem=wrong) if wrong else job.update(state="done")

    def find(self, asked: dict) -> dict:
        wanted, text = _id(asked), json.dumps(asked.get("lessons"))
        try:
            recordings, unclear = lessons.read(text), lessons.unclear(self.data)
        except (SystemExit, KeyError, TypeError, ValueError) as error:
            raise Problem(400, f"it can't read the lessons: {error}")
        recording = next((r for r in recordings if r.id == wanted), None)
        if recording is None:
            raise Problem(404, "the recording isn't among the lessons")
        kept = measure.measured(self.data, recording)
        if kept is None:
            raise Problem(409, "it hasn't measured this recording")
        with self.lock:
            # Kept for `score`, which then needs no export by hand.
            if not lessons.path(self.data).exists() or lessons.path(self.data).read_text() != text:
                lessons.save(self.data, text)
        # Its own measurement, so it needs no answer from pycommflag in mHub.
        recording.found["pycommflag"] = kept["breaks"]
        recording.chances = list(zip(kept["times"], kept["chances"]))
        measure.add_logo(self.data, recording)
        teachers = find.others(recording, lessons.corrected(recordings, unclear))
        breaks = find.find(recording, find.shifts(teachers))
        measure.say(f"{recording.file}: {len(breaks)} breaks, learned from {len(teachers)} recordings")
        return {"breaks": breaks, "learned": len(teachers)}

    def clues(self, asked: dict) -> dict:
        recording = _recording(asked)
        if measure.measured(self.data, recording) is None:
            raise Problem(409, "it hasn't measured this recording")
        with self.reading:
            return clues.clues(measure.folder(self.data, recording))


def _recording(asked: dict) -> Recording:
    """One that only has to be measured, so nothing else needs to be known of it."""
    return Recording(id=_id(asked), title="", channel="", station="", file=str(asked.get("file", "")), deleted=False, length=0, show=[0, 0], right=None, found={})


def _id(asked: dict) -> int:
    if type(asked.get("id")) is not int:
        raise Problem(400, "send the recording's id")
    return asked["id"]


def server(service: Service, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _asked(self) -> dict:
            size = int(self.headers.get("Content-Length") or 0)
            if size > LIMIT:
                raise Problem(413, "that is too much")
            try:
                asked = json.loads(self.rfile.read(size))
            except ValueError:
                asked = None
            if not isinstance(asked, dict):
                raise Problem(400, "send JSON")
            return asked

        def _answer(self) -> None:
            key = self.path.removeprefix("/jobs/")
            try:
                match self.command, self.path:
                    case "GET", "/version":
                        body = {"application": "mskip", "api": API, "version": VERSION}
                    case "POST", "/jobs":
                        body = service.add(self._asked())
                    case "POST", "/find":
                        body = service.find(self._asked())
                    case "POST", "/clues":
                        body = service.clues(self._asked())
                    case "GET", _ if key != self.path:
                        body = service.look(key)
                    case "DELETE", _ if key != self.path:
                        body = service.drop(key)
                    case _:
                        raise Problem(404, "there is no such page")
                status = 200
            except Problem as problem:
                status, body = problem.status, {"error": str(problem)}
            except Exception as error:
                measure.say(f"{self.command} {self.path}: {error!r}")
                status, body = 500, {"error": str(error)[:300]}
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_DELETE = _answer

        def log_message(self, *_) -> None:
            pass

    threading.Thread(target=service.work, daemon=True).start()
    return ThreadingHTTPServer(("", port), Handler)


def serve(data: Path) -> None:
    data.mkdir(parents=True, exist_ok=True)
    port = int(os.environ.get("PORT", PORT))
    with server(Service(data), port) as answering:
        measure.say(f"mSkip {VERSION} answers on port {port}")
        answering.serve_forever()
