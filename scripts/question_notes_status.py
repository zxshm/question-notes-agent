#!/usr/bin/env python3
"""查看疑问草稿文件中待整理条目的数量。"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any


CONFIG_FILE_NAME = ".question-notes.json"
TRUE_VALUES = {"1", "true", "yes", "on", "y", "启用", "是", "真"}
FALSE_VALUES = {"0", "false", "no", "off", "n", "禁用", "否", "假"}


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


def read_project_config(cwd: Path) -> tuple[dict[str, Any], Path | None, str]:
    config_path = find_project_config(cwd)
    if not config_path:
        return {}, None, ""
    try:
        value = json.loads(config_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return {}, config_path, f"{type(exc).__name__}: {exc}"
    if not isinstance(value, dict):
        return {}, config_path, "配置文件顶层必须是 JSON 对象"
    return value, config_path, ""


def resolve_draft_path(cwd: Path, explicit: str | None) -> tuple[Path, dict[str, Any], Path | None, str]:
    if explicit:
        return Path(explicit), {}, None, ""

    config, config_path, config_error = read_project_config(cwd)
    if not config_error:
        configured_draft = config.get("draft") or config.get("draft_file")
        if configured_draft:
            draft = Path(str(configured_draft)).expanduser()
            if not draft.is_absolute():
                draft = (config_path.parent if config_path else cwd) / draft
            return draft, config, config_path, config_error

    return cwd / "疑问知识点草稿.md", config, config_path, config_error


def main() -> int:
    parser = argparse.ArgumentParser(description="查看 Question Notes 草稿状态")
    parser.add_argument("--cwd", default=".", help="工作目录")
    parser.add_argument("--draft", default=None, help="草稿文件路径")
    args = parser.parse_args()

    cwd = Path(args.cwd).resolve()
    draft, config, config_path, config_error = resolve_draft_path(cwd, args.draft)
    default_enabled = read_bool(os.environ.get("QUESTION_NOTES_DEFAULT_ENABLED"), False)
    enabled = default_enabled
    if config_path and not config_error:
        enabled = read_bool(config.get("enabled"), True)
    if config_error:
        enabled = False

    print(f"工作目录：{cwd}")
    print(f"项目配置：{config_path if config_path else '未找到'}")
    if config_error:
        print(f"配置错误：{config_error}")
    print(f"自动记录：{'已启用' if enabled else '未启用'}")

    if not draft.exists():
        print(f"草稿文件不存在：{draft}")
        return 0

    text = draft.read_text(encoding="utf-8")
    pending = len(re.findall(r'status="待整理"', text))
    done = len(re.findall(r'status="已整理"', text))
    total = len(re.findall(r"question-notes:begin", text))

    print(f"草稿文件：{draft}")
    print(f"总条目：{total}")
    print(f"待整理：{pending}")
    print(f"已整理：{done}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
