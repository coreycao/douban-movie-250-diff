import json
import os
import tempfile
import unittest

from src.diff_record import build_diff_record, movie_record, save_diff_record
from src.diff_processor import MovieChanges


def make_movie(rank, movie_id):
    return {
        'rank': str(rank),
        'pic': 'https://img.example.com/p.webp',
        'name': f'Movie {movie_id}',
        'link': f'https://movie.douban.com/subject/{movie_id}',
        'score': '9.0',
        'id': str(movie_id),
    }


class TestBuildDiffRecord(unittest.TestCase):
    """diff 记录 schema：流水线与站点生成器之间的契约"""

    def test_record_structure(self):
        changes = MovieChanges(
            added=[make_movie(1, 11)],
            removed=[make_movie(250, 12)],
            changed=[(make_movie(3, 13), make_movie(2, 13))],
        )

        record = build_diff_record('2026-12-30', changes)

        self.assertEqual(record['date'], '2026-12-30')
        self.assertEqual([m['id'] for m in record['added']], ['11'])
        self.assertEqual([m['id'] for m in record['removed']], ['12'])
        self.assertEqual(len(record['changed']), 1)
        self.assertEqual(record['changed'][0]['old']['rank'], '3')
        self.assertEqual(record['changed'][0]['new']['rank'], '2')

    def test_movie_record_strips_unused_fields(self):
        """pic 无消费方，不进 diff 记录"""
        movie = make_movie(1, 11)
        rec = movie_record(movie)

        self.assertEqual(
            sorted(rec.keys()), ['id', 'link', 'name', 'rank', 'score'])
        self.assertEqual(rec['name'], 'Movie 11')

    def test_movie_record_requires_core_fields(self):
        """缺核心字段时大声失败，而不是写入残缺记录"""
        with self.assertRaises(KeyError):
            movie_record({'id': '1', 'name': 'x'})

    def test_record_is_json_serializable(self):
        """记录必须可直接落盘"""
        changes = MovieChanges(
            added=[make_movie(1, 11)],
            removed=[],
            changed=[],
        )
        record = build_diff_record('2026-12-30', changes)
        json.dumps(record, ensure_ascii=False)  # 不抛错即通过


class TestSaveDiffRecord(unittest.TestCase):
    """diff 记录写入"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.diffs_dir = os.path.join(self.tmp.name, 'diffs')

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_creates_dir_and_file(self):
        changes = MovieChanges(
            added=[make_movie(1, 11)],
            removed=[],
            changed=[],
        )

        save_diff_record(self.diffs_dir, '2026-12-30', changes)

        path = os.path.join(self.diffs_dir, '2026-12-30.json')
        self.assertTrue(os.path.exists(path))
        with open(path, 'r', encoding='utf-8') as f:
            record = json.load(f)
        self.assertEqual(record['date'], '2026-12-30')

    def test_same_day_rerun_overwrites(self):
        """同日重跑覆盖同一文件，与 README 的同日替换语义一致"""
        first = MovieChanges(added=[make_movie(1, 11)], removed=[], changed=[])
        second = MovieChanges(added=[make_movie(2, 22)], removed=[], changed=[])

        save_diff_record(self.diffs_dir, '2026-12-30', first)
        save_diff_record(self.diffs_dir, '2026-12-30', second)

        path = os.path.join(self.diffs_dir, '2026-12-30.json')
        with open(path, 'r', encoding='utf-8') as f:
            record = json.load(f)
        self.assertEqual([m['id'] for m in record['added']], ['22'])

    def test_no_tmp_file_left_behind(self):
        """原子写不留半截/临时文件"""
        changes = MovieChanges(added=[make_movie(1, 11)], removed=[], changed=[])
        save_diff_record(self.diffs_dir, '2026-12-30', changes)

        leftovers = [f for f in os.listdir(self.diffs_dir) if not f.endswith('.json')]
        self.assertEqual(leftovers, [])


if __name__ == '__main__':
    unittest.main()
