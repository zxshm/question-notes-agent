"""在课程目录定点查阅。候选索引只定位，原页和必要裁图独立核对。"""

import argparse
from heapq import nsmallest
import json
from pathlib import Path
import re
import sys
import unicodedata


BUDGET = 1800
HITS = 3
PAGES = 2
LONG_SIDE = 1240


def norm(value):
    return "".join(unicodedata.normalize("NFKC", str(value)).casefold().split())


def compact(text, limit, term=""):
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    match = re.search(re.escape(term), text, re.I) if term else None
    start = max(0, min(len(text) - limit, match.start() - limit // 3)) if match else 0
    return ("…" if start else "") + text[start:start + limit] + ("…" if start + limit < len(text) else "")


def local(root, name):
    file = (root / name).resolve()
    if not file.is_relative_to(root) or not file.is_file():
        raise ValueError("请指定课程内存在的文件：" + compact(str(name), 100))
    return file


def guide_rows(file):
    heading = ""
    with file.open(encoding="utf-8-sig") as lines:
        for n, line in enumerate(lines, 1):
            if line.startswith("#"):
                heading = compact(line.strip("# "), 40)
            if line.strip():
                yield n, heading, line


def guide_hits(file, term, span=None):
    if span:
        start, end = span
        if not 1 <= start <= end <= start + 11:
            raise ValueError("每次取连续 1～12 行，行号从 1 开始")
        rows = []
        for n, _, line in guide_rows(file):
            if n > end:
                break
            if n >= start:
                rows.append(f"{n} {compact(line, 200, term)}")
        return rows
    query = norm(term)
    def matches():
        for n, heading, line in guide_rows(file):
            body = norm(line)
            if query in body:
                score = (4 if line.startswith("#") else 0) + (2 if query in norm(heading) else 0)
                yield -score, n, f"{n} {heading} | {compact(line, 145, term)}"
    return [hit[2] for hit in nsmallest(HITS, matches())]


def index_hits(root, term, document):
    idx = root / ".question-notes-index" / "pages.jsonl"
    if not idx.is_file():
        return ["没有页索引，按课程文件名定位原页"]
    query = norm(term)
    def matches():
        with local(root, idx).open(encoding="utf-8-sig") as lines:
            for n, line in enumerate(lines):
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(item, dict):
                    continue
                name = str(item.get("relative_path") or item.get("path") or "").replace("\\", "/")
                if document and norm(document.replace("\\", "/")) not in norm(name):
                    continue
                body = str(item.get("text") or "")
                text = norm(body)
                count = text.count(query)
                if not count:
                    continue
                number = compact(str(item.get("page", "?")), 10)
                score = min(count, 8) + 3 * (query in text[:60])
                yield -score, n, f"{compact(name, 92)}::{number} {compact(body, 92, term)}"
    return [hit[2] for hit in nsmallest(HITS, matches())]


def extract(root, spec, term, out):
    import fitz
    parts = spec.split("::")
    if len(parts) not in (2, 3):
        raise ValueError("原页格式：文件.pdf::页码[::左,上,右,下]")
    path = local(root, parts[0])
    number = int(parts[1])
    if path.suffix.lower() != ".pdf":
        raise ValueError("原页核对仅接受 PDF")
    box = (0, 0, 1, 1) if len(parts) == 2 else tuple(map(float, parts[2].split(",")))
    if len(box) != 4 or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        raise ValueError("裁区应在 0～1 之间，且面积为正")
    with fitz.open(path) as pdf:
        if not 1 <= number <= len(pdf):
            raise ValueError(f"页码超界：共 {len(pdf)} 页")
        page = pdf[number - 1]
        r = page.rect
        rect = fitz.Rect(r.width * box[0], r.height * box[1], r.width * box[2], r.height * box[3])
        label = f"{compact(path.relative_to(root).as_posix(), 96)} PDF {number}"
        if out is None:
            clip = rect * page.derotation_matrix
            text = page.get_text("text", clip=clip)
            if not text.strip():
                return label + " 无文本，请看原图"
            # 扫描页有时只能提取到水印或页眉，不把少量文字当成完整证据。
            caution = ""
            if len(text.strip()) < 120 and any(
                    (fitz.Rect(im["bbox"]) & clip).get_area() > .6 * clip.get_area()
                    for im in page.get_image_info()):
                caution = "【图片为主，文字可能仅为页眉或水印，请核对裁图】"
            return label + " " + caution + compact(text, 440, term)
        target = Path(out).expanduser().resolve()
        if target.suffix.lower() != ".png" or target.is_relative_to(root):
            raise ValueError("请把核对图放在本次会话的可视化目录，扩展名为 .png")
        scale = min(4.0, (LONG_SIDE - 2) / max(rect.width, rect.height))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=rect, alpha=False)
        target.parent.mkdir(exist_ok=True, parents=True)
        with target.open("xb") as f:
            f.write(pix.tobytes("png"))
        return f"{label} → {target.as_posix()} ({pix.width}×{pix.height})"


def run(args):
    root = Path(args.root).expanduser().resolve(strict=True)
    term = args.find.strip()
    if len(args.page) > PAGES or (args.out and len(args.page) != 1):
        raise ValueError("每次最多核对两页文本；导出单图时只选一页")
    if args.lines and not args.guide:
        raise ValueError("--lines 需同时指定 --guide")
    if args.guide and not (args.lines or term):
        raise ValueError("指定导读文件时请给出关键词或行号")
    if not (args.page or args.guide or term):
        raise ValueError("请给出查询词、导读行号或原页")
    if len(term) > 80:
        raise ValueError("请用短关键词定位，勿粘贴整段提问")
    sections = []
    if args.guide:
        span = tuple(map(int, args.lines.split("-"))) if args.lines else None
        guide = local(root, args.guide)
        if guide.suffix.lower() not in (".md", ".txt", ".tex"):
            raise ValueError("导读文件仅支持 Markdown、文本或 TeX")
        rows = guide_hits(guide, term, span)
        sections.append("导读 " + compact(guide.name, 64) + "\n" + ("\n".join(rows) or "无命中"))
    if term and not args.no_index:
        matches = index_hits(root, term, args.document)
        sections.append("索引候选，需核原页\n" + ("\n".join(matches) or "无命中，按原文件核对"))
    if args.page:
        sections.append("原页\n" + "\n".join(extract(root, spec, term, args.out) for spec in args.page))
    if not sections:
        raise ValueError("已关闭索引，请指定导读或原页")
    # 给原页保留空间，任何一组长命中都不能挤掉其余来源。
    result = "\n".join(sections)
    if len(result) <= BUDGET:
        return result
    suffix = "…（节选）"
    # 超限时优先保留完整原页摘录，避免漏掉第二页或把裁图路径截断。
    page = sections.pop() if args.page else None
    remaining = BUDGET - (len(page) + 1 if page else 0)
    if sections and remaining > len(sections) * len(suffix):
        allowance = (remaining - len(sections) + 1) // len(sections)
        sections = [s if len(s) <= allowance else s[:allowance - len(suffix)] + suffix
                    for s in sections]
    else:
        sections = []
    if page:
        sections.append(page)
    return "\n".join(sections)[:BUDGET]


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default=".", help="课程目录")
    p.add_argument("--find", default="", help="具体知识点或题号")
    p.add_argument("--document", help="按文件名片段限定页索引")
    p.add_argument("--guide", help="课程复习入口或章节目录")
    p.add_argument("--lines", help="精准取行，例如 52-58")
    p.add_argument("--no-index", action="store_true", help="只查导读或原页")
    p.add_argument("--page", action="append", default=[], help="文件.pdf::页码[::左,上,右,下]")
    p.add_argument("--out", help="仅需要看图时，输出至新的会话 PNG")
    return p


if __name__ == "__main__":
    cli = parser()
    try:
        print(run(cli.parse_args()))
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        sys.exit("核对失败：" + compact(str(exc), 160))
