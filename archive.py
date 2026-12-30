import datetime
import os
import re

from src.common import PATHS, log, write_text_atomic
from src.readme_renderer import DATE_HEADING_RE, extract_date_headings, render_header


def parse_archive_dates(filepath: str) -> tuple:
    """
    从归档文件中提取所有日期，返回第一个和最后一个日期

    Args:
        filepath: 归档文件路径

    Returns:
        (first_date, last_date) 或 (None, None) 如果没有找到日期
    """
    try:
        with open(filepath, encoding='utf-8') as f:
            content = f.read()

        dates = extract_date_headings(content)

        if dates:
            return dates[0], dates[-1]
        return None, None
    except Exception as e:
        log(f"Error parsing dates from {filepath}: {e}")
        return None, None


def count_entries_and_movies(filepath: str) -> tuple:
    """
    统计归档文件中的条目数和有变化的电影数

    Args:
        filepath: 归档文件路径

    Returns:
        (entries_count, unique_movies_count)
    """
    try:
        with open(filepath, encoding='utf-8') as f:
            content = f.read()

        entries = len(extract_date_headings(content))

        # 统计唯一电影数：按 subject id 而非链接文本——
        # 两部不同电影同名会并成一条，同一部电影改名会数成两条
        # 链接尾斜杠可有可无：spider 存的是无尾斜杠链接，旧归档里有带尾斜杠的
        subject_ids = re.findall(r'\[([^\]]+)\]\(https://movie\.douban\.com/subject/(\d+)/?\)', content)
        unique_movies = len({subject_id for _, subject_id in subject_ids})

        return entries, unique_movies
    except Exception as e:
        log(f"Error counting entries from {filepath}: {e}")
        return 0, 0


def generate_index_entry(filename: str, is_new_format: bool = False) -> dict:
    """
    为单个归档文件生成索引条目信息

    Args:
        filename: 归档文件名（如 2025-08.md 或 2025-08-30.md）
        is_new_format: 是否为新格式文件

    Returns:
        包含索引信息的字典
    """
    filepath = os.path.join(PATHS['archive_dir'], filename)
    parsed_dates = [d for d in parse_archive_dates(filepath) if d]
    entries, movies = count_entries_and_movies(filepath)

    # README/归档中日期按新→旧排列，区间统一改为时间正序（早 ~ 晚）
    first_date = min(parsed_dates) if parsed_dates else None
    last_date = max(parsed_dates) if parsed_dates else None

    entry = {
        'filename': filename,
        'first_date': first_date,
        'last_date': last_date,
        'entries': entries,
        'movies': movies
    }

    # 从文件名提取月份或日期
    if is_new_format:
        # 新格式: YYYY-MM.md
        month_match = re.match(r'(\d{4}-\d{2})\.md', filename)
        entry['month'] = month_match.group(1) if month_match else None
    else:
        # 旧格式: YYYY-MM-DD.md
        date_match = re.match(r'(\d{4}-\d{2}-\d{2})\.md', filename)
        entry['archived_date'] = date_match.group(1) if date_match else None

    return entry


def update_index():
    """更新归档索引文件"""
    archive_dir = PATHS['archive_dir']
    index_path = os.path.join(archive_dir, 'INDEX.md')

    # 获取所有归档文件
    try:
        files = sorted([f for f in os.listdir(archive_dir) if f.endswith('.md') and f != 'INDEX.md'], reverse=True)
    except FileNotFoundError:
        os.makedirs(archive_dir, exist_ok=True)
        files = []

    # 分类文件
    new_format_files = []
    old_format_files = []

    for filename in files:
        if re.match(r'\d{4}-\d{2}\.md', filename):
            new_format_files.append(filename)
        else:
            old_format_files.append(filename)

    # 生成索引内容
    content = "# Archive Index\n\n"
    content += "Historical changes archived by month.\n\n"

    # 新格式索引
    if new_format_files:
        content += "## Monthly Archives\n\n"
        content += "| Month | Date Range | File | Entries | Movies Changed |\n"
        content += "|-------|------------|------|---------|----------------|\n"

        for filename in sorted(new_format_files, reverse=True):
            entry = generate_index_entry(filename, is_new_format=True)
            date_range = f"{entry['first_date']} ~ {entry['last_date']}" if entry['first_date'] and entry['last_date'] else "N/A"
            content += f"| {entry['month']} | {date_range} | {entry['filename']} | {entry['entries']} | {entry['movies']} |\n"

    # 旧格式索引
    if old_format_files:
        content += "\n## Legacy Archives (Old Format)\n\n"
        content += "| Archived Date | Date Range | File | Entries |\n"
        content += "|---------------|------------|------|---------|\n"

        for filename in sorted(old_format_files, reverse=True):
            entry = generate_index_entry(filename, is_new_format=False)
            date_range = f"{entry['first_date']} ~ {entry['last_date']}" if entry['first_date'] and entry['last_date'] else "N/A"
            content += f"| {entry['archived_date']} | {date_range} | {entry['filename']} | {entry['entries']} |\n"

    # 写入索引文件
    write_text_atomic(index_path, content)

    log("Index updated successfully")


