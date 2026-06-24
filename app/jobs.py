"""Background job runner for the Phase 3 action buttons.

Two kinds of job, one streaming/polling model (`/api/job/<id>?since=N`), one at a time:

- **script jobs** (`start`): run a repo bash script (refresh / build / test). The repo `*.sh`
  scripts have Windows CRLF endings that cygwin/WSL/Git bash reject, so each run executes a
  CR-stripped *copy* in `.runtmp/` — the originals are never touched. The copy is run by a
  repo-relative path with `cwd=REPO_ROOT`, so the scripts' cwd-relative `find`/`cd` behave
  exactly as when run by hand.
- **command jobs** (`start_command`): run a direct argv (e.g. a per-student `git pull`/`git
  clone`). No script file, no bash, no CR handling.
"""

import os
import signal
import subprocess
import threading
import time
import uuid
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
TMP_DIR = APP_DIR / ".runtmp"


def run_script_blocking(script_path, args, cwd, bash_exe="bash"):
    """Run a repo bash script synchronously and return (returncode, lines). Uses the same
    CR-stripped temp-copy + repo-relative-path trick as the streaming runner, for quick scripts
    (e.g. scaffold.sh) that finish instantly and don't need polling."""
    script_path = Path(script_path)
    TMP_DIR.mkdir(exist_ok=True)
    tmp = TMP_DIR / f"{uuid.uuid4().hex[:12]}.sh"
    tmp.write_bytes(script_path.read_bytes().replace(b"\r\n", b"\n"))
    try:
        rel = os.path.relpath(tmp, str(cwd)).replace("\\", "/")
        proc = subprocess.run(
            [bash_exe, rel, *[str(a) for a in args]],
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return proc.returncode, proc.stdout.splitlines()
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


class Job:
    """A single subprocess invocation and its captured output.

    Either `script_path` (+ `args`, run via `bash_exe` after CR-stripping) or `argv`
    (run directly) is set, never both.
    """

    def __init__(self, action, label, cwd, *, script_path=None, args=None, argv=None, bash_exe="bash"):
        self.id = uuid.uuid4().hex[:12]
        self.action = action
        self.label = label
        self.cwd = str(cwd)
        self.script_path = Path(script_path) if script_path is not None else None
        self.args = list(args or [])
        self.argv = list(argv or [])
        self.bash_exe = bash_exe
        self.lines = []
        self.status = "running"  # running | done | error | stopped
        self.returncode = None
        self.started = None
        self.ended = None
        self.error = None
        self._proc = None
        self._lock = threading.Lock()

    def append(self, line):
        with self._lock:
            self.lines.append(line)

    def snapshot(self, since=0):
        with self._lock:
            since = max(0, min(since, len(self.lines)))
            return {
                "id": self.id,
                "action": self.action,
                "label": self.label,
                "status": self.status,
                "returncode": self.returncode,
                "started": self.started,
                "ended": self.ended,
                "error": self.error,
                "lines": self.lines[since:],
                "nextSince": len(self.lines),
                "total": len(self.lines),
            }


class JobRunner:
    """Serializes runs (one at a time) and retains finished jobs for polling."""

    def __init__(self):
        self._lock = threading.Lock()
        self._current = None  # the most recently started Job
        self._jobs = {}       # id -> Job

    def get(self, job_id):
        return self._jobs.get(job_id)

    @property
    def current(self):
        return self._current

    def is_busy(self):
        with self._lock:
            return self._current is not None and self._current.status == "running"

    def start(self, action, label, script_path, args, cwd, bash_exe="bash"):
        """Start a bash-script job, or return None if one is already running."""
        return self._launch(
            Job(action, label, cwd, script_path=script_path, args=args, bash_exe=bash_exe)
        )

    def start_command(self, action, label, argv, cwd):
        """Start a direct-argv job (e.g. git), or return None if one is already running."""
        return self._launch(Job(action, label, cwd, argv=argv))

    def _launch(self, job):
        with self._lock:
            if self._current is not None and self._current.status == "running":
                return None
            self._jobs[job.id] = job
            self._current = job
            if len(self._jobs) > 20:
                for k in list(self._jobs)[:-20]:
                    if self._jobs[k].status != "running":
                        del self._jobs[k]
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job

    def stop(self, job_id):
        job = self._jobs.get(job_id)
        if not job or job.status != "running":
            return False
        proc = job._proc
        if proc is not None and proc.poll() is None:
            with job._lock:
                job.status = "stopped"
            job.append("[stopped by user]")
            try:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                else:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except (OSError, ProcessLookupError):
                pass
        return True

    def _run(self, job):
        job.started = time.time()
        tmp = None
        try:
            if job.script_path is not None:
                TMP_DIR.mkdir(exist_ok=True)
                tmp = TMP_DIR / f"{job.id}.sh"
                tmp.write_bytes(job.script_path.read_bytes().replace(b"\r\n", b"\n"))
                rel = os.path.relpath(tmp, job.cwd).replace("\\", "/")
                argv = [job.bash_exe, rel, *job.args]
            else:
                argv = job.argv

            popen_kwargs = {}
            if os.name == "nt":
                popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
            else:
                popen_kwargs["start_new_session"] = True
            proc = subprocess.Popen(
                argv,
                cwd=job.cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                encoding="utf-8",
                errors="replace",
                **popen_kwargs,
            )
            job._proc = proc
            for line in proc.stdout:
                job.append(line.rstrip("\n"))
            proc.wait()
            job.returncode = proc.returncode
            with job._lock:
                if job.status == "running":
                    job.status = "done" if proc.returncode == 0 else "error"
        except Exception as exc:  # noqa: BLE001 — surface any launch failure to the UI
            job.error = str(exc)
            job.append(f"[runner error] {exc}")
            with job._lock:
                if job.status == "running":
                    job.status = "error"
        finally:
            job.ended = time.time()
            if tmp is not None:
                try:
                    tmp.unlink()
                except OSError:
                    pass
