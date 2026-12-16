#!/usr/bin/env python3
"""自动捕获对话中的学习疑问，并追加为 Markdown 草稿。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any


CONFIG_FILE_NAME = ".question-notes.json"
TRUE_VALUES = {"1", "true", "yes", "on", "y", "启用", "是", "真"}
FALSE_VALUES = {"0", "false", "no", "off", "n", "禁用", "否", "假"}

QUESTION_PATTERNS = [
    "为什么",
    "怎么",
    "如何",
    "是什么",
    "什么意思",
    "是不是",
    "能不能",
    "可不可以",
    "可以理解为",
    "区别",
    "关系",
    "含义",
    "推导",
    "证明",
    "总结",
    "得到",
    "从哪里来",
    "哪",
]

TEACHING_PATTERNS = [
    "讲解",
    "讲一下",
    "讲讲",
    "解释",
    "解释一下",
    "教我",
    "带我学",
    "详细讲",
    "详细说明",
    "通俗讲",
    "从头讲",
    "逐步讲",
    "一步一步讲",
    "帮我理解",
    "展开讲",
    "说明一下",
    "举例说明",
    "结合例题讲",
]

COMMAND_PATTERNS = [
    "创建",
    "新建",
    "生成",
    "安装",
    "查询",
    "搜索",
    "查找",
    "转换",
    "运行",
    "执行",
    "修改文件",
    "设置",
    "配置",
    "触发",
]

OPERATION_PATTERNS = [
    "codex",
    "hook",
    "插件",
    "钩子",
    "项目文件夹",
    "文件夹",
    "写入",
    "关键词",
    "obsidian",
    "草稿",
    "记录",
    "自动判断",
    "自动记录",
    "自动捕获",
    "skill",
    "技能",
    "question notes",
]

COURSE_CONTEXT_PATTERNS = [
    "课件",
    "ppt",
    "教材",
    "章节",
    "小节",
    "例题",
    "习题",
    "原理",
]

SECTION_REFERENCE_PATTERN = re.compile(r"(?<!\d)\d+(?:\.\d+){1,3}(?!\d)")

STUDY_PATTERNS = [
    "公式",
    "方程",
    "定理",
    "概念",
    "物理",
    "数学",
    "电场",
    "磁场",
    "麦克斯韦",
    "拉普拉斯",
    "散度",
    "旋度",
    "梯度",
    "证明",
    "推导",
    "理解",
]

ANSWER_EXPLANATION_PATTERNS = [
    "核心结论",
    "易错点",
    "相关公式",
    "推导",
    "证明",
    "原因",
    "因此",
    "所以",
    "可以理解为",
    "记住",
    "本质",
    "区别",
    "关系",
    "总结",
]

ANSWER_FORMULA_PATTERNS = [
    "$$",
    "\\nabla",
    "\\frac",
    "\\partial",
    "\\mathbf",
    "\\varphi",
    "\\rho",
    "\\varepsilon",
    "\\mu",
    "\\times",
    "\\cdot",
]

DO_NOT_CAPTURE_PATTERNS = [
    "不要记录",
    "别记录",
    "不用记录",
    "不要添加草稿",
    "别添加草稿",
    "不要写入草稿",
    "别写入草稿",
    "不要保存到草稿",
    "别保存到草稿",
]

EXPLICIT_CAPTURE_ACTIONS = [
    "添加",
    "加入",
    "保存",
    "写入",
    "记录",
    "记下",
    "追加",
    "add",
    "save",
    "capture",
]

EXPLICIT_CAPTURE_TARGETS = [
    "obsidian",
    "草稿",
    "疑问知识点草稿",
    "笔记",
    "question notes",
]

EXPLICIT_CAPTURE_SCOPE = [
    "附近",
    "刚才",
    "上面",
    "上一轮",
    "最近",
    "这段",
    "这条",
    "这个",
    "当前",
    "本轮",
    "对话",
    "聊天",
    "conversation",
]

RECENT_PROMPTS_KEEP = 120
RECENT_TURNS_KEEP = 80
NEARBY_TURN_LIMIT = 3


def plugin_data_dir() -> Path:
    raw = (
        os.environ.get("PLUGIN_DATA")
        or os.environ.get("CLAUDE_PLUGIN_DATA")
        or os.environ.get("CODEX_QUESTION_NOTES_DATA")
    )
    if raw:
        return Path(raw)
    if os.environ.get("CLAUDE_PLUGIN_ROOT") and not os.environ.get("PLUGIN_ROOT"):
        return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "question-notes"
    return Path.home() / ".codex" / "question-notes"


def safe_cwd(payload: dict[str, Any]) -> Path:
    raw = payload.get("cwd") or os.getcwd()
    try:
        path = Path(raw).resolve()
        if str(path).strip() and "?" not in str(path):
            return path
    except Exception:
        pass
    return Path.cwd().resolve()


def read_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    return default


def find_project_config(cwd: Path) -> Path | None:
    for directory in (cwd, *cwd.parents):
        candidate = directory / CONFIG_FILE_NAME
        if candidate.is_file():
            return candidate
    return None


def read_project_config(payload: dict[str, Any]) -> tuple[dict[str, Any], Path | None, str]:
    config_path = find_project_config(safe_cwd(payload))
    if not config_path:
        return {}, None, ""
    try:
        value = json.loads(config_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return {}, config_path, f"{type(exc).__name__}: {exc}"
    if not isinstance(value, dict):
        return {}, config_path, "配置文件顶层必须是 JSON 对象"
    return value, config_path, ""


def project_capture_settings(payload: dict[str, Any]) -> dict[str, Any]:
    config, config_path, config_error = read_project_config(payload)
    default_enabled = read_bool(os.environ.get("QUESTION_NOTES_DEFAULT_ENABLED"), False)
    enabled = default_enabled
    if config_path and not config_error:
        enabled = read_bool(config.get("enabled"), True)
    if config_error:
        enabled = False

    return {
        "project_enabled": enabled,
        "project_config": str(config_path or ""),
        "project_config_error": config_error,
        "project_subject": str(config.get("subject") or safe_cwd(payload).name),
    }


def project_log_fields(payload: dict[str, Any]) -> dict[str, Any]:
    settings = project_capture_settings(payload)
    fields = dict(settings)
    try:
        fields["project_draft_path"] = str(draft_path(payload))
    except Exception as exc:
        fields["project_draft_path_error"] = f"{type(exc).__name__}: {exc}"
    return fields


def merge_payload_with_pending(payload: dict[str, Any], pending: dict[str, Any]) -> dict[str, Any]:
    merged = dict(pending)
    for key, value in payload.items():
        if value is not None and value != "":
            merged[key] = value
    return merged


def draft_path(payload: dict[str, Any]) -> Path:
    explicit = os.environ.get("QUESTION_NOTES_DRAFT_PATH")
    if explicit:
        return Path(explicit)

    config, config_path, config_error = read_project_config(payload)
    if not config_error:
        configured_draft = config.get("draft") or config.get("draft_file")
        if configured_draft:
            path = Path(str(configured_draft)).expanduser()
            if not path.is_absolute():
                path = (config_path.parent if config_path else safe_cwd(payload)) / path
            return path

    return safe_cwd(payload) / "疑问知识点草稿.md"


def capture_is_enabled(payload: dict[str, Any]) -> bool:
    return bool(project_capture_settings(payload)["project_enabled"])


def pending_path() -> Path:
    return plugin_data_dir() / "pending-prompts.jsonl"


def seen_path() -> Path:
    return plugin_data_dir() / "seen-turns.jsonl"


def error_log_path() -> Path:
    return plugin_data_dir() / "capture-errors.log"


def invocation_log_path() -> Path:
    return plugin_data_dir() / "hook-invocations.jsonl"


def recent_prompt_path() -> Path:
    return plugin_data_dir() / "recent-prompts.jsonl"


def recent_turns_path() -> Path:
    return plugin_data_dir() / "recent-turns.jsonl"


def write_invocation_log(stage: str, **extra: Any) -> None:
    # 诊断宿主是否调用了 hook；只记录必要元数据，不记录环境变量值。
    try:
        item = {
            "recorded_at": datetime.now().isoformat(timespec="seconds"),
            "stage": stage,
            "argv": sys.argv,
            "process_cwd": os.getcwd(),
            "plugin_data": str(plugin_data_dir()),
            "env_keys_present": sorted(
                key
                for key in [
                    "PLUGIN_ROOT",
                    "CLAUDE_PLUGIN_ROOT",
                    "PLUGIN_DATA",
                    "CLAUDE_PLUGIN_DATA",
                    "CODEX_QUESTION_NOTES_DATA",
                    "QUESTION_NOTES_DRAFT_PATH",
                    "QUESTION_NOTES_DEFAULT_ENABLED",
                ]
                if os.environ.get(key)
            ),
            **extra,
        }
        append_jsonl(invocation_log_path(), item)
    except Exception:
        pass


def normalize_text(text: str, limit: int = 6000) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    if len(text) > limit:
        return text[:limit].rstrip() + "\n\n……（已截断）"
    return text


def prompt_from_payload(payload: dict[str, Any]) -> str:
    return str(
        payload.get("prompt")
        or payload.get("user_prompt")
        or payload.get("userPrompt")
        or payload.get("message")
        or payload.get("text")
        or ""
    )


def assistant_answer_from_payload(payload: dict[str, Any]) -> str:
    return str(
        payload.get("last_assistant_message")
        or payload.get("lastAssistantMessage")
        or payload.get("last_response")
        or payload.get("lastResponse")
        or payload.get("assistant_message")
        or payload.get("assistantMessage")
        or ""
    )


def is_explicit_capture_request(prompt: str) -> bool:
    text = prompt.strip().lower()
    if not text:
        return False
    has_action = any(pattern in text for pattern in EXPLICIT_CAPTURE_ACTIONS)
    has_target = any(pattern in text for pattern in EXPLICIT_CAPTURE_TARGETS)
    has_scope = any(pattern in text for pattern in EXPLICIT_CAPTURE_SCOPE)
    return has_action and has_target and has_scope


def is_do_not_capture_request(prompt: str) -> bool:
    text = prompt.strip()
    if not text:
        return False
    return any(pattern in text for pattern in DO_NOT_CAPTURE_PATTERNS)


def has_study_signal(text: str) -> bool:
    return any(pattern in text for pattern in STUDY_PATTERNS)


def has_course_context(text: str) -> bool:
    lowered = text.lower()
    return any(pattern in lowered for pattern in COURSE_CONTEXT_PATTERNS) or bool(
        SECTION_REFERENCE_PATTERN.search(text)
    )


def looks_like_learning_answer(answer: str) -> bool:
    text = answer.strip()
    if len(text) < 80:
        return False

    score = 0
    if has_study_signal(text):
        score += 2
    if any(pattern in text for pattern in ANSWER_EXPLANATION_PATTERNS):
        score += 1
    if any(pattern in text for pattern in ANSWER_FORMULA_PATTERNS):
        score += 2
    if re.search(r"(?m)^\s*(问题|核心结论|推导|解释|易错点|相关公式)[:：]", text):
        score += 2

    return score >= 3


def should_capture_after_answer(prompt: str, answer: str) -> bool:
    if is_do_not_capture_request(prompt):
        return False
    if is_explicit_capture_request(prompt):
        return True

    lowered = prompt.lower()
    prompt_has_operation = any(pattern in prompt for pattern in COMMAND_PATTERNS) or any(
        pattern in lowered for pattern in OPERATION_PATTERNS
    )
    if prompt_has_operation and not has_study_signal(prompt):
        return False

    return looks_like_learning_answer(answer)


def looks_like_learning_question(prompt: str) -> bool:
    text = prompt.strip()
    if not text:
        return False
    if is_do_not_capture_request(text):
        return False
    if is_explicit_capture_request(text):
        return True

    has_question_signal = (
        "?" in text
        or "？" in text
        or any(p in text for p in QUESTION_PATTERNS)
        or any(p in text for p in TEACHING_PATTERNS)
    )
    if not has_question_signal:
        return False

    lowered = text.lower()
    has_command_signal = any(p in text for p in COMMAND_PATTERNS)
    study_signal = has_study_signal(text)
    has_operation_signal = any(p in lowered for p in OPERATION_PATTERNS)
    course_context = has_course_context(text)
    if (has_command_signal or has_operation_signal) and not (study_signal or course_context):
        return False
    return True


def append_jsonl(path: Path, item: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    items: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                items.append(value)
    return items


def trim_jsonl(path: Path, keep: int) -> None:
    items = read_jsonl(path)
    if len(items) <= keep:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for item in items[-keep:]:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")


def seen_turns() -> set[str]:
    values = read_jsonl(seen_path())
    return {str(item.get("turn_id")) for item in values if item.get("turn_id")}


def remember_seen(turn_id: str) -> None:
    append_jsonl(seen_path(), {"turn_id": turn_id, "recorded_at": datetime.now().isoformat(timespec="seconds")})


def course_key(payload: dict[str, Any]) -> str:
    cwd = safe_cwd(payload)
    project = find_project_config(cwd) or cwd
    return hashlib.sha256(os.fsencode(os.path.normcase(project))).hexdigest()


def exchange_local_turn(payload: dict[str, Any], new_id: str | None = None) -> str | None:
    """仅为没有原生轮次号的会话保留一个编号。结束通知只能取走一次。"""
    session = str(payload.get("session_id") or "")
    if not session:
        return None
    path = plugin_data_dir() / "active-turns.sqlite3"
    if not new_id and not path.exists():
        return None

    # 延迟加载，原生轮次和未启用课程无需创建数据库。表内不保存聊天正文。
    import sqlite3
    from contextlib import closing

    path.parent.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(session.encode("utf-8")).hexdigest()
    course = course_key(payload)
    with closing(sqlite3.connect(path, timeout=3)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS active (session TEXT PRIMARY KEY, course TEXT, turn TEXT)")
        if new_id:
            db.execute("INSERT OR REPLACE INTO active VALUES (?, ?, ?)", (key, course, new_id))
            return new_id
        row = db.execute("SELECT course, turn FROM active WHERE session=?", (key,)).fetchone()
        db.execute("DELETE FROM active WHERE session=?", (key,))
        if row and row[0] == course:
            return row[1]
    return None


def matching_prompt(path: Path, payload: dict[str, Any]) -> dict[str, Any] | None:
    turn_id = payload.get("turn_id")
    if not turn_id:
        return None
    session = payload.get("session_id")
    for item in reversed(read_jsonl(path)):
        if item.get("turn_id") == turn_id and item.get("session_id") == session:
            return item
    return None


def best_pending(payload: dict[str, Any]) -> dict[str, Any] | None:
    return matching_prompt(pending_path(), payload)


def best_recent_prompt(payload: dict[str, Any]) -> dict[str, Any] | None:
    return matching_prompt(recent_prompt_path(), payload)


def append_recent_prompt(payload: dict[str, Any], prompt: str) -> None:
    if not prompt.strip():
        return
    append_jsonl(
        recent_prompt_path(),
        {
            "recorded_at": datetime.now().isoformat(timespec="seconds"),
            "session_id": payload.get("session_id"),
            "turn_id": payload.get("turn_id"),
            "cwd": payload.get("cwd"),
            "subject": project_capture_settings(payload)["project_subject"],
            "prompt": normalize_text(prompt, 4000),
        },
    )
    trim_jsonl(recent_prompt_path(), RECENT_PROMPTS_KEEP)


def append_recent_turn(payload: dict[str, Any]) -> None:
    prompt_item = best_recent_prompt(payload) or {}
    prompt = normalize_text(str(prompt_item.get("prompt") or ""), 3000)
    answer = normalize_text(assistant_answer_from_payload(payload), 5000)
    if not prompt and not answer:
        return
    append_jsonl(
        recent_turns_path(),
        {
            "recorded_at": datetime.now().isoformat(timespec="seconds"),
            "session_id": payload.get("session_id") or prompt_item.get("session_id"),
            "turn_id": payload.get("turn_id") or prompt_item.get("turn_id"),
            "cwd": payload.get("cwd") or prompt_item.get("cwd"),
            "subject": project_capture_settings(payload)["project_subject"],
            "prompt": prompt,
            "answer": answer,
        },
    )
    trim_jsonl(recent_turns_path(), RECENT_TURNS_KEEP)


def nearby_completed_turns(payload: dict[str, Any], limit: int = NEARBY_TURN_LIMIT) -> list[dict[str, Any]]:
    session_id = str(payload.get("session_id") or "")
    cwd = str(payload.get("cwd") or "")
    candidates = []
    for item in read_jsonl(recent_turns_path()):
        item_session = str(item.get("session_id") or "")
        item_cwd = str(item.get("cwd") or "")
        if str(payload.get("turn_id") or "").startswith("local-"):
            if item_session != session_id or not item_cwd or course_key(item) != course_key(payload):
                continue
        if session_id and item_session and item_session != session_id:
            continue
        if not session_id and cwd and item_cwd and item_cwd != cwd:
            continue
        if is_explicit_capture_request(str(item.get("prompt") or "")):
            continue
        candidates.append(item)
    return candidates[-limit:]


def format_nearby_context(turns: list[dict[str, Any]]) -> str:
    if not turns:
        return "（未找到已完成的附近对话；插件会从更新后的后续回合开始积累最近对话。）"
    chunks = []
    for index, item in enumerate(turns, start=1):
        prompt = normalize_text(str(item.get("prompt") or ""), 2500)
        answer = normalize_text(str(item.get("answer") or ""), 4000)
        chunks.append(
            f"""#### 附近对话 {index}

