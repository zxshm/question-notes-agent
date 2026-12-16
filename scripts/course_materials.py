"""从本轮用户提供的本地材料按课程归档独立文件并建立复习目录。"""
from __future__ import annotations

import argparse
from contextlib import closing
from itertools import chain, islice
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from urllib.parse import quote, unquote, urlsplit

GROUPS = ("课件", "习题", "试卷", "教材", "笔记", "待确认")
SUFFIXES = set("ppt pptx odp pdf doc docx xls xlsx md txt tex epub jpg jpeg png webp heic bmp tif tiff".split())
FILE_FIELDS = ("attachments", "attachment", "file", "file_refs", "local_files", "filePathsList", "files", "file_paths", "filePaths", "input_files", "images", "local_images")
FIELDS = FILE_FIELDS + ("parts", "content", "input", "message", "prompt", "user_input")
PATH_KEYS = ("path", "file_path", "filePath", "local_path", "localPath", "uri", "url", "source_path")
END = r"\.(?:" + "|".join(sorted(SUFFIXES)) + r")(?![\w\d]|\.[a-z])"
# 仅识别显式本地路径、引用和独立文件名。不把自然语言当作目录通配符。
PATH = re.compile(r"(?i)(?:file:///|(?<![\w:/\\])(?:[a-z]:[\\/]|/|\./|~/)|@(?=[^ \r\n]))"
                  r"[^\r\n<>\"|?*，；]{1,700}?" + END.replace(r"[\w\d]", "[a-z0-9_]"))
NAME = re.compile(r"(?i)(?:^|[\s'\"“‘<（(，、,;；：])([^ \r\n\\/:\"<>?*|，、,；]{1,250}?" + END + ")")
SKIP = re.compile(r"(?:不要|不用|别|不必|无需|不)(?:自动)?(?:收集|归档|收录|记录|保存|复制|整理|入库)")
DIRECTORY = "课程资料"
PAGE = "资料清单.md"
DB = ".question-notes-materials.sqlite3"


def attachment_paths(data):
    """只保留用户文件定位，不传递附件内容、模型回复或会话记录。"""
    def walk(obj, plain, depth):
        if depth > 5:
            return
        if isinstance(obj, str):
            if plain and 0 < len(obj) < 2048:
                yield obj
        elif isinstance(obj, list):
            for item in obj[:128]:
                yield from walk(item, plain, depth + 1)
        elif isinstance(obj, dict):
            if obj.get("role") in ("assistant", "system", "tool") or obj.get("ignored") or obj.get("synthetic"):
                return
            for key in PATH_KEYS:
                if isinstance(obj.get(key), str) and len(obj[key]) < 2048:
                    yield obj[key]
            for key in ("source", "file", "content", "parts", "attachments", "files", "image_url"):
                if key in obj:
                    yield from walk(obj[key], key in ("file", "files", "attachments"), depth + 1)
    for field in FIELDS:
        yield from walk(data.get(field), field in FILE_FIELDS, 0)


def references(text):
    text = text[:64000]
    for item in re.finditer(r"\]\(\s*<?([^>\n]+?)>?\s*\)|[\"“'‘\x60]([^\n\"”'’\x60]{1,750})[\"”'’\x60]", text):
        yield (item[1] or item[2]).strip()
    for item in PATH.finditer(text):
        yield item[0].removeprefix("@")
    for item in NAME.finditer(text):
        yield item[1].removeprefix("@")
    for line in text.splitlines():
        yield line.strip().removeprefix("@")
    # 相对目录亦可粘贴在中文句子中，冒号或空格分隔。
    for item in re.finditer(r"(?:^|[\s，：、])([^\\/\s:<>，、]+(?:[\\/][^\\/\s:<>，、]+)+)", text):
        yield item[1]


