"""验证轻量状态查询不加载全文和 OCR，且保留完整诊断入口。"""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "question_notes_index_test", Path(__file__).with_name("learning_file_index.py")
)
index = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = index
spec.loader.exec_module(index)


class BriefStatusTests(unittest.TestCase):
    def run_status(self, root, brief=True):
        args = index.build_parser().parse_args(
            ["status", "--root", str(root)] + (["--brief"] if brief else [])
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(args.func(args), 0)
        return json.loads(output.getvalue()), output.getvalue()

    def test_missing_index_does_not_create_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, _ = self.run_status(tmp)
            self.assertFalse(result["exists"])
            self.assertEqual(result["document_count"], 0)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_large_manifest_returns_counts_without_full_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / ".question-notes-index"
            directory.mkdir()
            docs = {
                str(i): {"status": "indexed", "text_pages": 0,
                         "needs_ocr": True, "error": "长诊断文本" * 100}
                for i in range(1000)
            }
            docs["failed"] = {"status": "failed"}
            docs["unsupported"] = {"status": "unsupported"}
            (directory / "documents.json").write_text(
                json.dumps({"documents": docs}), encoding="utf-8"
            )
            # 即使页面文件不可解析，轻量查询也不能读取它。
            (directory / "pages.jsonl").write_text("非 JSON", encoding="utf-8")
            with patch.object(index, "read_page_records", side_effect=AssertionError("读取了全文")), \
                 patch.object(index, "ocr_dependency_status", create=True,
                              side_effect=AssertionError("加载了 OCR")):
                result, output = self.run_status(tmp)
            self.assertEqual(result["document_count"], 1002)
            self.assertEqual(result["document_counts"], {
                "failed": 1, "unsupported": 1, "zero_text": 1000, "needs_ocr": 1000
            })
            self.assertFalse(result["page_records_checked"])
            self.assertFalse(result["ocr_dependencies_checked"])
            self.assertLess(len(output.encode("utf-8")), 1200)
            self.assertNotIn("长诊断文本", output)

    def test_full_status_still_reads_page_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(index, "read_page_records", return_value=[{}, {}]) as pages, \
                 patch.object(index, "ocr_dependency_status", create=True, return_value={}):
                result, _ = self.run_status(tmp, brief=False)
            pages.assert_called_once()
            self.assertEqual(result["page_record_count"], 2)
            self.assertIn("failed_documents", result)


if __name__ == "__main__":
    unittest.main()
