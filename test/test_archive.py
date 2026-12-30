import datetime
import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from archive import archive_data, count_entries_and_movies, generate_index_entry, parse_archive_dates


def make_section(date_str: str, movie_id: int, name: str = "Movie") -> str:
    """生成一个最小可解析的单日章节文本（含一行可被 subject 正则匹配的电影链接）"""
    return (
        f"## {date_str}\n\n"
        "### 📊 今日统计\n\n"
        "- **总变更数**: 1 部电影\n"
        "\n"
        f"| {name} | [link](https://movie.douban.com/subject/{movie_id}) | 8.8 |\n"
        "\n"
    )


def patch_today(fake_today: datetime.date):
    """固定 archive_data 里的 today，便于断言 Archived 元信息"""
    mock_dt = MagicMock()
    mock_dt.date.today.return_value = fake_today
    return patch('archive.datetime', mock_dt)


class TestParseArchiveDates(unittest.TestCase):
    """测试日期解析函数"""

    def test_parse_new_format(self):
        """测试解析新格式归档文件"""
        # 创建临时文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("<!-- Archive: 2025-08 -->\n")
            f.write("<!-- Date Range: 2025-08-01 ~ 2025-08-30 -->\n")
            f.write("\n")
            f.write("## 2025-08-30\n\n")
            f.write("Content here\n")
            f.write("\n")
            f.write("## 2025-08-15\n\n")
            f.write("More content\n")
            f.write("\n")
            f.write("## 2025-08-01\n\n")
            f.write("First entry\n")
            temp_path = f.name

        try:
            first, last = parse_archive_dates(temp_path)
            self.assertEqual(first, "2025-08-30")
            self.assertEqual(last, "2025-08-01")
        finally:
            os.unlink(temp_path)

    def test_parse_old_format(self):
        """测试解析旧格式归档文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("# Douban-Movie-250-Diff\n\n")
            f.write("A diff log of the Douban top250 movies.\n\n")
            f.write("*Updated on 2025-03-03*\n\n")
            f.write("## 2025-03-03\n\n")
            f.write("Content\n")
            f.write("\n")
            f.write("## 2025-02-24\n\n")
            f.write("More content\n")
            temp_path = f.name

        try:
            first, last = parse_archive_dates(temp_path)
            self.assertEqual(first, "2025-03-03")
            self.assertEqual(last, "2025-02-24")
        finally:
            os.unlink(temp_path)

    def test_parse_empty_file(self):
        """测试解析空文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            temp_path = f.name

        try:
            first, last = parse_archive_dates(temp_path)
            self.assertIsNone(first)
            self.assertIsNone(last)
        finally:
            os.unlink(temp_path)

    def test_parse_no_dates(self):
        """测试解析没有日期的文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("# Some content\n")
            f.write("But no dates\n")
            temp_path = f.name

        try:
            first, last = parse_archive_dates(temp_path)
            self.assertIsNone(first)
            self.assertIsNone(last)
        finally:
            os.unlink(temp_path)


class TestCountEntriesAndMovies(unittest.TestCase):
    """测试条目和电影计数函数"""

    def test_count_new_format(self):
        """测试统计新格式文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("<!-- Archive: 2025-08 -->\n")
            f.write("## 2025-08-30\n\n")
            f.write("| [Movie A](https://movie.douban.com/subject/1/) | data |\n")
            f.write("| [Movie B](https://movie.douban.com/subject/2/) | data |\n")
            f.write("\n")
            f.write("## 2025-08-15\n\n")
            f.write("| [Movie A](https://movie.douban.com/subject/1/) | data |\n")
            f.write("| [Movie C](https://movie.douban.com/subject/3/) | data |\n")
            temp_path = f.name

        try:
            entries, movies = count_entries_and_movies(temp_path)
            self.assertEqual(entries, 2)
            self.assertEqual(movies, 3)  # Movie A, Movie B, Movie C
        finally:
            os.unlink(temp_path)

    def test_count_old_format(self):
        """测试统计旧格式文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("# Douban-Movie-250-Diff\n\n")
            f.write("## 2025-03-03\n\n")
            f.write("| [Movie A](https://movie.douban.com/subject/1/) | data |\n")
            f.write("## 2025-02-24\n\n")
            f.write("| [Movie B](https://movie.douban.com/subject/2/) | data |\n")
            temp_path = f.name

        try:
            entries, movies = count_entries_and_movies(temp_path)
            self.assertEqual(entries, 2)
            self.assertEqual(movies, 2)
        finally:
            os.unlink(temp_path)

    def test_count_movies_without_trailing_slash(self):
        """无尾斜杠的豆瓣链接也必须计数（spider 存储的就是这种格式）"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("## 2026-06-01\n\n")
            f.write("| [Movie A](https://movie.douban.com/subject/1) | data |\n")
            f.write("| [Movie B](https://movie.douban.com/subject/2) | data |\n")
            f.write("\n")
            f.write("## 2026-06-02\n\n")
            f.write("| [Movie A](https://movie.douban.com/subject/1) | data |\n")
            temp_path = f.name

        try:
            entries, movies = count_entries_and_movies(temp_path)
            self.assertEqual(entries, 2)
            self.assertEqual(movies, 2)  # Movie A, Movie B
        finally:
            os.unlink(temp_path)

    def test_count_movies_mixed_link_styles(self):
        """带/不带尾斜杠的同一电影应去重为一条"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("## 2026-06-01\n\n")
            f.write("| [Movie A](https://movie.douban.com/subject/1/) | data |\n")
            f.write("## 2026-06-02\n\n")
            f.write("| [Movie A](https://movie.douban.com/subject/1) | data |\n")
            temp_path = f.name

        try:
            _, movies = count_entries_and_movies(temp_path)
            self.assertEqual(movies, 1)
        finally:
            os.unlink(temp_path)

    def test_same_name_different_id_counts_two(self):
        """同名不同 subject id 的两部电影应计为 2 部"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("## 2026-06-01\n\n")
            f.write("| [Movie](https://movie.douban.com/subject/1) | data |\n")
            f.write("## 2026-06-02\n\n")
            f.write("| [Movie](https://movie.douban.com/subject/2) | data |\n")
            temp_path = f.name

        try:
            _, movies = count_entries_and_movies(temp_path)
            self.assertEqual(movies, 2)
        finally:
            os.unlink(temp_path)

    def test_same_id_different_name_counts_one(self):
        """同一 subject id 改名前后应计为 1 部"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("## 2026-06-01\n\n")
            f.write("| [Old Name](https://movie.douban.com/subject/1) | data |\n")
            f.write("## 2026-06-02\n\n")
            f.write("| [New Name](https://movie.douban.com/subject/1) | data |\n")
            temp_path = f.name

        try:
            _, movies = count_entries_and_movies(temp_path)
            self.assertEqual(movies, 1)
        finally:
            os.unlink(temp_path)

    def test_count_empty_file(self):
        """测试统计空文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            temp_path = f.name

        try:
            entries, movies = count_entries_and_movies(temp_path)
            self.assertEqual(entries, 0)
            self.assertEqual(movies, 0)
        finally:
            os.unlink(temp_path)


