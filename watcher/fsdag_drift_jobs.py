"""Run the report-only drift check for released jobs or from the checks lane."""

import argparse
import gzip
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import threading
import time


REPO = Path(__file__).resolve().parent.parent
DIRECTORY = "fsdag-drift"
REPORT = "drift-report.md"
RELEASED = ".released"
BEFORE = ".before.json.gz"
ERROR = ".before_error"
# Andrew 2026-12-03 12:03 PM: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
# A3's 181 s run included publication. A4 Part 1's disk-only builds took about 6 s.
SNAPSHOT_LIMIT = 45
NOTIFY_LIMIT = 2 * SNAPSHOT_LIMIT + 10
RETENTION = 7 * 24 * 60 * 60
JOB_NAME = re.compile(r"[A-Za-z0-9._-]{1,80}")


def release(state, job):
    """Keep the first baseline across usage-limit pauses and lane changes."""
    directory = state / DIRECTORY
    directory.mkdir(parents=True, exist_ok=True)
    (directory / (job + RELEASED)).touch(exist_ok=False)


def terminal_time(folder):
    for marker in ("STOPPED", "DONE"):
        try:
            return (folder / marker).stat().st_mtime
        except FileNotFoundError:
            pass
    return None


def counts(group):
    return ", ".join(f"{group[kind]['total']} {kind}" for kind in ("broken", "cycles", "orphans"))


def markdown(changes):
    lines = [f"drift: {counts(changes['new'])}", f"fixed: {counts(changes['fixed'])}"]
    for label, group in (("New", changes["new"]), ("Fixed", changes["fixed"])):
        for kind, data in group.items():
            if not data["total"]:
                continue
            lines.extend(["", f"## {label} {kind} ({data['total']})", ""])
            for item in data["items"]:
                if kind == "broken":
                    item = f"{item['location']} · {item['kind']} · {item['raw']}"
                elif kind == "cycles":
                    item = ", ".join(item)
                lines.append("- " + " ".join(item.splitlines()))
            remaining = data["total"] - len(data["items"])
            if remaining:
                lines.append(f"- … and {remaining} more")
    return "\n".join(lines) + "\n"


def unavailable(error):
    reason = " ".join(str(error).split())[:300] or type(error).__name__
    return f"drift: unavailable — {reason}\n"


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix="drift_", suffix=".tmp", delete=False) as temp:
        temp.write(data)
    Path(temp.name).replace(path)


