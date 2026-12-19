# 音乐智能体这一层的 Agent SDK 比较

日期：2026-12-19  
任务：MVP-001  
范围：产品里负责哼唱录音、旋律转 MIDI、以及和用户一起修改的音乐教练。  
不在范围：编码助手接口。Codex、Kimi Code 不是这次比较的对象。

没有批准，不调用付费模型。本轮接入的是可本地运行的工具循环，听音仍由仓库里的音频算法完成。

## 这一层需要什么

音乐教练不是写代码的 Agent。它要：

1. 只调用已经注册的音乐工具，例如读取作品、分析音高、转录 MIDI、预览旋律或歌词修改。
2. 音高、节奏、音符时值只来自算法。模型不能编造听音结果。
3. 修改先预览，用户确认后才写新版本。原始录音不可覆盖。
4. 会话和作品状态能在刷新后恢复。作品数据不放进模型供应商的会话里当唯一副本。
5. 能换模型供应商。没有批准时，默认路径不能打到付费接口。
6. 能记下工具调用和用量。本轮付费调用次数必须是 0。

## 比较

| 方案 | 工具与依赖注入 | 会话 / 状态 | 修改前人工确认 | 不接付费模型能否跑通 MVP | 和本仓库的匹配 |
|---|---|---|---|---|---|
| Pydantic AI | `@agent.tool`，`RunContext` 注入作品库 | 作品状态由我们自己的 SQLite 保存；SDK 负责一轮工具循环 | 工具只写预览，确认走单独接口 | 能。`FunctionModel` 不访问网络 | 高。Python、类型清楚、可先接本地教练 |
| LangGraph | 节点里调工具 | Checkpointer 能按 thread 恢复图状态 | `interrupt()` 适合确认点 | 能，但要自己写图和无模型节点 | 中。确认流更强，MVP 偏重 |
| OpenAI Agents SDK | Function tools、guardrails、sessions | `SQLiteSession` 可存对话 | 要自己把 commit 挡在工具外 | 默认路径容易绑到 OpenAI 付费接口 | 中。能力全，供应商绑定更紧 |
| Google ADK | 函数工具、`ToolContext` | Session 服务可换存储 | 要自己做预览 / 确认 | 默认更贴近 Gemini | 中。会话模型完整，首版不必上 |

编码助手 SDK 解决的是改仓库、跑命令、交补丁。音乐教练要守的是录音授权、算法听音、预览后确认。两套接口不要混用。

## 建议

1. **MVP 采用 Pydantic AI 作为音乐智能体这一层的 Agent SDK。** 工具注册、依赖注入和本地 `FunctionModel` 能在没有付费密钥时跑通共同修改。
2. 听音不走任何 Agent SDK。`audio.analyze_pitch` 和 `melody.transcribe` 继续调用 pYIN、音分和 Basic Pitch。
3. 作品、原始录音、分析、版本继续放在本地作品库。SDK 会话不能替代原始音频存储。
4. 以后若批准某一家对话模型，只替换 Provider Adapter 里的模型，不改工具名单，也不把 commit 交给模型直接执行。
5. 若后面共同创作出现多步确认、可回放的修改图，再评估 LangGraph 的 `interrupt()`。现在不引入第二套运行时。
6. 在选定供应商并得到批准之前，不把 OpenAI Agents SDK 或 Google ADK 接成默认路径。

## 本轮实际接入

- 包：`pydantic-ai-slim`
- 模型：`muse_providers.local_coach.FunctionModel`
- 开关：`ALLOW_MODEL_REQUESTS = False`
- 已注册工具：`audio.get_status`、`audio.analyze_pitch`、`melody.transcribe`、`melody.propose_edit`、`lyrics.revise`、`project.get_state`
- 付费调用：无
