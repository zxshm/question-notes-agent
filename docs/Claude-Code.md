# 在 Claude Code 中使用 Question Notes

## 临时加载

在课程目录运行以下命令，将路径替换为本机的插件源码目录。这样只在本次会话加载，适合试用。已经安装并启用时，无需重复加载。

```powershell
claude --plugin-dir "插件源码目录"
```

## 常用安装方式

在插件源码根目录运行以下命令。第一条向当前用户登记本地插件市场，第二条安装插件。保持源码目录可访问，更新时仍需要这个路径。

```powershell
claude plugin marketplace add (Get-Location).Path
claude plugin install question-notes@question-notes-local
claude plugin list
```

重新打开 Claude Code，在课程目录开始新会话。可通过 `/hooks` 检查 `UserPromptSubmit` 和 `Stop`，通过 `/question-notes:question-notes` 使用疑问整理技能。需要停用时运行 `claude plugin disable question-notes@question-notes-local`。

本机验证环境为 Windows、Claude Code 2.1.117、Git Bash 和 Python 3.13。自动记录只用 Python 标准库。Windows 的 Git Bash 需要能找到 `python`，其他使用 POSIX Shell 的系统需要 `python3`。资料解析和 OCR 仍按各技能的依赖配置。尚未在 macOS 和 Linux 真机验证。

## 课程与隐私

使用原有的 `.question-notes.json` 即可。新课程需要自动记录时，在课程根目录新建该文件，示例如下。

```json
{
  "enabled": true,
  "subject": "数字信号处理",
  "draft": "疑问知识点草稿.md",
  "formal_notes": "知识点整理.md"
}
```

- 默认只给已启用的课程记录。已有的环境变量覆盖设置仍生效。将 `enabled` 设为 `false` 可关闭本课程的自动记录。
- 同一门课的两个客户端会按课程配置写入同一个草稿文件。各自的会话状态由宿主分开保存。近期提问和回答摘录可能包含普通对话，用于手动保存附近对话。避免把插件运行数据提交到课程仓库。
- 以“为什么会出现频谱混叠？”开始一轮，答完再发“谢谢”。普通简短回复不应重复记录上一题。要求“整理最近的疑问草稿”时才整理正式笔记。
- Claude Code 缺少原生轮次号时，脚本生成本地编号，按会话和课程配对。新输入取代同一会话中被中断的上一轮。没有会话号且没有轮次号时跳过捕获。重复结束通知只有一次能取到编号。
- Codex 继续使用其提供的原生轮次号、原有配置和数据目录。旧安装缓存不会被本次源码改动重写。将来重新安装新版插件时，若客户端要求审核更新后的钩子，在客户端检查后启用。

## 验证

在源码目录运行以下命令。测试创建独立的临时课程和运行状态，不依赖模型服务。

```powershell
claude plugin validate .claude-plugin/plugin.json
claude plugin validate .claude-plugin/marketplace.json
python -B -X utf8 -m unittest discover -s scripts -p "test_*.py"
```
