"""纯 HTML 渲染：把 DailyDiff / ArchiveMonth / 榜单渲染成站点页面。

所有 HTML 转义都发生在这一层——markdown_parser 与 diff_store 只产出原始文本，
模型层不掺杂展示关注点。
"""

from datetime import datetime
from html import escape

from .models import ArchiveMonth, ChangeEntry, DailyDiff


# ---------------------------------------------------------------------------
# Static snippets
# ---------------------------------------------------------------------------

_FAVICON = ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' "
            "viewBox='0 0 64 64'><rect width='64' height='64' rx='14' "
            "fill='%2300B51D'/><text x='32' y='45' font-size='34' "
            "font-weight='700' text-anchor='middle' fill='white' "
            "font-family='sans-serif'>豆</text></svg>")

_CHEVRON = ('<svg class="chev" viewBox="0 0 16 16" aria-hidden="true">'
            '<path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>')

_ICON_FILM = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
              'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
              '<rect x="3" y="4" width="18" height="16" rx="2"/>'
              '<path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/></svg>')

_ICON_FOLDER = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
                '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>')


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def _fmt_date_cn(date_str: str) -> str:
    """'2026-10-12' -> '2026年10月12日'."""
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d")
        return f"{d.year}年{d.month}月{d.day}日"
    except ValueError:
        return date_str


def _weekday_cn(date_str: str) -> str:
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d")
        return "星期" + "一二三四五六日"[d.weekday()]
    except ValueError:
        return ""


def _short_date(date_str: str, ref_year: str = "") -> str:
    """'2026-10-05' -> '10-05'; keeps the full date when the year
    differs from ref_year (some old archive files span years)."""
    parts = date_str.split('-')
    if len(parts) == 3:
        if ref_year and parts[0] != ref_year:
            return date_str
        return f"{parts[1]}-{parts[2]}"
    return date_str


def _total_of(diff: DailyDiff) -> int:
    return diff.total_changes or (
        len(diff.new_entries) + len(diff.removed_entries) + len(diff.changes))


def _movement_counts(diff: DailyDiff) -> tuple[int, int]:
    up = sum(1 for e in diff.changes if (e.rank_delta or 0) > 0)
    down = sum(1 for e in diff.changes if (e.rank_delta or 0) < 0)
    return up, down


def _delta_pill(delta: int | None) -> str:
    if delta is None or delta == 0:
        return ""
    if delta > 0:
        return f'<span class="delta delta-up">▲ {delta}</span>'
    return f'<span class="delta delta-down">▼ {abs(delta)}</span>'


def _score_delta_pill(delta_str: str) -> str:
    if not delta_str:
        return ""
    try:
        v = float(delta_str)
    except ValueError:
        return ""
    if v > 0:
        return f'<span class="delta delta-up">▲ {delta_str.lstrip("+")}</span>'
    if v < 0:
        return f'<span class="delta delta-down">▼ {delta_str.lstrip("-")}</span>'
    return ""


def _rank_cell_html(e: ChangeEntry) -> str:
    if not e.rank_new:
        return '<span class="num-muted">—</span>'
    if e.rank_old:
        return (f'<span class="rank-move"><span class="rank-from">{e.rank_old}</span>'
                f'<span class="move-arrow" aria-hidden="true">→</span>'
                f'<b class="rank-to">{e.rank_new}</b>{_delta_pill(e.rank_delta)}</span>')
    return f'<b class="rank-to">{e.rank_new}</b>'


def _score_cell_html(e: ChangeEntry) -> str:
    if not e.score_new:
        return '<span class="num-muted">—</span>'
    if e.score_old:
        return (f'<span class="score-move"><span class="score-from">{e.score_old}</span>'
                f'<span class="move-arrow" aria-hidden="true">→</span>'
                f'<b class="score-to">{e.score_new}</b>{_score_delta_pill(e.score_delta)}</span>')
    return f'<span class="score"><i class="star" aria-hidden="true">★</i><b>{e.score_new}</b></span>'


# ---------------------------------------------------------------------------
# Page skeleton
# ---------------------------------------------------------------------------

