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

约束写代码的 Agent。可运行的第一轮实现放在 `packages/loop-engine`，设计以 `docs/LOOP_ENGINEERING.md` V0.2 为准。`packages/shared-contracts` 里仍保留 V0.1 小写状态机，只为兼容旧测试。

| 模块 | 职责 |
|---|---|
| Task Store | PostgreSQL 中的任务、依赖和只追加事件 |
| Scheduler | 依赖检查、租约领取、版本号乐观锁 |
| Coding Adapter | 统一执行接口。当前有本地工作区实现 |
| Test Runner | 在任务工作区跑真实测试命令 |
| Evidence Store | 保存执行、测试和验收证据 |
| Verifier | 独立验收，提示词在 `prompts/verification-agent.md` |

循环配置在 `engineering/loop.yaml`。策略在 `engineering/policies.yaml`。Phase 1 的状态转移已经由代码执行门禁。预算总账、自动修复和 Checkpoint 恢复还在 Phase 2。

## 两套提示词

| 文件 | 谁在用 |
|---|---|
| `prompts/music-agent.md` | 产品里的音乐教练 |
| `prompts/engineering-agent.md` | 写这个仓库的研发 Agent |
| `prompts/verification-agent.md` | 不实现功能、只核对证据的验收 Agent |
