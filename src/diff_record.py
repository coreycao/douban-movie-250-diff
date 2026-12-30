"""结构化 diff 记录（diffs/YYYY-MM-DD.json）的 schema 与写入。

这是流水线（src/diff_processor）与站点生成器（sitegen）之间的数据契约：

- 站点生成器以 JSON 记录为权威来源，markdown（README/归档）只是给人看的渲染输出；
- 同一日期同时存在 JSON 与 markdown 时以 JSON 为准（sitegen.build.apply_json_overlay），
  markdown 解析器仅服务于此切换之前的历史数据；
- test_round_trip.py 保证「JSON 路径」与「markdown 渲染→再解析路径」产出等价数据，
  两条链路不会悄悄漂移。

记录 schema：
    {
      "date": "YYYY-MM-DD",
      "added":   [movie, ...],
      "removed": [movie, ...],
      "changed": [{"old": movie, "new": movie}, ...]
    }
movie 字段见 MOVIE_FIELDS（pic 无任何消费方，不落盘）。
"""

import json
import os
from typing import Any, Dict

from src.common import write_text_atomic


MOVIE_FIELDS = ('id', 'name', 'link', 'rank', 'score')


def movie_record(movie: Dict[str, Any]) -> Dict[str, Any]:
    """提取 diff 记录所需的电影字段（多余字段如 pic 不落盘）。"""
    return {field: movie[field] for field in MOVIE_FIELDS}


def build_diff_record(day: str, changes: Any) -> Dict[str, Any]:
    """把 MovieChanges 转成可 JSON 序列化的 diff 记录。"""
    return {
        'date': day,
        'added': [movie_record(movie) for movie in changes.added],
        'removed': [movie_record(movie) for movie in changes.removed],
        'changed': [
            {'old': movie_record(old), 'new': movie_record(new)}
            for old, new in changes.changed
        ],
    }


def save_diff_record(diffs_dir: str, day: str, changes: Any) -> None:
    """把单日变更原子写入 diffs/<day>.json。同日重跑覆盖，与 README 的同日替换语义一致。"""
    record = build_diff_record(day, changes)
    os.makedirs(diffs_dir, exist_ok=True)
    write_text_atomic(
        os.path.join(diffs_dir, f"{day}.json"),
        json.dumps(record, ensure_ascii=False, indent=2),
    )
