"""回归测试：长输入有界、页码指向原件，图片编码不会混入对话。"""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import fitz

from lookup import BUDGET, HITS, LONG_SIDE, parser, run


class LookupTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/"课程"
        self.root.mkdir()
        self.guide = self.root/"导读.md"
        self.guide.write_text("# 考点\n" + "甲"*5000 + "循环卷积" + "乙"*5000 + "\n" +
                              ("题号 循环卷积 例题\n"*60), encoding="utf-8")
        self.file = self.root/"第三章.pdf"
        with fitz.open() as pdf:
            page = pdf.new_page(width=500, height=740)
            page.insert_text((30, 60), "PageOne")
            page.insert_text((30, 670), "Bottom")
            page = pdf.new_page()
            for n in range(25):
                page.insert_text((50, 30+20*n), "Filter "*11)
            pdf.new_page()
            pdf.save(self.file)

    def query(self, *args):
        options = parser().parse_args(["--root", str(self.root), *args])
        with redirect_stdout(StringIO()) as output:
            result = run(options)
        self.assertEqual(output.getvalue(), "")
        self.assertLessEqual(len(result), BUDGET)
        return result

    def test_large_guide_and_index_are_bounded(self):
        idx = self.root/".question-notes-index"
        idx.mkdir()
        with (idx/"pages.jsonl").open("w", encoding="utf-8") as fp:
            fp.write("损坏的一行\n")
            for n in range(180):
                fp.write(json.dumps({"relative_path": "PPT/第三章.pdf", "page": n+1,
                                     "text": "循环卷积" + "长段落"*1500}, ensure_ascii=False)+"\n")
        result = self.query("--guide", self.guide.name, "--find", "循环卷积",
                            "--document", "PPT", "--page", "第三章.pdf::2")
        self.assertLessEqual(result.count("PPT/第三章.pdf::"), HITS)
        self.assertIn("PPT/第三章.pdf::1", result)
        self.assertIn("循环卷积", result)
        self.assertIn("Filter", result)
        self.assertNotIn("长段落"*100, result)
        self.assertNotIn("PPT/", self.query("--find", "循环卷积", "--document", "试卷"))

    def test_no_index_and_text_crop(self):
        result = self.query("--find", "循环卷积", "--guide", self.guide.name,
                            "--page", "第三章.pdf::1::0,0,1,0.5")
        self.assertIn("没有页索引", result)
        self.assertIn("PageOne", result)
        self.assertNotIn("Bottom", result)
        self.assertIn("无文本", self.query("--page", "第三章.pdf::3"))
        self.assertFalse((self.root/".question-notes-index").exists())

    def test_watermark_is_not_the_only_evidence(self):
        scan = self.root/"图片.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=120, height=120)
            image = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 40), 0)
            image.clear_with(255)
            page.insert_image(page.rect, pixmap=image)
            page.insert_text((10, 30), "Heading")
            doc.save(scan)
        self.assertIn("请核对裁图", self.query("--page", "图片.pdf::1"))

    def test_budget_preserves_two_page_references(self):
        result = self.query("--guide", self.guide.name, "--lines", "1-12",
                            "--page", "第三章.pdf::2", "--page", "第三章.pdf::1")
        self.assertIn("PDF 2", result)
        self.assertIn("Bottom", result)

    def test_lines_and_bounds(self):
        result = self.query("--guide", self.guide.name, "--lines", "1-2", "--find", "循环卷积")
        self.assertIn("循环卷积", result)
        self.assertNotIn("题号", result)
        for args in [("--lines", "1-999", "--guide", self.guide.name),
                     ("--page", "第三章.pdf::1::0,0,0,1"), ("--page", "第三章.pdf::99"),
                     ("--page", "第三章.pdf::1")*3, ("--find", "词"*81)]:
            with self.assertRaises(ValueError):
                self.query(*args)

    def test_outputs_only_png_path_and_dimensions(self):
        dest = self.root.parent/"图.png"
        args = ["--page", "第三章.pdf::1::0,0,0.8,0.9", "--out", str(dest)]
        result = self.query(*args)
        pix = fitz.Pixmap(str(dest))
        self.assertLessEqual(max(pix.width, pix.height), LONG_SIDE)
        self.assertIn("图.png", result)
        self.assertNotIn("base64", result.lower())
        self.assertNotIn("iVBOR", result)
        with self.assertRaises(FileExistsError):
            self.query(*args)
        with self.assertRaises(ValueError):
            self.query(*args[:-1], str(self.root/"不应写入.png"))

    def test_outside_course_is_not_used(self):
        (self.root.parent/"外部.md").write_text("外部", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.query("--guide", "../外部.md", "--find", "外部")
        self.assertFalse(list(self.root.glob("*.png")))


if __name__ == "__main__":
    unittest.main()
