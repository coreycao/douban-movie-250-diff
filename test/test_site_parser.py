import os
import tempfile
import unittest

from sitegen.markdown_parser import parse_archive_meta, parse_markdown_diffs
from src.readme_renderer import render_diff_section
from src.diff_processor import MovieChanges


NEW_FORMAT_MD = """# Douban-Movie-250-Diff

*Updated on 2026-11-23*

## 2026-11-23

### 📊 今日统计

- **总变更数**: 3 部电影
- **排名变化**: 1 部
- **评分变化**: 1 部
- **新上榜**: 1 部
- **退出榜单**: 1 部


#### 新上榜电影 🆕

|   Rank  |     Name     |   Score  |
| ------- | ------------ | -------- |
| 4 | [新片](https://movie.douban.com/subject/1001) | 9.1 |

#### 退出榜单电影 ❌

|   Rank  |     Name     |   Score  |
| ------- | ------------ | -------- |
| 250 | [旧片](https://movie.douban.com/subject/1002) | 8.2 |

#### 排名及分数变化

|     Name    |   Rank   |   Score  |
| ---------- | -------- | -------- |
| [甲](https://movie.douban.com/subject/1003) | ↑ 150→149 (+1) | ↑ 8.8→8.9 (+0.1) |
| [乙](https://movie.douban.com/subject/1004) | ↓ 20→21 (-1) | 8.5 |
| [丙](https://movie.douban.com/subject/1005) | — | ↓ 8.9→8.7 (-0.2) |
"""

LEGACY_FORMAT_MD = """# Douban-Movie-250-Diff

*Updated on 2025-03-03*

## 2025-03-03

#### 新上榜电影

|   Rank  |     Name     |   Score  |
| ------- | ------------ | -------- |
| 250 | [机器人之梦](https://movie.douban.com/subject/35426925) | 9.0 |

#### 排名及分数变化

|     Name    |   Rank   |   Score  |
| ---------- | -------- | -------- |
| [天堂电影院](https://movie.douban.com/subject/1291828) | 58 ➡️ 59 | 9.2 |
"""


def write_temp(content: str) -> str:
    tmp = tempfile.NamedTemporaryFile(
        mode='w', suffix='.md', encoding='utf-8', delete=False)
    try:
        tmp.write(content)
    finally:
        tmp.close()
    return tmp.name


