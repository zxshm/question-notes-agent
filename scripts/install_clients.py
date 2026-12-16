"""将 Question Notes 安装到指定客户端，默认只预览，不改课程或用户设置。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from host_hook import EVENTS

ROOT = Path(__file__).resolve().parents[1]
CLIENTS = {
    "trae": (".trae", "hooks.json"),
    "qwen": (".qwen", "settings.json"),
    "gemini": (".gemini", "settings.json"),
    "codebuddy": (".codebuddy", "settings.json"),
    "cursor": (".cursor", "hooks.json"),
    "opencode": (".opencode", None),
}
TOOLS = ("course_materials.py", "capture_questions.py", "host_hook.py", "question_notes_status.py",
         "learning_file_index.py", "exam_file_inventory.py", "pdf_toc_extract.py", "validate_formal_notes.py")


def content(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def read_config(path):
    def unique(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError(f"配置存在重复字段 {k}，已停止")
            result[k] = v
        return result
    obj = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError(f"{path} 的顶层必须是对象")
    return obj


def entries(host, script):
    # Qwen 在 Windows 对带引号的字符串做二次解析，使用原生参数数组。
    args = ["-I", "-X", "utf8", script.as_posix(), host]
    exe = "python" if os.name == "nt" else "python3"
    if os.name == "nt":
        if any(ch in script.as_posix() for ch in '"$%`!\n\r'):
            raise ValueError("安装目录含不兼容的 Shell 特殊字符，请换用常规目录")
        command = f'{exe} -I -X utf8 "{script.as_posix()}" {host}'
    else:
        command = shlex.join([exe, *args])
    if host == "cursor":
        item = {"command": command}
    else:
        hook = {"type": "command", "command": command}
        if host == "qwen":
            hook.update(command=exe, args=args)
        item = {"hooks": [hook]}
    return {event: item for event in EVENTS[host]}


def skill_files(host):
    if host == "opencode":
        yield Path("plugins/question-notes.js"), (ROOT / "clients/opencode/question-notes.js").read_bytes()
    for p in sorted((ROOT / "skills").rglob("*")):
        if not p.is_file() or p.suffix not in (".md", ".py", ".png", ".yaml"):
            continue
        rel = p.relative_to(ROOT)
        if p.name == "SKILL.md":
            body = p.read_text(encoding="utf-8")
            lines = [s for s in body.splitlines() if not s.startswith("在 Claude Code 中，以下命令")]
            body = "\n".join(lines) + "\n"
            body = body.replace("优先使用当前工作目录下的 `电磁场易混知识点整理.md`。",
                                "优先读取本课程配置的 formal_notes，缺省时查找 `知识点整理.md`。")
            if "$PLUGIN_ROOT" in body:
                guide = ("下文的 `$PLUGIN_ROOT` 是本客户端 skills 目录中的 question-notes 目录，"
                         "在当前技能目录的同级查找。执行前先替换成实际路径，路径保留引号。")
                body = body.replace("\n# ", "\n" + guide + "\n\n# ", 1)
                body = body.replace("在非插件环境下，把 `$PLUGIN_ROOT` 替换为插件根目录。", "")
            yield rel, body.encode()
        else:
            yield rel, p.read_bytes()
    for name in TOOLS:
        yield Path("skills/question-notes/scripts") / name, (ROOT / "scripts" / name).read_bytes()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        file.write(data)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def safe(base, name):
    path = base / name
    if not path.resolve().is_relative_to(base) or path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"拒绝越界路径或非普通文件 {path}")
    return path


def plan(host, parent, remove=False, user=False):
    folder, settings = CLIENTS[host]
    if user:
        folder = {"trae": ".trae-cn", "opencode": ".config/opencode"}.get(host, folder)
    base = (parent / folder).resolve()
    if not base.is_relative_to(parent.resolve()):
        raise ValueError("客户端目录指向项目之外")
    record = safe(base, "question-notes.install.json")
    prior = read_config(record) if record.exists() else {}
    if remove and not prior:
        return {}
    if prior and prior.get("host") != host:
        raise ValueError(f"安装记录不匹配 {record}")
    old = prior.get("files", {})
    wanted = {} if remove else {p.as_posix(): data for p, data in skill_files(host)}
    writes = {}
    for name in sorted(set(old) | set(wanted)):
        parts = Path(name).parts
        allowed_plugin = host == "opencode" and name == "plugins/question-notes.js"
        if not allowed_plugin and (len(parts) < 3 or parts[0] != "skills" or not parts[1].startswith("question-notes") or ".." in parts):
            raise ValueError("安装记录包含非法路径")
        path = safe(base, name)
        data = path.read_bytes() if path.exists() else None
        if data is not None and (name not in old or digest(data) != old[name]):
            raise ValueError(f"保留已有文件或用户修改，未执行安装或卸载 {path}")
        if data != wanted.get(name):
            writes[path] = wanted.get(name)

    info = {"host": host, "files": {k: digest(v) for k, v in wanted.items()}}
    if settings:
        path = safe(base, settings)
        exists = path.exists()
        conf = read_config(path) if exists else {}
        original = content(conf)
        info["created"] = prior.get("created", not exists)
        info["had_hooks"] = prior.get("had_hooks", "hooks" in conf)
        info["had_version"] = prior.get("had_version", "version" in conf)
        if host in ("cursor", "trae") and conf.get("version", 1) != 1:
            raise ValueError("未知的钩子配置版本")
        hooks = conf.setdefault("hooks", {})
        if not isinstance(hooks, dict):
            raise ValueError("已有 hooks 字段格式异常")
        current = entries(host, base / "skills/question-notes/scripts/host_hook.py")
        info["entries"] = current
        info["existing_events"] = prior.get("existing_events", list(set(current).intersection(hooks)))
        for key, entry in current.items():
            items = hooks.setdefault(key, [])
            if not isinstance(items, list):
                raise ValueError(f"已有 {key} 不是数组")
            previous = prior.get("entries", {}).get(key)
            if previous and previous in items:
                items.remove(previous)
            if any("host_hook.py" in json.dumps(it) and "question-notes" in json.dumps(it) for it in items):
                raise ValueError(f"已有 Question Notes 钩子，请先检查 {path}")
            if not remove:
                items.append(entry)
            elif not items and key not in info["existing_events"]:
                del hooks[key]
        if host in ("cursor", "trae") and not remove:
            conf.setdefault("version", 1)
        if remove and not hooks:
            if not info["had_hooks"]:
                conf.pop("hooks")
        if remove and not info["had_version"] and host in ("cursor", "trae"):
            conf.pop("version", None)
        if content(conf) != original:
            writes[path] = None if not conf and info["created"] else content(conf)
    if remove or info != prior:
        writes[record] = None if remove else content(info)
    return writes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hosts", choices=sorted(CLIENTS), nargs="+")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--project", type=Path, help="课程根目录")
    scope.add_argument("--user", action="store_true", help="当前用户的客户端目录")
    parser.add_argument("--remove", action="store_true", help="仅移除本工具安装且未改动的内容")
    parser.add_argument("--apply", action="store_true", help="实际写入，默认只预览")
    args = parser.parse_args()
    parent = (Path.home() if args.user else args.project).resolve(strict=True)
    if not parent.is_dir():
        parser.error("需要已存在的目录")
    changes = {}
    for host in dict.fromkeys(args.hosts):
        edits = plan(host, parent, args.remove, args.user)
        print(host, "计划变更文件数", len(edits))
        changes.update(edits)
    if args.apply:
        for path, data in changes.items():
            write(path, data)
        print("完成，未改动课程开关和已有笔记。")
    else:
        print("仅预览，实际修改需添加 --apply。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"安装操作停止：{exc}")
