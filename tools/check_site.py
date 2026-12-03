#!/usr/bin/env python3
"""Mechanical check of the dashboard inputs: every file index.json references exists, parses and has the Exporter shape,
and latest.json lines point at series that exist. On the real site (a dir holding cases.json) it also checks that every
workload and case has a description and every workload a README section. Usage: check_site.py [dir]  (default: site/fixtures)."""
import json
import os
import re
import sys

root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "fixtures")
errors = []


def load(rel):
    try:
        with open(os.path.join(root, rel)) as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        errors.append("%s: %s" % (rel, e))
        return None


index = load("index.json")
latest = load("latest.json")
known = set()
n_files = 0
workloads = []
if index:
    for w in index["workloads"]:
        workloads.append(w["workload"])
        for c in w["cases"]:
            for m in c["metrics"]:
                n_files += 1
                known.add((w["workload"], c["case"], c["scale"], m["metric"]))
                s = load(m["file"])
                if not s:
                    continue
                if s["metric"] != m["metric"]:
                    errors.append("%s: metric %s != %s" % (m["file"], s["metric"], m["metric"]))
                for line in s["lines"]:
                    for p in line["points"]:
                        for k in ("t", "commit", "tag", "median", "status", "runId"):
                            if k not in p:
                                errors.append("%s: point lacks %s" % (m["file"], k))
                        # runAt (the run start) came with the commit-date X axis; older exports lack it
                        if "runAt" in p and not re.match(r"\d{4}-\d{2}-\d{2}T", p["runAt"] or ""):
                            errors.append("%s: runAt %r is not an ISO instant" % (m["file"], p["runAt"]))
                        if "benchCommit" not in p:
                            errors.append("%s: point lacks benchCommit" % m["file"])
                        # "unknown" is what the bench records when it was not told its own commit (no --bench-commit)
                        elif p["benchCommit"] not in (None, "unknown") and not re.fullmatch(r"[0-9a-f]{7,40}", p["benchCommit"]):
                            errors.append("%s: benchCommit %r is not a short or full sha, nor unknown" % (m["file"], p["benchCommit"]))
                        if p["median"] is None and p["status"] == "ok":
                            errors.append("%s: ok point without median" % m["file"])
if latest:
    for e in latest["series"]:
        if (e["workload"], e["case"], e["scale"], e["metric"]) not in known:
            errors.append("latest.json: no series for %s" % ((e["workload"], e["case"], e["scale"], e["metric"]),))
        for k in ("last", "previous", "previousRelease"):
            if k not in e:
                errors.append("latest.json: entry lacks %s" % k)
descriptions = os.path.join(root, "cases.json")
if os.path.exists(descriptions):
    # the real site: every workload and case needs a description in cases.json and a README section to link to
    cases = load("cases.json")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "README.md")) as f:
        headings = set(re.findall(r"^### (\S+)$", f.read(), re.M))
    if index and cases:
        for w in index["workloads"]:
            info = cases["workloads"].get(w["workload"])
            if not info or not info.get("summary"):
                errors.append("cases.json: no summary for workload %s" % w["workload"])
                continue
            if w["workload"] not in headings:
                errors.append("README.md: no '### %s' section for the dashboard to link to" % w["workload"])
            compose = info.get("compose")
            for c in w["cases"]:
                if c["case"] in info.get("cases", {}):
                    continue
                m = compose and re.match(compose["pattern"], c["case"])
                if not (m and all(m.group(i + 1) in compose["parts"].get(g, {}) for i, g in enumerate(compose["groups"]))):
                    errors.append("cases.json: no description for %s/%s" % (w["workload"], c["case"]))
else:
    # the fixtures
    expected = {"ingestion", "graph-oltp", "vector", "fulltext", "facet", "graph-analytics"}
    if index and expected != set(workloads):
        errors.append("workloads %s != %s" % (sorted(workloads), sorted(expected)))
if errors:
    print("FAIL")
    print("\n".join(errors))
    sys.exit(1)
print("OK: %d workloads, %d series files, %d latest lines" % (len(workloads), n_files, len(latest["series"])))
