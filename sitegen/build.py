"""构建编排：合并数据源（JSON 权威 + markdown 兜底），渲染写出 _site/。

数据源优先级（同一日期）：
    diffs/<date>.json  >  README.md 解析  >  archive/*.md 解析
JSON 记录覆盖同日期的 markdown 解析结果；两边都没有覆盖到的 JSON 日期
（孤儿日期，如 README 章节意外丢失）追加到首页「最新」列表，保证不丢数据。
"""

import glob
import json
import os
import shutil
from pathlib import Path

from .diff_store import load_daily_diffs
from .markdown_parser import parse_archive_meta, parse_markdown_diffs
from .models import ArchiveMonth, DailyDiff
from .render import (
    render_archive_index,
    render_index,
    render_month_page,
    render_toplist_page,
)


def month_label(month_str: str) -> str:
    """Convert '2026-05' or '2026-05-28' to '2026年5月'."""
    parts = month_str.split('-')
    if len(parts) >= 2:
        try:
            return f"{parts[0]}年{int(parts[1])}月"
        except (ValueError, IndexError):
            return month_str
    return month_str


def dedupe_by_date(diffs: list[DailyDiff]) -> list[DailyDiff]:
    """同日期去重，保留首个（最新）记录。"""
    seen = set()
    deduped = []
    for d in diffs:
        if d.date not in seen:
            seen.add(d.date)
            deduped.append(d)
    return deduped


def collect_archive_months(archive_dir: Path | str) -> list[ArchiveMonth]:
    """解析 archive/*.md，按文件名月份（YYYY-MM）分组成 ArchiveMonth。

    同月的多个旧文件（如 2025-03-03.md 与 2025-03-31.md）合并为一个页面，
    避免相互覆盖。
    """
    archive_dir = Path(archive_dir)
    archive_months: list[ArchiveMonth] = []
    for fpath in sorted(glob.glob(str(archive_dir / '*.md'))):
        fname = os.path.basename(fpath)
        if fname == 'INDEX.md':
            continue

        # Derive month key from filename
        stem = fname.replace('.md', '')
        # e.g. "2026-05" or "2025-03-03" → use first 7 chars for key
        month_key = stem[:7] if len(stem) >= 7 else stem

        meta = parse_archive_meta(fpath)
        diffs = dedupe_by_date(parse_markdown_diffs(fpath))

        first_date = meta.get('Date Range', '').split(' ~ ')[0] if 'Date Range' in meta else ''
        last_date = meta.get('Date Range', '').split(' ~ ')[-1] if 'Date Range' in meta else ''
        if not first_date and diffs:
            first_date = diffs[-1].date  # oldest (listed last in file)
            last_date = diffs[0].date    # newest (listed first in file)

        entry_count = int(meta.get('Total Entries', str(len(diffs))))

        existing = next((m for m in archive_months if m.filename == month_key), None)
        if existing is not None:
            # Merge into the existing month: union of day records
            known = {d.date for d in existing.diffs}
            existing.diffs.extend(d for d in diffs if d.date not in known)
            existing.diffs.sort(key=lambda d: d.date, reverse=True)
            existing.entry_count += entry_count or len(diffs)
            for date in (first_date, last_date):
                if date and date < existing.first_date:
                    existing.first_date = date
                if date and date > existing.last_date:
                    existing.last_date = date
        else:
            archive_months.append(ArchiveMonth(
                filename=month_key,
                month_label=month_label(month_key),
                first_date=first_date,
                last_date=last_date,
                entry_count=entry_count or len(diffs),
                diffs=diffs,
            ))

    # Sort by month descending (newest first)
    archive_months.sort(key=lambda m: m.filename, reverse=True)
    return archive_months


