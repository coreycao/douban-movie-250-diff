"""把历史 markdown（README.md、archive/*.md）解析回 DailyDiff。

这套解析器只服务于此切换（diffs/ JSON 记录）之前的历史数据：
新数据一律走 sitegen.diff_store 的 JSON 路径，不再依赖 markdown 往返。

与渲染端（src/readme_renderer.py）的格式兼容由 test_round_trip.py 契约测试守护。
"""

import re

from src.readme_renderer import DATE_HEADING_RE
from .models import ChangeEntry, DailyDiff


_RE_DATE = DATE_HEADING_RE
_RE_STAT = re.compile(r'- \*\*(.+?)\*\*:\s*(\d+)')
_RE_LINK = re.compile(r'\[([^\]]+)\]\(https?://movie\.douban\.com/subject/(\d+)/?\)')
_RE_NEW_RANK = re.compile(r'(↑|↓)\s*(\d+)→(\d+)\s*\(([+-]?\d+)\)')
_RE_OLD_RANK = re.compile(r'(\d+)\s*➡️\s*(\d+)')
_RE_NEW_SCORE = re.compile(r'(↑|↓)\s*([\d.]+)→([\d.]+)\s*\(([+-]?[\d.]+)\)')
_RE_ARCHIVE_META = re.compile(r'^<!--\s*(\w[\w\s]*?):\s*(.+?)\s*-->$')


def parse_markdown_diffs(filepath: str) -> list[DailyDiff]:
    """Parse a markdown file into a list of DailyDiff objects."""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = content.split('\n')
    diffs: list[DailyDiff] = []
    current: DailyDiff | None = None
    section = ""  # "", "stats", "new", "removed", "changes"

    for line in lines:
        m = _RE_DATE.match(line)
        if m:
            if current:
                diffs.append(current)
            current = DailyDiff(date=m.group(1))
            section = "stats"
            continue

        if current is None:
            continue

        # Stats
        if section == "stats":
            sm = _RE_STAT.match(line.strip())
            if sm:
                key, val = sm.group(1), int(sm.group(2))
                if '总变更' in key:
                    current.total_changes = val
                elif '排名变化' in key:
                    current.rank_changes = val
                elif '评分变化' in key:
                    current.score_changes = val
                elif '新上榜' in key:
                    current.new_count = val
                elif '退出榜单' in key:
                    current.removed_count = val

        # Section headers
        if '新上榜' in line and line.startswith('####'):
            section = "new"
            continue
        if '退出榜单' in line and line.startswith('####'):
            section = "removed"
            continue
        if ('排名及分数变化' in line or '变化' in line) and line.startswith('####'):
            section = "changes"
            continue

        # Table rows
        if line.startswith('|') and '[' in line:
            entry = _parse_table_row(line)
            if entry is None:
                continue
            if section == "new":
                current.new_entries.append(entry)
            elif section == "removed":
                current.removed_entries.append(entry)
            elif section == "changes":
                current.changes.append(entry)

    if current:
        diffs.append(current)

    return diffs


def _parse_table_row(line: str) -> ChangeEntry | None:
    """Parse a single markdown table row into a ChangeEntry.

    注意：这里不做 HTML 转义——name 保持原始文本，
    转义是渲染层的职责（sitegen.render）。
    """
    lm = _RE_LINK.search(line)
    if not lm:
        return None

    name = lm.group(1)
    movie_id = lm.group(2)
    link = f"https://movie.douban.com/subject/{movie_id}/"

    cells = [c.strip() for c in line.split('|')]
    # cells: ['', name-cell, rank-cell, score-cell, ''] or ['', rank, name, score, '']
    # Detect layout by checking which cell has the link
    link_cell_idx = None
    for i, c in enumerate(cells):
        if movie_id in c:
            link_cell_idx = i
            break
    if link_cell_idx is None:
        return None

    # For new/removed tables: | rank | [name](link) | score |
    # For changes table:       | [name](link) | rank | score |
    if link_cell_idx == 2:
        rank_cell = cells[1] if len(cells) > 1 else ""
        score_cell = cells[3] if len(cells) > 3 else ""
    elif link_cell_idx == 1:
        rank_cell = cells[2] if len(cells) > 2 else ""
        score_cell = cells[3] if len(cells) > 3 else ""
    else:
        rank_cell = cells[link_cell_idx + 1] if len(cells) > link_cell_idx + 1 else ""
        score_cell = cells[link_cell_idx + 2] if len(cells) > link_cell_idx + 2 else ""

    rank_old, rank_new, rank_delta = _parse_rank_cell(rank_cell)
    score_old, score_new, score_delta = _parse_score_cell(score_cell)

    return ChangeEntry(
        name=name,
        link=link,
        movie_id=movie_id,
        rank_old=rank_old,
        rank_new=rank_new,
        rank_delta=rank_delta,
        score_old=score_old,
        score_new=score_new,
        score_delta=score_delta,
    )


def _parse_rank_cell(cell: str) -> tuple[str, str, int | None]:
    """Return (rank_old, rank_new, rank_delta) for a rank cell."""
    cell = cell.strip()
    if not cell or cell == '—':
        return '', '', None

    # New format: ↑ 189→188 (+1)
    m = _RE_NEW_RANK.search(cell)
    if m:
        old_rank, new_rank = m.group(2), m.group(3)
        try:
            delta = int(m.group(4))
        except ValueError:
            delta = None
        return old_rank, new_rank, delta

    # Old format: 58 ➡️ 59
    m = _RE_OLD_RANK.search(cell)
    if m:
        old_rank, new_rank = m.group(1), m.group(2)
        try:
            delta = int(old_rank) - int(new_rank)
        except ValueError:
            delta = None
        return old_rank, new_rank, delta

    # Plain number (new/removed tables)
    return '', cell, None


def _parse_score_cell(cell: str) -> tuple[str, str, str]:
    """Return (score_old, score_new, score_delta) for a score cell."""
    cell = cell.strip()
    if not cell or cell == '—':
        return '', '', ''

    # New format: ↑ 9.0→9.1 (+0.1)
    m = _RE_NEW_SCORE.search(cell)
    if m:
        return m.group(2), m.group(3), m.group(4)

    # Plain number like "9.2"
    return '', cell, ''


def parse_archive_meta(filepath: str) -> dict:
    """Extract metadata from archive HTML comments."""
    meta = {}
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line.startswith('<!--'):
                break
            m = _RE_ARCHIVE_META.match(line)
            if m:
                meta[m.group(1).strip()] = m.group(2).strip()
    return meta