def _header(active: str = "home", base_path: str = "") -> str:
    """Render site header.

    base_path: "" for root pages, "../" for archive subdirectory pages.
    """
    nav_items = [
        ("home", "首页", f"{base_path}index.html"),
        ("toplist", "榜单", f"{base_path}top250.html"),
        ("archive", "历史归档", f"{base_path}archive/index.html"),
        ("github", "GitHub", "https://github.com/coreycao/douban-movie-250-diff"),
    ]
    nav_html = ""
    for key, label, href in nav_items:
        cls = ' class="active"' if key == active else ''
        nav_html += f'<a href="{href}"{cls}>{label}</a>\n'

    return f"""<header class="site-header">
  <div class="header-inner">
    <a href="{base_path}index.html" class="site-title">
      <span class="brand-mark" aria-hidden="true">豆</span>
      <span class="brand-name">Top 250 变化追踪</span>
    </a>
    <nav class="site-nav">
      {nav_html}
    </nav>
    <button class="hamburger" aria-label="菜单" aria-expanded="false">
      <svg viewBox="0 0 24 24" fill="none" stroke-width="2" stroke-linecap="round">
        <line x1="3" y1="6" x2="21" y2="6"/>
        <line x1="3" y1="12" x2="21" y2="12"/>
        <line x1="3" y1="18" x2="21" y2="18"/>
      </svg>
    </button>
  </div>
</header>"""


def _footer() -> str:
    return """<footer class="site-footer">
  <p>豆瓣 Top 250 变化追踪 · 数据每日自动更新 ·
    <a href="https://github.com/coreycao/douban-movie-250-diff">GitHub</a>
  </p>
</footer>"""


def _page_wrapper(title: str, header_active: str, body: str,
                   base_path: str = "") -> str:
    """Wrap body in full HTML page.

    base_path: "" for root pages, "../" for archive subdirectory pages.
    """
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="color-scheme" content="light dark">
  <meta name="theme-color" media="(prefers-color-scheme: light)" content="#f5f4ee">
  <meta name="theme-color" media="(prefers-color-scheme: dark)" content="#15170f">
  <title>{escape(title)}</title>
  <link rel="icon" href="{_FAVICON}">
  <link rel="stylesheet" href="{base_path}style.css">
</head>
<body>
{_header(header_active, base_path)}
<main class="container">
{body}
</main>
{_footer()}
<script src="{base_path}script.js"></script>
</body>
</html>"""


def _section_head(title: str, side_html: str = "") -> str:
    side = f'\n    <span class="section-side">{side_html}</span>' if side_html else ''
    return f"""<header class="section-head">
    <h2>{title}</h2>
    <span class="section-rule" aria-hidden="true"></span>{side}
  </header>"""


# ---------------------------------------------------------------------------
# Diff card fragments
# ---------------------------------------------------------------------------

def _stat_strip(diff: DailyDiff) -> str:
    items = [
        (_total_of(diff), '总变更'),
        (diff.rank_changes or len(diff.changes), '排名变化'),
        (diff.score_changes, '评分变化'),
        (diff.new_count or len(diff.new_entries), '新上榜'),
        (diff.removed_count or len(diff.removed_entries), '退出榜单'),
    ]
    cells = "\n".join(
        f'<div class="stat"><b>{v}</b><span>{label}</span></div>'
        for v, label in items
    )
    return f'<div class="stat-strip">{cells}</div>'


def _entry_table(kind: str, entries: list) -> str:
    if not entries:
        return ""
    label = "新上榜" if kind == "new" else "退出榜单"
    tag_cls = "tag-new" if kind == "new" else "tag-out"

    rows = ""
    for e in entries:
        rows += f"""<tr>
      <td><a href="{e.link}" target="_blank" rel="noopener" class="movie-link">{escape(e.name)}</a></td>
      <td class="cell-rank"><b class="rank-to">{e.rank_new or '—'}</b></td>
      <td class="cell-score">{_score_cell_html(e)}</td>
    </tr>\n"""

    return f"""<div class="sub-head">
  <span class="tag {tag_cls}">{label}</span>
  <span class="sub-count">{len(entries)} 部</span>
</div>
<table class="change-table">
  <thead><tr><th>电影</th><th class="col-rank">排名</th><th class="col-score">评分</th></tr></thead>
  <tbody>{rows}  </tbody>
