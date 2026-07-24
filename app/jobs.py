"""Runs the slow buttons (Refresh / Build / Sync / Hard reset) in the background.

WHY THIS FILE EXISTS
When you click "Build & test", it can take a while to build and test a whole section. We don't want
the web page to freeze while that happens. So instead of running the work directly, we start it in a
background "thread" (a second line of work) as a "subprocess" (another program — here `bash` or
`git`). We capture everything it prints, line by line, and the browser keeps asking "any new output?"
so the console panel updates live. See ../docs/GLOSSARY.md for thread / subprocess / lock / polling.

THE TWO KINDS OF JOB
- A **script job** runs one of the repo's bash scripts (clone / pull / build / test). Catch: the
  `.sh` files have Windows line endings (CRLF) that the bash we use rejects. So we make a *copy* of
  the script with the `\r` stripped out, run the copy, and delete it — the originals are never
  touched. (Started with `start()` / `run_script_blocking()`.)
- A **command job** runs a program directly with no script and no bash (e.g. `git pull`).
  (Started with `start_command()`.)

Only ONE job runs at a time (see JobRunner). Finished jobs are kept around for a little while so the
browser can still fetch their final output.

⚠ THIS IS THE MOST ADVANCED FILE IN THE PROJECT (threads, subprocesses, killing process trees,
line-ending fixes). It works and rarely needs changing. If you must change it, change as little as
possible and re-read the "⚠ watch out" notes next to the tricky parts. Prefer NOT to refactor here.
"""

import os
import signal
import subprocess
import threading
import time
import uuid
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
# Where we put the temporary CR-stripped copies of scripts. Gitignored; copies are deleted after use.
TMP_DIR = APP_DIR / ".runtmp"


def run_script_blocking(script_path, args, cwd, bash_exe="bash"):
    """Run a bash script and WAIT for it to finish (no background, no live streaming).

    Used for quick scripts (like scaffold.sh) that finish instantly, so there's nothing to watch
    live. For slow scripts the dashboard uses JobRunner.start() instead.

    How it works: copy the script with Windows line endings (`\\r\\n`) replaced by plain `\\n` into
    .runtmp/, run the copy, then delete it in the `finally` block so we never leave junk behind.

    script_path  the .sh file to run.
    args         a list of arguments to pass to the script.
    cwd          the folder to run it from (the data root, so the script's paths line up).
    bash_exe     which bash program to use (Git Bash on Windows).
    Returns: (returncode, lines) — the exit code (0 means success) and the printed output as a list
             of lines.
    """
    script_path = Path(script_path)
    TMP_DIR.mkdir(exist_ok=True)
    # A random filename so two runs can't clash.
    tmp = TMP_DIR / f"{uuid.uuid4().hex[:12]}.sh"
    # Make the CR-stripped copy (read raw bytes, swap \r\n -> \n, write it out).
    tmp.write_bytes(script_path.read_bytes().replace(b"\r\n", b"\n"))
    try:
        # Run the copy by a path relative to cwd (e.g. "app/.runtmp/abc.sh"), so the script's own
        # relative paths (its `find`/`cd`) behave exactly as if you ran it by hand from cwd.
        rel = os.path.relpath(tmp, str(cwd)).replace("\\", "/")
        proc = subprocess.run(
            [bash_exe, rel, *[str(a) for a in args]],
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,   # fold error output into normal output, so we see everything
            text=True,
            encoding="utf-8",
            errors="replace",           # never crash on odd characters in student output
        )
        return proc.returncode, proc.stdout.splitlines()
    finally:
        # Always clean up the temp copy, even if the run above failed.
        try:
            tmp.unlink()
        except OSError:
            pass


