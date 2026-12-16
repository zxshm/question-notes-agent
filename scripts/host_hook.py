"""把外部学习客户端的标准输入转换为现有的课程记录事件。"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

# 通过 python -I 运行时只从本插件目录导入，避免加载课程目录里的同名脚本。
sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_questions as capture
from course_materials import attachment_paths

EVENTS = {
    "opencode": ("UserPromptSubmit", "Stop"),
    "trae": ("UserPromptSubmit", "Stop"),
    "qwen": ("UserPromptSubmit", "Stop"),
    "codebuddy": ("UserPromptSubmit", "Stop"),
    "kimi": ("UserPromptSubmit", "Stop"),
    "gemini": ("BeforeAgent", "AfterAgent"),
    "cursor": ("beforeSubmitPrompt", "afterAgentResponse"),
}


def text_value(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "\n".join(text_value(v) for v in value if isinstance(v, str)
                         or isinstance(v, dict) and v.get("type") in ("text", "input_text", "output_text"))
    if isinstance(value, dict):
        return text_value(value.get("text") or value.get("content"))
    return ""


def first(data, *names):
    for name in names:
        value = text_value(data.get(name))
        if value:
            return value
    return ""


def project_dir(host, data):
    raw = first(data, "cwd", "working_directory", "project_dir")
    roots = data.get("workspace_roots")
    if not raw and isinstance(roots, list) and len(roots) == 1:
        raw = text_value(roots[0])
    if raw.startswith("file://"):
        uri = urlsplit(raw)
        if uri.netloc not in ("", "localhost"):
            return None
        raw = unquote(uri.path)
    if os.name == "nt" and re.match(r"^/[a-zA-Z]:/", raw):
        raw = raw[1:]
    if not raw:
        # Kimi 插件的工作目录是插件根目录，不能当成课程目录。
        if host in ("cursor", "kimi"):
            return None
        raw = os.getcwd()
    path = Path(raw)
    if not path.is_absolute() or not path.is_dir():
        return None
    return path.resolve()


def convert(host, data):
    start, end = EVENTS[host]
    event = first(data, "hook_event_name", "event_name", "event")
    if event not in (start, end):
        return None
    cwd = project_dir(host, data)
    session = first(data, "session_id", "conversation_id", "sessionId")
    if cwd is None or not session:
        return None
    # 项目、平台、会话分别隔离。部分宿主只在 Stop 提供轮次号，统一走一次性匹配。
    key = hashlib.sha256(session.encode()).hexdigest()
    payload = dict(cwd=str(cwd), session_id=host + "-" + key)
    if host == "cursor" and first(data, "generation_id"):
        payload["session_id"] += "-" + hashlib.sha256(data["generation_id"].encode()).hexdigest()
    if event == start:
        payload["prompt"] = first(data, "submitted_prompt", "prompt", "user_prompt", "user_input", "input", "text", "message")
        payload["attachments"] = list(attachment_paths(data))[:128]
        payload["hook_event_name"] = "UserPromptSubmit"
    else:
        payload["last_assistant_message"] = first(
            data, "response_text", "prompt_response", "last_assistant_message", "lastAssistantMessage",
            "last_response", "assistant_message", "response", "text")
        payload["hook_event_name"] = "Stop"
    return payload


def process(host, data):
    event = convert(host, data)
    if not event:
        return
    config, path, error = capture.read_project_config(event)
    if not path:
        return
    project = capture.course_key(event)
    # 独立状态文件，既不读取其他宿主数据，也不把历史写进课程仓库。
    base = Path(os.environ.get("QUESTION_NOTES_STATE_HOME") or Path.home() / ".question-notes" / "hosts")
    os.environ["PLUGIN_DATA"] = str(base / host / project)
    if error or not capture.read_bool(config.get("enabled"), True):
        capture.exchange_local_turn(event)
        return
    # 新接入的客户端只在已明确启用的本地课程内追加 Markdown。
    target = capture.draft_path(event).resolve()
    if target.suffix.lower() != ".md" or not target.is_relative_to(path.parent.resolve()):
        capture.exchange_local_turn(event)
        raise ValueError("草稿位置超出本课程")
    if event["hook_event_name"] == "UserPromptSubmit":
        capture.handle_user_prompt(event)
    else:
        capture.handle_stop(event)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in EVENTS:
        return 1
    host = sys.argv[1]
    data = {}
    try:
        raw = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        if isinstance(raw, dict):
            data = raw
            process(host, data)
    except Exception as exc:
        # 记录失败不能阻止提问，诊断中不回显原文、账户信息或本地路径。
        print(f"Question Notes 记录失败（{host}，{type(exc).__name__}）", file=sys.stderr)
    if host == "cursor" and data.get("hook_event_name") == "beforeSubmitPrompt":
        print('{"continue":true}')
    elif host in ("cursor", "gemini"):
        print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
