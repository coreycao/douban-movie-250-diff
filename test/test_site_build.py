import os
import tempfile
import unittest

from sitegen.build import (
    collect_archive_months,
    dedupe_by_date,
    month_label,
)
from sitegen.models import DailyDiff


def make_diff(day, total=1):
    return DailyDiff(date=day, total_changes=total)


def make_archive_file(archive_dir, filename, meta_lines, body):
    path = os.path.join(archive_dir, filename)
    with open(path, 'w', encoding='utf-8') as f:
        for line in meta_lines:
            f.write(line + '\n')
        f.write('\n')
        f.write(body)
    return path


MONTH_BODY_2026_10 = (
    "## 2026-10-26\n\n"
    "### 📊 今日统计\n\n- **总变更数**: 1 部电影\n\n"
    "#### 新上榜电影 🆕\n\n"
    "|   Rank  |     Name     |   Score  |\n"
    " | ------- | ------------ | -------- |\n"
    "| 4 | [甲](https://movie.douban.com/subject/1) | 9.1 |\n\n"
    "## 2026-10-05\n\n"
    "### 📊 今日统计\n\n- **总变更数**: 2 部电影\n\n"
    "#### 新上榜电影 🆕\n\n"
    "|   Rank  |     Name     |   Score  |\n"
    " | ------- | ------------ | -------- |\n"
    "| 5 | [乙](https://movie.douban.com/subject/2) | 9.0 |\n"
)


class TestMonthLabel(unittest.TestCase):
    def test_month_key(self):
        self.assertEqual(month_label('2026-05'), '2026年5月')

    def test_day_key_falls_back_to_month(self):
        self.assertEqual(month_label('2025-03-03'), '2025年3月')

    def test_garbage_passthrough(self):
        self.assertEqual(month_label('README'), 'README')


class TestDedupeByDate(unittest.TestCase):
    def test_keeps_first_occurrence(self):
        first = make_diff('2026-12-30', total=1)
        dup = make_diff('2026-12-30', total=99)
        other = make_diff('2026-12-29', total=2)

        result = dedupe_by_date([first, dup, other])

        self.assertEqual(len(result), 2)
        self.assertIs(result[0], first)  # 保留首个（最新）
        self.assertEqual([d.date for d in result], ['2026-12-30', '2026-12-29'])


class TestCollectArchiveMonths(unittest.TestCase):
    """归档月份收集：按文件名月份分组、旧格式多文件同月合并"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.archive_dir = os.path.join(self.tmp.name, 'archive')
        os.makedirs(self.archive_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_month_grouping_and_meta(self):
        make_archive_file(
            self.archive_dir, '2026-10.md',
            ['<!-- Archive: 2026-10 -->',
             '<!-- Date Range: 2026-10-05 ~ 2026-10-26 -->',
             '<!-- Total Entries: 2 -->'],
            MONTH_BODY_2026_10,
        )
        make_archive_file(
            self.archive_dir, 'INDEX.md', [], '# Archive Index\n',
        )

        months = collect_archive_months(self.archive_dir)

        self.assertEqual(len(months), 1)
        month = months[0]
        self.assertEqual(month.filename, '2026-10')
        self.assertEqual(month.month_label, '2026年10月')
        self.assertEqual(month.first_date, '2026-10-05')
        self.assertEqual(month.last_date, '2026-10-26')
        self.assertEqual(month.entry_count, 2)
        # 日期按新→旧排列
        self.assertEqual([d.date for d in month.diffs],
                         ['2026-10-26', '2026-10-05'])

    def test_legacy_split_files_merge_into_one_month(self):
        """旧格式的同月多文件（2025-03-03.md、2025-03-31.md）合并为一个页面"""
        body = (
            "## 2025-03-03\n\n#### 新上榜电影\n\n"
            "|   Rank  |     Name     |   Score  |\n"
            " | ------- | ------------ | -------- |\n"
            "| 250 | [甲](https://movie.douban.com/subject/1) | 9.0 |\n"
        )
        make_archive_file(self.archive_dir, '2025-03-03.md', [], body)
        make_archive_file(self.archive_dir, '2025-03-31.md', [], body)

        months = collect_archive_months(self.archive_dir)

        self.assertEqual(len(months), 1)
        month = months[0]
        self.assertEqual(month.filename, '2025-03')
        # 同日期在两个文件里只保留一份
        self.assertEqual(len(month.diffs), 1)
        self.assertEqual(month.diffs[0].date, '2025-03-03')

    def test_sorted_newest_first(self):
        make_archive_file(self.archive_dir, '2026-10.md',
                          ['<!-- Total Entries: 1 -->'], MONTH_BODY_2026_10)
        body = (
            "## 2026-11-20\n\n#### 新上榜电影\n\n"
            "|   Rank  |     Name     |   Score  |\n"
            " | ------- | ------------ | -------- |\n"
            "| 4 | [丙](https://movie.douban.com/subject/3) | 9.1 |\n"
        )
        make_archive_file(self.archive_dir, '2026-11.md', [], body)

        months = collect_archive_months(self.archive_dir)

        self.assertEqual([m.filename for m in months], ['2026-11', '2026-10'])


if __name__ == '__main__':
    unittest.main()
