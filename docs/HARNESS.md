# Harness 设计 V0.1

产品运行时和研发运行时分开。不要把用户的创作会话和 CI、任务队列放在同一个进程里互相调用。

## 产品 Harness

约束音乐 Agent 在用户面前能做什么。目录 `harness/product/` 目前只有说明，没有运行时。

| 模块 | 职责 |
|---|---|
| Session Manager | 用户会话的开始、暂停和结束 |
| Context Builder | 按预算组装当前作品上下文 |
| Tool Registry | 注册和发现音乐工具 |
| Permission Gateway | 录音、提交版本、导出、删除都要经过权限 |
| Workflow Engine | CAPTURE 到 EXPORT 的状态 |
| Provider Adapter | 更换语言模型或歌曲生成供应商 |
| Artifact Store | 音频、MIDI、歌词、作品 |
| Version Manager | 创作版本，原始录音不覆盖 |
| Event Store | 发生过的事 |
| Recovery Manager | 失败后续作 |
| Budget Controller | token、音频推理和费用 |
| Observability | 日志、指标、调用链 |

### 音乐工具

| 工具 | 作用 | 权限 |
|---|---|---|
| `audio.get_status` | 录音状态 | 读 |
| `audio.start_recording` | 请求开始录音 | 用户确认 |
| `audio.stop_recording` | 结束录音 | 当前会话 |
| `audio.analyze_pitch` | 音高 | 计算 |
| `audio.analyze_rhythm` | 节奏 | 计算 |
| `melody.transcribe` | 转录旋律 | 计算 |
| `melody.play` | 播放旋律 | 当前会话 |
| `melody.compare` | 比较两段旋律 | 计算 |
| `melody.propose_edit` | 修改预览 | 草稿 |
| `melody.commit_version` | 提交新版本 | 用户确认 |
| `lyrics.revise` | 歌词修改稿 | 草稿 |
| `harmony.suggest` | 和弦建议 | 计算 |
| `project.export` | 导出 | 用户确认 |
| `project.delete` | 删除 | 用户确认 |

Agent 不得声称自己有还没注册的工具。工具失败时记录错误，能重试才重试，不编造结果，已经做好的进度留着。

MUSE-004 的代码是算法验证，还不是这些工具的产品实现。接入 `audio.analyze_pitch` 和 `melody.transcribe` 时，要把 pYIN 的音分和 Basic Pitch 的音符一起交出去，并在纯噪声、深颤音、滑音上带警告。

## 研发 Harness

约束写代码的 Agent。目录 `harness/engineering/` 目前只有说明。任务状态机的纯函数在 `packages/shared-contracts`，可以序列化，还没有接到调度器。

| 模块 | 职责 |
|---|---|
| Task Store | 任务和依赖，见 `engineering/tasks/` |
| Sandbox | 执行隔离。本轮就是本地虚拟环境和测试 |
| Verifier | 独立验收，提示词在 `prompts/verification-agent.md` |

循环配置在 `engineering/loop.yaml`。策略在 `engineering/policies.yaml`。YAML 本身不会拦住任何人。真正的限制要等 Harness 读这些文件并执行。在那之前，研发 Agent 仍要自己遵守里面的预算和批准要求。

## 两套提示词

| 文件 | 谁在用 |
|---|---|
| `prompts/music-agent.md` | 产品里的音乐教练 |
| `prompts/engineering-agent.md` | 写这个仓库的研发 Agent |
| `prompts/verification-agent.md` | 不实现功能、只核对证据的验收 Agent |
