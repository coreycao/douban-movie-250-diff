"""静态站点生成器包：把 README / 归档 markdown 渲染成 GitHub Pages 站点。

模块划分：
- models.py          数据模型（ChangeEntry / DailyDiff / ArchiveMonth）
- markdown_parser.py 把 markdown（README、归档）解析回结构化数据
- render.py          纯 HTML 渲染（转义全部发生在这里）
- build.py           构建编排：解析数据源、写出 _site/
"""
