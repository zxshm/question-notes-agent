"""只将指定的运行代码、技能和文档装入发行包，不遍历用户数据目录。"""

from pathlib import Path
import json
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
sys.path.insert(0, str(Path(__file__).resolve().parent))
from install_clients import ROOT, TOOLS


def build(target, entries):
    with ZipFile(target, "w") as archive:
        for name, src in sorted(entries.items()):
            info = ZipInfo(name)
            info.compress_type = ZIP_DEFLATED
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            data = src.read_bytes()
            if name == ".codex-plugin/plugin.json":
                # 保留本机 Codex 的缓存版本号，发行包使用公开版本号。
                config = json.loads(data)
                config["version"] = "0.5.0"
                data = (json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode()
            archive.writestr(info, data)
    with ZipFile(target) as archive:
        assert archive.testzip() is None
        print(target.name, len(archive.namelist()), "个文件")


def main():
    out = ROOT / "releases"
    out.mkdir(exist_ok=True)
    skill = "skills/question-notes/SKILL.md"
    short = ROOT / "clients/chatgpt" / skill
    build(out / "Question-Notes-ChatGPT.zip", {"question-notes/SKILL.md": short})
    files = [
        "LICENSE", "kimi.plugin.json", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
        ".codex-plugin/plugin.json", "hooks/capture.sh", "hooks/hooks.json",
        "clients/opencode/question-notes.js", "clients/chatgpt/plugin.json", "clients/chatgpt/" + skill,
        "docs/课程资料自动整理.md", "docs/多平台使用说明.md", "docs/Claude-Code.md", "scripts/install_clients.py",
        *("scripts/" + name for name in TOOLS),
    ]
    entries = {name: ROOT / name for name in files}
    for p in (ROOT / "skills").rglob("*"):
        if p.is_file() and not p.is_symlink() and p.suffix in (".py", ".md", ".yaml", ".png") and not p.name.startswith("test_"):
            entries[p.relative_to(ROOT).as_posix()] = p
    for name, p in entries.items():
        if not p.resolve().is_relative_to(ROOT):
            raise ValueError(f"文件不属于插件目录 {name}")
        if name.endswith(".json"):
            json.loads(p.read_text(encoding="utf-8"))
    build(out / "Question-Notes-0.5.0.zip", entries)


if __name__ == "__main__":
    main()
