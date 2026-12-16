"""用隔离课程验证真实入口、文件分类、重复事件与不收录边界。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

import course_materials as mat

HERE = Path(__file__).parent.resolve()


class MaterialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="收录 测试")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.course = self.base / "数字信号处理"
        self.cwd = self.course / "周一"
        self.cwd.mkdir(parents=True)
        self.cfg = self.course / ".question-notes.json"
        self.cfg.write_text('{"enabled":true}', encoding="utf8")
        self.env = dict(os.environ, PLUGIN_DATA=str(self.base / "状态"), QUESTION_NOTES_STATE_HOME=str(self.base / "客户端"))
        self.page = self.course / "课程资料" / "资料清单.md"

    def file(self, name):
        p = self.cwd / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_text("课程文件", encoding="utf8")
        return p

    def event(self, host="", **data):
        fields = dict(cwd=str(self.cwd), hook_event_name="UserPromptSubmit", session_id="甲", **data)
        cmd = [sys.executable, "-I", "-X", "utf8"]
        cmd += [str(HERE / "host_hook.py"), host] if host else [str(HERE / "capture_questions.py")]
        r = subprocess.run(cmd, input=json.dumps(fields).encode(), env=self.env, cwd=self.cwd,
                           check=True, capture_output=True, timeout=10)
        self.assertFalse(r.stderr)

    def test_real_fields(self):
        files = [self.file(n) for n in ["第二章.pptx", "习题 2.docx", "2025 期末试卷.pdf", "课程教材.pdf"]]
        self.event(attachments=[str(files[0]), {"path": str(files[1])}], files=[{"url":files[2].as_uri()}],
                   input=[{"type":"input_file","file_path":str(files[3])}])
        self.assertEqual(set(k for _, k in mat.rows(self.course)),set(mat.GROUPS[:4]))
        page = self.page.read_text(encoding="utf8")
        self.assertIn("习题 2.docx", page)
        self.assertIn("%20",page)
        self.assertTrue(all(p.read_text(encoding="utf8")=="课程文件" for p in files))
        self.event(prompt="请看 @" + str(files[0]))
        self.assertEqual(len(mat.rows(self.course)), 4)
        self.assertEqual(page,self.page.read_text(encoding="utf8"))

    def test_prompt_only(self):
        a,b,c,d=[self.file(n) for n in ["第 2 讲.PPT","2024真题.pdf","作业.png","课本.pdf"]]
        self.event(prompt=f"请分析这几份资料\n- 课件: {a}\n[卷子](<{b.as_uri()}>)\n@{c.name} 和 \x60{d.name}\x60")
        self.assertEqual(len(mat.rows(self.course)),4)
        self.assertIn("2024真题.pdf",self.page.read_text(encoding="utf8"))

    def test_adapters(self):
        for host in ("qwen","opencode","kimi","codebuddy","trae"):
            p=self.file(host + ".pptx")
            self.event(host,attachments=[{"filePath":str(p)}])
        self.assertEqual(len(mat.rows(self.course)),5)

    def test_private(self):
        p=self.file("教材.pdf")
        for text in ("不用记录","别归档","不要收录","不要自动收集"):
            self.event(files=[str(p)],prompt=text)
        self.event(files=["https://example.com/archive.pdf","data:text/plain,abc","file://server/share/test.pdf",
                          str(self.file(".hidden/试卷.pdf")),str(self.file("配置.json"))])
        self.event(input=[{"role":"assistant","content":[{"path":str(p)}]}])
        for conf in ('{"collect_materials":false}', '{"enabled":false}',"{",None):
            if conf:self.cfg.write_text(conf)
            else:self.cfg.unlink()
            self.event(files=[str(p)])
        self.assertFalse(self.page.parent.exists())

    def test_same_name_and_scope(self):
        self.event(files=[str(self.file("甲/习题.pdf")),str(self.file("乙/习题.pdf"))])
        self.assertEqual(len(mat.rows(self.course)),2)
        self.cwd=self.base / "另一门课"
        self.cwd.mkdir()
        (self.cwd / ".question-notes.json").write_text("{}")
        self.event(files=[str(self.file("习题.pdf"))])
        self.assertEqual(len(mat.rows(self.cwd)),1)
        self.assertEqual(len(mat.rows(self.course)),2)

    def test_external_inventory_and_refresh(self):
        p=self.base / "2024 A卷.pdf"
        p.write_text("示例", encoding="utf8")
        self.event(prompt=f"这套卷子怎么做？ [{p.name}](<{p}>)")
        cmd=[sys.executable,"-I","-X","utf8",str(HERE/"exam_file_inventory.py"),"--collected","--root",str(self.course)]
        report=json.loads(subprocess.check_output(cmd))
        self.assertEqual(report["files"][0]["category"],"试卷")
        stored = self.page.parent / "试卷" / p.name
        self.assertNotIn("file:///",self.page.read_text(encoding="utf8"))
        self.assertFalse(p.samefile(stored))
        self.assertEqual(report["files"][0]["absolute_path"], str(stored))
        p.unlink()
        mat.update(self.course,[],refresh=True)
        self.assertEqual(stored.read_text(encoding="utf8"),"示例")
        self.assertEqual(json.loads(subprocess.check_output(cmd))["missing"],[])
        stored.unlink()
        mat.update(self.course,[],refresh=True)
        self.assertIn("课程文件缺失",self.page.read_text(encoding="utf8"))
        self.assertEqual(json.loads(subprocess.check_output(cmd))["missing"],[str(stored)])

    def test_manual_page_is_safe(self):
        self.page.parent.mkdir()
        self.page.write_text("个人手写内容",encoding="utf8")
        self.event(files=[str(self.file("试卷.pdf"))],prompt="采样是什么？")
        self.assertEqual(self.page.read_text(encoding="utf8"),"个人手写内容")
        self.assertTrue((self.base / "状态" / "pending-prompts.jsonl").is_file())

    def test_parallel(self):
        files=[self.file(f"{n}讲.pptx") for n in range(8)]
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda p:mat.update(self.course,[p]),files))
        self.assertEqual(len(mat.rows(self.course)),8)
        self.assertIn("课件（8）",self.page.read_text(encoding="utf8"))

    def test_correct_unknown_category(self):
        path=self.file("scan 001.pdf")
        self.event(files=[str(path)])
        self.assertEqual(mat.rows(self.course)[0][1],"待确认")
        args=[sys.executable,"-I","-X","utf8",str(HERE/"course_materials.py"),
              "--root",str(self.course),"--add",str(path),"--kind","教材"]
        self.assertEqual(json.loads(subprocess.check_output(args))[0]["kind"],"教材")
        self.event(files=[str(path)],prompt="试卷里有提到吗？")
        self.assertEqual(mat.rows(self.course)[0][1],"教材")

    def test_no_unrelated_files(self):
        self.file("课堂笔记.pdf")
        self.event(prompt="讲讲第二章的重点")
        self.assertFalse(self.page.exists())
        self.event(prompt="请分析这张试卷",files=[str(self.file("截图.png"))])
        self.assertEqual(mat.rows(self.course),[("课程资料/试卷/截图.png","试卷")])

    def test_section_and_settings(self):
        path=self.file("第四讲.pptx")
        self.event(prompt=f'请看 "{path}"，但是不要收录')
        self.assertFalse(self.page.exists())
        self.cfg.write_text('{"collect_materials":false}')
        self.event(files=[str(path)],prompt="为什么？",turn_id="t1")
        self.assertFalse(self.page.exists())
        self.assertTrue((self.base / "状态" / "pending-prompts.jsonl").is_file())

    def test_files_survive_deleted_sources(self):
        inputs = [("01.pptx","课件"), ("习题集.pdf","习题"), ("期末试卷.docx","试卷"), ("教材.pdf","教材")]
        original = [self.file(n) for n, _ in inputs]
        for i, f in enumerate(original):
            f.write_bytes(bytes(range(256)) * (9001+i))
        self.event(files=[str(f) for f in original])
        for (name, category), f in zip(inputs, original):
            copy = self.page.parent / category / name
            self.assertFalse(copy.samefile(f))
            expected = f.read_bytes()
            f.write_bytes(b"")
            f.unlink()
            self.assertEqual(copy.read_bytes(), expected)
        self.assertEqual(len(mat.rows(self.course)), 4)

    def test_existing_file_and_revisions(self):
        f=self.file("期末试卷.pdf")
        folder=self.page.parent/"试卷"
        folder.mkdir(parents=True)
        (folder/f.name).write_bytes(b"original")
        for data in [b"version1", b"version2", b"version1"]:
            f.write_bytes(data)
            self.event(files=[str(f)])
        self.assertEqual({p.read_bytes() for p in folder.iterdir()}, {b"original",b"version1",b"version2"})
        self.assertEqual(len(mat.rows(self.course)),2)
        self.assertEqual((folder/f.name).read_bytes(),b"original")

    def test_legacy_migrate(self):
        import sqlite3
        p = self.file("教材.pdf")
        self.page.parent.mkdir()
        con = sqlite3.connect(self.page.parent/mat.DB)
        con.execute("CREATE TABLE materials(ref TEXT PRIMARY KEY,kind TEXT NOT NULL)")
        con.executemany("INSERT INTO materials VALUES (?,?)",[(str(p),"教材"),("遗失.pdf","试卷")])
        con.commit()
        con.close()
        for i in range(2):
            mat.update(self.course,[],migrate=True)
        p.unlink()
        self.assertEqual((self.page.parent/"教材"/p.name).read_text(encoding="utf8"),"课程文件")
        self.assertEqual(len(mat.rows(self.course)),2)
        self.assertIn("尚未归档",self.page.read_text(encoding="utf8"))

    def test_reclassify_after_original_removed(self):
        p=self.file("扫描件.pdf")
        self.event(files=[str(p)])
        p.unlink()
        old=self.page.parent/"待确认"/p.name
        mat.update(self.course,[old],kind="试卷")
        self.assertFalse(old.exists())
        self.assertEqual((self.page.parent/"试卷"/p.name).read_text(encoding="utf8"),"课程文件")
        self.assertEqual(mat.rows(self.course),[("课程资料/试卷/扫描件.pdf","试卷")])

    def test_preorganized_not_copied_again(self):
        folder=self.page.parent/"教材"
        folder.mkdir(parents=True)
        p=folder/"教材.pdf"
        p.write_bytes(b"test")
        self.event(files=[str(p)])
        self.event(files=[str(p)])
        self.assertEqual(list(folder.iterdir()),[p])
        self.assertEqual(mat.rows(self.course),[("课程资料/教材/教材.pdf","教材")])

    def test_corrupt_target_is_not_overwritten(self):
        p=self.file("作业.pdf")
        self.event(files=[str(p)])
        dest=self.page.parent/"习题"/p.name
        dest.write_bytes(b"my edit")
        self.event(files=[str(p)])
        self.assertEqual(dest.read_bytes(),b"my edit")
        self.assertEqual((dest.parent/"作业 (2).pdf").read_bytes(),p.read_bytes())
