"""Warm L2 with the most relevant lookups of the last GAN_PREFILL_DAYS (3) days, on every refresh.

Andrew 2026-12-01 2:55 AM: "establish a cache prefill that always run with the most relevent data 3 days
prior upon refresh similar to now".

What is prefilled (gan-lookup, plus gan-solutions for solutions):
  always    harness() and skills()
  used      every gan-lookup entry whose last_used is inside the 3 days (harness sections, skills, pins,
            symbols): the ones read in that window
  jobs      pins(spec) for each spec named by a job staged or run in the window (research/handoffs/<job>
            files and markers modified there, and approved-jobs.txt lines dated there)
  solutions gan-solutions chunks saved or found in the window
  cold      gan-lookup-cold records evicted in the window that were also used in it: brought back to L2
  specs     spec_index() always; spec(name) (spec.md and intake.md) for each spec a window job names or whose
            files changed in the window (retrieval-embed-cache-2). Inside the same GAN_PREFILL_MAX_KB cap.
  journal   when a journal root is configured (journal_map.root()): journal_index(), _Resume.md and _Board.md
            always; Projects/*.md changed in the window (read ones are already "used"). Never Daily/ or Feelings/.

Relevance. L2 keeps no per-key use count, only per-day totals (stats/<day>, every process's l1_hits +
l2_hits + l3_builds) and each entry's last_used. So an entry scores
    (1 + the reads counted on its last_used day) * recency,  recency = 1 - age / 3 days  (0..1]
and "always" and "jobs" entries rank above every scored one. Highest first, until GAN_PREFILL_MAX_KB (512).

Rebuild, never stale: each candidate's source fingerprint is taken from disk now; an entry whose stored
source_sha differs (or that is missing) is rebuilt from source. A cold value is not trusted as current:
a gan-lookup record is rebuilt from source; a solution chunk (nothing on disk rebuilds it) is restored as is.

Prefill writes are builds, not hits: no hit counter moves, and every written entry keeps its real last_used
(an entry with no recorded use yet takes the time of the evidence that selected it: a job marker, the ledger
line, or this run for harness()/skills()). Rebuilds are added to today's l3_builds under the field
"prefill". The run's summary goes to stats/prefill, which lookup_stats() reports as "prefill" and which
gan-memory reads at start to fill L1 with the same keys.

Runs: at the end of sync_overseer_harness.py, when gan-memory starts (L1 only), and by hand:
    py watcher\\cache_prefill.py           (exit 0 done, 3 cache down)
"""
from __future__ import annotations

from datetime import datetime, timezone
import base64
import gzip
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError

WATCHER = Path(__file__).resolve().parent
REPO = WATCHER.parent
sys.path.insert(0, str(WATCHER))
import lookup_cache  # noqa: E402

META = lookup_cache.STATS_PREFIX + "prefill"   # under stats/: the sweep and stats() never treat it as an entry
FIELD = "prefill"                               # its field in stats/<day>
SPEC = re.compile(r"harness/specs/([a-z0-9][a-z0-9-]{0,80})")
JOB_FILES = ("READY", "DONE", "STOPPED", ".running", "CLAUDE-PROMPT.md", "common.md", "OVERSEER-CARD",
             "claude-model", "model", "report.md")
SPEC_FILES = ("CLAUDE-PROMPT.md", "common.md", "OVERSEER-CARD")
LEDGER_LINE = re.compile(r"^[0-9a-f]{64}\s+(\S+)\s+(\d{4}-\d{2}-\d{2} \d{2}:\d{2})")
SOLUTIONS_TOOL = "save_solution"


def prefill_days():
    return float(os.environ.get("GAN_PREFILL_DAYS", "3"))


def max_bytes():
    return int(float(os.environ.get("GAN_PREFILL_MAX_KB", "512")) * 1024)


def key_of(tool, args):
    return tool + ":" + lookup_cache.canonical(args)


def split_key(key):
    tool, _, args = key.partition(":")
    try:
        return tool, json.loads(args)
    except ValueError:
        return tool, None


def entry_bytes(payload):
    return len(lookup_cache.canonical(payload).encode("utf-8"))


def write_entry(store, key, entry):
    """Return a per-entry rejection reason. Let cache availability failures propagate."""
    try:
        store.put(key, entry, (lookup_cache.window_days() + lookup_cache.grace_days()) * lookup_cache.DAY)
    except HTTPError as error:
        if error.code not in (400, 413, 422):
            raise
        return f"HTTP {error.code}"
    except (TypeError, ValueError) as error:
        return type(error).__name__
    return None


