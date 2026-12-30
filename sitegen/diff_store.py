"""读取结构化 diff 记录（diffs/YYYY-MM-DD.json，由 src.diff_record 写入）。

这是站点数据的权威来源：同一日期既有 JSON 记录又有 markdown 时，
build.apply_json_overlay 以 JSON 为准，markdown 解析结果只作兜底。

DailyDiff 的字段语义必须与 markdown 往返（markdown_parser）完全一致——
「未变化的维度折叠为空」这一约定两侧都要遵守，由 test_round_trip.py 契约测试守护。
"""

import glob
import json
import os
import re

from .models import ChangeEntry, DailyDiff


# markdown 解析器会从 URL 中的 id 重构链接（固定加尾斜杠），
# JSON 路径必须做同样的规范化，切换数据源时输出才逐字节一致。
_RE_DOUBAN_LINK = re.compile(r'https?://movie\.douban\.com/subject/(\d+)/?$')


def _canonical_link(movie: dict) -> str:
    link = str(movie['link'])
    if _RE_DOUBAN_LINK.match(link):
        return f"https://movie.douban.com/subject/{movie['id']}/"
    return link


def load_daily_diffs(diffs_dir: str) -> list[DailyDiff]:
    """加载目录下所有 diff 记录（按日期升序）。目录不存在视为空。"""
    pattern = os.path.join(diffs_dir, '*.json')
    records = []
    for path in sorted(glob.glob(pattern)):
        with open(path, 'r', encoding='utf-8') as f:
            records.append(json.load(f))
    return [daily_diff_from_record(record) for record in records]


def daily_diff_from_record(record: dict) -> DailyDiff:
    """单条 diff 记录 → DailyDiff。

    统计数字从条目直接推导（与 render_summary 的口径一致），
    不在 JSON 里存冗余字段。
    """
    changed_pairs = record.get('changed', [])

    changed = [_change_entry(pair['old'], pair['new']) for pair in changed_pairs]

    diff = DailyDiff(
        date=record['date'],
        new_entries=[_plain_entry(movie) for movie in record.get('added', [])],
        removed_entries=[_plain_entry(movie) for movie in record.get('removed', [])],
        changes=changed,
    )
    diff.new_count = len(diff.new_entries)
    diff.removed_count = len(diff.removed_entries)
    diff.total_changes = diff.new_count + diff.removed_count + len(changed)
    diff.rank_changes = sum(1 for pair in changed_pairs
                            if pair['old']['rank'] != pair['new']['rank'])
    diff.score_changes = sum(1 for pair in changed_pairs
                             if pair['old']['score'] != pair['new']['score'])
    return diff


def _plain_entry(movie: dict) -> ChangeEntry:
    """新上榜/退出榜单条目：只有当前排名与评分（无变化前值）。"""
    return ChangeEntry(
        name=movie['name'],
        link=_canonical_link(movie),
        movie_id=str(movie['id']),
        rank_new=str(movie['rank']),
        score_new=str(movie['score']),
    )


def _change_entry(old: dict, new: dict) -> ChangeEntry:
    """变化条目：与 markdown 渲染→解析的折叠规则一致——
    排名未变时 rank_old/rank_new 置空（渲染为 —），
    评分未变时 score_old/score_delta 置空（只显示当前值）。"""
    rank_old, rank_new, rank_delta = '', '', None
    if str(old['rank']) != str(new['rank']):
        rank_old, rank_new = str(old['rank']), str(new['rank'])
        rank_delta = int(old['rank']) - int(new['rank'])

    score_old, score_new, score_delta = '', str(new['score']), ''
    if str(old['score']) != str(new['score']):
        score_old, score_new = str(old['score']), str(new['score'])
        score_delta = _format_score_delta(float(new['score']) - float(old['score']))

    return ChangeEntry(
        name=new['name'],
        link=_canonical_link(new),
        movie_id=str(new['id']),
        rank_old=rank_old,
        rank_new=rank_new,
        rank_delta=rank_delta,
        score_old=score_old,
        score_new=score_new,
        score_delta=score_delta,
    )


def _format_score_delta(delta: float) -> str:
    """与 render 端 format_score_change 相同的格式：(+0.1) / (-0.2)。"""
    return f"{delta:+.1f}"
