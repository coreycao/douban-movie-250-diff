"""
Generate a static GitHub Pages site for Douban Movie 250 Diff.

Thin entry point — the implementation lives in the sitegen/ package
(sitegen.build). Reads recently_movie_250.json, README.md, diffs/*.json
and archive/*.md to produce a Douban-styled website in _site/.
"""

from sitegen.build import generate


if __name__ == '__main__':
    generate()