class Job:
    """One run of a script or command, plus the output it has printed so far.

    Think of it as a record card for a single background task: what it is, whether it's still
    running, and every line it has printed. The browser reads this card repeatedly while polling.

    A job is EITHER a script job (`script_path` + `args`) OR a command job (`argv`), never both.
    """

    def __init__(self, action, label, cwd, *, script_path=None, args=None, argv=None, bash_exe="bash",
                 env=None):
        """Set up a new job record. Nothing runs yet — JobRunner starts it.

        action     a short code for what this is, e.g. "build" / "sync" (used by the UI).
        label      a human-friendly title shown in the console panel.
        cwd        the folder to run in.
        script_path / args   set these for a bash-script job.
        argv       set this instead for a direct-command job (e.g. ["git", "pull"]).
        bash_exe   which bash to use for a script job.
        env        extra environment variables to add on top of the normal ones (a dict), or None to
                   just inherit the parent process's environment unchanged. Used by the AI grading
                   agent to pass its API key to the subprocess without putting it in config.json.
        """
        self.id = uuid.uuid4().hex[:12]          # a random id the browser uses to poll this job
        self.action = action
        self.label = label
        self.cwd = str(cwd)
        self.script_path = Path(script_path) if script_path is not None else None
        self.args = list(args or [])
        self.argv = list(argv or [])
        self.bash_exe = bash_exe
        self.env = dict(env) if env else None
        self.lines = []                          # every line printed so far
        self.status = "running"  # one of: running | done | error | stopped
        self.returncode = None                   # the program's exit code once it finishes
        self.started = None
        self.ended = None
        self.error = None
        self._proc = None                        # the live subprocess (set once it starts)
        # A lock guards `lines`/`status` because two threads touch them: the worker thread appends
        # output, while web requests read it. The lock lets only one in at a time. See GLOSSARY.md.
        self._lock = threading.Lock()

    def append(self, line):
        """Add one line of output (safely, while the lock is held)."""
        with self._lock:
            self.lines.append(line)

    def snapshot(self, since=0):
        """Take a copy of this job's current state to send to the browser.

        since  how many lines the browser already has; we only send the NEW lines after that, so
               each poll sends a little, not the whole log again.
        Returns: a dict the browser reads — id, status, the new lines, and `nextSince` (the number
                 to pass as `since` on the next poll).
        """
        with self._lock:
            # Clamp `since` into a safe range so a bad value can't crash the slice below.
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
                "lines": self.lines[since:],      # only the lines the browser hasn't seen yet
                "nextSince": len(self.lines),
                "total": len(self.lines),
            }


