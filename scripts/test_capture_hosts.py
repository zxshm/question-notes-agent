"""用独立课程和状态目录回放两个宿主的事件，不读取真实会话。"""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "capture_questions.py"
HOOKS = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="问答 回归 ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.course = self.root / "课程 甲"
        self.course.mkdir()
        self.config = self.course / ".question-notes.json"
        self.config.write_text('{"enabled":true,"draft":"笔记/草稿.md"}', encoding="utf-8")
        self.draft = self.course / "笔记" / "草稿.md"
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("QUESTION_NOTES_", "CODEX_QUESTION_NOTES_", "CLAUDE_PLUGIN_", "PLUGIN_"))}
        self.env["CLAUDE_PLUGIN_DATA"] = str(self.root / "状态")
        self.env["CLAUDE_PLUGIN_ROOT"] = str(ROOT)

    def event(self, name, session="课堂", turn=None, cwd=None, command=None, **fields):
        folder = cwd or self.course
        data = dict(session_id=session, cwd=str(folder), hook_event_name=name, **fields)
        if turn is not None:
            data["turn_id"] = turn
        result = subprocess.run(
            command or [sys.executable, "-I", "-X", "utf8", str(SCRIPT)],
            input=json.dumps(data, ensure_ascii=False).encode(), cwd=folder,
            env=self.env, capture_output=True, timeout=10, check=True,
        )
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, b"")
        for log in self.root.rglob("capture-errors.log"):
            self.fail(log.read_text(encoding="utf-8"))

    def ask(self, text, **params):
        self.event("UserPromptSubmit", prompt=text, **params)

    def stop(self, text, **params):
        self.event("Stop", last_assistant_message=text, stop_hook_active=False, **params)

    def read(self):
        return self.draft.read_text(encoding="utf-8") if self.draft.exists() else ""

    def test_claude_consecutive_turns(self):
        for text, answer in [("采样是什么？", "回答一"), ("卷积是什么？", "回答二"), ("谢谢", "不客气")]:
            self.ask(text)
            self.stop(answer)
        body = self.read()
        ids = re.findall(r'begin turn_id="([^"]+)"', body)
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(set(ids)), 2)
        self.assertNotIn("不客气", body)
        self.assertIn("回答二", body)

    def test_interrupted_and_ignored(self):
        self.ask("为什么会有混叠？")
        self.ask("谢谢")
        self.stop("好的")
        self.ask("如何推导？")
        self.ask("不要记录，刚才的公式怎么推导？")
        self.stop("略")
        self.stop("重复通知")
        self.ask("怎么看频谱？", session=None)
        self.stop("无会话", session=None)
        self.assertEqual(self.read(), "")

    def test_concurrent_duplicate_stop(self):
        self.ask("为什么需要采样？")
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(self.stop, ["回答甲", "回答乙"]))
        self.assertEqual(self.read().count("question-notes:begin"), 1)

    def test_session_and_project_isolation(self):
        self.ask("问题甲是什么？", session="甲")
        self.ask("问题乙是什么？", session="乙")
        self.stop("回答乙", session="乙")
        self.stop("回答甲", session="甲")
        blocks = self.read().split("question-notes:begin")
        self.assertIn("问题乙", blocks[1])
        self.assertIn("回答乙", blocks[1])
        self.assertIn("问题甲", blocks[2])
        other = self.root / "课程乙"
        other.mkdir()
        (other / ".question-notes.json").write_text("{}", encoding="utf-8")
        self.ask("为什么换课？")
        self.stop("不应跨课", cwd=other)
        self.assertFalse((other / "疑问知识点草稿.md").exists())
        self.stop("不能补写")
        self.assertNotIn("不能补写", self.read())

    def test_answer_judged_and_nearby(self):
        self.ask("再说说")
        self.stop("核心结论：采样定理的推导和条件。" * 8)
        self.ask("不要记录，私密问题是什么？")
        self.stop("私密回答")
        self.ask("把附近对话保存到 Obsidian 草稿")
        self.stop("好的")
        self.assertIn('mode="answer_judged"', self.read())
        self.assertIn('mode="manual_nearby"', self.read())
        self.assertIn("再说说", self.read().split('mode="manual_nearby"')[1])
        self.assertNotIn("私密", self.read())

    def test_native_codex_out_of_order(self):
        self.env.update(PLUGIN_ROOT=str(ROOT), PLUGIN_DATA=str(self.root / "原生状态"))
        for turn in ("a", "b"):
            self.ask("如何解释问题" + turn + "？", turn=turn)
        self.stop("回答b", turn="b")
        self.stop("回答a", turn="a")
        self.stop("重复", turn="b")
        self.ask("谢谢", turn="c")
        self.stop("不客气", turn="c")
        body = self.read()
        self.assertEqual(re.findall(r'begin turn_id="([^"]+)"', body), ["b", "a"])
        self.assertIn("问题b", body.split("question-notes:end")[0])
        self.assertNotIn("重复", body)
        self.assertFalse((self.root / "状态").exists())
        self.assertFalse((self.root / "原生状态" / "active-turns.sqlite3").exists())

    def test_disabled_and_parent_config(self):
        sub = self.course / "复习"
        sub.mkdir()
        self.ask("为什么有相位？", cwd=sub)
        self.stop("同一课程", cwd=self.course)
        self.assertIn("同一课程", self.read())
        self.ask("如何计算频率？")
        self.config.write_text('{"enabled":false}', encoding="utf-8")
        self.stop("已禁用")
        self.config.unlink()
        self.ask("没配置时会记录吗？")
        self.stop("没有配置")
        self.assertEqual(self.read().count("question-notes:begin"), 1)
        self.assertFalse((self.course / "疑问知识点草稿.md").exists())

    @unittest.skipUnless(os.name == "nt", "仅验证 Windows 命令解析")
    def test_codex_windows_entry(self):
        self.env.pop("CLAUDE_PLUGIN_ROOT")
        self.env.update(PLUGIN_ROOT=str(ROOT), PLUGIN_DATA=str(self.root / "原生状态"))
        for name, fields in [("UserPromptSubmit", {"prompt": "怎么画图？"}),
                             ("Stop", {"last_assistant_message": "执行成功"})]:
            cmd = HOOKS[name][0]["hooks"][0]["commandWindows"]
            self.event(name, turn="win", command=cmd, **fields)
        self.assertIn("执行成功", self.read())


if __name__ == "__main__":
    unittest.main()
