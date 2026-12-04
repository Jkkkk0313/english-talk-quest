"""把根目录的题库与网页样式同步到 docs/，供 GitHub Pages 静态版使用。

单项数据源仍是根目录的 scenes.json 和 web/static/style.css，
改完这两处跑一次本脚本，docs/ 里的副本就会更新，避免两份内容走样。

用法：
    python tools/sync_docs.py
"""

from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent.parent
TARGETS = [
    (ROOT / "scenes.json", ROOT / "docs" / "scenes.json"),
    (ROOT / "web" / "static" / "style.css", ROOT / "docs" / "style.css"),
]


def main():
    for src, dst in TARGETS:
        if not src.exists():
            raise SystemExit(f"源文件不存在：{src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        print(f"已同步 {src.relative_to(ROOT)} -> {dst.relative_to(ROOT)}")


if __name__ == "__main__":
    main()