def resolve_local(value, cwd, root):
    value = value.strip()
    if not value or len(value) > 1500 or any(ord(c) < 32 for c in value):
        return None
    if value.lower().startswith("file:"):
        url = urlsplit(value)
        if url.netloc not in ("", "localhost"):
            return None
        value = url.path
    elif "://" in value or value.lower().startswith(("data:", "http:", "https:")):
        return None
    value = unquote(value)
    if re.match(r"^/[a-zA-Z]:[\\/]", value):
        value = value[1:]
    if value.startswith(("//", "\\\\", "\\/","/\\")) or any(ord(c) < 32 for c in value):
        return None
    p = Path(value).expanduser()
    if p.suffix.lower()[1:] not in SUFFIXES or p.name.startswith(("~$", ".")):
        return None
    if p.drive and not p.is_absolute():
        return None
    if any(s.startswith(".") and s != ".." for s in p.parts) or ":" in value[2:]:
        return None
    for original in ([p] if p.is_absolute() else [cwd / p, root / p]):
        if not original.is_file():
            continue
        actual = original.resolve(strict=True)
        if actual.suffix.lower()[1:] not in SUFFIXES or any(s.startswith(".") for s in actual.parts):
            continue
        if original.is_symlink() and not actual.is_relative_to(root):
            continue
        if actual == root / DIRECTORY / PAGE or actual.name.lower() in ("agents.md", "claude.md", "skill.md"):
            continue
        return actual
    return None


def classify(path, hint=""):
    def match(s):
        if re.search(r"试卷|考卷|真题|模拟卷|试题|历年卷|期[中末](?:考试|卷)|[AB]卷|exam|past[ _-]?paper", s, re.I):
            return "试卷"
        if re.search(r"习题|练习|作业|题库|例题|课后题|课后答案|exercise|homework|quiz|problem", s, re.I):
            return "习题"
        if re.search(r"教材|教科书|课本|textbook", s, re.I):
            return "教材"
        if re.search(r"课件|讲义|幻灯片|slides?|lecture|ppt", s, re.I):
            return "课件"
        if re.search(r"笔记|提纲|错题本|知识点|复习重点|考试范围|课堂提示|notes?", s, re.I):
            return "笔记"
    return (match(path.stem) or ("课件" if path.suffix.lower() in (".ppt", ".pptx", ".odp") else None)
            or match(path.parent.name) or match(hint) or "待确认")


def location(root, path):
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)


def get_path(root, ref):
    return root / ref


def catalog_dir(root):
    dest = root / DIRECTORY
    if (dest.is_symlink() or dest.resolve() != dest or (dest / DB).is_symlink() or (dest / PAGE).is_symlink()
            or any((dest / name).is_symlink() for name in (DB + "-wal", DB + "-shm", DB + "-journal"))):
        raise ValueError("资料目录或清单有链接重定向")
    return dest


def rows(root):
    db = catalog_dir(root) / DB
    if not db.is_file():
        return []
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='materials'").fetchone():
            return []
        return con.execute("SELECT ref,kind FROM materials ORDER BY kind,ref").fetchall()


def archive_folder(root, kind):
    if kind not in GROUPS:
        raise ValueError("资料分类无效")
    folder = catalog_dir(root) / kind
    if folder.is_symlink() or folder.resolve() != folder:
        raise ValueError("分类目录不能重定向到其他位置")
    return folder


