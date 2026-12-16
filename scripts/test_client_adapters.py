"""在临时课程内测试客户端事件、重复提交和安装边界。"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import install_clients as clients

ROOT = Path(__file__).resolve().parents[1]


class ClientTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="学习 适配 ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.course = self.base / "信号 系统"
        self.course.mkdir()
        self.cfg = self.course / ".question-notes.json"
        self.cfg.write_text('{"enabled":true,"draft":"笔记/问题.md"}', encoding="utf8")
        self.draft = self.course / "笔记/问题.md"
        self.env = dict(os.environ, QUESTION_NOTES_STATE_HOME=str(self.base / "state"))
        self.env.pop("QUESTION_NOTES_DRAFT_PATH", None)

    def run_event(self, host, event, **fields):
        before = host == "cursor" and event == "beforeSubmitPrompt"
        if host == "cursor":
            fields.update(conversation_id="甲", generation_id="turn", workspace_roots=[self.course.as_uri()])
        else:
            fields.setdefault("session_id", "甲")
            fields.setdefault("cwd", str(self.course))
        folder = self.course / clients.CLIENTS[host][0] if host in clients.CLIENTS else None
        script = folder / "skills/question-notes/scripts/host_hook.py" if folder else ROOT / "scripts/host_hook.py"
        data = json.dumps(dict(hook_event_name=event, **fields), ensure_ascii=False).encode()
        proc = subprocess.run([sys.executable, "-I", "-X", "utf8", str(script), host],
                              input=data, cwd=self.base, env=self.env, capture_output=True, check=True)
        self.assertFalse(proc.stderr, proc.stderr)
        if before:
            self.assertEqual(json.loads(proc.stdout), {"continue": True})

    def install(self, host, remove=False):
        for path, data in clients.plan(host, self.course, remove).items():
            clients.write(path, data)

    def test_realistic_events(self):
        cases = {
            "qwen": (dict(submitted_prompt="采样是什么？", prompt="展开后的文本"), dict(last_assistant_message="取值")),
            "trae": (dict(prompt="采样是什么？"), dict(last_assistant_message="取值")),
            "codebuddy": (dict(prompt="采样是什么？"), dict(last_assistant_message="取值", generation_id="1")),
            "kimi": (dict(prompt="采样是什么？"), dict(response_text="取值", turn_id=1)),
            "cursor": (dict(prompt="采样是什么？"), dict(text="取值")),
            "opencode": (dict(prompt="采样是什么？"), dict(last_assistant_message="取值")),
            "gemini": (dict(prompt="采样是什么？"), dict(prompt_response="取值")),
        }
        for host, (question, answer) in cases.items():
            with self.subTest(host=host):
                if host in clients.CLIENTS:
                    self.install(host)
                start, end = clients.EVENTS[host]
                self.run_event(host, start, **question)
                self.run_event(host, end, **answer)
                self.run_event(host, end, **answer)
                self.run_event(host, start, prompt="谢谢")
                self.run_event(host, end, text="不客气")
                body = self.draft.read_text(encoding="utf8")
                self.assertEqual(body.count("question-notes:begin"), 1)
                self.assertIn("采样是什么？", body)
                self.assertIn("取值", body)
                self.assertNotIn("展开后的文本", body)
                self.draft.unlink()

    def test_course_boundaries(self):
        self.install("trae")
        self.install("qwen")
        self.run_event("trae", "UserPromptSubmit", prompt="为什么？")
        self.run_event("qwen", "Stop", last_assistant_message="不要串平台")
        self.run_event("trae", "Stop", session_id="乙", last_assistant_message="不要串会话")
        self.run_event("trae", "UserPromptSubmit", prompt="不要记录，为什么？")
        self.run_event("trae", "Stop", last_assistant_message="不要补写")
        for conf in ('{"enabled":false}', None):
            if conf:
                self.cfg.write_text(conf, encoding="utf8")
            else:
                self.cfg.unlink()
            self.run_event("qwen", "UserPromptSubmit", prompt="如何计算？")
            self.run_event("qwen", "Stop", last_assistant_message="不写")
        self.assertFalse(self.draft.exists())
        self.assertFalse(list(self.course.glob("*.md")))

    def test_roundtrip(self):
        for host, (folder, filename) in clients.CLIENTS.items():
            with self.subTest(host=host):
                other = {"name": "其他配置", "hooks": {"Stop": [{"command": "已有命令"}]}}
                if filename:
                    file = self.course / folder / filename
                    file.parent.mkdir()
                    file.write_text(json.dumps(other), encoding="utf8")
                self.install(host)
                self.assertEqual(clients.plan(host, self.course), {})
                if filename:
                    after = clients.read_config(file)
                    for key in clients.EVENTS[host]:
                        self.assertIn(key, after["hooks"])
                self.install(host, True)
                if filename:
                    self.assertEqual(clients.read_config(file), other)
                self.assertFalse((self.course / folder / "skills/question-notes/SKILL.md").exists())
                self.assertEqual(clients.plan(host, self.course, True), {})

    def test_user_edits(self):
        self.install("trae")
        skill = self.course / ".trae/skills/question-notes/SKILL.md"
        skill.write_text("自己的修改", encoding="utf8")
        for remove in (True, False):
            with self.assertRaises(ValueError):
                clients.plan("trae", self.course, remove)
        self.assertEqual(skill.read_text(encoding="utf8"), "自己的修改")

    def test_invalid_json_kept(self):
        p = self.course / ".gemini/settings.json"
        p.parent.mkdir()
        for content in ('{ // 原有注释 }', '{"hooks":{}, "hooks":{}}', '{"hooks":false}'):
            p.write_text(content, encoding="utf8")
            with self.assertRaises(ValueError):
                clients.plan("gemini", self.course)
            self.assertEqual(p.read_text(encoding="utf8"), content)


if __name__ == "__main__":
    unittest.main()
