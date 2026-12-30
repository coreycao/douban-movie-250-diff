# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository. It is the single source of agent guidance — AGENTS.md only points here.

## Project Overview

This project monitors and tracks changes to the Douban (Chinese movie rating platform) Top 250 movies list. Every day it scrapes the latest rankings, compares them with the previous state, and records the diff in two forms:

- `diffs/YYYY-MM-DD.json` — structured diff records; the authoritative data source consumed by the static site generator.
- `README.md` — the same diff log rendered as human-readable markdown (browsable on GitHub).

A monthly archive step moves README sections into `archive/YYYY-MM.md`, and a static GitHub Pages site (`_site/`) presents current rankings, recent changes, and monthly history.

## Development Commands

```bash
# Install dependencies (uv-managed venv; requires uv)
uv sync --frozen

# Run the daily scraper + diff pipeline (fetches Douban; several minutes due to delays)
uv run python main.py

# Run the pipeline offline against mock data, writing to a scratch dir
tmp_dir="$(mktemp -d)"
cp mock_data/recently_movie_250.json "$tmp_dir/state.json"
cp README.md "$tmp_dir/README.md"
uv run python main.py --mock mock_data/latest_movie_250.json \
  --state-file "$tmp_dir/state.json" --readme-file "$tmp_dir/README.md" \
  --diffs-dir "$tmp_dir/diffs"

# Run the monthly archive script
uv run python archive.py

# Rebuild the static site into _site/
uv run python generate_site.py

# Lint (ruff: line-length 120, py312, E4/E7/E9/F/I/UP/B — the CI gate)
uv run ruff check .

# Run tests (all network calls are mocked; no test hits Douban; ~0.1s)
uv run python -m unittest discover -s test
# Run a single test file
uv run python -m unittest test.test_spider
```

## Architecture

Daily pipeline (`main.py`):

