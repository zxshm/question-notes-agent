#!/usr/bin/env python3
"""为课程 PDF 和文本资料建立轻量本地索引。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable
import xml.etree.ElementTree as ET


SCHEMA_VERSION = 1
DEFAULT_INDEX_DIR = ".question-notes-index"
SUPPORTED_EXTENSIONS = {".pdf", ".md", ".txt", ".tex", ".pptx", ".ppt"}
TEXT_EXTENSIONS = {".md", ".txt", ".tex"}
DEFAULT_EXCLUDED_DIRS = {
    DEFAULT_INDEX_DIR,
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "tmp",
}
DEFAULT_EXCLUDED_FILES = {
    "疑问知识点草稿.md",
}
LOW_TEXT_COVERAGE_THRESHOLD = 0.2
_OCR_ENGINE_CACHE: dict[str, object] = {}


@dataclass(frozen=True)
class OcrOptions:
    enabled: bool = False
    engine: str = "auto"
    mode: str = "missing"
    dpi: int = 180
    max_ocr_pages: int | None = None
    min_text_chars: int = 20


def configure_output_encoding() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass


def print_json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def ocr_dependency_status() -> dict[str, object]:
    status: dict[str, object] = {
        "rapidocr": False,
        "rapidocr_onnxruntime": False,
        "pypdfium2": False,
        "available": False,
        "preferred_engine": None,
        "notes": [],
    }
    try:
        import rapidocr  # type: ignore

        status["rapidocr"] = True
        status["rapidocr_version"] = getattr(rapidocr, "__version__", "unknown")
    except Exception as exc:
        status["notes"].append(f"rapidocr 不可用：{type(exc).__name__}: {exc}")

    try:
        import rapidocr_onnxruntime  # type: ignore

        status["rapidocr_onnxruntime"] = True
        status["rapidocr_onnxruntime_version"] = getattr(rapidocr_onnxruntime, "__version__", "unknown")
    except Exception as exc:
        status["notes"].append(f"rapidocr_onnxruntime 不可用：{type(exc).__name__}: {exc}")

    try:
        import pypdfium2  # type: ignore

        status["pypdfium2"] = True
        status["pypdfium2_version"] = getattr(pypdfium2, "__version__", "unknown")
    except Exception as exc:
        status["notes"].append(f"pypdfium2 不可用：{type(exc).__name__}: {exc}")

    if status["pypdfium2"] and status["rapidocr"]:
        status["available"] = True
        status["preferred_engine"] = "rapidocr"
    elif status["pypdfium2"] and status["rapidocr_onnxruntime"]:
        status["available"] = True
        status["preferred_engine"] = "rapidocr_onnxruntime"
    return status


def get_ocr_engine(engine: str = "auto") -> tuple[str, object]:
    selected = engine
    if selected == "auto":
        deps = ocr_dependency_status()
        selected = str(deps.get("preferred_engine") or "")
    if not selected:
        raise RuntimeError("没有可用 OCR 引擎：需要安装 rapidocr 或 rapidocr_onnxruntime，并安装 pypdfium2 用于 PDF 渲染。")

    if selected in _OCR_ENGINE_CACHE:
        return selected, _OCR_ENGINE_CACHE[selected]

    if selected == "rapidocr":
        from rapidocr import LangDet, LangRec, ModelType, OCRVersion, RapidOCR  # type: ignore

        # 中文课程资料优先使用 PP-OCRv4 中文模型；PP-OCRv6 默认 multi 模型对中文效果较差。
        engine_obj = RapidOCR(
            params={
                "Det.ocr_version": OCRVersion.PPOCRV4,
                "Det.model_type": ModelType.MOBILE,
                "Det.lang_type": LangDet.CH,
                "Rec.ocr_version": OCRVersion.PPOCRV4,
                "Rec.model_type": ModelType.MOBILE,
                "Rec.lang_type": LangRec.CH,
                "Global.log_level": "warning",
            }
        )
    elif selected == "rapidocr_onnxruntime":
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        engine_obj = RapidOCR()
    else:
        raise RuntimeError(f"未知 OCR 引擎：{engine}")

    _OCR_ENGINE_CACHE[selected] = engine_obj
    return selected, engine_obj


def ocr_image_to_text(image_path: Path, options: OcrOptions) -> tuple[str, dict[str, object]]:
    engine_name, engine = get_ocr_engine(options.engine)
    raw_result = engine(str(image_path))

    texts: list[str] = []
    scores: list[float] = []
    if engine_name == "rapidocr":
        values = getattr(raw_result, "txts", None) or []
        raw_scores = getattr(raw_result, "scores", None) or []
        texts = [str(value) for value in values if str(value).strip()]
        scores = [float(value) for value in raw_scores if value is not None]
    else:
        result = raw_result[0] if isinstance(raw_result, tuple) else raw_result
        for item in result or []:
            if len(item) >= 3:
                texts.append(str(item[1]))
                try:
                    scores.append(float(item[2]))
                except Exception:
                    pass

    text = normalize_text(" ".join(texts))
    avg_score = round(sum(scores) / len(scores), 4) if scores else None
    return text, {
        "ocr_engine": engine_name,
        "ocr_line_count": len(texts),
        "ocr_avg_score": avg_score,
    }


def render_pdf_page_to_image(path: Path, page_index: int, dpi: int, output_dir: Path) -> Path:
    try:
        import pypdfium2 as pdfium  # type: ignore
    except Exception as exc:
        raise RuntimeError(f"缺少 pypdfium2，无法把 PDF 页渲染成 OCR 图片：{exc}") from exc

    pdf = pdfium.PdfDocument(str(path))
    try:
        page = pdf[page_index]
        bitmap = page.render(scale=dpi / 72)
        image = bitmap.to_pil()
        image_path = output_dir / f"page-{page_index + 1}.png"
        image.save(image_path)
        return image_path
    finally:
        try:
            pdf.close()
        except Exception:
            pass


def should_ocr_page(text: str, options: OcrOptions) -> bool:
    if not options.enabled:
        return False
    if options.mode == "always":
        return True
    if options.mode == "missing":
        return len(text.strip()) < options.min_text_chars
    if options.mode == "low-text":
        return len(text.strip()) < options.min_text_chars * 4
    return False


def now_text() -> str:
    return datetime.now().isoformat(timespec="seconds")


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def doc_id_for(path: Path) -> str:
    return hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:16]


def file_signature(path: Path) -> dict[str, object]:
    stat = path.stat()
    return {
        "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


def index_dir_for(root: Path, index_dir: str | None) -> Path:
    if index_dir:
        return Path(index_dir).expanduser().resolve()
    return root / DEFAULT_INDEX_DIR


def documents_path(index_dir: Path) -> Path:
    return index_dir / "documents.json"


def pages_path(index_dir: Path) -> Path:
    return index_dir / "pages.jsonl"


def read_documents(index_dir: Path) -> dict[str, object]:
    path = documents_path(index_dir)
    if not path.exists():
        return {
            "schema_version": SCHEMA_VERSION,
            "updated_at": None,
            "documents": {},
        }
    return json.loads(path.read_text(encoding="utf-8"))


def write_documents(index_dir: Path, data: dict[str, object]) -> None:
    index_dir.mkdir(parents=True, exist_ok=True)
    data["schema_version"] = SCHEMA_VERSION
    data["updated_at"] = now_text()
    documents_path(index_dir).write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def read_page_records(index_dir: Path) -> list[dict[str, object]]:
    path = pages_path(index_dir)
    if not path.exists():
        return []
    records: list[dict[str, object]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def write_page_records(index_dir: Path, records: Iterable[dict[str, object]]) -> None:
    index_dir.mkdir(parents=True, exist_ok=True)
    with pages_path(index_dir).open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def safe_relative(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def is_under_excluded_dir(path: Path, root: Path, excluded_dirs: set[str]) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return False
    return any(part in excluded_dirs for part in relative.parts[:-1])


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def iter_target_files(
    root: Path,
    files: list[str],
    recursive: bool,
    excluded_dirs: set[str],
    excluded_files: set[str],
) -> list[Path]:
    if files:
        targets = []
        for file in files:
            file_path = Path(file).expanduser()
            if not file_path.is_absolute():
                file_path = root / file_path
            targets.append(file_path.resolve())
    else:
        pattern = "**/*" if recursive else "*"
        targets = [
            path
            for path in root.glob(pattern)
            if path.is_file()
            and not is_under_excluded_dir(path, root, excluded_dirs)
            and path.name not in excluded_files
        ]
    return sorted(
        [
            path
            for path in targets
            if path.exists() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        ],
        key=lambda path: str(path),
    )


def extraction_summary(
    status: str,
    page_count: int,
    text_pages: int,
    empty_pages: int,
    error: str | None = None,
    limited_to_pages: int | None = None,
    **extra: object,
) -> dict[str, object]:
    coverage = (text_pages / page_count) if page_count else 0.0
    return {
        "status": status,
        "error": error,
        "page_count": page_count,
        "indexed_pages": text_pages,
        "text_pages": text_pages,
        "empty_pages": empty_pages,
        "text_coverage": round(coverage, 4),
        "needs_ocr": page_count > 0 and coverage < LOW_TEXT_COVERAGE_THRESHOLD,
        "limited_to_pages": limited_to_pages,
        **extra,
    }


def extract_pdf_pages(path: Path, max_pages: int | None, ocr_options: OcrOptions) -> tuple[list[dict[str, object]], dict[str, object]]:
    try:
        import pdfplumber  # type: ignore
    except ImportError:
        return [], extraction_summary(
            "failed",
            page_count=0,
            text_pages=0,
            empty_pages=0,
            error="当前 Python 环境缺少 pdfplumber，无法解析 PDF。",
            content_unit="page",
        )

    records: list[dict[str, object]] = []
    empty_pages = 0
    page_count = 0
    ocr_attempted_pages = 0
    ocr_text_pages = 0
    ocr_failed_pages = 0
    ocr_errors: list[str] = []
    rendered_pages = 0

    try:
        with tempfile.TemporaryDirectory(prefix="question-notes-ocr-") as tmp:
            image_dir = Path(tmp)
            with pdfplumber.open(str(path)) as pdf:
                pages = pdf.pages[:max_pages] if max_pages else pdf.pages
                page_count = len(pdf.pages)
                for index, page in enumerate(pages, start=1):
                    text = normalize_text(page.extract_text() or "")
                    source = "pdf_text"
                    extra: dict[str, object] = {}

                    if should_ocr_page(text, ocr_options) and (
                        ocr_options.max_ocr_pages is None or ocr_attempted_pages < ocr_options.max_ocr_pages
                    ):
                        ocr_attempted_pages += 1
                        try:
                            image_path = render_pdf_page_to_image(path, index - 1, ocr_options.dpi, image_dir)
                            rendered_pages += 1
                            ocr_text, ocr_meta = ocr_image_to_text(image_path, ocr_options)
                            if ocr_text:
                                text = ocr_text
                                source = "ocr"
                                ocr_text_pages += 1
                                extra.update(ocr_meta)
                        except Exception as exc:
                            ocr_failed_pages += 1
                            if len(ocr_errors) < 5:
                                ocr_errors.append(f"第 {index} 页：{type(exc).__name__}: {exc}")

                    if not text:
                        empty_pages += 1
                        continue
                    records.append(
                        {
                            "page": index,
                            "text": text,
                            "chars": len(text),
                            "extraction_method": source,
                            **extra,
                        }
                    )
    except Exception as exc:
        return [], extraction_summary(
            "failed",
            page_count=page_count,
            text_pages=0,
            empty_pages=empty_pages,
            error=str(exc),
            content_unit="page",
            ocr_enabled=ocr_options.enabled,
            ocr_attempted_pages=ocr_attempted_pages,
            ocr_text_pages=ocr_text_pages,
            ocr_failed_pages=ocr_failed_pages,
            ocr_errors=ocr_errors,
        )

    text_pages = len(records)
    return records, extraction_summary(
        "indexed",
        page_count=page_count,
        text_pages=text_pages,
        empty_pages=empty_pages,
        limited_to_pages=max_pages,
        content_unit="page",
        ocr_enabled=ocr_options.enabled,
        ocr_engine=ocr_options.engine,
        ocr_mode=ocr_options.mode,
        ocr_dpi=ocr_options.dpi,
        ocr_max_pages=ocr_options.max_ocr_pages,
        ocr_attempted_pages=ocr_attempted_pages,
        ocr_text_pages=ocr_text_pages,
        ocr_failed_pages=ocr_failed_pages,
        ocr_rendered_pages=rendered_pages,
        ocr_errors=ocr_errors,
    )


def pptx_slide_number(name: str) -> int:
    match = re.search(r"/slide(\d+)\.xml$", name)
    return int(match.group(1)) if match else 0


def pptx_xml_text(raw_xml: bytes) -> str:
    try:
        root = ET.fromstring(raw_xml)
    except ET.ParseError:
        return ""

    texts: list[str] = []
    for element in root.iter():
        if element.tag.endswith("}t") and element.text:
            texts.append(element.text)
    return normalize_text(" ".join(texts))


def first_sentence(text: str, limit: int = 80) -> str:
    compact = normalize_text(text)
    if not compact:
        return ""
    for separator in ["。", "？", "?", "！", "!", "\n"]:
        if separator in compact:
            compact = compact.split(separator, 1)[0]
            break
    return compact[:limit].strip()


def extract_pptx_slides(path: Path, max_pages: int | None) -> tuple[list[dict[str, object]], dict[str, object]]:
    records: list[dict[str, object]] = []
    empty_pages = 0

    try:
        with zipfile.ZipFile(path) as deck:
            slide_names = sorted(
                [
                    name
                    for name in deck.namelist()
                    if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
                ],
                key=pptx_slide_number,
            )
            page_count = len(slide_names)
            selected_names = slide_names[:max_pages] if max_pages else slide_names
            for name in selected_names:
                slide_no = pptx_slide_number(name)
                slide_text = pptx_xml_text(deck.read(name))

                notes_name = f"ppt/notesSlides/notesSlide{slide_no}.xml"
                notes_text = pptx_xml_text(deck.read(notes_name)) if notes_name in deck.namelist() else ""
                text = normalize_text(" ".join(part for part in [slide_text, notes_text] if part))
                if not text:
                    empty_pages += 1
                    continue
                records.append(
                    {
                        "page": slide_no,
                        "text": text,
                        "chars": len(text),
                        "title": first_sentence(slide_text) or first_sentence(notes_text),
                    }
                )
    except zipfile.BadZipFile as exc:
        return [], extraction_summary(
            "failed",
            page_count=0,
            text_pages=0,
            empty_pages=0,
            error=f"PPTX 文件结构读取失败：{exc}",
            content_unit="slide",
        )
    except Exception as exc:
        return [], extraction_summary(
            "failed",
            page_count=0,
            text_pages=0,
            empty_pages=empty_pages,
            error=str(exc),
            content_unit="slide",
        )

    return records, extraction_summary(
        "indexed",
        page_count=page_count,
        text_pages=len(records),
        empty_pages=empty_pages,
        limited_to_pages=max_pages,
        content_unit="slide",
    )


def extract_text_file(path: Path) -> tuple[list[dict[str, object]], dict[str, object]]:
    encodings = ["utf-8", "gb18030"]
    last_error = None
    for encoding in encodings:
        try:
            text = normalize_text(path.read_text(encoding=encoding))
            has_text = bool(text)
            return ([{"page": 1, "text": text, "chars": len(text)}] if has_text else []), {
                "status": "indexed",
                "error": None,
                "page_count": 1,
                "indexed_pages": 1 if has_text else 0,
                "text_pages": 1 if has_text else 0,
                "empty_pages": 0 if has_text else 1,
                "text_coverage": 1.0 if has_text else 0.0,
                "needs_ocr": False,
                "content_unit": "file",
                "limited_to_pages": None,
                "encoding": encoding,
            }
        except UnicodeDecodeError as exc:
            last_error = exc
    return [], {
        "status": "failed",
        "error": f"文本编码识别失败：{last_error}",
        "page_count": 0,
        "indexed_pages": 0,
        "text_pages": 0,
        "empty_pages": 0,
        "text_coverage": 0.0,
        "needs_ocr": False,
        "content_unit": "file",
        "limited_to_pages": None,
    }


def extract_unsupported_ppt(path: Path) -> tuple[list[dict[str, object]], dict[str, object]]:
    return [], extraction_summary(
        "unsupported",
        page_count=0,
        text_pages=0,
        empty_pages=0,
        error="旧版 .ppt 暂不支持直接解析，请先转成 .pptx 或 PDF 后重建索引。",
        content_unit="slide",
    )


def index_one_file(
    path: Path,
    root: Path,
    max_pages: int | None,
    ocr_options: OcrOptions,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    doc_id = doc_id_for(path)
    extension = path.suffix.lower()
    if extension == ".pdf":
        pages, extraction = extract_pdf_pages(path, max_pages, ocr_options)
        kind = "PDF"
    elif extension == ".pptx":
        pages, extraction = extract_pptx_slides(path, max_pages)
        kind = "PowerPoint"
    elif extension == ".ppt":
        pages, extraction = extract_unsupported_ppt(path)
        kind = "PowerPoint"
    else:
        pages, extraction = extract_text_file(path)
        kind = "Text"

    page_records = []
    for record in pages:
        page_records.append(
            {
                "doc_id": doc_id,
                "path": str(path),
                "relative_path": safe_relative(path, root),
                "page": record["page"],
                "content_unit": extraction.get("content_unit"),
                "title": record.get("title"),
                "extraction_method": record.get("extraction_method"),
                "ocr_engine": record.get("ocr_engine"),
                "ocr_avg_score": record.get("ocr_avg_score"),
                "ocr_line_count": record.get("ocr_line_count"),
                "text": record["text"],
                "chars": record["chars"],
            }
        )

    metadata = {
        "doc_id": doc_id,
        "path": str(path),
        "relative_path": safe_relative(path, root),
        "kind": kind,
        "extension": extension,
        "signature": file_signature(path),
        "indexed_at": now_text(),
        **extraction,
    }
    return metadata, page_records


def command_index(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    index_dir = index_dir_for(root, args.index_dir)
    ocr_options = OcrOptions(
        enabled=bool(args.ocr),
        engine=args.ocr_engine,
        mode=args.ocr_mode,
        dpi=args.ocr_dpi,
        max_ocr_pages=args.ocr_max_pages,
        min_text_chars=args.ocr_min_text_chars,
    )
    docs_data = read_documents(index_dir)
    documents = docs_data.setdefault("documents", {})
    assert isinstance(documents, dict)

    existing_pages = read_page_records(index_dir)
    excluded_dirs = set(DEFAULT_EXCLUDED_DIRS)
    excluded_dirs.update(args.exclude_dir or [])
    excluded_files = set(DEFAULT_EXCLUDED_FILES)
    if args.include_drafts:
        excluded_files.discard("疑问知识点草稿.md")
    excluded_files.update(args.exclude_file or [])
    targets = iter_target_files(root, args.file, args.recursive, excluded_dirs, excluded_files)

    updated_doc_ids: set[str] = set()
    target_doc_ids = {doc_id_for(path) for path in targets}
    indexed = 0
    skipped = 0
    failed = 0
    pruned = 0
    new_page_records: list[dict[str, object]] = []

    if not args.file:
        stale_doc_ids: set[str] = set()
        for doc_id, metadata in list(documents.items()):
            if not isinstance(metadata, dict):
                continue
            raw_path = metadata.get("path")
            if not raw_path:
                continue
            indexed_path = Path(str(raw_path))
            if is_relative_to(indexed_path, root) and doc_id not in target_doc_ids:
                stale_doc_ids.add(str(doc_id))
                documents.pop(str(doc_id), None)
        if stale_doc_ids:
            existing_pages = [
                record
                for record in existing_pages
                if str(record.get("doc_id")) not in stale_doc_ids
            ]
            pruned = len(stale_doc_ids)

    for path in targets:
        doc_id = doc_id_for(path)
        old_meta = documents.get(doc_id)
        signature = file_signature(path)
        if (
            not args.force
            and isinstance(old_meta, dict)
            and old_meta.get("signature") == signature
        ):
            skipped += 1
            continue

        metadata, page_records = index_one_file(path, root, args.max_pages, ocr_options)
        documents[doc_id] = metadata
        updated_doc_ids.add(doc_id)
        indexed += 1
        if metadata.get("status") in {"failed", "unsupported"}:
            failed += 1
        new_page_records.extend(page_records)

    kept_pages = [
        record
        for record in existing_pages
        if str(record.get("doc_id")) not in updated_doc_ids
    ]
    write_page_records(index_dir, [*kept_pages, *new_page_records])
    write_documents(index_dir, docs_data)

    result = {
        "index_dir": str(index_dir),
        "target_count": len(targets),
        "indexed": indexed,
        "skipped_unchanged": skipped,
        "failed": failed,
        "pruned_documents": pruned,
        "page_records": len(kept_pages) + len(new_page_records),
        "recursive": args.recursive,
        "excluded_dirs": sorted(excluded_dirs),
        "excluded_files": sorted(excluded_files),
        "supported_extensions": sorted(SUPPORTED_EXTENSIONS),
        "ocr": {
            "enabled": ocr_options.enabled,
            "engine": ocr_options.engine,
            "mode": ocr_options.mode,
            "dpi": ocr_options.dpi,
            "max_ocr_pages": ocr_options.max_ocr_pages,
            "dependency_status": ocr_dependency_status() if ocr_options.enabled else None,
        },
        "low_text_coverage_documents": [
            doc
            for doc in documents.values()
            if isinstance(doc, dict) and doc.get("needs_ocr")
        ],
        "documents": list(documents.values()),
    }
    print_json(result)
    return 0


def query_terms(query: str) -> list[str]:
    terms = [term.lower() for term in re.split(r"\s+", query.strip()) if term.strip()]
    full_query = query.strip().lower()
    if full_query and full_query not in terms:
        terms.insert(0, full_query)
    return terms


def make_snippet(text: str, terms: list[str], width: int = 90) -> str:
    lowered = text.lower()
    positions = [lowered.find(term) for term in terms if term and lowered.find(term) >= 0]
    if not positions:
        return text[: width * 2]
    center = min(positions)
    start = max(0, center - width)
    end = min(len(text), center + width)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(text) else ""
    return prefix + text[start:end] + suffix


def score_text(text: str, terms: list[str]) -> int:
    lowered = text.lower()
    score = 0
    for index, term in enumerate(terms):
        if not term:
            continue
        hits = lowered.count(term)
        if hits:
            score += hits * (10 if index == 0 else 3)
    return score


def format_location(unit: object, page: object) -> str:
    if page in {None, ""}:
        return ""
    if unit == "slide":
        return f"第 {page} 张幻灯片"
    if unit == "file":
        return "全文"
    return f"第 {page} 页"


def command_search(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    index_dir = index_dir_for(root, args.index_dir)
    docs_data = read_documents(index_dir)
    documents = docs_data.get("documents", {})
    if not isinstance(documents, dict):
        documents = {}

    terms = query_terms(args.query)
    results = []
    for record in read_page_records(index_dir):
        text = str(record.get("text", ""))
        score = score_text(text, terms)
        if score <= 0:
            continue
        doc_id = str(record.get("doc_id"))
        metadata = documents.get(doc_id, {})
        if not isinstance(metadata, dict):
            metadata = {}
        unit = record.get("content_unit") or metadata.get("content_unit") or "page"
        page = record.get("page")
        results.append(
            {
                "score": score,
                "file": record.get("relative_path") or metadata.get("relative_path") or record.get("path"),
                "path": record.get("path") or metadata.get("path"),
                "kind": metadata.get("kind"),
                "page": page,
                "content_unit": unit,
                "location": format_location(unit, page),
                "title": record.get("title"),
                "extraction_method": record.get("extraction_method"),
                "ocr_engine": record.get("ocr_engine"),
                "ocr_avg_score": record.get("ocr_avg_score"),
                "snippet": make_snippet(text, terms),
            }
        )

    results.sort(key=lambda item: (-int(item["score"]), str(item["file"]), int(item["page"] or 0)))
    output = {
        "index_dir": str(index_dir),
        "query": args.query,
        "count": len(results),
        "results": results[: args.limit],
    }
    print_json(output)
    return 0


def extension_counts(docs: list[object]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        extension = str(doc.get("extension") or "")
        counts[extension] = counts.get(extension, 0) + 1
    return dict(sorted(counts.items()))


def brief_status(index_dir: Path, docs_data: dict[str, object]) -> dict[str, object]:
    """仅检查索引清单，不加载页面正文或 OCR 运行库。"""
    documents = docs_data.get("documents", {})
    docs = list(documents.values()) if isinstance(documents, dict) else []
    counts = {"failed": 0, "unsupported": 0, "zero_text": 0, "needs_ocr": 0}
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        status = doc.get("status")
        if status in ("failed", "unsupported"):
            counts[status] += 1
        if status == "indexed":
            counts["zero_text"] += int(int(doc.get("text_pages") or 0) == 0)
            counts["needs_ocr"] += int(bool(doc.get("needs_ocr")))
    return {
        "index_dir": str(index_dir),
        "exists": documents_path(index_dir).exists() or pages_path(index_dir).exists(),
        "updated_at": docs_data.get("updated_at"),
        "document_count": len(docs),
        "document_counts": counts,
        "page_records_checked": False,
        "ocr_dependencies_checked": False,
    }


def command_status(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    index_dir = index_dir_for(root, args.index_dir)
    docs_data = read_documents(index_dir)
    if getattr(args, "brief", False):
        print(json.dumps(brief_status(index_dir, docs_data), ensure_ascii=False, indent=2))
        return 0
    documents = docs_data.get("documents", {})
    if not isinstance(documents, dict):
        documents = {}
    page_records = read_page_records(index_dir)
    docs = list(documents.values())
    output = {
        "index_dir": str(index_dir),
        "exists": documents_path(index_dir).exists() or pages_path(index_dir).exists(),
        "updated_at": docs_data.get("updated_at"),
        "document_count": len(docs),
        "page_record_count": len(page_records),
        "supported_extensions": sorted(SUPPORTED_EXTENSIONS),
        "ocr_dependency_status": ocr_dependency_status(),
        "document_count_by_extension": extension_counts(docs),
        "failed_documents": [
            doc for doc in docs if isinstance(doc, dict) and doc.get("status") == "failed"
        ],
        "unsupported_documents": [
            doc for doc in docs if isinstance(doc, dict) and doc.get("status") == "unsupported"
        ],
        "zero_text_documents": [
            doc
            for doc in docs
            if isinstance(doc, dict)
            and doc.get("status") == "indexed"
            and int(doc.get("text_pages") or 0) == 0
        ],
        "low_text_coverage_documents": [
            doc
            for doc in docs
            if isinstance(doc, dict)
            and doc.get("status") == "indexed"
            and doc.get("needs_ocr")
        ],
    }
    print_json(output)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="建立和查询课程资料本地索引。")
    subparsers = parser.add_subparsers(dest="command", required=True)

    index_parser = subparsers.add_parser("index", help="建立或更新索引。")
    index_parser.add_argument("--root", default=".", help="资料目录，默认当前目录。")
    index_parser.add_argument("--index-dir", default=None, help="索引目录，默认 root/.question-notes-index。")
    index_parser.add_argument("--file", action="append", default=[], help="只索引指定文件，可重复传入。")
    index_parser.add_argument("--recursive", action="store_true", default=True, help="递归扫描子目录，默认开启。")
    index_parser.add_argument("--no-recursive", dest="recursive", action="store_false", help="只扫描当前目录。")
    index_parser.add_argument(
        "--exclude-dir",
        action="append",
        default=[],
        help="递归扫描时排除指定目录名，可重复传入。",
    )
    index_parser.add_argument(
        "--exclude-file",
        action="append",
        default=[],
        help="扫描时排除指定文件名，可重复传入。",
    )
    index_parser.add_argument("--include-drafts", action="store_true", help="把疑问知识点草稿也纳入索引。")
    index_parser.add_argument("--force", action="store_true", help="即使文件未变化也重新索引。")
    index_parser.add_argument("--max-pages", type=int, default=None, help="每个 PDF 最多索引多少页，默认全部。")
    index_parser.add_argument("--ocr", action="store_true", help="对文字层不足的 PDF 页面启用 OCR。")
    index_parser.add_argument(
        "--ocr-engine",
        choices=["auto", "rapidocr", "rapidocr_onnxruntime"],
        default="auto",
        help="OCR 引擎，默认自动选择。",
    )
    index_parser.add_argument(
        "--ocr-mode",
        choices=["missing", "low-text", "always"],
        default="missing",
        help="OCR 触发条件：missing 仅无文字页，low-text 低文字量页，always 每页。",
    )
    index_parser.add_argument("--ocr-dpi", type=int, default=180, help="PDF 页面 OCR 渲染 DPI，默认 180。")
    index_parser.add_argument("--ocr-max-pages", type=int, default=None, help="每个 PDF 最多 OCR 多少页，默认不限。")
    index_parser.add_argument(
        "--ocr-min-text-chars",
        type=int,
        default=20,
        help="低于多少字符视为需要 OCR 的无文字页，默认 20。",
    )
    index_parser.set_defaults(func=command_index)

    search_parser = subparsers.add_parser("search", help="查询索引。")
    search_parser.add_argument("query", help="要检索的关键词或短语。")
    search_parser.add_argument("--root", default=".", help="资料目录，默认当前目录。")
    search_parser.add_argument("--index-dir", default=None, help="索引目录，默认 root/.question-notes-index。")
    search_parser.add_argument("--limit", type=int, default=10, help="最多返回多少条结果。")
    search_parser.set_defaults(func=command_search)

    status_parser = subparsers.add_parser("status", help="查看索引状态。")
    status_parser.add_argument("--root", default=".", help="资料目录，默认当前目录。")
    status_parser.add_argument("--index-dir", default=None, help="索引目录，默认 root/.question-notes-index。")
    status_parser.add_argument("--brief", action="store_true", help="只返回清单摘要，不读取页面正文或检查 OCR 依赖。")
    status_parser.set_defaults(func=command_status)

    return parser


def main() -> int:
    configure_output_encoding()
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
