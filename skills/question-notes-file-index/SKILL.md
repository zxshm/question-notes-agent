---
name: question-notes-file-index
description: 为课程 PDF、PPTX、Markdown、TeX 和文本资料建立本地检索索引，并在后续访问资料、查找课本/PPT 内容、分析课本或试题前优先查询索引；当用户要求“建立索引”“更新资料索引”“查找 PDF/PPT 信息”“下次快速检索”“访问文件时留下索引”“先查索引”时使用。
---

# Question Notes File Index

在 Claude Code 中，以下命令的 `$PLUGIN_ROOT` 指 `${CLAUDE_PLUGIN_ROOT}`。执行前换成加载该技能的插件根目录并保留路径引号。若变量未展开，使用本技能目录的上两级目录。

用这个技能为课程资料建立轻量本地索引。第一次访问 PDF 或 PPTX 时提取每页/每张幻灯片文字并保存；后续回答相关问题时先查索引，再决定是否需要重新打开原文件。

## 默认索引位置

- 默认索引目录：当前资料目录下的 `.question-notes-index/`。
- 元信息文件：`.question-notes-index/documents.json`。
- 页文本文件：`.question-notes-index/pages.jsonl`。
- 索引只保存在本地，不上传。

## 工作原则

- 访问课程 PDF、PPTX、课本、试卷、讲义前，若用户要求快速检索或长期复用，先检查索引状态。
- 如果索引不存在，先建立索引；如果文件大小或修改时间变化，重新索引该文件。
- 回答用户问题时，优先用 `search` 查询索引，找到候选文件和页码后，再按需打开原文件核对。
- 对扫描版 PDF 或无文本层 PDF，要记录“可提取文字不足”，不要假装已经完成全文索引。
- 用户要求处理扫描版课本、OCR、无文字层 PDF 时，运行 `index --ocr`；首次对大课本 OCR 时优先用 `--ocr-max-pages` 限制页数，避免一次处理几百页耗时过长。
- 对 PPTX 按幻灯片记录位置；对旧版 `.ppt` 标记为暂不支持，建议先转成 PPTX 或 PDF。
- 默认不索引 `疑问知识点草稿.md`，避免原始对话草稿污染课本/PPT 检索结果；只有用户明确要求时才使用 `--include-drafts`。
- 不要把索引提交到 Git；索引属于本地缓存。

## 可用脚本

在插件环境中使用：

```bash
python "$PLUGIN_ROOT/scripts/learning_file_index.py" status --brief --root "$PWD"
python "$PLUGIN_ROOT/scripts/learning_file_index.py" index --root "$PWD"
python "$PLUGIN_ROOT/scripts/learning_file_index.py" index --root "$PWD" --ocr --ocr-max-pages 20
python "$PLUGIN_ROOT/scripts/learning_file_index.py" search --root "$PWD" "洛伦兹条件"
```

在非插件环境下，把 `$PLUGIN_ROOT` 替换为插件根目录。

## 常见流程

### 建立或更新索引

用户说“给当前目录建立索引”“以后访问 PDF 时留下索引”时：

1. 运行 `status --brief` 查看是否已有索引；只有诊断 OCR 运行库或需要完整异常文件列表时才运行完整 `status`。
2. 运行 `index --root <资料目录>` 建立或更新索引；默认会递归扫描子目录。
3. 告诉用户索引了多少个文件、多少页/幻灯片、哪些文件需要 OCR 或格式转换。

### 查询资料内容

用户问“某个概念在哪个 PDF 里”“快速找一下推迟位”时：

1. 运行 `search --root <资料目录> "<关键词>"`。
2. 根据结果列出文件、页码、片段。
3. 若结果会影响答案准确性，再打开原 PDF 对候选页核对。

### 配合试题分析

执行 `question-notes-exam-analysis` 前，可以先使用本技能：

1. 为课本 PDF、试题 PDF、PPTX 课件和讲义 PDF 建立索引。
2. 用索引快速定位知识点在课本或讲义中的位置。
3. 再把试题考点映射到课本目录和重点矩阵。

## 输出要求

- 同一知识点的追问复用已核对位置，不反复检查状态或全量建立索引。查询先用 `search --limit 3`，必要时再扩大。
- 只向聊天返回本题命中的短片段、页码和必要摘要；全量索引命令的文件清单留在工具进程中汇总，不直接输出整份 JSON。

- 向用户说明索引是辅助检索，不是最终权威来源。
- 给出索引目录位置，方便用户删除或重建。
- 搜索结果要包含文件名、页码/幻灯片号和简短片段。
- 扫描版 PDF、空文本页、读取失败文件、暂不支持的 `.ppt` 文件要列入限制说明。
- OCR 结果要说明其来自 OCR，并提醒公式和低置信度文本需要回到原 PDF 核对。