class JobRunner:
    """Keeps track of jobs and makes sure only ONE runs at a time.

    Why one at a time: the scripts build student code on disk, and two builds at once would fight
    over the same files. So a new job is refused while another is still running.
    """

    def __init__(self):
        """Set up an empty runner (no jobs yet)."""
        # This lock guards the "is anything running?" decision and the jobs dict below.
        self._lock = threading.Lock()
        self._current = None  # the most recently started Job
        self._jobs = {}       # job id -> Job (recent jobs, so the browser can still fetch their output)

    def get(self, job_id):
        """Look up a job by its id (or None if we don't have it)."""
        return self._jobs.get(job_id)

    @property
    def current(self):
        """The most recently started job (used to re-attach the console after a page reload)."""
        return self._current

    def is_busy(self):
        """True if a job is running right now. Endpoints check this before starting another."""
        with self._lock:
            return self._current is not None and self._current.status == "running"

    def start(self, action, label, script_path, args, cwd, bash_exe="bash"):
        """Start a bash-SCRIPT job. Returns the Job, or None if one is already running."""
        return self._launch(
            Job(action, label, cwd, script_path=script_path, args=args, bash_exe=bash_exe)
        )

    def start_command(self, action, label, argv, cwd, env=None):
        """Start a direct-COMMAND job, e.g. git (no script, no bash). Returns the Job, or None if busy.

        env  extra environment variables (a dict) to add on top of the normal ones, or None to just
             inherit the parent process's environment unchanged (the existing behavior — every
             call site before the AI grading agent leaves this as None, so nothing else changes).
        """
        return self._launch(Job(action, label, cwd, argv=argv, env=env))

    def _launch(self, job):
        """Shared "actually begin a job" step for both start() and start_command().

        Refuses if something is already running, records the new job, trims old finished jobs so the
        list can't grow forever, then runs the job on a background thread.
        Returns the Job, or None if we were busy.
        """
        with self._lock:
            # Don't start a second job while one is still running.
            if self._current is not None and self._current.status == "running":
                return None
            self._jobs[job.id] = job
            self._current = job
            # Keep memory in check: once we have more than 20 jobs, drop the oldest FINISHED ones.
            # (Dicts remember insertion order, so list(self._jobs)[:-20] is "everything but the newest 20".)
            if len(self._jobs) > 20:
                for k in list(self._jobs)[:-20]:
                    if self._jobs[k].status != "running":
                        del self._jobs[k]
        # daemon=True means this thread won't keep the program alive on its own.
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job

    def stop(self, job_id):
        """Try to stop a running job (the "Stop" button). Returns True if there was one to stop.

        ⚠ Watch out: the job is usually `bash`, which itself started `dotnet`/`git` children. Just
        ending `bash` would leave those children running. So we kill the whole PROCESS GROUP (the
        parent and all its children) — `taskkill /T` on Windows, `killpg` elsewhere. This pairs with
        the "start as a new process group" setup in _run(); changing one without the other re-opens
        the orphaned-process bug.
        """
        job = self._jobs.get(job_id)
        if not job or job.status != "running":
            return False
        proc = job._proc
        # proc.poll() is None means "still running".
        if proc is not None and proc.poll() is None:
            with job._lock:
                job.status = "stopped"
            job.append("[stopped by user]")
            try:
                if os.name == "nt":  # Windows
                    # /F = force, /T = whole tree (the process and its children).
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                else:  # macOS / Linux
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except (OSError, ProcessLookupError):
                # The process may have finished on its own between the check and here — that's fine.
                pass
        return True

    def _run(self, job):
        """The background worker: actually run the job and collect its output line by line.

        This runs on its own thread (started by _launch). It builds the command to run, starts it as
        a subprocess, reads each printed line into the job as it appears, and records the final
        status. The `finally` block deletes any temp script copy.
        """
        job.started = time.time()
        tmp = None
        try:
            if job.script_path is not None:
                # Script job: make the CR-stripped temp copy (same trick as run_script_blocking).
                TMP_DIR.mkdir(exist_ok=True)
                tmp = TMP_DIR / f"{job.id}.sh"
                tmp.write_bytes(job.script_path.read_bytes().replace(b"\r\n", b"\n"))
                rel = os.path.relpath(tmp, job.cwd).replace("\\", "/")
                argv = [job.bash_exe, rel, *job.args]
            else:
                # Command job: run the given program directly.
                argv = job.argv

            # ⚠ Start the job as its own PROCESS GROUP so stop() can kill the whole tree later.
            # Windows and Unix need different flags for this; keep both branches in sync with stop().
            popen_kwargs = {}
            if os.name == "nt":
                popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
            else:
                popen_kwargs["start_new_session"] = True
            if job.env is not None:
                # Merge ON TOP OF the normal environment (not replace it), so things like PATH still
                # resolve — only used by the AI grading agent, to hand its subprocess an API key
                # without ever writing that key to config.json.
                popen_kwargs["env"] = {**os.environ, **job.env}
            proc = subprocess.Popen(
                argv,
                cwd=job.cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,   # error output shows up in the same stream as normal output
                text=True,
                bufsize=1,                  # line-buffered, so we get each line as it's printed
                encoding="utf-8",
                errors="replace",
                **popen_kwargs,
            )
            job._proc = proc
            # Read output one line at a time until the program closes its output.
            for line in proc.stdout:
                job.append(line.rstrip("\n"))
            proc.wait()
            job.returncode = proc.returncode
            with job._lock:
                # Don't overwrite "stopped" (set by the Stop button) — only finalize if still running.
                if job.status == "running":
                    job.status = "done" if proc.returncode == 0 else "error"
        except Exception as exc:  # noqa: BLE001 — show ANY startup failure in the console instead of hiding it
            job.error = str(exc)
            job.append(f"[runner error] {exc}")
            with job._lock:
                if job.status == "running":
                    job.status = "error"
        finally:
            job.ended = time.time()
            # Clean up the temp script copy if we made one.
            if tmp is not None:
                try:
                    tmp.unlink()
                except OSError:
                    pass