def read_baseline(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def capture(repo):
    """Put a hard deadline on extraction, including a stuck filesystem scan."""
    try:
        process = subprocess.run([sys.executable, "-B", __file__, "snapshot", str(repo)],
                                 capture_output=True, timeout=SNAPSHOT_LIMIT)
    except subprocess.TimeoutExpired as error:
        raise TimeoutError(f"snapshot timed out after {SNAPSHOT_LIMIT} s") from error
    if process.returncode:
        raise RuntimeError(process.stderr.decode("utf-8", errors="replace").strip() or
                           f"snapshot exited {process.returncode}")
    return json.loads(process.stdout)


def comparison(before, after):
    from fsdag_drift import diff

    return markdown(diff(before, after))


class DriftJobs:
    def __init__(self, repo, handoffs, state, log, *, clock=time.time, snapshot=capture):
        self.repo = repo
        self.handoffs = handoffs
        self.directory = state / DIRECTORY
        self.archive = state / "_to_delete" / DIRECTORY
        self.log = log
        self.clock = clock
        self.snapshot = snapshot
        self.workers = {}

    def handle(self, folder, baseline, failure, ended):
        report = folder / REPORT
        if not baseline.is_file() and not failure.is_file():
            try:
                if ended is not None:
                    raise RuntimeError("job ended before its baseline could start")
                data = self.snapshot(self.repo)
                atomic_write(baseline, gzip.compress(json.dumps(data).encode("utf-8"), mtime=0))
            except Exception as error:
                try:
                    atomic_write(failure, unavailable(error).encode("utf-8"))
                except OSError as write_error:
                    self.log(f"drift {folder.name}: {write_error}")
                    atomic_write(report, unavailable(error).encode("utf-8"))
                    return
        if terminal_time(folder) is None:
            return
        try:
            if failure.is_file():
                result = failure.read_text(encoding="utf-8")
            else:
                result = comparison(read_baseline(baseline), self.snapshot(self.repo))
        except Exception as error:
            result = unavailable(error)
        atomic_write(report, result.encode("utf-8"))

    def tick(self):
        for released in self.directory.glob(f"*{RELEASED}"):
            try:
                self.poll_job(released)
            except OSError as error:
                self.log(f"drift {released.stem}: {error}")

    def poll_job(self, released):
        job = released.name.removesuffix(RELEASED)
        if not JOB_NAME.fullmatch(job):
            return
        worker = self.workers.get(job)
        if worker is not None:
            if worker.is_alive():
                return
            self.workers.pop(job)
        folder = self.handoffs / job
        baseline = self.directory / (job + BEFORE)
        failure = self.directory / (job + ERROR)
        ended = terminal_time(folder)
        report = folder / REPORT
        ready = ended is not None and report.is_file() and report.stat().st_mtime >= ended
        exists = folder.is_dir()
        issued = released.stat()
        created = baseline.stat().st_mtime if baseline.is_file() else issued.st_mtime
        archived = self.archive / f"{job}_{issued.st_mtime_ns}"
        if self.clock() - created >= RETENTION:
            archived.mkdir(parents=True, exist_ok=True)
            for path in (baseline, failure):
                if path.is_file():
                    path.rename(archived / path.name)
            if ready or not exists:
                released.rename(archived / released.name)
            baseline, failure = archived / baseline.name, archived / failure.name
        if ready or not exists:
            return
        if ended is None and (baseline.is_file() or failure.is_file()):
            return
        worker = threading.Thread(target=self.handle, name=f"drift-{job}", daemon=True,
                                  args=(folder, baseline, failure, ended))
        self.workers[job] = worker
        worker.start()

    def run(self, stop):
        while not stop.is_set():
            self.tick()
            stop.wait(0.25)


def head_tree(repo, folder):
    """Materialize just HEAD's blobs in scratch without registering a worktree."""
    def git(*args, data=None):
        return subprocess.run(["git", "-C", str(repo), *args], input=data,
                              capture_output=True, check=True, timeout=SNAPSHOT_LIMIT).stdout

    tree = git("show", "-s", "--format=%T", "HEAD").decode("ascii").strip()
    entries = []
    for item in git("ls-tree", "-r", "-z", tree).split(b"\0"):
        if not item:
            continue
        meta, name = item.split(b"\t", 1)
        mode, kind, digest = meta.split()
        path = PurePosixPath(name.decode("utf-8"))
        if kind == b"blob" and {"daily", "feelings"}.isdisjoint(p.lower() for p in path.parts[:-1]):
            entries.append((path, mode, digest))

    blobs = git("cat-file", "--batch", data=b"".join(digest + b"\n" for _, _, digest in entries))
    pos = 0
    for path, mode, digest in entries:
        end = blobs.index(b"\n", pos)
        actual, kind, size = blobs[pos:end].split()
        if actual != digest or kind != b"blob":
            raise ValueError(f"could not read HEAD blob for {path}")
        pos = end + 1 + int(size)
        content = blobs[end + 1:pos]
        pos += 1
        dest = folder.joinpath(*path.parts)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if mode == b"120000":
            dest.symlink_to(os.fsdecode(content))
        else:
            dest.write_bytes(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "snapshot"))
    parser.add_argument("value", nargs="?", default="")
    args = parser.parse_args()
    if args.action == "snapshot":
        try:
            from fsdag_drift import snapshot

            print(json.dumps(snapshot(args.value)))
        except Exception as error:
            print(str(error), file=sys.stderr)
            return 1
        return 0

    job = args.value
    handoffs = Path(os.environ.get("HANDOFF_DIR") or REPO / "research" / "handoffs")
    state = Path(os.environ.get("UNIVERSAL_STATE") or REPO / "watcher" / "state")
    if job and (job in {".", ".."} or not JOB_NAME.fullmatch(job) or not (handoffs / job).is_dir()
                or (handoffs / job).resolve().parent != handoffs.resolve()):
        parser.error("filter must be an existing handoff job name or empty")
    try:
        if job:
            before = read_baseline(state / DIRECTORY / (job + BEFORE))
            result = comparison(before, capture(REPO))
        else:
            folder = Path(tempfile.mkdtemp(prefix="fsdag_drift_head_"))
            try:
                head_tree(REPO, folder)
                result = comparison(capture(folder), capture(REPO))
            finally:
                archive = REPO / "_to_delete" / "fsdag_drift_a4_1203"
                archive.mkdir(parents=True, exist_ok=True)
                # The copy is disposable, but local cleanup is move-only.
                folder.rename(archive / folder.name)
    except Exception as error:
        result = unavailable(error)
    sys.stdout.reconfigure(encoding="utf-8")
    print(result, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
