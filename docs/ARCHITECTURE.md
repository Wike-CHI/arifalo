# 架构说明 V0.1

状态跟随 ADR，全部是 Proposed。这里描述的是建议结构，不是已经上线的系统。

## 形态

首版是一个仓库里的模块化单体，不拆微服务。

```text
手机浏览器 / PWA
    录音、播放、对话、编辑
        |
实时网关（WebSocket / WebRTC，尚未实现）
        |
Music Agent Runtime
    会话、工具调用、创作状态、用户确认
        |
+----------------+------------------+
| 音频分析        | 创作推理          | 音乐生成
| 音高 / MIDI     | 语言模型 / 工具    | Provider Adapter
+----------------+------------------+
        |
Music Project Store
    原始音频、分析结果、MIDI、歌词、版本
        |
PostgreSQL 与对象存储（尚未部署）
```

音频算法和语言模型分开。音高、节拍和音符时值由算法计算。语言模型只读结构化结果，用来解释和陪用户改。MUSE-004 已经说明：算法自己也会在纯噪声上给出音符，所以“有结构化结果”不等于“结果可信”。Agent 必须把置信度、空结果和不确定告诉用户。

## 仓库里的模块

| 路径 | 现在的状态 |
|---|---|
| `packages/shared-contracts` | 已有工具返回结构和 V0.1 研发任务状态机，并有测试 |
| `packages/loop-engine` | Loop Engine Phase 1：PostgreSQL 任务存储、V0.2 状态机、调度、适配器、测试、证据和独立验收 |
| `packages/audio-engine` | 已有合成哼唱、pYIN 和评价指标，供可行性验证使用 |
| `packages/melody-engine` | 已有音高切分、Basic Pitch ONNX 转写和 MIDI 写出 |
| `packages/music-theory` | 空。以后放音名、音分和调性，不放听音算法 |
| `packages/provider-adapters` | 空。以后放模型和歌曲生成供应商 |
| `packages/project-store` | 空。以后放作品、版本和对象存储 |
| `packages/agent-runtime` | 空。以后放产品里的 Music Agent |
| `apps/web` | 空。建议 React + TypeScript，本轮不实现 |
| `apps/api` | 空。建议 Python + FastAPI，本轮不实现 |
| `evaluations/` | 合成音频验证已能运行 |
| `harness/` | 产品 Harness 仍只有说明。研发闭环的可运行代码在 `packages/loop-engine` |
| `infrastructure/` | 本地开发可用 PostgreSQL。没有生产服务器或对象存储 |

建议过的技术选型，尚未接受为决策：

| 模块 | 建议 |
|---|---|
| 前端 | React + TypeScript |
| 录音 | Web Audio API + MediaRecorder |
| 后端 | Python + FastAPI |
| 音高 | pYIN。CREPE 本轮没有跑通安装 |
| 音频转 MIDI | Basic Pitch 的 ONNX 权重 |
| 乐理 | music21，尚未引入 |
| 浏览器播放 MIDI | Tone.js，尚未引入 |
| 数据 | PostgreSQL |
| 音频文件 | 兼容 S3 的对象存储 |

MUSE-004 的用法建议是：pYIN 负责音高曲线和音分，Basic Pitch 负责干净旋律的音符切分。颤音不要信任 Basic Pitch 切出来的一串短音。滑音要保留曲线。详见可行性报告。

## 数据

原始音频、分析结果、创作版本、Agent 运行记录分开存。原始音频默认不可变，用户仍可以删除自己的数据。

```text
USER 拥有 PROJECT
PROJECT 包含 SESSION、AUDIO_ASSET、MELODY_VERSION、LYRIC_VERSION、ARRANGEMENT、EXPORT
AUDIO_ASSET 产生 ANALYSIS
SESSION 执行 AGENT_RUN
AGENT_RUN 记录 TOOL_INVOCATION、EVENT、CHECKPOINT
```

工具不直接改数据库或音频文件。统一返回：

```text
invocationId, status, data, confidence, evidence, warnings, durationMs, cost, error
```

`confidence` 必须来自算法或校准过的评价。失败时带 `retryable`。这个结构已经在 `muse_contracts.tool_result` 里，并有测试。

## 上下文预算

单轮文本输入的初始软预算是 1 万 token，大致分成：系统提示 2000、项目状态 1500、最近对话 2500、音频分析摘要 2000、相关记忆 1000、工具定义 1000。这是建议，不是测过的最优值。原始音频不要反复塞进通用语言模型。

## 和 music-agent 的边界

`Wike-CHI/music-agent` 从 JSON 乐谱生成 MIDI、分轨和混音。时间单位是拍。本仓库从录音得到音符，时间单位是秒。以后若要把哼唱旋律送去渲染小样，可以复用它的 PrettyMIDI 事件字段、GM 乐器编号和已经测过的多轨写出。不要把两个仓库合成一个，也不要改那个仓库。