用户：

{prompt if prompt else "（无用户提问摘录）"}

助手：

{answer if answer else "（无回答摘录）"}"""
        )
    return "\n\n".join(chunks)


def first_title(text: str) -> str:
    compact = " ".join(text.split())
    compact = re.sub(r"^#+\s*", "", compact)
    if len(compact) <= 60:
        return compact
    return compact[:57].rstrip() + "..."


def append_markdown_draft(payload: dict[str, Any], pending: dict[str, Any]) -> None:
    path = draft_path(payload)
    path.parent.mkdir(parents=True, exist_ok=True)

    prompt = normalize_text(str(pending.get("prompt") or ""), 3000)
    answer = normalize_text(assistant_answer_from_payload(payload), 5000)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    turn_id = str(payload.get("turn_id") or pending.get("turn_id") or "")
    session_id = str(payload.get("session_id") or pending.get("session_id") or "")
    cwd = str(payload.get("cwd") or pending.get("cwd") or "")
    capture_mode = str(pending.get("capture_mode") or "auto")
    is_manual_nearby = capture_mode == "manual_nearby"
    is_answer_judged = capture_mode == "answer_judged"
    if is_manual_nearby:
        title = "手动保存附近对话到 Obsidian 草稿"
    elif is_answer_judged:
        title = first_title(prompt) or "AI 回复判断为学习内容"
    else:
        title = first_title(prompt) or "未命名疑问"
    mode_attr = f' mode="{capture_mode}"' if capture_mode != "auto" else ""
    if is_manual_nearby:
        question_body = f"""### 用户要求

