#!/usr/bin/env python3
"""只读检查正式知识点笔记的 Obsidian Markdown 与公式结构。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Issue:
    line: int
    code: str
    message: str


def blank(text: str) -> str:
    """遮盖字面内容，同时保留换行和原始字符位置。"""
    return re.sub(r"[^\n]", " ", text)


def escaped(text: str, pos: int) -> bool:
    start = pos
    while start > 0 and text[start - 1] == "\\":
        start -= 1
    return (pos - start) % 2 == 1


def mask_code(text: str, issues: list[Issue]) -> tuple[str, str]:
    """返回排除围栏的表格文本，以及进一步排除行内代码的数学文本。"""
    lines = text.splitlines(keepends=True)
    marker = ""
    width = 0
    opened = 0
    for i, line in enumerate(lines):
        fence = re.match(r"^\s*(?:>\s*)*(`{3,}|~{3,})(.*)$", line.rstrip("\r\n"))
        if marker:
            lines[i] = blank(line)
            if fence and fence[1][0] == marker and len(fence[1]) >= width and not fence[2].strip():
                marker = ""
        elif fence:
            marker, width, opened = fence[1][0], len(fence[1]), i + 1
            lines[i] = blank(line)
    if marker:
        issues.append(Issue(opened, "code-fence", "代码围栏未闭合"))
    visible = "".join(lines)
    visible = re.sub(r"<!--[\s\S]*?-->", lambda m: blank(m[0]), visible)
    mathematical = re.sub(
        r"(`+)([^\n]*?)\1(?!`)", lambda m: blank(m[0]), visible
    )
    return visible, mathematical


def check_latex(body: str, offset: int, text: str, issues: list[Issue]) -> None:
    braces: list[int] = []
    for pos, char in enumerate(body):
        if escaped(body, pos):
            continue
        if char == "{":
            braces.append(pos)
        elif char == "}":
            if braces:
                braces.pop()
            else:
                issues.append(Issue(text.count("\n", 0, offset + pos) + 1, "math-brace", "公式出现多余的右大括号"))
    if braces:
        issues.append(Issue(text.count("\n", 0, offset + braces[0]) + 1, "math-brace", "公式大括号未闭合，可能存在截断"))

    environments: list[str] = []
    for match in re.finditer(r"\\(begin|end)\{([^{}]+)\}", body):
        if match[1] == "begin":
            environments.append(match[2])
        elif environments and environments[-1] == match[2]:
            environments.pop()
        else:
            issues.append(Issue(text.count("\n", 0, offset + match.start()) + 1, "math-environment", "LaTeX 环境结束标记与开始标记不匹配"))
    if environments:
        issues.append(Issue(text.count("\n", 0, offset) + 1, "math-environment", "LaTeX 环境未闭合：" + "、".join(environments)))


def table_cells(line: str) -> list[str]:
    line = line.strip()
    boundaries = [-1] + [pos for pos, char in enumerate(line) if char == "|" and not escaped(line, pos)] + [len(line)]
    cells = [line[left + 1:right] for left, right in zip(boundaries, boundaries[1:])]
    if cells and not cells[0].strip():
        cells.pop(0)
    if cells and not cells[-1].strip():
        cells.pop()
    return cells


def inspect_text(text: str) -> tuple[list[Issue], list[dict], int]:
    issues: list[Issue] = []
    tables, visible = mask_code(text, issues)
    formulas: list[dict] = []
    outside = list(visible)
    pos = 0
    while pos < len(visible):
        if visible[pos] != "$" or escaped(visible, pos):
            pos += 1
            continue
        size = 2 if visible.startswith("$$", pos) else 1
        end = pos + size
        while end < len(visible):
            if size == 1 and visible[end] == "\n":
                break
            if visible.startswith("$" * size, end) and not escaped(visible, end):
                if size == 2 or not visible.startswith("$$", end):
                    break
            end += 1
        closed = end < len(visible) and visible.startswith("$" * size, end)
        if not closed:
            issues.append(Issue(text.count("\n", 0, pos) + 1, "math-delimiter", "独立公式的 $$ 未闭合" if size == 2 else "行内公式的 $ 未在同一行闭合"))
            outside[pos:pos + size] = " " * size
            pos += size
            continue
        body = visible[pos + size:end]
        line = text.count("\n", 0, pos) + 1
        if not body.strip():
            issues.append(Issue(line, "empty-math", "公式内容为空"))
        if size == 2:
            before = visible[visible.rfind("\n", 0, pos) + 1:pos]
            after = visible[end + 2:visible.find("\n", end + 2) if "\n" in visible[end + 2:] else len(visible)]
            open_line_end = visible.find("\n", pos + 2)
            open_tail = visible[pos + 2:open_line_end if open_line_end >= 0 else len(visible)]
            close_head = visible[visible.rfind("\n", 0, end) + 1:end]
            if before.strip() or after.strip() or open_tail.strip() or close_head.strip():
                issues.append(Issue(line, "display-layout", "独立公式的 $$ 应独占行，与正文分开"))
        check_latex(body, pos + size, text, issues)
        formulas.append({"line": line, "display": size == 2, "latex": body})
        outside[pos:end + size] = blank(visible[pos:end + size])
        pos = end + size

    outside_text = "".join(outside)
    for match in re.finditer(r"(?<!\\)\\[()\[\]]", outside_text):
        issues.append(Issue(text.count("\n", 0, match.start()) + 1, "legacy-math", "聊天公式分隔符应改为 Obsidian 的 $ 或 $$"))
    for match in re.finditer(r"\\(?:begin|end)\{", outside_text):
        issues.append(Issue(text.count("\n", 0, match.start()) + 1, "unwrapped-math", "LaTeX 环境位于公式分隔符之外"))
    for match in re.finditer(r":codex-file-citation\{|(?:cite|filecite|filenav|image|i|entity|video|forecast)\b", visible):
        issues.append(Issue(text.count("\n", 0, match.start()) + 1, "chat-artifact", "聊天专用引用应替换为已核实的普通链接或来源说明"))
    for match in re.finditer(r"(?m)^\s*(?:…+|\.{3,})[（(]已截断[）)]\s*$", visible):
        issues.append(Issue(text.count("\n", 0, match.start()) + 1, "truncated", "正式笔记残留截断标记，应核对原文或明确记录待核对事项"))
    if "\ufffd" in text or "\x00" in text:
        issues.append(Issue(1, "encoding-content", "文件含替换字符或空字符，需要核对编码及原文"))

    rows = tables.splitlines()
    table_count = 0
    for index, line in enumerate(rows):
        cells = table_cells(line)
        if "|" not in line or not cells or not all(re.fullmatch(r"\s*:?-{3,}:?\s*", cell) for cell in cells):
            continue
        table_count += 1
        width = len(cells)
        candidates = [index - 1] if index else []
        next_row = index + 1
        while next_row < len(rows) and rows[next_row].strip() and "|" in rows[next_row]:
            candidates.append(next_row)
            next_row += 1
        for row in candidates:
            if len(table_cells(rows[row])) != width:
                issues.append(Issue(row + 1, "table-columns", "表格列数不一致；检查公式或行内代码中的未转义竖线"))
    return sorted(issues, key=lambda item: (item.line, item.code)), formulas, table_count


def select_files(cwd: Path, explicit: list[str] | None) -> list[Path]:
    if explicit:
        return [(Path(name).expanduser() if Path(name).expanduser().is_absolute() else cwd / Path(name).expanduser()).resolve() for name in explicit]
    config_path = next((parent / ".question-notes.json" for parent in (cwd, *cwd.parents) if (parent / ".question-notes.json").is_file()), None)
    if config_path:
        config = json.loads(config_path.read_text(encoding="utf-8-sig"))
        if not isinstance(config, dict):
            raise ValueError("项目配置的顶层必须是 JSON 对象")
        name = config.get("formal_notes")
        if name:
            if not isinstance(name, str):
                raise ValueError("formal_notes 必须是文件路径字符串")
            target = Path(name).expanduser()
            return [(target if target.is_absolute() else config_path.parent / target).resolve()]
    candidates = [cwd / "知识点整理.md", cwd / "电磁场易混知识点整理.md"]
    return [next((path for path in candidates if path.is_file()), candidates[0]).resolve()]


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cwd", default=".", help="项目工作目录")
    parser.add_argument("--file", action="append", help="正式笔记路径，可重复传入；相对当前项目目录解析")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结构检查结果")
    args = parser.parse_args()
    try:
        files = select_files(Path(args.cwd).expanduser().resolve(), args.file)
    except (OSError, ValueError) as exc:
        print("配置错误：" + str(exc), file=sys.stderr)
        return 2
    results = []
    for path in files:
        try:
            text = path.read_bytes().decode("utf-8-sig")
            issues, formulas, tables = inspect_text(text)
        except (OSError, UnicodeError) as exc:
            issues, formulas, tables = [Issue(1, "file-read", "无法按 UTF-8 读取文件：" + str(exc))], [], 0
        results.append({"file": str(path), "ok": not issues, "math_count": len(formulas), "table_count": tables, "issues": [asdict(issue) for issue in issues]})
    ok = all(item["ok"] for item in results)
    if args.json:
        print(json.dumps({"ok": ok, "files": results}, ensure_ascii=False, indent=2))
    else:
        for item in results:
            print(f"文件：{item['file']}")
            print(f"公式：{item['math_count']}；表格：{item['table_count']}；问题：{len(item['issues'])}")
            for issue in item["issues"]:
                print(f"  第{issue['line']}行 [{issue['code']}] {issue['message']}")
        print("结构检查通过；仍需核对公式含义、来源与实际渲染。" if ok else "结构检查未通过；本脚本未修改文件。")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
