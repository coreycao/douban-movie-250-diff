"""站点数据模型。

DailyDiff 是两种数据源（diffs/*.json 与 markdown 解析）统一的中间表示，
render.py 只认这个模型，不关心数据来自哪里。
"""

from dataclasses import dataclass, field


@dataclass
class ChangeEntry:
    """单个条目（新上榜 / 退出 / 变化）。"""
    name: str
    link: str
    movie_id: str
    rank_old: str = ""
    rank_new: str = ""
    rank_delta: int | None = None
    score_old: str = ""
    score_new: str = ""
    score_delta: str = ""


@dataclass
class DailyDiff:
    """单日变更记录。"""
    date: str = ""
    total_changes: int = 0
    rank_changes: int = 0
    score_changes: int = 0
    new_count: int = 0
    removed_count: int = 0
    new_entries: list = field(default_factory=list)       # list[ChangeEntry]
    removed_entries: list = field(default_factory=list)   # list[ChangeEntry]
    changes: list = field(default_factory=list)          # list[ChangeEntry]


@dataclass
class ArchiveMonth:
    """归档月份页面。"""
    filename: str = ""        # e.g. "2026-05"（页面文件名，不含扩展名）
    month_label: str = ""     # e.g. "2026年5月"
    first_date: str = ""
    last_date: str = ""
    entry_count: int = 0
    diffs: list = field(default_factory=list)  # list[DailyDiff]
