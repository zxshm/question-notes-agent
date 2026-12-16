# Question Notes · Agent 学习插件

**今晚只剩一小时，该翻哪页课件、做哪道原题？**

Question Notes 把平时发来的资料和问过的问题留在同一门课里。考前，把老师划的范围、历年卷和你的疑问放在一起，就能排出一张带页码和题号的复习清单。

[**按平台安装**](docs/安装指南.md)　·　[下载完整插件](https://github.com/zxshm/question-notes-agent/releases/download/v0.5.0/Question-Notes-0.5.0.zip)　·　[下载 ChatGPT 技能](https://github.com/zxshm/question-notes-agent/releases/download/v0.5.0/Question-Notes-ChatGPT.zip)

[![点击查看 Question Notes 两分十五秒演示，整本书都是重点？](docs/assets/demo.jpg)](https://github.com/zxshm/question-notes-agent/releases/download/v0.5.0/Question.Notes.mp4)

**[▶ 下载完整演示 · 02:15](https://github.com/zxshm/question-notes-agent/releases/download/v0.5.0/Question.Notes.mp4)**　　00:20 归档资料　·　00:34 跟课件学　·　00:49 分析历年卷　·　01:31 考前一小时

## 平时怎么用

| 你手头有什么 | 可以直接这样说 |
| --- | --- |
| 一堆课件、教材、习题和试卷 | “这是数字信号处理的资料，按类型存好，把分不清的列出来。” |
| 上课没跟上的一页 PPT | “从第 18 页接着讲。先指给我看图里的采样点，等我看懂了再往下。” |
| 一章里问过好几次的问题 | “把这章的疑问按知识点合并，标出课件页码。没确认弄懂的先留着。” |
| 刚做错的一道题 | “找出我在哪一步读错了图。换一道题考我，先别给答案。” |

## 期末怎么用

先发老师最后一讲的笔记、教材目录和历年卷，再试试这句话。

> 按题号把每道题对应到教材章节，重复的卷子只算一次。把老师点名的、往年考过的、我总问的分开列。我今晚只有一小时，帮我排个顺序。每一项告诉我去哪一页、做哪道题，找不到出处就标待核对。

拿片中的示例来说，老师划了信号采样，三份试卷都出现过这个考点，你又问过三次怎么读图。今晚就从这节开始。

| 时间 | 做什么 | 去哪儿找 |
| --- | --- | --- |
| 前 10 分钟 | 看图，回忆采样间隔 | 教材 § 2.3、课件第 18 页 |
| 接着 30 分钟 | 合上答案，重做原题 | 2023 年第 4 题、2024 年第 7 题 |
| 最后 20 分钟 | 对照错因，换一道题自测 | 疑问草稿、这次做错的步骤 |

临考前还可以把几章串成思维导图，只展开没弄懂的分支。以上题号、频次和时间分配均为示例，实际范围请核对本学期的要求。

## 选你正在用的平台

- [Qwen Code](docs/安装指南.md#qwen-code)　·　[Kimi Code CLI](docs/安装指南.md#kimi-code-cli)　·　[CodeBuddy Code](docs/安装指南.md#codebuddy-code)
- [Claude Code](docs/安装指南.md#claude-code)　·　[Codex](docs/安装指南.md#codex)　·　[Gemini CLI](docs/安装指南.md#gemini-cli)
- [OpenCode](docs/安装指南.md#opencode)　·　[TRAE IDE](docs/安装指南.md#trae-ide)　·　[Cursor](docs/安装指南.md#cursor)
- [ChatGPT](docs/安装指南.md#chatgpt)

本地版需要 Python 3.10 或更高版本。客户端能提供可读文件路径时，插件会将**文件本身**保存到课程目录，原下载文件移走后仍可打开。普通 ChatGPT 技能可以整理当前附件，无法自动写入电脑里的课程文件夹。TRAE 和 Cursor 目前只完成配置与事件回放验证。

安装后，按[课程配置和验收步骤](docs/安装指南.md#启用一门课)试发一份课件。可在本地看到这样的目录。

```text
数字信号处理/
├── .question-notes.json
├── 课程资料/
│   ├── 课件/第二章 信号采样.pptx
│   ├── 习题/课后习题 02.docx
│   ├── 试卷/2025 期末试卷.pdf
│   ├── 教材/数字信号处理教材.pdf
│   └── 资料清单.md
└── 疑问知识点草稿.md
```

[归档规则、去重与旧版迁移](docs/课程资料自动整理.md)　·　[各客户端实测范围](docs/多平台使用说明.md)　·　[所有版本](https://github.com/zxshm/question-notes-agent/releases)

## 数据与开关

只在可信的课程目录中启用插件。已启用课程默认会收录消息里的受支持文件和明确的本地文件引用，包括课外路径。对单次文件说“不要收录”，长期停用归档可设 `"collect_materials": false`。停用课程记录可设 `"enabled": false`。关闭不会删除已保存的材料。

本地插件不会主动把归档的文件上传至此仓库。使用在线模型时请另行核对客户端的数据设置。不要把个人材料、草稿、本地运行数据库或含私有路径的配置提交到公开仓库。

## 开发与验证

```powershell
python -B -X utf8 -m unittest discover -s scripts -p "test_*.py"
python -B -X utf8 scripts/build_clients.py
```

[MIT 许可证](LICENSE)