# ---- what the jobs of the window name ---------------------------------------------------------

def handoffs_dir():
    return Path(os.environ.get("HANDOFF_DIR") or REPO / "research" / "handoffs")


def window_jobs(since, handoffs=None, ledger=None):
    """{job: newest evidence time} for jobs staged or run since `since` (file times, ledger dates)."""
    handoffs = Path(handoffs or handoffs_dir())
    jobs = {}
    for folder in sorted(handoffs.iterdir()) if handoffs.is_dir() else ():
        if not folder.is_dir():
            continue
        times = []
        for path in [*(folder / n for n in JOB_FILES), *folder.glob("part-[0-9][0-9].md")]:
            try:
                times.append(path.stat().st_mtime)
            except OSError:
                pass
        newest = max(times, default=0)
        if newest >= since:
            jobs[folder.name] = newest
    ledger = Path(ledger or handoffs / "approved-jobs.txt")
    try:
        lines = ledger.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    for line in lines:
        m = LEDGER_LINE.match(line)
        if not m:
            continue
        when = datetime.strptime(m[2], "%Y-%m-%d %H:%M").astimezone().timestamp()  # the ledger is local time
        if when >= since:
            jobs[m[1]] = max(jobs.get(m[1], 0), when)
    return jobs


def job_specs(jobs, handoffs=None):
    """{spec: evidence time} for every harness/specs/<name> named in those jobs' prompt files."""
    handoffs = Path(handoffs or handoffs_dir())
    specs = {}
    for job, when in jobs.items():
        folder = handoffs / job
        paths = [folder / n for n in SPEC_FILES] + sorted(folder.glob("part-[0-9][0-9].md"))
        for path in paths:
            try:
                text = path.read_text(encoding="utf-8", errors="replace").replace("\\", "/")
            except OSError:
                continue
            for spec in SPEC.findall(text):
                specs[spec] = max(specs.get(spec, 0), when)
    return specs


# ---- the live builders (gan-memory's own) -----------------------------------------------------

def live_builders(g=None):
    """tool -> fn(args) -> (fingerprint(), build(), storable(payload)): exactly gan-memory's reads.
    gan-memory passes its own module, so it is not imported twice."""
    if g is None:
        import gan_memory_mcp as g
    sections = lambda a: (g.harness_fingerprint, lambda: g.build_section(a["name"]),
                          lambda p: p.get("files_current", False))
    return {
        "harness": lambda a: (g.harness_fingerprint, g.build_harness,
                              lambda p: g.disk_files_match(p.get("files", {}))),
        "harness_section": sections,
        "skills": lambda a: (g.skills_map.fingerprint, g.skills_map.listing, lambda p: True),
        "skill": lambda a: (g.skills_map.fingerprint, lambda: {**g.skills_map.text(a["name"]), "fallback": False},
                            lambda p: True),
        "pins": lambda a: (lambda: g.pins_fingerprint(a["spec"]), lambda: g.build_pins(a["spec"]),
                           lambda p: g.pins_current(a["spec"], p)),
        "symbols": lambda a: (lambda: g.symbols_fingerprint(a["repo"]), lambda: g.symbols(a["repo"], a["query"]),
                              lambda p: g.symbols_current(a["repo"])),
        "journal_index": lambda a: (g.journal_map.fingerprint_index, g.journal_map.index, lambda p: True),
        "journal": lambda a: (lambda: g.journal_map.fingerprint_note(a["path"]),
                              lambda: g.journal_map.note(a["path"]), lambda p: True),
        "spec_index": lambda a: (g.spec_map.fingerprint, g.spec_map.index, lambda p: True),
        "spec": lambda a: (lambda: g.spec_fingerprint(a["name"], a["file"]),
                           lambda: g.build_spec(a["name"], a["file"]), lambda p: True),
    }


def live():
    sys.path.insert(0, str(REPO.parent / "custom_Database" / "tools"))
    import cache_helper
    import solution_memory
    store = lookup_cache.HttpStore(cache_helper)
    cold = lookup_cache.ColdStore(lookup_cache.HttpStore(cache_helper, lookup_cache.COLD_NAMESPACE))
    import journal_map
    import spec_map
    return Prefill(store, cold, lookup_cache.HttpStore(cache_helper, solution_memory.NAMESPACE), live_builders(),
                   journal=journal_map, specs=spec_map)


