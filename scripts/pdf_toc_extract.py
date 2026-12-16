#!/usr/bin/env python3
"""从 PDF 中尽量提取课本目录，优先使用书签，其次尝试识别文字目录页。"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


TOC_PATTERNS = [
    re.compile(r"^\s*(第[一二三四五六七八九十零〇百\d]+[章节篇]\s*.+?)\s*[.·。．…\s]{2,}\s*(\d{1,4})\s*$"),
    re.compile(r"^\s*((?:\d+\.)+\d*\s+.+?)\s*[.·。．…\s]{2,}\s*(\d{1,4})\s*$"),
    re.compile(r"^\s*(\d+(?:\.\d+)*\s+.+?)\s+(\d{1,4})\s*$"),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="从 PDF 课本中提取目录。")
    parser.add_argument("--pdf", required=True, help="课本 PDF 路径。")
    parser.add_argument("--max-pages", type=int, default=25, help="无书签时扫描前多少页，默认 25 页。")
    return parser.parse_args()


def load_pdf_reader(pdf_path: Path) -> Any:
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        from PyPDF2 import PdfReader  # type: ignore

    return PdfReader(str(pdf_path))


def title_from_outline_item(item: Any) -> str:
    title = getattr(item, "title", None)
    if title:
        return str(title).strip()
    return str(item).strip()


def extract_outline(reader: Any) -> list[dict[str, Any]]:
    outline = getattr(reader, "outline", None)
    if outline is None:
        outline = getattr(reader, "outlines", None)
    if not outline:
        return []

    items: list[dict[str, Any]] = []

    def walk(nodes: Any, level: int) -> None:
        if not isinstance(nodes, list):
            nodes = [nodes]
        for node in nodes:
            if isinstance(node, list):
                walk(node, level + 1)
                continue
            title = title_from_outline_item(node)
            if not title:
                continue
            try:
                page = reader.get_destination_page_number(node) + 1
            except Exception:
                page = None
            items.append({"level": level, "title": title, "page": page, "source": "pdf_outline"})

    walk(outline, 1)
    return items


def guess_level(title: str) -> int:
    text = title.strip()
    if text.startswith("第") and any(mark in text[:8] for mark in ["章", "篇"]):
        return 1
    match = re.match(r"^(\d+(?:\.\d+)*)", text)
    if match:
        return match.group(1).count(".") + 1
    return 2


def extract_text_toc(pdf_path: Path, max_pages: int) -> tuple[list[dict[str, Any]], list[str]]:
    notes: list[str] = []
    try:
        import pdfplumber  # type: ignore
    except ImportError:
        return [], ["当前 Python 环境缺少 pdfplumber，无法尝试文字目录识别。"]

    items: list[dict[str, Any]] = []
    scanned_pages = 0
    with pdfplumber.open(str(pdf_path)) as pdf:
        selected_pages = pdf.pages[:max_pages]
        for index, page in enumerate(selected_pages, start=1):
            text = page.extract_text() or ""
            if not text.strip():
                scanned_pages += 1
            for raw_line in text.splitlines():
                line = " ".join(raw_line.strip().split())
                if not line:
                    continue
                for pattern in TOC_PATTERNS:
                    match = pattern.match(line)
                    if not match:
                        continue
                    title, page_text = match.groups()
                    items.append(
                        {
                            "level": guess_level(title),
                            "title": title.strip(),
                            "page": int(page_text),
                            "toc_page": index,
                            "source": "text_toc",
                        }
                    )
                    break

    if not items and selected_pages and scanned_pages == len(selected_pages):
        notes.append("前几页没有可提取文字，PDF 可能是扫描版或缺少文本层，需要 OCR 或人工提供目录。")
    elif not items:
        notes.append("未从前几页识别出稳定的文字目录，可能需要人工提供目录或增加扫描页数。")
    return items, notes


def main() -> int:
    args = parse_args()
    pdf_path = Path(args.pdf).expanduser().resolve()
    notes: list[str] = []

    try:
        reader = load_pdf_reader(pdf_path)
        items = extract_outline(reader)
    except Exception as exc:
        items = []
        notes.append(f"读取 PDF 书签失败：{exc}")

    method = "pdf_outline" if items else "none"
    if not items:
        text_items, text_notes = extract_text_toc(pdf_path, args.max_pages)
        items = text_items
        notes.extend(text_notes)
        if items:
            method = "text_toc"

    print(
        json.dumps(
            {
                "source": str(pdf_path),
                "method": method,
                "count": len(items),
                "items": items,
                "notes": notes,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
