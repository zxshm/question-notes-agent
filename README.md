<div align="center">

# Question Notes · Agent 学习插件

**平时记下没听懂的地方，考前找回那一页、那道题。**

[看完整演示](https://github.com/zxshm/question-notes-agent/releases/download/v0.5.0/Question.Notes.mp4)　·　[按平台安装](docs/安装指南.md)　·　[跟着体验课试一次](examples/体验课/README.md)　·　[常见问题](#常见问题)

[![点击查看完整演示。从按课程存资料、对照课件讲解到安排期末复习。](docs/assets/preview.gif)](https://github.com/zxshm/question-notes-agent/releases/download/v0.5.0/Question.Notes.mp4)

**[下载 2 分 15 秒原片](https://github.com/zxshm/question-notes-agent/releases/download/v0.5.0/Question.Notes.mp4)**　·　[静态封面](docs/assets/demo.jpg)　·　[MIT 开源](LICENSE)

</div>

上课时你问过「图里明明有五个点，怎么只算四个间隔？」两个月后，复习到这一章，记得自己没弄明白，已经想不起当时看的哪张图。

Question Notes 装在你常用的学习助手里。**平时，它把课件、习题、试卷和教材分门别类存在这门课里，记下你卡住的地方。期末，它能从这些材料里找到那张图、对应的原题和你上次问过的问题。**

先看看你现在需要什么。刚收到一批文件，可以从[整理课程](#资料发过来以后)开始。明天就考试，可以直接看[最后一小时](#考前只剩一小时)。想先试用，有一套[不含个人资料的体验课](#拿一门课试试)。

## 拿一门课试试

| 你现在想做什么 | 从这里开始 |
| --- | --- |
| 先看看整理完是什么样 | [打开体验课，直接对照 3 份模拟卷和复习结果](examples/体验课/README.md) |
| 在电脑上自动保存和记录 | [下载本地插件](https://github.com/zxshm/question-notes-agent/releases/download/v0.5.0/Question-Notes-0.5.0.zip) · [选择安装方式](#安装到你的客户端) |
| 在 ChatGPT 里试用 | [下载单独的技能包](https://github.com/zxshm/question-notes-agent/releases/download/v0.5.0/Question-Notes-ChatGPT.zip) · [没有上传入口也可以这样用](docs/安装指南.md#chatgpt) |

安装后，[下载这 7 份原创材料](https://github.com/zxshm/question-notes-agent/releases/download/v0.5.0/Question-Notes-Sample.zip)，解压后交给助手。在本地客户端，请先[启用一门课](docs/安装指南.md#启用一门课)。第一句话可以直接复制。

```text
这是同一门课的 7 份材料。先按类型整理好，再只看三份期末卷。
哪一节三年都考过？请列出原卷题号、题型、教材小节和对应的课件页。
把老师提过的范围和我自己的疑问分开，找不到出处的就写待核对。
```

你可以自己核对答案。三份卷子里的第 4、7、2 题都能追到教材 § 2.3，精简课件对应第 2 页。[看完整对照表](examples/体验课/README.md#第三次查清楚考点从哪来)

## 资料发过来以后

课件在班群，习题在下载目录，往年的卷子又是同学单独发来的。用本地版时，在这门课的对话里发一次可读取的文件，或给出本机路径。插件会把**文件副本**放进课程目录，自动更新可点击的资料清单。

```text
数字信号处理/
├── .question-notes.json
├── 课程资料/
│   ├── 课件/第二章采样课件.pptx
│   ├── 习题/课后习题.md
│   ├── 试卷/
│   │   ├── 2023 年期末试卷.md
│   │   ├── 2024 年期末试卷.md
│   │   └── 2025 年期末试卷.md
│   ├── 教材/教材节选.md
│   ├── 笔记/最后一讲课堂笔记.md
│   └── 资料清单.md
└── 疑问知识点草稿.md
```

- **原件移走了**　只要副本已保存，从清单仍能打开。搬电脑时带走整个课程文件夹。
- **同一个文件发了两次**　同一来源、内容没变，只收一份。改过的新版本会另存，避免覆盖。
- **名字只有“扫描件 01”**　分不清的先放进 `待确认`。可以直接说“把扫描件 01 归到试卷”。
- **只记得一句话**　可以让助手建立本地索引，按词找出候选文件和页码，再回到原页核实。扫描版可能需要 OCR。

[文件识别、去重和迁移规则](docs/课程资料自动整理.md)　·　[文件索引与扫描件说明](skills/question-notes-file-index/SKILL.md)

## 平时学到哪儿就记到哪儿

### 对着老师的课件讲

> 从第 2 页接着讲。我数到五个采样点，为什么中间只有四个间隔？先指给我看横轴上的位置，等我说懂了再翻页。

可以要求助手沿用课件里的符号，分清老师原来画的图和补充示意。课件和试卷都有时，还可以让它先拟一份讲解顺序，每讲完一项就更新进度。下次打开同一门课，按进度找到上次停下来的地方。

### 从一句追问到一页笔记

在支持自动记录的客户端里，学习问题先进入疑问草稿。学完一章，再让助手合并同一件事的不同问法，保留原来困惑的原因。正式笔记使用 Markdown，可以放进 Obsidian。

<details>
<summary><b>展开看一条笔记怎么整理</b></summary>

| 留下的内容 | 体验课示例 |
| --- | --- |
| 我问过什么 | 横轴从 0 到 8，为什么有五个点？起点算一次吗？ |
| 当时容易弄混的地方 | 我把采样点的个数当成了相邻的间隔数。 |
| 下次先检查什么 | 先看横轴单位，再确认起点和终点是否都取。 |
| 回到哪里看 | 第二章采样课件第 2 页，教材 § 2.3，2024 年卷第 7 题。 |
| 怎么确认自己会了 | 把间隔改成 4 毫秒，合上笔记，自己标一次。 |

试着说“把这周的疑问按章节归并，保留我的原问题，标出还需要再做的题。不要把我听过的内容都标成已掌握。”

</details>

## 考前只剩一小时

这时候，最有用的是知道**先翻哪一页，为什么先看它，做完哪道题就能检查自己会没会**。

![示例复习安排。根据课堂范围、三份模拟卷和个人疑问，先复习信号采样，再回看卷积。](docs/assets/plan.jpg)

### 先把三件事分开

| 依据 | 体验课里能查到什么 | 从哪里核对 |
| --- | --- | --- |
| 老师划了什么 | 信号采样和离散卷积。数字滤波未明确提到。 | [最后一讲的课堂笔记](examples/体验课/材料/最后一讲课堂笔记.md) |
| 卷子考过什么 | 采样出现在 3 份卷子里，卷积 2 份，滤波 1 份。 | [2023 年卷](examples/体验课/材料/2023%20年期末试卷.md) · [2024 年卷](examples/体验课/材料/2024%20年期末试卷.md) · [2025 年卷](examples/体验课/材料/2025%20年期末试卷.md) |
| 自己卡在哪儿 | 三个问题都在问采样点和间隔。 | 课堂笔记中的个人疑问、自己的疑问草稿 |

同一个知识点可以换成选择、作图、简答三种问法。请助手列出原题号，对照教材小节，再按不同试卷的份数统计。同一套卷子的照片和 PDF 要先核对去重。这里的数字全部来自体验课模拟资料，历年频次不能保证今年的命题范围。

### 再把一小时排到具体页码和题号

- **00–10 分钟**　打开[教材 § 2.3](examples/体验课/材料/教材节选.md)和课件第 2 页，遮住讲解，自己先数一遍。
- **10–40 分钟**　按选择、作图、简答的顺序重做 2023 年第 4 题、2024 年第 7 题和 2025 年第 2 题。
- **40–60 分钟**　拍下做错的那一步，回到之前的疑问，再拿[课后习题](examples/体验课/材料/课后习题.md)换条件自测。没过的地方留到明天。

<details>
<summary><b>复制给助手 · 换成自己的课，怎么问？</b></summary>

```text
我今晚只有一小时。先找这门课已收录的历年卷、老师划的范围和我的疑问草稿。
按教材章节列出常考题型。每个判断注明年份、题号、页码，残卷标清缺失部分。
分开写老师明确要求、历年统计和个人薄弱点。相同试卷的多个版本只算一次。
给我一张能照着执行的清单，标出每一步花多久、翻到哪里、做哪一题。
最后按我的错因换一道题，等我作答再给提示。把没弄懂的地方留到下次。
```

</details>

<details>
<summary><b>考前最后一眼 · 只看还没弄懂的分支</b></summary>

```mermaid
mindmap
  root((数字信号处理))
    信号采样
      已复习 横轴与单位
      待自测 两个端点都取
    离散卷积
      明天复习 翻转与平移
      回到 2025 年第 6 题
    数字滤波
      核对本学期要求
```

可以直接说“把这章画成思维导图。保留还要复习的分支，每个分支给一个能回去看的题号”。

</details>

## 安装到你的客户端

先选平时已经在用的客户端。**本地自动归档需要客户端提供可读文件路径，并允许插件在课程目录写入。** 普通聊天网页和同名代码客户端的能力有差别。

| 平台 | 安装方法 | 注意事项 |
| --- | --- | --- |
| [千问 Qwen Code](docs/安装指南.md#qwen-code) | 项目安装器 `qwen` | 在课程目录启动 |
| [Kimi Code CLI](docs/安装指南.md#kimi-code-cli) | `/plugins install` 加载插件目录 | 选择有 `kimi.plugin.json` 的文件夹 |
| [腾讯 CodeBuddy Code](docs/安装指南.md#codebuddy-code) | 项目安装器 `codebuddy` | 检查项目钩子 |
| [Claude Code](docs/安装指南.md#claude-code) | 临时加载或本地插件市场 | Windows 需能使用 Git Bash |
| [Codex](docs/安装指南.md#codex) | 从 GitHub 添加插件市场 | 已安装用户可以沿用原配置 |
| [Gemini CLI](docs/安装指南.md#gemini-cli) | 项目安装器 `gemini` | 检查项目设置 |
| [OpenCode](docs/安装指南.md#opencode) | 本地 JavaScript 插件 | 验证过 1.x，尚未验证 2.x |
| [TRAE IDE](docs/安装指南.md#trae-ide) · [Cursor](docs/安装指南.md#cursor) | 项目安装器 `trae` 或 `cursor` | 已验证配置和事件回放，图形界面待验收 |
| [ChatGPT](docs/安装指南.md#chatgpt) | 独立技能 ZIP 或粘贴学习指令 | 可整理当前附件，无本地自动归档 |

本地记录、归档和清单工具需要 Python 3.10 或更高版本。现有客户端实测主要在 Windows 完成。[查看具体版本和验证范围](docs/多平台使用说明.md)

<details>
<summary><b>装好以后，怎么知道它真的在工作？</b></summary>

在你信任的课程根目录新建 `.question-notes.json`。已经有配置时，请保留原有字段。

```json
{
  "enabled": true,
  "subject": "数字信号处理",
  "collect_materials": true
}
```

1. 打开课程目录，重新开始会话。发一份课件并问一个具体问题。
2. 在 `课程资料/课件/` 中直接打开文件，再从 `资料清单.md` 打开一次。
3. 回答结束后查看 `疑问知识点草稿.md`。若只有草稿，检查客户端是否传入本机文件路径。

[查看详细步骤和手动收录命令](docs/安装指南.md#没有自动存文件怎么办)

</details>

## 常见问题

<details>
<summary><b>发过去的每句话都会写进正式笔记吗？</b></summary>

本地自动记录先保存符合条件的学习疑问。简短聊天通常不会写进草稿，部分客户端会保留近期上下文供手动摘录。要整理正式笔记时，再让助手按章节合并并核对。单次跳过可以明确说“不要记录”。

</details>

<details>
<summary><b>文件会上传到这个开源仓库吗？能只记问题、不保存文件吗？</b></summary>

插件不会主动把课程文件上传到这个仓库。你发给在线模型的内容仍由所用客户端处理。请避免将私人资料、草稿、数据库和本机设置提交到公开仓库。

只想跳过当前文件，可以说“不要收录”。长期关闭文件归档用 `"collect_materials": false`，整门课暂停记录用 `"enabled": false`。已保存的材料仍会保留。

</details>

<details>
<summary><b>旧文件、网盘链接和扫描版怎么办？</b></summary>

插件不会倒查聊天历史或自行下载网盘链接。只有路径的旧清单可以[迁移仍能打开的文件](docs/课程资料自动整理.md)。已失效的原件需要重新提供。能归档不等于能识别正文。旧版 PPT 建议先转 PPTX 或 PDF，扫描件需要合适的 OCR 工具，重要公式和题号应回到原图核对。

</details>

<details>
<summary><b>换了助手，能接着上一节课吗？</b></summary>

支持本地文件的客户端可以共用同一份课程资料、正式笔记和进度文件。各平台的聊天历史不会自动同步。请让新会话先读取课程里的进度和待复习清单。普通网页可以手动上传上次导出的笔记。

</details>

## 想了解实现或参与改进

项目把学习过程拆成七项技能。可以直接打开每一项的说明查看它怎样使用资料。

[整理疑问和笔记](skills/question-notes/SKILL.md) · [按课件讲解](skills/question-notes-ppt-teaching/SKILL.md) · [查找原文](skills/question-notes-file-index/SKILL.md) · [分析历年试卷](skills/question-notes-exam-analysis/SKILL.md) · [讲解顺序和进度](skills/question-notes-teaching-framework/SKILL.md) · [自测](skills/question-notes-quiz/SKILL.md) · [思维导图](skills/question-notes-mindmap/SKILL.md)

<details>
<summary>本地运行测试与打包</summary>

```powershell
python -B -X utf8 -m unittest discover -s scripts -p "test_*.py"
python -B -X utf8 scripts/build_clients.py
```

反馈问题时，请附上客户端版本、操作系统、最小复现步骤，以及经过脱敏的错误信息。可以直接用体验课复现，避免公开个人资料。

</details>

[反馈问题](https://github.com/zxshm/question-notes-agent/issues)　·　[下载与版本记录](https://github.com/zxshm/question-notes-agent/releases)　·　[MIT 许可证](LICENSE)
