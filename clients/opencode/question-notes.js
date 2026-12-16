import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

// OpenCode 1.x 本地插件，只配对当前插件实例实际收到的用户输入。
const hook = fileURLToPath(new URL("../skills/question-notes/scripts/host_hook.py", import.meta.url));

function configured(dir) {
  while (dir) {
    if (existsSync(join(dir, ".question-notes.json"))) return true;
    const up = dirname(dir);
    if (up === dir) break;
    dir = up;
  }
  return false;
}

function text(parts) {
  return (parts ?? []).filter(p => p.type === "text" && !p.synthetic && !p.ignored)
    .map(p => p.text).join("\n").trim();
}

function send(data) {
  // 单次运行的 CLI 在发出结束事件后会立即退出，必须在回调返回前完成落盘。
  const exe = process.platform === "win32" ? "python" : "python3";
  const child = spawnSync(exe, ["-I", "-X", "utf8", hook, "opencode"], {
    windowsHide: true, input: JSON.stringify(data), stdio: ["pipe", "ignore", "ignore"], timeout: 8000,
  });
  return child.status === 0;
}

export const QuestionNotes = async ({ directory }) => {
  const active = new Map();
  return {
    async "chat.message"(input, output) {
      const id = input.sessionID;
      active.delete(id);
      const parent = output.message?.id ?? input.messageID;
      if (!parent || !id || !configured(directory)) return;
      const ok = send({ cwd: directory, session_id: id, hook_event_name: "UserPromptSubmit", prompt: text(output.parts),
        files: (output.parts ?? []).filter(p => p.type === "file" && !p.ignored && !p.synthetic)
          .map(p => p.source?.path ?? p.url).filter(p => typeof p === "string" && !p.startsWith("data:")) });
      if (ok) active.set(id, { parent, parts: new Map() });
    },
    async event({ event }) {
      const { sessionID, info, part } = event.properties ?? {};
      const id = sessionID ?? info?.sessionID ?? part?.sessionID;
      const turn = active.get(id);
      if (!turn) return;
      if (["session.error", "session.idle", "session.deleted"].includes(event.type)) {
        active.delete(id);
        return;
      }
      if (event.type === "message.part.updated" && part?.type === "text" && !part.synthetic && !part.ignored) {
        turn.parts.set(part.id, { messageID: part.messageID, text: part.text });
      }
      if (event.type !== "message.updated" || info?.role !== "assistant" || info.parentID !== turn.parent) return;
      if (!info.finish || ["tool-calls", "unknown"].includes(info.finish)) return;
      active.delete(id);
      if (info.error) return;
      const answer = [...turn.parts.values()].filter(p => p.messageID === info.id).map(p => p.text).join("\n");
      send({ cwd: directory, session_id: id, hook_event_name: "Stop", last_assistant_message: answer });
    },
  };
};