</table>"""


def _changes_table(changes: list) -> str:
    if not changes:
        return ""

    rows = ""
    for e in changes:
        rows += f"""<tr>
      <td><a href="{e.link}" target="_blank" rel="noopener" class="movie-link">{escape(e.name)}</a></td>
      <td class="cell-rank">{_rank_cell_html(e)}</td>
      <td class="cell-score">{_score_cell_html(e)}</td>
    </tr>\n"""

    return f"""<div class="sub-head">
  <span class="sub-dot" aria-hidden="true"></span>
  <span class="sub-label">排名及分数变化</span>
  <span class="sub-count">{len(changes)} 部</span>
</div>
<table class="change-table">
  <thead><tr><th>电影</th><th class="col-rank">排名</th><th class="col-score">评分</th></tr></thead>
  <tbody>{rows}  </tbody>
</table>"""


def _diff_card_body(diff: DailyDiff) -> str:
    parts = [
        _stat_strip(diff),
        _entry_table("new", diff.new_entries),
        _entry_table("removed", diff.removed_entries),
        _changes_table(diff.changes),
    ]
    return "\n".join(p for p in parts if p)


def _render_latest_card(diff: DailyDiff) -> str:
    weekday = _weekday_cn(diff.date)
    weekday_html = f'<span class="diff-weekday">{weekday}</span>' if weekday else ''
    return f"""<article class="diff-card is-latest">
  <header class="diff-head">
    <h3 class="diff-date">{_fmt_date_cn(diff.date)}{weekday_html}</h3>
    <span class="tag tag-latest">最新</span>
  </header>
  {_diff_card_body(diff)}
</article>"""


def _render_diff_detail(diff: DailyDiff, ref_year: str = "") -> str:
    up, down = _movement_counts(diff)
    new_n = diff.new_count or len(diff.new_entries)
    removed_n = diff.removed_count or len(diff.removed_entries)

    chips = [f'<span class="chip">{_total_of(diff)} 项变更</span>']
    if up:
        chips.append(f'<span class="chip chip-up">↑ {up}</span>')
    if down:
        chips.append(f'<span class="chip chip-down">↓ {down}</span>')
    if new_n:
        chips.append(f'<span class="chip chip-new">新 {new_n}</span>')
    if removed_n:
        chips.append(f'<span class="chip chip-out">退 {removed_n}</span>')

    weekday = _weekday_cn(diff.date)
    weekday_html = f'<span class="diff-weekday">{weekday}</span>' if weekday else ''

    return f"""<details class="diff-detail">
  <summary>
    <span class="dd-date">{_short_date(diff.date, ref_year)}</span>
    <span class="dd-chips">{''.join(chips)}</span>
    {_CHEVRON}
  </summary>
  <div class="detail-body">
    <article class="diff-card">
      <header class="diff-head">
        <h3 class="diff-date">{_fmt_date_cn(diff.date)}{weekday_html}</h3>
      </header>
      {_diff_card_body(diff)}
    </article>
  </div>
</details>"""


# ---------------------------------------------------------------------------
# Top 250 index & archive rows
# ---------------------------------------------------------------------------

def _index_rows(movies: list) -> str:
    """Render movies as compact index rows: rank · name · score.

    Douban's CDN (img*.doubanio.com) rejects hotlinked posters with
    418/403 unless the Referer is on douban.com, so the deployed site
    can never display them — a dense typographic index is used instead.
    """
    rows = ""
    for m in movies:
        rank = m.get('rank', '')
        name = escape(m.get('name', ''))
        link = m.get('link', '')
        score = m.get('score', '')

        try:
            rank_num = int(rank)
        except (ValueError, TypeError):
            rank_num = 999

        top_class = ' top-10' if rank_num <= 10 else ''
        rank_padded = str(rank_num).zfill(3) if rank_num <= 999 else escape(rank)

        rows += (f'<a class="idx-row{top_class}" href="{link}" target="_blank" rel="noopener">'
                 f'<span class="idx-rank">{rank_padded}</span>'
                 f'<span class="idx-name">{name}</span>'
                 f'<span class="idx-score">{escape(score)}</span></a>\n')

    return rows


def _archive_row(am: ArchiveMonth, prefix: str = "") -> str:
    if am.first_date and am.last_date:
        range_html = f'\n  <span class="ar-range">{am.first_date} ~ {am.last_date}</span>'
    else:
        range_html = ''
    return f"""<a class="archive-row" href="{prefix}{am.filename}.html">
  <span class="ar-month">{am.month_label}</span>
  <span class="ar-count"><b>{am.entry_count}</b>次更新</span>{range_html}
  <span class="ar-go" aria-hidden="true">→</span>