# ---- the prefill ------------------------------------------------------------------------------

class Prefill:
    def __init__(self, store, cold, solutions, builders, clock=time.time, handoffs=None, ledger=None, journal=None,
                 specs=None):
        self.store, self.cold, self.solutions, self.builders = store, cold, solutions, builders
        self.journal = journal  # journal_map (or a stand-in); None: no journal candidates
        self.specs = specs      # spec_map (or a stand-in); None: no spec_index()/spec() candidates
        self.clock, self.handoffs, self.ledger = clock, handoffs, ledger

    def day(self, when):
        return datetime.fromtimestamp(when, timezone.utc).date().isoformat()

    def day_reads(self, days):
        """{day: l1_hits + l2_hits + l3_builds over every process} for the window's days."""
        out = {}
        for day in days:
            total = 0
            try:
                for name, counters in self.store.hgetall(lookup_cache.STATS_PREFIX + day).items():
                    if name != FIELD and isinstance(counters, dict):
                        total += sum(int(counters.get(c, 0)) for c in ("l1_hits", "l2_hits", "l3_builds"))
            except Exception:
                pass
            out[day] = total
        return out

    def candidates(self, now):
        """[(rank, score, kind, key, held entry or None, evidence time, cold record or None)]."""
        span = prefill_days() * lookup_cache.DAY
        since = now - span
        found = {}

        def add(rank, score, kind, key, entry, when, rec=None):
            old = found.get(key)
            if old is None or (rank, score) > (old[0], old[1]):
                found[key] = (rank, score, kind, key, entry if entry is not None else (old[4] if old else None),
                              when, rec)

        held = {}
        for key in self.store.keys(""):
            if key.startswith(lookup_cache.STATS_PREFIX):
                continue
            entry = self.store.get(key)
            if isinstance(entry, dict) and "payload" in entry:
                held[key] = entry
        used = {k: e for k, e in held.items() if float(e.get("last_used", 0)) >= since}
        reads = self.day_reads({self.day(float(e["last_used"])) for e in used.values()})
        for key, entry in used.items():
            last = float(entry["last_used"])
            recency = max(0.0, 1.0 - (now - last) / span)
            add(0, (1 + reads.get(self.day(last), 0)) * recency, "used", key, entry, last)
        for tool in ("harness", "skills"):
            key = key_of(tool, {})
            add(2, 0.0, "always", key, held.get(key), float(held[key]["last_used"]) if key in held else now)
        self.journal_candidates(add, held, since, now)
        jobs = window_jobs(since, self.handoffs, self.ledger)
        named = job_specs(jobs, self.handoffs)
        for spec, when in named.items():
            key = key_of("pins", {"spec": spec})
            add(1, when, "job", key, held.get(key), float(held[key]["last_used"]) if key in held else when)
        self.spec_candidates(add, held, named, since, now)
        try:
            rows, _ = self.cold.rows()
        except Exception:
            rows = {}
        for sha, row in rows.items():
            if row.get("tool") in (SOLUTIONS_TOOL, "lookup_stats") or float(row.get("evicted_at", 0)) < since:
                continue
            rec = self.cold_record(sha)
            if rec is None or float(rec.get("last_used", 0)) < since:
                continue
            key = key_of(rec["tool"], rec["args"])
            if key in held:
                continue
            last = float(rec["last_used"])
            add(0, (1 + reads.get(self.day(last), 0)) * max(0.0, 1.0 - (now - last) / span), "cold", key,
                None, last, rec)
        return sorted(found.values(), key=lambda c: (c[0], c[1]), reverse=True), jobs

    def spec_candidates(self, add, held, named, since, now):
        """spec_index() always; spec(name) (spec.md and intake.md, first page) for each spec a window job names
        or whose files changed since `since` (retrieval-embed-cache-2). Only with a spec map."""
        if self.specs is None:
            return

        def last(key, fallback):
            return float(held[key]["last_used"]) if key in held else fallback
        key = key_of("spec_index", {})
        add(2, 0.0, "always", key, held.get(key), last(key, now))
        try:
            names = self.specs.names()
        except Exception:
            return
        for name in names:
            for file in self.specs.FILES:
                try:
                    mtime = self.specs.resolve(name, file).stat().st_mtime
                except (ValueError, OSError):
                    continue
                when = max(named.get(name, 0), mtime if mtime >= since else 0)
                if when:
                    key = key_of("spec", {"file": file, "name": name})
                    add(1, when, "spec", key, held.get(key), last(key, when))

    def journal_candidates(self, add, held, since, now):
        """journal_index(), _Resume.md, _Board.md always; Projects notes changed since `since`. Only with a root."""
        try:
            base = self.journal.root() if self.journal is not None else None
        except Exception:
            base = None
        if base is None:
            return

        def last(key, fallback):
            return float(held[key]["last_used"]) if key in held else fallback

        for key in [key_of("journal_index", {}), *(key_of("journal", {"path": rel}) for rel in self.journal.pinned(base))]:
            add(2, 0.0, "always", key, held.get(key), last(key, now))
        for rel, mtime in self.journal.projects(base):
            if mtime >= since:
                key = key_of("journal", {"path": rel})
                add(1, mtime, "journal", key, held.get(key), last(key, mtime))

    def cold_record(self, sha):
        try:
            rec = self.cold.store.get(lookup_cache.COLD_PREFIX + sha)
        except Exception:
            rec = None
        if not isinstance(rec, dict):
            rec = next((r for _, r, _ in self.cold.spooled() if r["sha"] == sha), None)
        return rec if isinstance(rec, dict) else None

    def warm(self, key, entry, when, rec, now, remaining):
        """(bytes, action, source sha) for one lookup key: kept as is, rebuilt from source, or skipped."""
        tool, args = split_key(key)
        make = self.builders.get(tool)
        if make is None or not isinstance(args, dict):
            if entry is None:
                return 0, "skipped (no builder)", None
            return entry.get("bytes", 0), "kept (no builder)", entry.get("source_sha")
        try:
            fingerprint, build, storable = make(args)
            source = fingerprint()
        except Exception as error:
            return 0, f"skipped ({type(error).__name__})", None
        if entry is not None and entry.get("source_sha") == source:
            return entry.get("bytes", entry_bytes(entry["payload"])), "current", source
        try:
            payload = build()
            if (isinstance(payload, dict) and payload.get("fallback")) or not storable(payload):
                return 0, "skipped (fallback or not current)", None
            size = entry_bytes(payload)
        except (TypeError, ValueError) as error:
            return 0, f"skipped ({type(error).__name__})", None
        last = float(entry["last_used"]) if entry else float(rec["last_used"]) if rec else when
        first = float(entry.get("first_seen", last)) if entry else float(rec.get("first_seen", last)) if rec else last
        if size > remaining:
            return size, "over cap", None
        rejection = write_entry(self.store, key, {
            "source_sha": source, "sha": lookup_cache.digest(payload), "payload": payload,
            "last_used": last, "first_seen": first, "bytes": size, "prefilled_at": now})
        if rejection:
            return 0, f"skipped ({rejection})", None
        return size, "restored from cold" if rec else "rebuilt", source

    def warm_solutions(self, since, now, budget, skipped):
        """gan-solutions chunks saved or found in the window: count them; bring back evicted ones from cold."""
        keys, size, restored = [], 0, []
        try:
            for key in self.solutions.keys(SOLUTIONS_TOOL + ":"):
                entry = self.solutions.get(key)
                if isinstance(entry, dict) and float(entry.get("last_used", 0)) >= since:
                    keys.append(key)
                    size += entry.get("bytes", 0)
        except Exception:
            pass
        try:
            rows, _ = self.cold.rows()
        except Exception:
            rows = {}
        for sha, row in rows.items():
            if row.get("tool") != SOLUTIONS_TOOL or row.get("kind") != "value" or row.get("dropped"):
                continue
            if float(row.get("evicted_at", 0)) < since:
                continue
            rec = self.cold_record(sha)
            if rec is None or float(rec.get("last_used", 0)) < since or not rec.get("value"):
                continue
            key = key_of(SOLUTIONS_TOOL, rec["args"])
            if key in keys:
                continue
            payload = json.loads(gzip.decompress(base64.b64decode(rec["value"])).decode("utf-8"))
            nbytes = entry_bytes(payload)
            if size + nbytes > budget:
                continue
            rejection = write_entry(self.solutions, key, {
                "source_sha": payload.get("solution_sha256"), "sha": lookup_cache.digest(payload),
                "payload": payload, "last_used": float(rec["last_used"]),
                "first_seen": float(rec.get("first_seen", rec["last_used"])), "bytes": nbytes, "prefilled_at": now})
            if rejection:
                skipped[key] = f"skipped ({rejection})"
                continue
            keys.append(key)
            size += nbytes
            restored.append(key)
        return keys, size, restored

    def run(self):
        now = self.clock()
        since = now - prefill_days() * lookup_cache.DAY
        cands, jobs = self.candidates(now)
        cap, total = max_bytes(), 0
        keys, actions, over, sources, skipped = [], {}, [], {}, {}
        for rank, score, kind, key, entry, when, rec in cands:
            expect = (entry or {}).get("bytes") or (rec or {}).get("chars", 0)
            if total + expect > cap:
                over.append(key)
                continue
            size, action, source = self.warm(key, entry, when, rec, now, cap - total)
            if size and total + size > cap:
                over.append(key)
                continue
            total += size
            if action.startswith("skipped"):
                skipped[key] = action
            else:
                keys.append(key)
                sources[key] = source
            actions[key] = f"{kind}: {action}"
        sol_keys, sol_bytes, sol_restored = self.warm_solutions(since, now, max(0, cap - total), skipped)
        written = [key for key, action in actions.items() if action.endswith(("rebuilt", "restored from cold"))]
        builds = len(written)
        if builds:
            day = lookup_cache.STATS_PREFIX + self.day(now)
            try:
                held = self.store.hgetall(day).get(FIELD) or {}
            except Exception:
                held = {}
            self.store.hset(day, FIELD, {**dict.fromkeys(lookup_cache.COUNTERS, 0), **held,
                                         "l3_builds": int(held.get("l3_builds", 0)) + builds})
        meta = {"when": datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="seconds"),
                "days": prefill_days(), "max_kb": cap // 1024, "keys": keys, "bytes": total,
                "source_sha": lookup_cache.digest(sources),
                "rebuilt": builds, "over_cap": over, "jobs": sorted(jobs),
                "solutions": {"keys": len(sol_keys), "bytes": sol_bytes, "restored_from_cold": len(sol_restored)},
                "actions": actions, "written": written + sol_restored, "skipped": skipped}
        self.store.put(META, meta, None)
        return meta