def apply_json_overlay(json_days: list[DailyDiff], latest_diffs: list[DailyDiff],
                       archive_months: list[ArchiveMonth]) -> None:
    """把 JSON 记录叠加到 markdown 解析结果上（就地修改后两个参数）。

    - 首页列表 / 归档月份中同日期的 markdown 记录被 JSON 版本替换；
    - 两边都没有的 JSON 日期（孤儿）追加到首页列表并按日期降序排序。
    """
    json_by_date = {d.date: d for d in json_days}

    replaced = set()
    for i, d in enumerate(latest_diffs):
        if d.date in json_by_date:
            latest_diffs[i] = json_by_date[d.date]
            replaced.add(d.date)
    for month in archive_months:
        for i, d in enumerate(month.diffs):
            if d.date in json_by_date:
                month.diffs[i] = json_by_date[d.date]
                replaced.add(d.date)

    orphans = [d for date, d in json_by_date.items() if date not in replaced]
    if orphans:
        latest_diffs.extend(orphans)
        latest_diffs.sort(key=lambda d: d.date, reverse=True)


def generate():
    """Generate the full static site."""
    base_dir = Path(__file__).parent.parent
    site_dir = base_dir / '_site'
    assets_dir = base_dir / 'site_assets'
    archive_dir = base_dir / 'archive'
    diffs_dir = base_dir / 'diffs'

    # Clean output
    if site_dir.exists():
        shutil.rmtree(site_dir)
    os.makedirs(site_dir / 'archive', exist_ok=True)

    # 1. Load current movie list
    movies = []
    json_path = base_dir / 'recently_movie_250.json'
    if json_path.exists():
        with open(json_path, 'r', encoding='utf-8') as f:
            movies = json.load(f)
        print(f"Loaded {len(movies)} movies from recently_movie_250.json")

    # 2. Latest diffs from README (markdown fallback for pre-JSON dates)
    readme_path = base_dir / 'README.md'
    latest_diffs: list[DailyDiff] = []
    if readme_path.exists():
        latest_diffs = dedupe_by_date(parse_markdown_diffs(str(readme_path)))
        print(f"Parsed {len(latest_diffs)} diff entries from README.md")

    # 3. Archive months from archive/*.md
    archive_months = collect_archive_months(archive_dir)
    print(f"Parsed {len(archive_months)} archive months")

    # 4. Overlay authoritative JSON records (diffs/<date>.json)
    if diffs_dir.exists():
        json_days = load_daily_diffs(str(diffs_dir))
        if json_days:
            apply_json_overlay(json_days, latest_diffs, archive_months)
            print(f"Overlaid {len(json_days)} JSON diff records")

    # 5. Copy static assets
    if assets_dir.exists():
        for asset in assets_dir.iterdir():
            shutil.copy2(str(asset), str(site_dir / asset.name))
    else:
        print("Warning: site_assets/ directory not found")

    # 6. Render pages
    # index.html
    index_html = render_index(latest_diffs, archive_months, movies)
    (site_dir / 'index.html').write_text(index_html, encoding='utf-8')
    print("Generated index.html")

    # top250.html
    if movies:
        (site_dir / 'top250.html').write_text(render_toplist_page(movies),
                                               encoding='utf-8')
        print("Generated top250.html")

    # archive/index.html
    archive_index_html = render_archive_index(archive_months)
    (site_dir / 'archive' / 'index.html').write_text(archive_index_html, encoding='utf-8')
    print("Generated archive/index.html")

    # archive/YYYY-MM.html
    for i, month in enumerate(archive_months):
        prev_month = archive_months[i + 1] if i + 1 < len(archive_months) else None
        next_month = archive_months[i - 1] if i > 0 else None
        month_html = render_month_page(month, prev_month, next_month)
        (site_dir / 'archive' / f'{month.filename}.html').write_text(month_html, encoding='utf-8')

    print(f"Generated {len(archive_months)} archive month pages")

    # Summary
    total_files = 3 + len(archive_months) + len(list(site_dir.glob('*.css'))) + len(list(site_dir.glob('*.js')))
    print(f"\nDone! Generated {total_files} files in _site/")
