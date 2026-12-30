"""静态站点生成器包：把 README / 归档 / diffs/*.json 渲染成 GitHub Pages 站点。

模块划分：
- models.py          数据模型（ChangeEntry / DailyDiff / ArchiveMonth）
- markdown_parser.py 把历史 markdown（README、旧归档）解析回结构化数据
- diff_store.py      读取结构化 diff 记录（diffs/*.json，权威数据源）
- render.py          纯 HTML 渲染（转义全部发生在这里）
- build.py           构建编排：合并数据源、写出 _site/
"""