</a>
"""


def _empty_state(icon: str, text: str) -> str:
    return f"""<div class="empty-state">
  {icon}
  <p>{text}</p>
</div>"""


# ---------------------------------------------------------------------------
# Page renderers
# ---------------------------------------------------------------------------

def render_index(latest_diffs: list, archive_months: list, movies: list) -> str:
    """Render the home page."""
    sections = []

    # Latest diff
    if latest_diffs:
        sections.append(f"""<section class="page-section">
  {_section_head("最新变化", "每日自动更新")}
  {_render_latest_card(latest_diffs[0])}
</section>""")
    else:
        sections.append(_empty_state(_ICON_FILM, "暂无变化记录"))

    # Recent history (if more diffs in README)
    if len(latest_diffs) > 1:
        ref_year = latest_diffs[0].date[:4]
        items = "".join(_render_diff_detail(d, ref_year) for d in latest_diffs[1:])
        sections.append(f"""<section class="page-section">
  {_section_head("近期变化")}
{items}</section>""")

    # Current leaders: compact Top 10 preview, full index on its own page
    if movies:
        sections.append(f"""<section class="page-section">
  {_section_head("当前榜单", '<a href="top250.html">完整 Top 250 →</a>')}
  <div class="index-grid cols-2">
{_index_rows(movies[:10])}  </div>
</section>""")

    # Quick archive links
    if archive_months:
        rows = "".join(_archive_row(am, prefix="archive/") for am in archive_months[:6])
        sections.append(f"""<section class="page-section">
  {_section_head("历史归档", '<a href="archive/index.html">查看全部 →</a>')}
  <div class="archive-list">
{rows}  </div>
</section>""")

    body = "\n".join(sections)
    return _page_wrapper("豆瓣 Top250 变化追踪", "home", body)


def render_toplist_page(movies: list) -> str:
    """Render the full Top 250 index page."""
    body = f"""{_section_head("当前榜单", '<a href="https://movie.douban.com/top250" target="_blank" rel="noopener">在豆瓣查看 ↗</a>')}
<p class="page-lede">共 {len(movies)} 部 · 数据每日自动更新</p>
<div class="index-grid">
{_index_rows(movies)}</div>"""

    return _page_wrapper("当前榜单 - 豆瓣 Top250 变化追踪", "toplist", body)


def render_archive_index(archive_months: list) -> str:
    """Render the archive listing page."""
    if not archive_months:
        body = _empty_state(_ICON_FOLDER, "暂无归档记录")
        return _page_wrapper("历史归档", "archive", body, base_path="../")

    rows = "".join(_archive_row(am) for am in archive_months)
    body = f"""{_section_head("历史归档", f"{len(archive_months)} 个月")}
<div class="archive-list">
{rows}</div>"""

    return _page_wrapper("历史归档 - 豆瓣 Top250 变化追踪", "archive", body,
                         base_path="../")


def render_month_page(month: ArchiveMonth, prev_month: ArchiveMonth | None,
                      next_month: ArchiveMonth | None) -> str:
    """Render a monthly archive page."""
    prev_link = (f'<a class="month-arrow" href="{prev_month.filename}.html">'
                 f'← {prev_month.month_label}</a>' if prev_month else
                 '<span class="month-arrow" aria-hidden="true"></span>')
    next_link = (f'<a class="month-arrow" href="{next_month.filename}.html">'
                 f'{next_month.month_label} →</a>' if next_month else
                 '<span class="month-arrow" aria-hidden="true"></span>')

    total_updates = len(month.diffs) or month.entry_count
    total_changes = sum(_total_of(d) for d in month.diffs)
    ref_year = month.filename[:4]

    diffs_html = "".join(_render_diff_detail(d, ref_year) for d in month.diffs)

    body = f"""<div class="month-nav">
  {prev_link}
  <div class="month-center">
    <h1 class="month-title">{month.month_label}</h1>
    <p class="month-sub">{total_updates} 次更新 · {total_changes} 项变更</p>
  </div>
  {next_link}
</div>
<div class="list-toolbar">
  <span class="toolbar-label">每日记录</span>
  <button class="btn-ghost" id="toggleAll" type="button" aria-pressed="false">全部展开</button>
</div>
{diffs_html}"""

    return _page_wrapper(f"{month.month_label} - 豆瓣 Top250 变化追踪", "archive", body,
                         base_path="../")