{prompt if prompt else "（无用户要求摘录）"}

### 附近对话摘录

{normalize_text(str(pending.get("nearby_context") or ""), 7000)}"""
    else:
        question_body = f"""### 疑问

{prompt}"""

    block = f"""

<!-- question-notes:begin turn_id="{turn_id}" status="待整理"{mode_attr} -->
## {now} - {title}

{question_body}

### 本轮回答摘录

{answer if answer else "（Stop 事件未提供最后回答内容，可在整理时结合对话上下文补充。）"}

### 元数据

- 会话：`{session_id}`
- 轮次：`{turn_id}`
- 工作目录：`{cwd}`

<!-- question-notes:end -->
"""
    with path.open("a", encoding="utf-8") as f:
        if path.stat().st_size == 0:
            f.write("# 疑问知识点草稿\n\n本文件由 Question Notes hook 自动追加。整理进正式笔记后，可以把条目标记为已整理或删除。\n")
        f.write(block)


def handle_user_prompt(payload: dict[str, Any]) -> None:
    if not capture_is_enabled(payload):
        if not payload.get("turn_id"):
            exchange_local_turn(payload)
        write_invocation_log("skipped", reason="project_disabled_or_unconfigured", **project_log_fields(payload))
        return

    prompt = prompt_from_payload(payload)
    # 提交时先收录资料，包括没有附带问题的文件。收录失败不影响原有问答配对。
    config, project, error = read_project_config(payload)
    if (project and not error and read_bool(config.get("collect_materials"), True)
            and not is_do_not_capture_request(prompt)):
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("course_materials", Path(__file__).with_name("course_materials.py"))
            materials = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(materials)
            materials.collect(payload, project.parent, safe_cwd(payload), prompt)
        except Exception as exc:
            write_invocation_log("materials_failed", reason=type(exc).__name__)
    if not payload.get("turn_id"):
        # 普通聊天也开启新轮次，防止沿用上一条被中断的学习提问。
        if not prompt.strip() or is_do_not_capture_request(prompt):
            exchange_local_turn(payload)
            return
        turn_id = exchange_local_turn(payload, "local-" + uuid.uuid4().hex)
        if not turn_id:
            return
        payload = {**payload, "turn_id": turn_id}
    append_recent_prompt(payload, prompt)
    explicit_capture = is_explicit_capture_request(prompt)
    if not explicit_capture and not looks_like_learning_question(prompt):
        return
    pending_item = {
        "recorded_at": datetime.now().isoformat(timespec="seconds"),
        "session_id": payload.get("session_id"),
        "turn_id": payload.get("turn_id"),
        "cwd": payload.get("cwd"),
        "subject": project_capture_settings(payload)["project_subject"],
        "project_config": project_capture_settings(payload)["project_config"],
        "draft_path": str(draft_path(payload)),
        "prompt": normalize_text(prompt, 4000),
    }
    if explicit_capture:
        pending_item["capture_mode"] = "manual_nearby"
        pending_item["nearby_context"] = format_nearby_context(nearby_completed_turns(payload))
    append_jsonl(
        pending_path(),
        pending_item,
    )


def handle_stop(payload: dict[str, Any]) -> None:
    if not payload.get("turn_id"):
        local_id = exchange_local_turn(payload)
        if not local_id:
            return
        payload = {**payload, "turn_id": local_id}
    turn_id = str(payload.get("turn_id") or "")
    if turn_id and turn_id in seen_turns():
        return
    if not capture_is_enabled(payload):
        write_invocation_log("skipped", reason="project_disabled_before_stop", **project_log_fields(payload))
        return
    pending = best_pending(payload)
    if pending:
        explicit_capture = str(pending.get("capture_mode") or "") == "manual_nearby"
        if not explicit_capture and not looks_like_learning_question(str(pending.get("prompt") or "")):
            write_invocation_log("skipped", reason="pending_not_learning_question", **project_log_fields(payload))
        else:
            merged_payload = merge_payload_with_pending(payload, pending)
            if not capture_is_enabled(merged_payload):
                write_invocation_log("skipped", reason="project_disabled_before_stop", **project_log_fields(merged_payload))
                return
            append_markdown_draft(merged_payload, pending)
    else:
        recent_prompt = best_recent_prompt(payload) or {}
        prompt = normalize_text(str(recent_prompt.get("prompt") or ""), 4000)
        answer = assistant_answer_from_payload(payload)
        if prompt and should_capture_after_answer(prompt, answer):
            append_markdown_draft(
                payload,
                {
                    "recorded_at": datetime.now().isoformat(timespec="seconds"),
                    "session_id": payload.get("session_id") or recent_prompt.get("session_id"),
                    "turn_id": payload.get("turn_id") or recent_prompt.get("turn_id"),
                    "cwd": payload.get("cwd") or recent_prompt.get("cwd"),
                    "subject": project_capture_settings(payload)["project_subject"],
                    "project_config": project_capture_settings(payload)["project_config"],
                    "draft_path": str(draft_path(payload)),
                    "prompt": prompt,
                    "capture_mode": "answer_judged",
                },
            )
    append_recent_turn(payload)
    if turn_id:
        remember_seen(turn_id)


def main() -> int:
    write_invocation_log("start")
    raw_bytes = sys.stdin.buffer.read()
    try:
        raw = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raw = raw_bytes.decode("utf-8", errors="replace")
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {"hook_event_name": "unknown", "raw_stdin": raw}

    event_name = str(payload.get("hook_event_name") or payload.get("event") or payload.get("event_name") or "")
    normalized_event_name = re.sub(r"[^a-z]", "", event_name.lower())
    write_invocation_log(
        "parsed",
        raw_stdin_bytes=len(raw_bytes),
        event_name=event_name,
        normalized_event_name=normalized_event_name,
        payload_keys=sorted(str(key) for key in payload.keys()),
        payload_cwd=str(payload.get("cwd") or ""),
        session_id=str(payload.get("session_id") or ""),
        turn_id=str(payload.get("turn_id") or ""),
        **project_log_fields(payload),
    )
    if normalized_event_name in {"userpromptsubmit", "userprompt"}:
        handle_user_prompt(payload)
    elif normalized_event_name in {"stop", "turnend", "turnended"}:
        handle_stop(payload)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        try:
            path = error_log_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(f"{datetime.now().isoformat(timespec='seconds')} {type(exc).__name__}: {exc}\n")
        except Exception:
            pass
        raise SystemExit(0)
