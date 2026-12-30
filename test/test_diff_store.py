import json
import os
import tempfile
import unittest

from sitegen.diff_store import daily_diff_from_record, load_daily_diffs


def movie(rank, movie_id, name=None, score='9.0'):
    return {
        'id': str(movie_id),
        'name': name or f'Movie {movie_id}',
        'link': f'https://movie.douban.com/subject/{movie_id}',
        'rank': str(rank),
        'score': score,
    }


class TestDailyDiffFromRecord(unittest.TestCase):
    """JSON 记录 → DailyDiff 的转换规则必须与 markdown 往返语义一致"""

    def test_full_record(self):
        record = {
            'date': '2026-12-30',
            'added': [movie(1, 11, '新片', '9.1')],
            'removed': [movie(250, 12, '旧片', '8.2')],
            'changed': [
                {'old': movie(150, 13, '甲'), 'new': movie(148, 13, '甲')},
                {'old': movie(55, 14, '乙', '8.9'), 'new': movie(55, 14, '乙', '9.0')},
            ],
        }

        diff = daily_diff_from_record(record)

        self.assertEqual(diff.date, '2026-12-30')
        # 统计从条目推导，口径与 render_summary 一致
        self.assertEqual(diff.total_changes, 4)
        self.assertEqual(diff.rank_changes, 1)
        self.assertEqual(diff.score_changes, 1)
        self.assertEqual(diff.new_count, 1)
        self.assertEqual(diff.removed_count, 1)

        added = diff.new_entries[0]
        self.assertEqual(added.name, '新片')
        self.assertEqual(added.movie_id, '11')
        self.assertEqual(added.rank_new, '1')
        self.assertEqual(added.score_new, '9.1')
        self.assertEqual(added.rank_old, '')

        # 排名变化：old/new/delta 齐全；评分未变则折叠
        e = diff.changes[0]
        self.assertEqual((e.rank_old, e.rank_new, e.rank_delta), ('150', '148', 2))
        self.assertEqual((e.score_old, e.score_new, e.score_delta), ('', '9.0', ''))

        # 评分变化：old/new/delta 齐全；排名未变则折叠（渲染为 —）
        e = diff.changes[1]
        self.assertEqual((e.rank_old, e.rank_new, e.rank_delta), ('', '', None))
        self.assertEqual((e.score_old, e.score_new, e.score_delta), ('8.9', '9.0', '+0.1'))

    def test_score_delta_format_matches_markdown(self):
        """score_delta 格式与 markdown 渲染端一致：( +0.1 / -0.2 )"""
        record = {
            'date': '2026-12-30',
            'added': [],
            'removed': [],
            'changed': [
                {'old': movie(10, 21, '甲', '8.8'), 'new': movie(10, 21, '甲', '8.9')},
                {'old': movie(11, 22, '乙', '8.9'), 'new': movie(11, 22, '乙', '8.7')},
            ],
        }
        diff = daily_diff_from_record(record)
        self.assertEqual(diff.changes[0].score_delta, '+0.1')
        self.assertEqual(diff.changes[1].score_delta, '-0.2')

    def test_empty_lists(self):
        diff = daily_diff_from_record({'date': '2026-12-30'})
        self.assertEqual(diff.total_changes, 0)
        self.assertEqual(diff.new_entries, [])
        self.assertEqual(diff.changes, [])


class TestLoadDailyDiffs(unittest.TestCase):
    """diffs/ 目录读取"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.diffs_dir = os.path.join(self.tmp.name, 'diffs')
        os.makedirs(self.diffs_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, day, added_ids):
        record = {
            'date': day,
            'added': [movie(1, i) for i in added_ids],
            'removed': [],
            'changed': [],
        }
        with open(os.path.join(self.diffs_dir, f'{day}.json'), 'w', encoding='utf-8') as f:
            json.dump(record, f)

    def test_loads_all_sorted_by_date(self):
        self._write('2026-12-28', [1])
        self._write('2026-12-30', [2])
        self._write('2026-12-29', [3])

        diffs = load_daily_diffs(self.diffs_dir)

        self.assertEqual([d.date for d in diffs],
                         ['2026-12-28', '2026-12-29', '2026-12-30'])

    def test_missing_dir_returns_empty(self):
        self.assertEqual(load_daily_diffs(os.path.join(self.tmp.name, 'nope')), [])

    def test_ignores_non_json_files(self):
        self._write('2026-12-30', [1])
        with open(os.path.join(self.diffs_dir, 'notes.txt'), 'w') as f:
            f.write('not a record')

        diffs = load_daily_diffs(self.diffs_dir)
        self.assertEqual(len(diffs), 1)


if __name__ == '__main__':
    unittest.main()