def split_date_sections(content: str) -> list[list[str]]:
    """把 markdown 文本按日期标题切成章节列表；首个标题之前的内容（README 头部/旧元信息）忽略"""
    sections: list[list[str]] = []
    current: list[str] | None = None
    for line in content.splitlines(keepends=True):
        if DATE_HEADING_RE.match(line):
            if current:
                sections.append(current)
            current = [line]
        elif current is not None:
            current.append(line)
    if current:
        sections.append(current)
    return sections


def section_date(section: list[str]) -> str:
    """章节的日期标题（YYYY-MM-DD），章节首行必为日期标题"""
    return DATE_HEADING_RE.match(section[0]).group(1)


def read_archive_sections(filepath: str) -> list[list[str]]:
    """读取已有归档文件中的章节；文件不存在视为空。其他读错误直接抛出，避免覆盖丢历史"""
    try:
        with open(filepath, encoding='utf-8') as f:
            return split_date_sections(f.read())
    except FileNotFoundError:
        return []


def merge_sections(existing: list[list[str]], incoming: list[list[str]]) -> list[list[str]]:
    """按日期标题合并章节：已有归档中的日期保留旧副本，同一来源内先出现者优先，输出按日期新→旧"""
    by_date: dict[str, list[str]] = {}
    for section in existing:
        by_date.setdefault(section_date(section), section)
    for section in incoming:
        by_date.setdefault(section_date(section), section)
    return [by_date[date_str] for date_str in sorted(by_date, reverse=True)]


def render_archive_file(month_key: str, sections: list[list[str]], archived_date: datetime.date) -> str:
    """组装单个月份归档文件：按文件内实际内容重算元信息块 + 章节正文"""
    dates = [section_date(section) for section in sections]
    lines = [
        f"<!-- Archive: {month_key} -->\n",
        # README/归档中日期按新→旧排列，Date Range 统一为时间正序（早 ~ 晚），
        # INDEX.md 与 sitegen 都按 "起点 ~ 终点" 顺序解析展示
        f"<!-- Date Range: {min(dates)} ~ {max(dates)} -->\n",
        f"<!-- Archived: {archived_date.isoformat()} -->\n",
        f"<!-- Total Entries: {len(sections)} -->\n",
        "\n",
    ]
    for section in sections:
        normalized = list(section)
        if not normalized[-1].endswith('\n'):
            normalized[-1] += '\n'
        lines.extend(normalized)
    return "".join(lines)


def archive_data():
    """归档数据 - 按各章节自身的月份归档，并与已有月份文件合并"""
    today = datetime.date.today()

    # 读取当前 README
    try:
        with open(PATHS['readme_filename'], encoding='utf-8') as f_readme:
            readme_content = f_readme.read()
    except FileNotFoundError:
        log("README file not found")
        return

    readme_sections = split_date_sections(readme_content)
    if not readme_sections:
        log("No date entries found in README")
        return

    # 按章节自身的月份分组：月度 cron 延迟到新月初次运行时，上月条目仍归档到上月文件，
    # 不会被整体归入本月
    groups: dict[str, list[list[str]]] = {}
    for section in readme_sections:
        groups.setdefault(section_date(section)[:7], []).append(section)

    os.makedirs(PATHS['archive_dir'], exist_ok=True)
    for month_key, incoming in groups.items():
        archive_filename = os.path.join(PATHS['archive_dir'], f"{month_key}.md")
        merged = merge_sections(read_archive_sections(archive_filename), incoming)
        write_text_atomic(archive_filename, render_archive_file(month_key, merged, today))
        log(f"Archived to {month_key}.md ({len(merged)} entries)")

    # 更新索引
    update_index()

    # 重置 README
    write_text_atomic(PATHS['readme_filename'], render_header(today))

    log("README reset complete")


if __name__ == "__main__":
    log("archive data start")
    archive_data()