1. **MovieSpider** (`src/spider.py`): fetches 10 pages × 25 movies from Douban Top 250.
   - Rate limiting: token-bucket limiter (0.3 req/s, `time.monotonic` clock, single-threaded by contract) plus 2–5s random delay between pages; random User-Agent rotation per request via `get_headers()` (`src/common.py`) over one reused `requests.Session` (keep-alive).
   - Retry: 3 attempts per page with increasing backoff (tuning lives in `REQUEST_CONFIG`); page-structure anomalies (anti-crawler pages) raise and are retried. Per-item parse errors intentionally do NOT retry — fail fast, see the comment at `_parse_movie_item`.
   - Completeness validation before anything downstream: exactly 250 movies, ranks exactly 1..250, unique ids. A partial fetch aborts the run — never diff against incomplete data (it would look like mass exits from the list).
   - Movie records carry `rank, name, link, score, id` — the `pic` field was dropped (no consumer; the site can't hotlink Douban posters).

2. **DiffProcessor** (`src/diff_processor.py`): loads previous state from `recently_movie_250.json`, compares by movie `id` (added / removed / rank-or-score changed), then writes in this order: README.md → `diffs/<date>.json` → state file. Any failure aborts before the state advances, so the next run retries the same batch of changes — a diff can be re-rendered but never silently dropped. All writes are atomic (`write_text_atomic` in `src/common.py`).

3. **Diff record schema** (`src/diff_record.py`): the data contract between the pipeline and the site. Movie records contain exactly `id, name, link, rank, score`.

Monthly (`archive.py`, runs on the 1st):

4. Files each README date section under **its own** month (`archive/YYYY-MM.md`, metadata in recomputed HTML comments) — a delayed cron run files the previous month's sections into that month's file, never into the run date's month. Existing monthly files are merged (dedupe by date heading, existing copy wins; newest-first order). Unique movies are counted by subject id, not link text. Regenerates `archive/INDEX.md`, resets README. All writes atomic.

Static site (`generate_site.py` — thin entry point; implementation in the `sitegen/` package):

5. `sitegen/models.py` — `ChangeEntry` / `DailyDiff` / `ArchiveMonth` dataclasses; the intermediate representation both data sources converge to.
   `sitegen/markdown_parser.py` — parses historical markdown (README, archive files) back into `DailyDiff`. Only serves pre-JSON history; new data never round-trips through markdown.
   `sitegen/diff_store.py` — loads `diffs/*.json` into `DailyDiff` (authoritative source; applies the same link/rank/score collapsing rules as the markdown path).
   `sitegen/render.py` — pure HTML rendering; all escaping happens here.
   `sitegen/build.py` — orchestrates: merge sources, write `_site/`.

Data-source precedence for the same date: JSON record > README markdown > archive markdown. JSON also covers dates whose markdown was lost ("orphan" days appear on the homepage).

Key invariants (guarded by tests, keep them intact):

- Never diff against partial fetches (spider validation).
- Never silently reset diff history: a corrupt state file is a hard error; a missing state preserves existing README sections.
- README / diff record / state write order guarantees retry semantics.
- `src/readme_renderer.py` and `sitegen/markdown_parser.py` must stay format-compatible (for the historical markdown the parser still reads). `test/test_round_trip.py` enforces this, and also asserts the JSON path and the markdown round-trip path produce identical `DailyDiff` — that is what lets the site switch data sources with zero visible change.

## Key Files

- `src/common.py` — PATHS, HTTP headers, REQUEST_CONFIG, `log`, `write_text_atomic`
- `recently_movie_250.json` — pipeline state (last fetched list)
- `diffs/` — per-day structured diff records (created on the first changed day)
- `README.md` — diff log output (data, not project docs)
- `archive/` — monthly markdown archives + `INDEX.md`
- `mock_data/` — fixtures for offline pipeline runs
- `site_assets/` — CSS/JS copied into `_site/`

## GitHub Actions

- `actions.yml` — daily 12:00 UTC: lint + tests (gates) → `main.py` → commit README/state/diffs. Token scoped to `contents: write`.
- `run_archive.yml` — monthly on the 1st at 10:00 UTC: `archive.py` → commit README/archive. Token scoped to `contents: write`.
- `run_tests.yml` — on push/PR to main: lint + tests. Token scoped to `contents: read`.
- `deploy_site.yml` — after either of the first two succeeds: `generate_site.py` (uv-pinned interpreter, same as everything else) → deploy Pages (with one automatic retry for a transient artifact-metadata failure; the first deploy step is `continue-on-error` so a successful retry ends the job green)

The README header (rendered by `render_header`) carries the daily-pipeline badge; README.md itself is pipeline data — never hand-edit it.

## Testing

unittest suite in `test/` (regular package with `__init__.py`; run from the repo root). 130 tests, ~0.1s. Lint gate: `uv run ruff check .` (config in pyproject.toml; the dev group provides ruff).

- `test_spider.py` — validation, retries, parsing failures (mocked network)
- `test_diff_processor.py` — comparison, corrupt-state guards, write-order retry semantics, diff-record writing
- `test_diff_record.py` — record schema and persistence
- `test_readme_renderer.py` — markdown rendering
- `test_round_trip.py` — renderer ⟷ parser ⟷ JSON-store contract tests
- `test_site_parser.py` — markdown parser unit tests (incl. legacy `➡️` format)
- `test_diff_store.py` — JSON loader
- `test_site_build.py` — month grouping, dedupe, JSON overlay merge
- `test_archive.py` — archive script
- `test_rate_limiter.py` — token bucket
- `test_main.py` — CLI and mock mode

## Code Notes

- The spider targets Douban's CSS classes (`grid_view`, `item`, `pic`, `info`, …); movie ids are extracted from the URL path. (The CSS class `pic` is unrelated to the dropped `pic` field — it's still parsed for the rank.)
- Rank/score are carried as strings throughout the pipeline (as the spider produces them); renderers format deltas like `↑ 150→149 (+1)`.
- Douban's CDN rejects hotlinked posters (Referer check), so the site renders a dense text index instead of poster images.
- `diffs/` accumulates one small JSON per changed day, indefinitely — the site overlays them by date; it is fine for it to grow.