class TestGenerateIndexEntry(unittest.TestCase):
    """测试索引条目生成函数"""

    def setUp(self):
        """创建临时目录和测试文件"""
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        """清理临时目录"""
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_generate_new_format_entry(self):
        """测试生成新格式索引条目"""
        # 创建新格式文件
        filepath = os.path.join(self.test_dir, "2025-08.md")
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write("<!-- Archive: 2025-08 -->\n")
            f.write("## 2025-08-30\n\n")
            f.write("| [Movie A](https://movie.douban.com/subject/1/) | data |\n")
            f.write("## 2025-08-01\n\n")
            f.write("| [Movie B](https://movie.douban.com/subject/2/) | data |\n")

        with patch('archive.PATHS', {'archive_dir': self.test_dir}):
            entry = generate_index_entry("2025-08.md", is_new_format=True)

            self.assertEqual(entry['filename'], "2025-08.md")
            self.assertEqual(entry['month'], "2025-08")
            # Date Range 统一为时间正序（早 ~ 晚），供 INDEX 与 site 正确展示
            self.assertEqual(entry['first_date'], "2025-08-01")
            self.assertEqual(entry['last_date'], "2025-08-30")
            self.assertEqual(entry['entries'], 2)
            self.assertEqual(entry['movies'], 2)

    def test_generate_old_format_entry(self):
        """测试生成旧格式索引条目"""
        filepath = os.path.join(self.test_dir, "2025-03-03.md")
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write("# Douban-Movie-250-Diff\n\n")
            f.write("## 2025-03-03\n\n")
            f.write("| [Movie A](https://movie.douban.com/subject/1/) | data |\n")

        with patch('archive.PATHS', {'archive_dir': self.test_dir}):
            entry = generate_index_entry("2025-03-03.md", is_new_format=False)

            self.assertEqual(entry['filename'], "2025-03-03.md")
            self.assertEqual(entry['archived_date'], "2025-03-03")
            self.assertEqual(entry['first_date'], "2025-03-03")
            self.assertEqual(entry['entries'], 1)
            self.assertEqual(entry['movies'], 1)


