"""Offline benchmark scoring; evidence checks are tooling, never a model.

prices.tsv: USD per million tokens, developersdigest GPT-6 tier table read
2026-11-26 (rates supplied by the approved plan); Claude awaits primary pricing.
"""
import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent


def read(path):
    return path.read_text(encoding="utf-8-sig")


def table(path, header):
    rows = list(csv.reader(read(path).splitlines(), delimiter="\t"))
    if not rows or rows[0] != header:
        raise ValueError(f"{path}: expected header {header}")
    if any(len(row) != len(header) for row in rows[1:]):
        raise ValueError(f"{path}: wrong column count")
    return rows[1:]


def url_key(value):
    parts = urlsplit(value if "://" in value else "https://" + value)
    if not parts.hostname or parts.scheme not in ("http", "https"):
        raise ValueError(f"invalid read URL: {value}")
    host = parts.netloc.lower().removeprefix("www.")
    return host, parts.path + ("?" + parts.query if parts.query else "")


def was_read(pattern, urls):
    host, prefix = url_key(pattern)
    return any(other_host == host and path.startswith(prefix)
               for other_host, path in urls)


def questions(text):
    active = False
    column = None
    found = total = 0
    for line in text.splitlines():
        if line.startswith("## "):
            active = line.strip() == "## COVERAGE"
            column = None
        if not active:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells == ["question", "asks", "answered by"]:
            column = 2
        elif column is not None and line.startswith("|"):
            if len(cells) != 3 or not cells[0].isdigit():
                continue
            total += 1
            found += bool(cells[column])
    return {"found": found, "total": total}


def cost(log, prices_path):
    prices = {}
    for model, inp, cached, out in table(
            prices_path, ["model", "input", "cached_input", "output"]):
        rates = tuple(Decimal(value) for value in (inp, cached, out))
        if model in prices or any(not value.is_finite() or value < 0 for value in rates):
            raise ValueError("invalid or duplicate price")
        prices[model] = rates
    models, usages = defaultdict(list), defaultdict(list)
    for line in log.splitlines():
        usage = re.search(r"(?:^|\s)usage stage=(\S+)(.*)", line)
        stage = re.search(r"(?:^|\s)stage=(\S+).*?\bmodel=(\S+)", line)
        if usage:
            fields = dict(re.findall(r"(\w+)=(\S+)", usage[2]))
            tokens = tuple(int(fields[key]) for key in ("in", "cached", "out"))
            if min(tokens) < 0 or tokens[1] > tokens[0]:
                raise ValueError("invalid usage tokens")
            usages[usage[1]].append(tokens)
        elif stage:
            models[stage[1]].append(stage[2])
    amount = Decimal(0)
    unknown = set()
    for stage, entries in usages.items():
        for index, (inp, cached, out) in enumerate(entries):
            names = models[stage]
            model = names[index] if index < len(names) else "<missing>"
            if model not in prices:
                unknown.add(model)
                continue
            a, b, c = prices[model]
            amount += ((inp - cached) * a + cached * b + out * c) / 1_000_000
    # No usage is missing evidence, not a free run. Never expose a partial total.
    return {"usd": float(amount) if usages and not unknown else None,
            "unknown_models": sorted(unknown),
            "usage_lines": sum(map(len, usages.values()))}


def score(run, case):
    read(case / "question.md")
    text = read(run / "map.md")
    sources = table(run / "sources.tsv", ["stage", "kind", "query or url"])
    urls = []
    for _, kind, detail in sources:
        if kind == "open" or (kind == "mcp" and "[completed]" in detail):
            urls.extend(url_key(url.rstrip(".,;)"))
                        for url in re.findall(r"https?://\S+", detail))
    result = {"schema_version": 1, "case": case.name}
    seen = set()
    hits = {kind: [] for kind in ("fact", "read", "ban")}
    totals = dict.fromkeys(hits, 0)
    for ident, kind, pattern, _ in table(case / "facts.tsv", ["id", "kind", "pattern", "note"]):
        if not ident or ident in seen or kind not in hits or not pattern:
            raise ValueError("invalid or duplicate fact row")
        seen.add(ident)
        totals[kind] += 1
        matched = was_read(pattern, urls) if kind == "read" else re.search(pattern, text, re.I)
        if matched:
            hits[kind].append(ident)
    for kind, key in (("fact", "facts"), ("read", "reads")):
        result[key] = {"found": len(hits[kind]), "total": totals[kind], "ids": hits[kind]}
    result["bans"] = {"hit": len(hits["ban"]), "total": totals["ban"], "ids": hits["ban"]}
    result["questions"] = questions(text)
    count = len(re.findall(r"\[unverified\]", text, re.I))
    result["unverified"] = {"count": count, "map_characters": len(text),
                            "per_1000_chars": count * 1000 / len(text) if text else 0}
    result["cost"] = cost(read(run / "run.log"), HERE / "prices.tsv")
    return result


def regressions(current, baseline):
    if baseline["schema_version"] != 1 or baseline["case"] != current["case"]:
        raise ValueError("baseline schema or case differs")
    changes = []
    for metric, field, rises in (("facts", "found", False), ("reads", "found", False),
                                 ("questions", "found", False), ("bans", "hit", True)):
        old, new = baseline[metric][field], current[metric][field]
        if type(old) is not int or old < 0:
            raise ValueError("invalid baseline count")
        if (new > old if rises else new < old):
            changes.append(f"REGRESSION {metric}: {old} -> {new}")
    return changes


def summary(result):
    ratios = " ".join(f"{key}={result[key]['found']}/{result[key]['total']}"
                      for key in ("facts", "reads", "questions"))
    usd = result["cost"]["usd"]
    price = "unknown" if usd is None else f"${usd:.6f}"
    return (f"{result['case']} {ratios} bans={result['bans']['hit']} "
            f"unverified/1k={result['unverified']['per_1000_chars']:.3f} cost={price}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_folder", type=Path)
    parser.add_argument("case", help="seed case name or case directory")
    parser.add_argument("--output", type=Path,
                        help="write score JSON here instead of inside the run folder")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--against", default="baseline", help="baseline (default) or JSON path")
    options.add_argument("--accept", action="store_true")
    args = parser.parse_args(argv)
    case = Path(args.case)
    if not case.is_dir():
        case = HERE / "cases" / args.case
    try:
        result = score(args.run_folder, case)
        baseline = case / "baseline.json" if args.against == "baseline" else Path(args.against)
        changes = []
        if not args.accept and (baseline.exists() or args.against != "baseline"):
            changes = regressions(result, json.loads(read(baseline)))
        payload = json.dumps(result, indent=2, allow_nan=False) + "\n"
        output = args.output if args.output is not None else args.run_folder / "quality.json"
        output.write_text(payload, encoding="utf-8")
        if args.accept:
            (case / "baseline.json").write_text(payload, encoding="utf-8")
        print(summary(result))
        for change in changes:
            print(change)
        return int(bool(changes))
    except (OSError, ValueError, KeyError, TypeError, re.error, ArithmeticError) as exc:
        print(f"bad input: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
