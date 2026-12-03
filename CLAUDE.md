# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Results store and static dashboard for ArcadeDB's continuous benchmarks. There is no benchmark code here: the bench CLI
lives in the ArcadeDB repo (`bench/src/main/java/com/arcadedb/bench/workload/`), and the nightly/release runs on `perf-01`
are driven by a private infra repo, whose publish step commits new results here as `arcadedb-perf-bot` ("perf run <sha>"
commits). Every push to `main` deploys `site/` to GitHub Pages (`.github/workflows/pages.yml`, upload and deploy are
deliberately separate jobs).

## Commands

```
./serve-fixtures.sh                # dashboard on http://localhost:8000 with fixture data (copies into git-ignored site-preview/)
python3 tools/check_site.py        # validates site/fixtures (default dir): index.json -> series files exist, parse, have Exporter shape
python3 tools/check_site.py site   # same on real data, plus: every workload/case has a description in cases.json and a README section
node --check site/app.js           # syntax check; there is no build, bundler, linter or test suite
python3 tools/gen_fixtures.py      # regenerate site/fixtures/ (synthetic, deterministic)
```

## Data flow

- `data/<yyyy>/<mm>/<run-id>.json` — raw per-run result files (one per commit × variant `jvm`/`native`). **Source of
  truth**, never edited. Run id format: `<ISO time with - for :>-<10-char commit>-<variant>`.
- `site/index.json`, `site/latest.json`, `site/series/<workload>/<case>__<scale>__<metric>.json` — derived by the bench
  Exporter in the infra repo's publish step. **Not edited by hand**; changes to their shape come from the Exporter.
  - `index.json`: workloads → cases (per scale) → metrics, each with `unit`, `better` (`higher`/`lower`) and `file`.
  - series file: `{metric, unit, better, lines:[{machineId, variant, points:[{t, runAt, commit, tag, benchCommit, median, status, runId}]}]}`.
    `t` is the commit date (the X axis), `runAt` when it was measured. `median: null` with `status` `failed`/`timeout` is a
    failed point that must render as a red marker, never interpolated across.
  - `_status` is a pseudo-metric for cases that never produced a measurement.
  - `latest.json`: one entry per series line with `last`, `previous`, `previousRelease` (drives the index-page cards).
- Lines are split by machine and variant; only the same scale shares a chart (one tab per scale on a workload page).
- `site/fixtures/` mirrors the exact export format with synthetic numbers for dashboard development; it is deployed but
  unlinked. `data/2026/11/` holds a sample raw file the fixture tooltips point at (not a real result).

## Dashboard (`site/`)

Plain JS IIFE in `app.js` (no framework, no build), `index.html` (summary cards) and `workload.html?w=<workload>&s=<scale>`
(per-workload charts). Constraints to preserve:

- Strict CSP in each HTML page: scripts only from self and cdnjs; ECharts 5.5.0 is loaded with an SRI hash — changing the
  version means recomputing the hash.
- The look follows arcadedb.com (`ArcadeData/arcadedb-website`, `assets/css/style.css` and its `benchmarks.html`): palette,
  header with logo, dark gradient hero, cards, dark footer. Logos, favicon and the Inter font (OFL) are copied into
  `site/assets/`, because the CSP allows fonts and images from this origin only (`font-src 'self'`). `app.js` reads the
  chart colours from CSS variables (`--fg`, `--muted`, `--grid`, `--jvm`, `--native`, ...): keep those names.
- All user-visible text goes in via `textContent`, DOM nodes or ECharts options, never `innerHTML`.
- Raw-file links go to `data/` relative when served from localhost, otherwise to the GitHub blob URL (`RAW_BASE`).
- Test descriptions live in `site/cases.json` (hand-written, optional at runtime): per workload a `summary` and `cases`
  by name, or `compose` (regex groups looked up in `parts`) for combinatorial names like `protocols`' `<op>-<protocol>-<n>c`.
  Each description links to the README section `### <workload>` under `## Tests`. When a bench workload or case is added or
  changed, update both `cases.json` and that README section; `check_site.py site` fails on a missing one.
- `graph-analytics` is JVM-only (Graphalytics runs embedded); `JVM_ONLY` in `app.js` handles its notes.

`README.md` is user-facing documentation of workloads, scales and the machine; keep it in sync when those change.