class TestParseMarkdownDiffs(unittest.TestCase):
    """markdown 解析器（只服务历史数据）"""

    def setUp(self):
        self.md_path = write_temp(NEW_FORMAT_MD)
        self.addCleanup(os.unlink, self.md_path)

    def test_sections_and_stats(self):
        diffs = parse_markdown_diffs(self.md_path)

        self.assertEqual(len(diffs), 1)
        diff = diffs[0]
        self.assertEqual(diff.date, '2026-11-23')
        self.assertEqual(diff.total_changes, 3)
        self.assertEqual(diff.rank_changes, 1)
        self.assertEqual(diff.score_changes, 1)
        self.assertEqual(diff.new_count, 1)
        self.assertEqual(diff.removed_count, 1)

    def test_table_layouts(self):
        """新上榜/退出表（链接在中间列）与变化表（链接在第一列）都要正确分列"""
        diff = parse_markdown_diffs(self.md_path)[0]

        entry = diff.new_entries[0]
        self.assertEqual(entry.name, '新片')
        self.assertEqual(entry.movie_id, '1001')
        self.assertEqual(entry.rank_new, '4')
        self.assertEqual(entry.score_new, '9.1')
        self.assertEqual(entry.rank_old, '')

        removed = diff.removed_entries[0]
        self.assertEqual(removed.name, '旧片')
        self.assertEqual(removed.rank_new, '250')

        by_id = {e.movie_id: e for e in diff.changes}
        self.assertEqual(len(by_id), 3)

        # 排名+评分同时变化
        e = by_id['1003']
        self.assertEqual((e.rank_old, e.rank_new, e.rank_delta), ('150', '149', 1))
        self.assertEqual((e.score_old, e.score_new, e.score_delta), ('8.8', '8.9', '+0.1'))

        # 仅排名变化：评分为纯数字
        e = by_id['1004']
        self.assertEqual((e.rank_old, e.rank_new, e.rank_delta), ('20', '21', -1))
        self.assertEqual((e.score_old, e.score_new, e.score_delta), ('', '8.5', ''))

        # 仅评分变化：排名折叠为空
        e = by_id['1005']
        self.assertEqual((e.rank_old, e.rank_new, e.rank_delta), ('', '', None))
        self.assertEqual((e.score_old, e.score_new, e.score_delta), ('8.9', '8.7', '-0.2'))

    def test_legacy_arrow_format(self):
        """旧格式（58 ➡️ 59、无统计段）仍可解析"""
        path = write_temp(LEGACY_FORMAT_MD)
        try:
            diffs = parse_markdown_diffs(path)
        finally:
            os.unlink(path)

        self.assertEqual(len(diffs), 1)
        diff = diffs[0]
        # 旧格式没有统计段，数字保持 0（渲染层用条目数兜底）
        self.assertEqual(diff.total_changes, 0)
        self.assertEqual(len(diff.new_entries), 1)

        e = diff.changes[0]
        self.assertEqual((e.rank_old, e.rank_new, e.rank_delta), ('58', '59', -1))
        self.assertEqual((e.score_old, e.score_new, e.score_delta), ('', '9.2', ''))

    def test_rows_without_link_are_skipped(self):
        """没有豆瓣链接的表格行（表头分隔等）不产生条目"""
        content = NEW_FORMAT_MD + "\n| 123 | 无链接 | 9.0 |\n"
        path = write_temp(content)
        try:
            diff = parse_markdown_diffs(path)[0]
        finally:
            os.unlink(path)

        self.assertEqual(len(diff.new_entries), 1)  # 没有增加
        self.assertEqual(len(diff.changes), 3)

    def test_name_not_html_escaped(self):
        """解析器不做 HTML 转义——转义属于渲染层"""
        changes = MovieChanges(
            added=[{
                'rank': '1', 'name': 'A & B <学>',
                'link': 'https://movie.douban.com/subject/1001', 'score': '9.0'
            }],
            removed=[],
            changed=[],
        )
        markdown = render_diff_section('2026-11-23', changes)
        path = write_temp(markdown)
        try:
            diff = parse_markdown_diffs(path)[0]
        finally:
            os.unlink(path)

        self.assertEqual(diff.new_entries[0].name, 'A & B <学>')

    def test_multiple_days(self):
        markdown = (
            "## 2026-11-23\n\n### 📊 今日统计\n\n- **总变更数**: 1 部电影\n\n"
            "#### 新上榜电影 🆕\n\n|   Rank  |     Name     |   Score  |\n"
            " | ------- | ------------ | -------- |\n"
            "| 4 | [甲](https://movie.douban.com/subject/1) | 9.1 |\n\n"
            "## 2026-11-16\n\n### 📊 今日统计\n\n- **总变更数**: 2 部电影\n\n"
            "#### 新上榜电影 🆕\n\n|   Rank  |     Name     |   Score  |\n"
            " | ------- | ------------ | -------- |\n"
            "| 5 | [乙](https://movie.douban.com/subject/2) | 9.0 |\n"
        )
        path = write_temp(markdown)
        try:
            diffs = parse_markdown_diffs(path)
        finally:
            os.unlink(path)

        self.assertEqual([d.date for d in diffs], ['2026-11-23', '2026-11-16'])
        self.assertEqual(diffs[0].new_entries[0].name, '甲')
        self.assertEqual(diffs[1].new_entries[0].name, '乙')


class TestParseArchiveMeta(unittest.TestCase):
    """归档文件头部的 HTML 注释元数据"""

    def test_meta_extraction(self):
        content = (
            "<!-- Archive: 2026-10 -->\n"
            "<!-- Date Range: 2026-10-05 ~ 2026-10-26 -->\n"
            "<!-- Archived: 2026-11-01 -->\n"
            "<!-- Total Entries: 5 -->\n"
            "\n"
            "## 2026-10-26\n"
        )
        path = write_temp(content)
        try:
            meta = parse_archive_meta(path)
        finally:
            os.unlink(path)

        self.assertEqual(meta['Archive'], '2026-10')
        self.assertEqual(meta['Date Range'], '2026-10-05 ~ 2026-10-26')
        self.assertEqual(meta['Total Entries'], '5')

    def test_no_meta(self):
        path = write_temp("## 2026-10-26\n")
        try:
            meta = parse_archive_meta(path)
        finally:
            os.unlink(path)
        self.assertEqual(meta, {})


if __name__ == '__main__':
    unittest.main()
