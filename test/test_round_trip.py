"""渲染器 ⟷ 解析器 ⟷ JSON 存储 的契约测试。

这是 A1 架构的核心保险：
- sitegen.markdown_parser 只服务历史数据，但只要它还在生产路径上，
  src.readme_renderer 渲染出的 markdown 就必须能被它无损解析回去；
- sitegen.diff_store 的 JSON 路径是新数据的唯一通道，它与
  「markdown 渲染→再解析」这条旧链路必须产出完全等价的 DailyDiff。

任何一侧改了格式（表格列序、箭头、空格、折叠规则），这里先红，
逼着改动者同步另一侧——而不是等站点静默渲染出错数据。
"""

import os
import tempfile
import unittest
from datetime import date

from sitegen.diff_store import daily_diff_from_record
from sitegen.markdown_parser import parse_markdown_diffs
from src.diff_record import build_diff_record
from src.readme_renderer import render_diff_section


def make_movie(rank, movie_id, name=None, score='9.0'):
    return {
        'rank': str(rank),
        'pic': f'https://img.example.com/p{movie_id}.webp',
        'name': name or f'Movie {movie_id}',
        'link': f'https://movie.douban.com/subject/{movie_id}',
        'score': score,
        'id': str(movie_id),
    }


def make_rich_changes():
    """覆盖全部变化形态：新上榜 / 退出 / 排名升 / 排名降 /
    评分升 / 评分降 / 排名+评分同时变 / 仅排名变 / 仅评分变。"""
    from src.diff_processor import MovieChanges
    return MovieChanges(
        added=[make_movie(1, 101, '新上榜甲', '9.1')],
        removed=[make_movie(250, 102, '退出乙', '8.4')],
        changed=[
            # 排名上升 +2（150→148）
            (make_movie(150, 103, '甲片', '8.8'), make_movie(148, 103, '甲片', '8.8')),
            # 排名下降 -1（20→21）
            (make_movie(20, 104, '乙片', '8.5'), make_movie(21, 104, '乙片', '8.5')),
            # 评分上升 +0.1，排名不变
            (make_movie(55, 105, '丙片', '8.9'), make_movie(55, 105, '丙片', '9.0')),
            # 评分下降 -0.2，排名不变
            (make_movie(66, 106, '丁片', '8.7'), make_movie(66, 106, '丁片', '8.5')),
            # 排名和评分同时变化
            (make_movie(90, 107, '戊片', '8.6'), make_movie(88, 107, '戊片', '8.7')),
        ],
    )


class TestMarkdownRoundTrip(unittest.TestCase):
    """render_diff_section → parse_markdown_diffs 无损往返"""

    def test_markdown_round_trip(self):
        changes = make_rich_changes()
        day = date(2026, 12, 30)

        markdown = render_diff_section(day, changes)
        with tempfile.TemporaryDirectory() as tmp:
            md_path = os.path.join(tmp, 'round_trip.md')
            with open(md_path, 'w', encoding='utf-8') as f:
                f.write(markdown)
            diffs = parse_markdown_diffs(md_path)

        self.assertEqual(len(diffs), 1)
        parsed = diffs[0]
        self.assertEqual(parsed.date, '2026-12-30')

        # 统计数字
        self.assertEqual(parsed.total_changes, 7)
        self.assertEqual(parsed.rank_changes, 3)
        self.assertEqual(parsed.score_changes, 3)
        self.assertEqual(parsed.new_count, 1)
        self.assertEqual(parsed.removed_count, 1)

        # 新上榜 / 退出榜单
        self.assertEqual(len(parsed.new_entries), 1)
        self.assertEqual(len(parsed.removed_entries), 1)
        self.assertEqual(parsed.new_entries[0].name, '新上榜甲')
        self.assertEqual(parsed.new_entries[0].movie_id, '101')
        self.assertEqual(parsed.new_entries[0].rank_new, '1')
        self.assertEqual(parsed.new_entries[0].score_new, '9.1')
        self.assertEqual(parsed.removed_entries[0].name, '退出乙')
        self.assertEqual(parsed.removed_entries[0].rank_new, '250')

        # 变化条目逐项核对（按 movie_id 建索引）
        by_id = {e.movie_id: e for e in parsed.changes}
        self.assertEqual(len(by_id), 5)

        e = by_id['103']  # 排名上升
        self.assertEqual((e.rank_old, e.rank_new, e.rank_delta), ('150', '148', 2))
        self.assertEqual((e.score_old, e.score_new, e.score_delta), ('', '8.8', ''))

        e = by_id['104']  # 排名下降
        self.assertEqual((e.rank_old, e.rank_new, e.rank_delta), ('20', '21', -1))

        e = by_id['105']  # 仅评分上升
        self.assertEqual((e.rank_old, e.rank_new, e.rank_delta), ('', '', None))
        self.assertEqual((e.score_old, e.score_new, e.score_delta), ('8.9', '9.0', '+0.1'))

        e = by_id['106']  # 仅评分下降
        self.assertEqual((e.score_old, e.score_new, e.score_delta), ('8.7', '8.5', '-0.2'))

        e = by_id['107']  # 排名+评分同时变
        self.assertEqual((e.rank_old, e.rank_new, e.rank_delta), ('90', '88', 2))
        self.assertEqual((e.score_old, e.score_new, e.score_delta), ('8.6', '8.7', '+0.1'))


class TestJsonMarkdownEquivalence(unittest.TestCase):
    """JSON 路径与 markdown 往返路径必须产出等价的 DailyDiff。

    同一天的同一批变更，一条链路是 build_diff_record → daily_diff_from_record，
    另一条是 render_diff_section → parse_markdown_diffs。
    站点切数据源时（JSON 覆盖 markdown），用户不应看到任何差异。
    """

    def test_json_path_equals_markdown_path(self):
        changes = make_rich_changes()
        day = '2026-12-30'

        # 链路一：JSON 记录
        record = build_diff_record(day, changes)
        json_diff = daily_diff_from_record(record)

        # 链路二：markdown 渲染→解析
        markdown = render_diff_section(day, changes)
        with tempfile.TemporaryDirectory() as tmp:
            md_path = os.path.join(tmp, 'round_trip.md')
            with open(md_path, 'w', encoding='utf-8') as f:
                f.write(markdown)
            md_diff = parse_markdown_diffs(md_path)[0]

        self.assertEqual(json_diff, md_diff)

    def test_json_path_equals_markdown_path_empty(self):
        """空变更两侧同样等价（如 README 只有当日标题的边界场景）。"""
        from src.diff_processor import MovieChanges
        changes = MovieChanges(added=[], removed=[], changed=[])

        json_diff = daily_diff_from_record(build_diff_record('2026-12-30', changes))
        markdown = render_diff_section('2026-12-30', changes)
        with tempfile.TemporaryDirectory() as tmp:
            md_path = os.path.join(tmp, 'empty.md')
            with open(md_path, 'w', encoding='utf-8') as f:
                f.write(markdown)
            md_diffs = parse_markdown_diffs(md_path)

        # markdown 渲染出"只有统计全为 0"的章节，两侧仍需等价
        self.assertEqual(json_diff, md_diffs[0])
        self.assertEqual(json_diff.total_changes, 0)


if __name__ == '__main__':
    unittest.main()
