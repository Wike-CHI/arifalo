# MuseAgent

面向没有乐理基础的音乐爱好者的创作助手。用户哼一段旋律，产品保存原始录音，把旋律识别成音高、节奏和可以播放、可以修改的 MIDI，再由用户和 Agent 一起改歌词、改旋律。

它是陪用户创作的教练，不是替用户生成一首歌的模型。

已经完成的事项：

- **MUSE-001**：仓库、需求、架构决策、提示词、Harness 说明、循环工程、任务清单、能跑的测试和 CI。
- **MUSE-004**：用合成音频验证哼唱能不能转成音高和 MIDI。结论写在 [可行性报告](evaluations/reports/MUSE-004-哼唱转音符可行性验证.md)。
- **Loop Engine Phase 1**：按 [循环工程 V0.2](docs/LOOP_ENGINEERING.md) 实现任务存储、状态机、调度、Coding Adapter、Test Runner、证据库和独立验收门。任务编号是 LOOP-001 到 LOOP-007，和 MUSE 任务分开。

真实人声还没有测。聊天记录里没有原始录音。没有用户授权的哼唱之前，不能说真实人声已经通过。

`Wike-CHI/music-agent` 是另一个仓库，用 JSON 乐谱做 MIDI 和混音。本仓库不修改它。

## 现在就能运行

需要 Python 3.11 或 3.12，以及 `libsndfile`。循环引擎把任务存在本地 SQLite 文件里，不需要单独安装或启动数据库服务。不需要付费的转写服务。

```bash
scripts/bootstrap.sh
source .venv/bin/activate
python -m pytest
python evaluations/audio/run_feasibility.py
```

`scripts/ci.sh` 会安装依赖、跑测试，并重新生成验证报告。检查脚本同时放在 `.github/workflows/ci.yml` 和 `.depot/workflows/ci.yml`。

本地 MVP 核心流程：

```bash
scripts/bootstrap.sh
scripts/run_mvp.sh
```

然后打开 `http://127.0.0.1:8000`。录音只在按下开始之后进行。默认音乐教练走本地工具循环，不调用付费模型。音乐智能体 SDK 的比较见 [docs/MUSIC_AGENT_SDK.md](docs/MUSIC_AGENT_SDK.md)。

生成的 MIDI 示例在 `evaluations/audio/examples/`。波形文件在 `evaluations/audio/generated/`，不提交进仓库，脚本会重新生成。

## 文档

| 文件 | 内容 |
|---|---|
| [docs/PRD.md](docs/PRD.md) | 需求与验收 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 模块化单体 |
| [docs/HARNESS.md](docs/HARNESS.md) | 产品 Harness 与研发 Harness |
| [docs/LOOP_ENGINEERING.md](docs/LOOP_ENGINEERING.md) | 循环工程 V0.2，当前正式设计 |
| [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) | 什么才算做完 |
| [docs/BUSINESS_VALIDATION.md](docs/BUSINESS_VALIDATION.md) | 30 天商业验证计划 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 30 天研发路线 |
| [docs/adr/](docs/adr/) | ADR-0001 到 ADR-0009，全部是 Proposed |
| [prompts/](prompts/) | 三套提示词 |
| [engineering/tasks/](engineering/tasks/) | MUSE-001 到 MUSE-010，以及 LOOP-001 到 LOOP-021 |
| [packages/loop-engine](packages/loop-engine) | 研发闭环第一轮实现 |

架构决策保持 **Proposed**。没有人接受之前，不要改成 Accepted。

## 许可证

仓库目前私有，保留所有权利。见 [LICENSE](LICENSE)。