def fill_l1(cascade, builders=None):
    """gan-memory at start: load the last prefill's keys from L2 into this process's L1, each only if its
    source fingerprint is still the one on disk. No counter moves and nothing is written. Returns the count."""
    try:
        meta = cascade.store.get(META)
    except Exception:
        return 0
    if not isinstance(meta, dict):
        return 0
    builders = builders or live_builders()
    loaded, now = 0, cascade.clock()
    for key in meta.get("keys", []):
        tool, args = split_key(key)
        try:
            entry = cascade.store.get(key)
            if not isinstance(entry, dict) or "payload" not in entry or key in cascade.l1:
                continue
            if entry.get("source_sha") != builders[tool](args)[0]():
                continue
            cascade.l1[key] = {"source_sha": entry["source_sha"], "entry": entry, "touched": now}
            loaded += 1
        except Exception:
            continue
    return loaded


READ_TIMEOUT = 30.0  # as cache_snapshot.py: the service has taken over 4 s for one call; the default is 5


def run_live():
    """One real run, each cache call allowed READ_TIMEOUT (unless CACHE_TIMEOUT is set)."""
    sys.path.insert(0, str(REPO.parent / "custom_Database" / "tools"))
    import cache_helper
    token = None
    if hasattr(cache_helper, "CALL_TIMEOUT") and "CACHE_TIMEOUT" not in os.environ:
        token = cache_helper.CALL_TIMEOUT.set(READ_TIMEOUT)
    try:
        return live().run()
    finally:
        if token is not None:
            cache_helper.CALL_TIMEOUT.reset(token)


def launch():
    """For sync_overseer_harness.py: prefill, then the snapshot, in a process of their own. The cache has
    answered one call in ~6 s, a prefill makes dozens, and start_gan_panes allows the sync 30 s."""
    import subprocess
    windows = os.name == "nt"
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--then-snapshot"], cwd=str(WATCHER),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
                     if windows else 0, start_new_session=not windows)
    return True


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    code = 0
    try:
        meta = run_live()
        print(json.dumps({k: meta[k] for k in ("when", "keys", "written", "skipped", "bytes", "rebuilt",
                                               "over_cap", "solutions")}))
    except Exception as error:
        print(f"prefill skipped: {type(error).__name__}: {error}", file=sys.stderr)
        code = 3
    if "--then-snapshot" in argv:   # as it already ran after each sync, now after the prefill too
        import cache_snapshot
        cache_snapshot.snapshot()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