def managed(root, ref, kind):
    p = root / ref
    return (p.parent == archive_folder(root, kind) and p.name not in ("", ".", "..")
            and not p.is_symlink() and p.resolve() == p)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def save_file(folder, source, name):
    """先写同卷临时文件再独占发布。源文件不移动，目标不与源文件共用数据。"""
    folder.mkdir(exist_ok=True)
    tmp = None
    try:
        with source.open("rb") as src, tempfile.NamedTemporaryFile(dir=folder, delete=False) as dst:
            tmp = Path(dst.name)
            before = os.fstat(src.fileno())
            h = hashlib.sha256()
            for data in iter(lambda: src.read(1024 * 1024), b""):
                h.update(data)
                dst.write(data)
            dst.flush()
            os.fsync(dst.fileno())
            after = os.fstat(src.fileno())
            if (before.st_size != dst.tell() or before.st_size != after.st_size
                    or before.st_mtime_ns != after.st_mtime_ns):
                raise OSError("保存过程中源文件发生变化")
        for n in range(1, 10001):
            target = folder / (name if n == 1 else f"{Path(name).stem} ({n}){Path(name).suffix}")
            try:
                if os.name == "nt":
                    os.rename(tmp, target)
                else:
                    # 发布独立写入的临时文件，绝不把原件做成硬链接。
                    os.link(tmp, target)
                return target, h.hexdigest()
            except FileExistsError:
                continue
        raise FileExistsError("重名资料过多")
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def archive_one(con, root, source, forced, hint, retired):
    src_ref = location(root, source)
    key = hashlib.sha256(os.path.normcase(src_ref).encode()).hexdigest()
    old = con.execute(
        "SELECT m.ref,m.kind,s.origin,s.sha,s.owned FROM materials m JOIN saved s ON m.ref=s.ref "
        "WHERE s.origin=? OR m.ref=? ORDER BY m.ref=? DESC", (key, src_ref, src_ref)).fetchall()
    guess = classify(source, hint)
    value = digest(source) if old else None
    previous = None
    for ref, category, origin, sha, owned in old:
        if not managed(root, ref, category):
            raise ValueError("归档路径异常")
        saved = root / ref
        same = saved == source
        if not same and (sha != value or not saved.is_file() or digest(saved) != value):
            continue
        group = forced or (guess if category == "待确认" else category)
        if group == category:
            if same and sha != value:
                con.execute("UPDATE saved SET sha=? WHERE ref=?", (value, ref))
            return False
        previous = (ref, category, origin, sha, owned)
        break
    else:
        group = forced or guess

    folder = archive_folder(root, group)
    if source.parent == folder:
        # 用户已经放到正确目录的文件不再复制，后续不主动删除。
        target, checksum, owned_new = source, value or digest(source), 0
    else:
        target, checksum = save_file(folder, source, source.name)
        owned_new = 1
    if previous:
        ref, category, key, sha, owned = previous
        if owned and checksum == sha:
            retired.append((root / ref, sha))
        con.execute("DELETE FROM materials WHERE ref=?", (ref,))
        con.execute("DELETE FROM saved WHERE ref=?", (ref,))
    ref = location(root, target)
    con.execute("INSERT OR REPLACE INTO materials VALUES (?,?)", (ref, group))
    con.execute("INSERT OR REPLACE INTO saved VALUES (?,?,?,?)", (ref, key, checksum, owned_new))
    return True


def markdown(root, items):
    lines = ["# 课程资料清单", "", "文件按类别保存在本课程的「课程资料」目录中。点击文件名打开课程内的文件。", ""]
    for kind in GROUPS:
        group = [(root / ref, saved) for ref, k, saved in items if k == kind]
        if not group:
            continue
        lines += [f"## {kind}（{len(group)}）", ""]
        for path, saved in sorted(group, key=lambda item: item[0].name.casefold()):
            name = re.sub(r"([\\\[\]<>*_\x60])", r"\\\1", path.name)
            if not saved:
                lines.append(f"- {name}（旧版记录，尚未归档，请补收或重新提供）")
            elif managed(root, location(root, path), kind) and path.is_file():
                href = quote(path.relative_to(root / DIRECTORY).as_posix(), safe="/")
                lines.append(f"- [{name}]({href})")
            else:
                lines.append(f"- {name}（课程文件缺失，请重新提供）")
        lines.append("")
    return "\n".join(lines).encode("utf-8")


