#!/usr/bin/env python3
"""用不同学科笔记与已发生的坏格式验证只读检查器。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from validate_formal_notes import inspect_text, select_files


class FormalNotesTests(unittest.TestCase):
    def assert_valid(self, text: str) -> None:
        issues, _, _ = inspect_text(text)
        self.assertEqual([], issues)

    def test_dsp_note_accepts_math_and_tables(self) -> None:
        self.assert_valid(r"""# 逆变换

序列为 $a^n u(n)$。

$$
\begin{aligned}
X(z)&=\sum_{n=0}^{\infty}a^n z^{-n}\\[6pt]
&=\frac{z}{z-a}.
\end{aligned}
$$

| 收敛域 | 序列 |
|---|---|
| $\lvert z\rvert>\lvert a\rvert$ | $a^nu(n)$ |
""")

    def test_other_subject_and_escaped_currency(self) -> None:
        self.assert_valid(r"""# 电磁场

散度关系为 $\nabla\cdot\mathbf{D}=\rho_v$，费用为 \$5。

$$
\mathbf{E}=\begin{cases}0,&r<R,\\kr^{-2},&r\ge R.\end{cases}
$$
""")

    def test_programming_literals_are_not_treated_as_math(self) -> None:
        self.assert_valid(r"""# 程序说明

字面量 `\(x\)` 与 `$HOME` 不是这里的数学公式。

```python
value = '$unclosed'
example = r'\[fragment'
artifact = ':codex-file-citation{example}'
```

~~~text
……（已截断）
~~~
""")

    def test_chat_delimiters_and_artifacts_fail(self) -> None:
        issues, _, _ = inspect_text(r"中文 \(x(n)\) :codex-file-citation{path='x'}")
        self.assertTrue(any(issue.code == "legacy-math" for issue in issues))
        self.assertTrue(any(issue.code == "chat-artifact" for issue in issues))

    def test_truncated_formula_and_environment_fail(self) -> None:
        text = "$$\n\\begin{aligned}\nX(z)=\\frac{1}{z-a\n\\end{align\n$$\n\n……（已截断）\n"
        issues, _, _ = inspect_text(text)
        codes = {issue.code for issue in issues}
        self.assertTrue({"math-brace", "math-environment", "truncated"}.issubset(codes))

    def test_unclosed_delimiters_and_fences_fail(self) -> None:
        for text in ["公式 $x(n)\n", "$$\nx(n)\n", "```python\nprint(1)\n"]:
            with self.subTest(text=text):
                self.assertTrue(inspect_text(text)[0])

    def test_display_delimiters_stand_alone(self) -> None:
        self.assertTrue(inspect_text("$$x(n)$$\n")[0])
        self.assert_valid("$$\nx(n)\n$$\n")

    def test_absolute_value_must_not_split_table(self) -> None:
        bad = "| 条件 | 说明 |\n|---|---|\n| $|z|<1$ | 内部 |\n"
        issues, _, _ = inspect_text(bad)
        self.assertTrue(any(issue.code == "table-columns" for issue in issues))
        self.assert_valid(bad.replace("$|z|<1$", r"$\lvert z\rvert<1$"))
        self.assert_valid(bad.replace("$|z|<1$", r"$\|z\|<1$"))

    def test_ancestor_config_selects_custom_subject_note(self) -> None:
        with tempfile.TemporaryDirectory(prefix="question-notes-format-") as temporary:
            root = Path(temporary)
            (root / ".question-notes.json").write_text(json.dumps({"formal_notes": "笔记/控制原理.md"}), encoding="utf-8")
            child = root / "课件"
            child.mkdir()
            self.assertEqual([root / "笔记/控制原理.md"], select_files(child, None))
            self.assertEqual([child / "自选.md"], select_files(child, ["自选.md"]))

    def test_cli_checks_multiple_projects_without_writing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="question-notes-format-") as temporary:
            root = Path(temporary)
            good = root / "数字信号处理.md"
            bad = root / "电磁场.md"
            good.write_text("# 公式\n\n$x(n)$\n", encoding="utf-8")
            bad.write_text(r"\[E=\frac{U}{d}\]", encoding="utf-8")
            before = {path.name: path.read_bytes() for path in root.iterdir()}
            result = subprocess.run([sys.executable, str(Path(__file__).with_name("validate_formal_notes.py")), "--cwd", str(root), "--file", good.name, "--file", bad.name, "--json"], capture_output=True, check=False)
            self.assertEqual(1, result.returncode)
            report = json.loads(result.stdout.decode("utf-8"))
            self.assertTrue(report["files"][0]["ok"])
            self.assertFalse(report["files"][1]["ok"])
            self.assertEqual(before, {path.name: path.read_bytes() for path in root.iterdir()})

    def test_cli_rejects_non_utf8(self) -> None:
        with tempfile.TemporaryDirectory(prefix="question-notes-format-") as temporary:
            path = Path(temporary) / "非UTF8.md"
            path.write_bytes("中文".encode("gbk"))
            result = subprocess.run([sys.executable, str(Path(__file__).with_name("validate_formal_notes.py")), "--file", str(path), "--json"], capture_output=True, check=False)
            self.assertEqual(1, result.returncode)
            self.assertEqual("file-read", json.loads(result.stdout.decode("utf-8"))["files"][0]["issues"][0]["code"])


if __name__ == "__main__":
    unittest.main()