class TestArchiveData(unittest.TestCase):
    """测试归档主流程"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.paths = {
            'readme_filename': os.path.join(self.test_dir, 'README.md'),
            'archive_dir': os.path.join(self.test_dir, 'archive')
        }
        self.archive_dir = self.paths['archive_dir']

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _write_readme(self, *sections: str):
        with open(self.paths['readme_filename'], 'w', encoding='utf-8') as f:
            f.write("# Douban-Movie-250-Diff\n\n")
            f.write("A diff log of the Douban top250 movies.\n\n")
            f.write("*Updated on 2026-01-01*\n\n")
            f.writelines(sections)

    def _read_file(self, filepath: str) -> str:
        with open(filepath, encoding='utf-8') as f:
            return f.read()

    def test_readme_spanning_two_months_splits_without_data_loss(self):
        """README 跨两个月时拆成两个归档文件，元信息各自重算且零丢失"""
        self._write_readme(
            make_section("2026-12-01", 101, "December Movie"),
            make_section("2026-11-30", 102, "November Movie B"),
            make_section("2026-11-29", 103, "November Movie A"),
        )

        with patch('archive.PATHS', self.paths), patch_today(datetime.date(2026, 12, 2)):
            archive_data()

        nov = self._read_file(os.path.join(self.archive_dir, '2026-11.md'))
        dec = self._read_file(os.path.join(self.archive_dir, '2026-12.md'))

        # 十一月文件只含十一月的章节，元信息按文件内实际日期重算
        self.assertIn("<!-- Archive: 2026-11 -->", nov)
        self.assertIn("<!-- Date Range: 2026-11-29 ~ 2026-11-30 -->", nov)
        self.assertIn("<!-- Archived: 2026-12-02 -->", nov)
        self.assertIn("<!-- Total Entries: 2 -->", nov)
        self.assertIn("## 2026-11-29", nov)
        self.assertIn("## 2026-11-30", nov)
        self.assertNotIn("2026-12-01", nov)

        self.assertIn("<!-- Archive: 2026-12 -->", dec)
        self.assertIn("<!-- Date Range: 2026-12-01 ~ 2026-12-01 -->", dec)
        self.assertIn("<!-- Total Entries: 1 -->", dec)
        self.assertIn("## 2026-12-01", dec)
        self.assertNotIn("2026-11", dec)

        # 零丢失：三个日期标题在两个归档文件中共恰好出现一次
        combined = nov + dec
        for date_str in ("2026-11-29", "2026-11-30", "2026-12-01"):
            self.assertEqual(combined.count(f"## {date_str}"), 1)

        # README 已重置，不再含任何日期章节
        readme = self._read_file(self.paths['readme_filename'])
        self.assertNotIn("## ", readme)
        self.assertNotIn("December Movie", readme)

        # 索引按月份收录，Movies Changed 按 subject id 计数
        index = self._read_file(os.path.join(self.archive_dir, 'INDEX.md'))
        self.assertIn("| 2026-11 | 2026-11-29 ~ 2026-11-30 | 2026-11.md | 2 | 2 |", index)
        self.assertIn("| 2026-12 | 2026-12-01 ~ 2026-12-01 | 2026-12.md | 1 | 1 |", index)

    def test_merge_into_existing_month_file_keeps_existing_copy(self):
        """并入已有月份文件时按日期去重：保留归档中已有副本，新日期追加，章节按新→旧排序"""
        os.makedirs(self.archive_dir, exist_ok=True)
        with open(os.path.join(self.archive_dir, '2026-11.md'), 'w', encoding='utf-8') as f:
            f.write("<!-- Archive: 2026-11 -->\n")
            f.write("<!-- Date Range: 2026-11-15 ~ 2026-11-30 -->\n")
            f.write("<!-- Archived: 2026-12-01 -->\n")
            f.write("<!-- Total Entries: 2 -->\n")
            f.write("\n")
            f.write(make_section("2026-11-30", 201, "Existing Latest"))
            f.write(make_section("2026-11-15", 202, "Existing Mid"))

        self._write_readme(
            make_section("2026-11-30", 999, "Incoming Latest"),
            make_section("2026-11-20", 203, "Incoming New"),
        )

        with patch('archive.PATHS', self.paths), patch_today(datetime.date(2026, 12, 1)):
            archive_data()

        merged = self._read_file(os.path.join(self.archive_dir, '2026-11.md'))

        # 同一日期去重：保留归档中已有副本，丢弃 README 中的副本
        self.assertEqual(merged.count("## 2026-11-30"), 1)
        self.assertIn("Existing Latest", merged)
        self.assertNotIn("Incoming Latest", merged)
        # 新日期并入
        self.assertIn("## 2026-11-20", merged)
        self.assertIn("Incoming New", merged)
        # 章节按日期新→旧排列
        self.assertLess(merged.index("## 2026-11-30"), merged.index("## 2026-11-20"))
        self.assertLess(merged.index("## 2026-11-20"), merged.index("## 2026-11-15"))
        # 元信息按合并后的内容重算
        self.assertIn("<!-- Archive: 2026-11 -->", merged)
        self.assertIn("<!-- Date Range: 2026-11-15 ~ 2026-11-30 -->", merged)
        self.assertIn("<!-- Archived: 2026-12-01 -->", merged)
        self.assertIn("<!-- Total Entries: 3 -->", merged)
        # README 仍被重置
        self.assertNotIn("## ", self._read_file(self.paths['readme_filename']))

    def test_delayed_run_files_previous_month_correctly(self):
        """月度 cron 延迟到新月初次运行：上月条目归档到上月文件，本月条目归档到本月文件"""
        self._write_readme(
            make_section("2026-01-05", 301, "Jan Fifth"),
            make_section("2026-01-01", 302, "Jan First"),
            make_section("2025-12-31", 303, "Dec ThirtyFirst"),
            make_section("2025-12-30", 304, "Dec Thirtieth"),
        )

        with patch('archive.PATHS', self.paths), patch_today(datetime.date(2026, 1, 5)):
            archive_data()

        dec = self._read_file(os.path.join(self.archive_dir, '2025-12.md'))
        jan = self._read_file(os.path.join(self.archive_dir, '2026-01.md'))

        # 十二月条目不再被整体归入一月
        self.assertIn("<!-- Archive: 2025-12 -->", dec)
        self.assertIn("<!-- Date Range: 2025-12-30 ~ 2025-12-31 -->", dec)
        self.assertIn("<!-- Total Entries: 2 -->", dec)
        self.assertIn("## 2025-12-31", dec)
        self.assertIn("## 2025-12-30", dec)
        # 不含任何一月章节（Archived 元信息里合法地有今天的日期，故只查章节标题与正文）
        self.assertNotIn("## 2026-01", dec)
        self.assertNotIn("Jan ", dec)

        self.assertIn("<!-- Archive: 2026-01 -->", jan)
        self.assertIn("<!-- Date Range: 2026-01-01 ~ 2026-01-05 -->", jan)
        self.assertIn("<!-- Total Entries: 2 -->", jan)
        self.assertIn("## 2026-01-05", jan)
        self.assertIn("## 2026-01-01", jan)
        self.assertNotIn("2025-12", jan)

    def test_readme_without_dates_is_left_untouched(self):
        """README 没有日期章节时不归档也不重置"""
        original = "# Douban-Movie-250-Diff\n\nNothing here yet.\n"
        with open(self.paths['readme_filename'], 'w', encoding='utf-8') as f:
            f.write(original)

        with patch('archive.PATHS', self.paths):
            archive_data()

        self.assertEqual(self._read_file(self.paths['readme_filename']), original)
        self.assertFalse(os.path.exists(self.archive_dir))

    def test_writes_leave_no_atomic_tmp_files(self):
        """三次写入都走原子替换，不应残留 .tmp 临时文件"""
        self._write_readme(make_section("2026-11-30", 401))

        with patch('archive.PATHS', self.paths), patch_today(datetime.date(2026, 12, 1)):
            archive_data()

        leftovers = []
        for _root, _, files in os.walk(self.test_dir):
            leftovers.extend(name for name in files if name.endswith('.tmp'))
        self.assertEqual(leftovers, [])

    def test_archive_data_resets_readme_without_empty_date_heading(self):
        """归档后 README 不应预留空日期标题"""
        with open(self.paths['readme_filename'], 'w', encoding='utf-8') as f:
            f.write("# Douban-Movie-250-Diff\n\n")
            f.write("A diff log of the Douban top250 movies.\n\n")
            f.write("*Updated on 2026-05-31*\n\n")
            f.write("## 2026-05-31\n\n")
            f.write("| [Movie A](https://movie.douban.com/subject/1/) | data |\n")

        with patch('archive.PATHS', self.paths):
            archive_data()

        with open(self.paths['readme_filename'], encoding='utf-8') as f:
            readme_content = f.read()

        self.assertIn("[GitHub Pages](https://coreycao.github.io/douban-movie-250-diff/)", readme_content)
        self.assertNotIn("## ", readme_content)


if __name__ == '__main__':
    unittest.main()