def update(root, files, *, refresh=False, kind=None, hint="", migrate=False):
    """课程内串行更新，只显式迁移旧版外部路径。每个文件独立归档。"""
    if not files and not refresh and not migrate:
        return
    dest = catalog_dir(root)
    dest.mkdir(exist_ok=True)
    page = dest / PAGE
    retired, errors = [], []
    with closing(sqlite3.connect(dest / DB, timeout=4)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("CREATE TABLE IF NOT EXISTS materials(ref TEXT PRIMARY KEY,kind TEXT NOT NULL)")
        con.execute("CREATE TABLE IF NOT EXISTS saved(ref TEXT PRIMARY KEY,origin TEXT,sha TEXT,owned INTEGER)")
        con.execute("CREATE TABLE IF NOT EXISTS page(hash TEXT)")
        previous = con.execute("SELECT hash FROM page").fetchone()
        writable = not page.exists() or (previous and hashlib.sha256(page.read_bytes()).hexdigest() == previous[0])
        legacy = dict(con.execute("SELECT ref,kind FROM materials WHERE ref NOT IN (SELECT ref FROM saved)"))
        work = {p: kind or legacy.get(location(root, p)) for p in files}
        legacy_keys = {path: [location(root, path)] for path in work}
        if migrate:
            for ref, category in legacy.items():
                path = resolve_local(ref, root, root)
                if path:
                    work.setdefault(path, category)
                    legacy_keys.setdefault(path, []).append(ref)
        changed = False
        for source, forced in sorted(work.items()):
            try:
                changed |= archive_one(con, root, source, forced, hint if len(work) == 1 else "", retired)
                for ref in legacy_keys[source]:
                    if ref in legacy:
                        con.execute("DELETE FROM materials WHERE ref=? AND ref NOT IN (SELECT ref FROM saved)", (ref,))
                        changed = True
            except (OSError, ValueError, RuntimeError) as exc:
                errors.append(type(exc).__name__)
        if writable and (changed or refresh or migrate):
            items = con.execute("SELECT m.ref,kind,s.ref IS NOT NULL FROM materials m LEFT JOIN saved s ON s.ref=m.ref")
            data = markdown(root, items.fetchall())
            with tempfile.NamedTemporaryFile(dir=dest, delete=False) as fp:
                tmp = Path(fp.name)
                fp.write(data)
            try:
                os.replace(tmp, page)
            finally:
                tmp.unlink(missing_ok=True)
            con.execute("DELETE FROM page")
            con.execute("INSERT INTO page VALUES (?)", (hashlib.sha256(data).hexdigest(),))
    # 仅更正插件自己保存且仍与新文件逐字节相同的旧分类副本。
    for old, sha in retired:
        if old.is_file() and not old.is_symlink() and old.resolve() == old and digest(old) == sha:
            old.unlink()
    if errors:
        raise OSError("部分材料未能归档：" + ", ".join(errors))
    if not writable:
        raise ValueError("保留了手写清单，归档文件请到分类目录查看")


def collect(payload, root, cwd, prompt):
    if SKIP.search(prompt):
        return
    files = set()
    # 路径中出现的“习题”等字眼不应影响同批其他材料的判定。
    for value in islice(chain(attachment_paths(payload), references(prompt)), 256):
        try:
            path = resolve_local(value, cwd, root)
            if path:
                files.add(path)
        except (OSError, ValueError, RuntimeError):
            continue
    update(root, files, hint=prompt[:350] if len(prompt) <= 350 else "")


def main():
    parser = argparse.ArgumentParser(description="收录本次指定的课程文件、手动纠正类别或检查归档状态。")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--kind", choices=GROUPS)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--migrate", action="store_true", help="将旧版清单仍可读取的来源保存到分类目录")
    parser.add_argument("--add", nargs="+", default=[])
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if not (root / ".question-notes.json").is_file():
        parser.error("请用 --root 指定已有 .question-notes.json 的课程根目录")
    if args.kind and not args.add:
        parser.error("--kind 需要配合 --add 使用")
    paths = [resolve_local(v, root, root) for v in args.add]
    if None in paths:
        parser.error("指定的材料不可用，请核对文件路径与格式")
    update(root, set(paths), refresh=args.refresh, kind=args.kind, migrate=args.migrate)
    print(json.dumps([dict(path=r, kind=k, available=managed(root, r, k) and get_path(root, r).is_file())
                      for r, k in rows(root)], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
