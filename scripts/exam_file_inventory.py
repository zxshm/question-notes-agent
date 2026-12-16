#!/usr/bin/env python3
"""盘点目录中可能属于试题、课本、讲义或复习材料的文件。"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path


SUPPORTED_EXTENSIONS = {
    ".pdf": "PDF",
    ".docx": "Word",
    ".doc": "Word",
    ".pptx": "PowerPoint",
    ".ppt": "PowerPoint",
    ".md": "Markdown",
    ".txt": "Text",
    ".png": "Image",
    ".jpg": "Image",
    ".jpeg": "Image",
    ".webp": "Image", ".heic": "Image", ".tif": "Image", ".tiff": "Image", ".bmp": "Image",
    ".xlsx": "Excel", ".xls": "Excel", ".epub": "EPUB", ".tex": "TeX", ".odp": "Presentation",
}

EXAM_KEYWORDS = [
    "试题",
    "试卷",
    "习题",
    "练习",
    "作业",
    "考试",
    "真题",
    "模拟",
    "题",
    "卷",
    "exam",
    "quiz",
    "exercise",
    "problem",
]

TEXTBOOK_KEYWORDS = [
    "课本",
    "教材",
    "教科书",
    "导论",
    "教程",
    "概论",
    "原理",
    "目录",
    "textbook",
    "book",
]

LECTURE_KEYWORDS = [
    "课件",
    "讲义",
    "速成",
    "公式",
    "总汇",
    "chapter",
    "lecture",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="盘点目录中的学习材料候选文件。")
    parser.add_argument("--root", default=".", help="要扫描的目录，默认当前目录。")
    parser.add_argument("--recursive", action="store_true", help="递归扫描子目录。")
    parser.add_argument("--collected", action="store_true", help="只盘点本课程归档的文件")
    return parser.parse_args()


def keyword_score(path: Path) -> int:
    text = str(path).lower()
    return sum(1 for keyword in EXAM_KEYWORDS if keyword.lower() in text)


def count_keywords(path: Path, keywords: list[str]) -> int:
    text = str(path).lower()
    return sum(1 for keyword in keywords if keyword.lower() in text)


def candidate_role(path: Path) -> str:
    exam_score = count_keywords(path, EXAM_KEYWORDS)
    textbook_score = count_keywords(path, TEXTBOOK_KEYWORDS)
    lecture_score = count_keywords(path, LECTURE_KEYWORDS)

    if exam_score > 0 and exam_score >= textbook_score and exam_score >= lecture_score:
        return "试题"
    if textbook_score > 0 and textbook_score >= lecture_score:
        return "课本"
    if lecture_score > 0:
        return "讲义/课件"
    if path.suffix.lower() in {".ppt", ".pptx"}:
        return "讲义/课件"
    return "待判断"


def file_record(path: Path, root: Path) -> dict[str, object]:
    stat = path.stat()
    modified = datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")
    return {
        "relative_path": str(path.relative_to(root)) if path.is_relative_to(root) else None,
        "absolute_path": str(path),
        "extension": path.suffix.lower(),
        "kind": SUPPORTED_EXTENSIONS[path.suffix.lower()],
        "candidate_role": candidate_role(path),
        "size_bytes": stat.st_size,
        "modified": modified,
        "hint_score": keyword_score(path),
    }


def main() -> int:
    args = parse_args()
    root = Path(args.root).expanduser().resolve()
    pattern = "**/*" if args.recursive else "*"
    files = []

    missing = []
    categories = {}
    if args.collected:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from course_materials import rows, managed
        categories = {root / ref: kind for ref, kind in rows(root)}
    for path in (categories if args.collected else root.glob(pattern)):
        if path == root / "课程资料" / "资料清单.md":
            continue
        if args.collected and (not managed(root, path, categories[path]) or not path.is_file()):
            missing.append(str(path))
            continue
        if not path.is_file():
            continue
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        rec = file_record(path, root)
        if args.collected:
            rec["category"] = categories[path]
            rec["candidate_role"] = {"课件":"讲义/课件","教材":"课本","试卷":"试题",
                                     "习题":"习题","笔记":"笔记"}.get(categories[path], "待判断")
        files.append(rec)

    files.sort(key=lambda item: (-int(item["hint_score"]), str(item["relative_path"])))
    print(
        json.dumps(
            {
                "root": str(root),
                "recursive": bool(args.recursive),
                **({"missing": missing} if args.collected else {}),
                "count": len(files),
                "files": files,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
