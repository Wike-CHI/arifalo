# MUSE-001 证据

- 日期：2026-12-18
- 需求：建立仓库、文档、ADR、CI 和测试框架

## 做了什么

按规划中的单体仓库放好了文档、三套提示词、Harness 说明、循环配置、十条任务和三个 Python 包。ADR-0001 到 ADR-0009 的状态行都是 Proposed。

测试覆盖工具返回、任务状态机、合成音频的已知音高、音符切分、MIDI 读写，以及一条 pYIN 冒烟和一条 Basic Pitch 冒烟。

## 怎么重跑

```bash
scripts/ci.sh
```

本地结果以执行 `scripts/ci.sh` 的退出码为准。Origin 上是否有外部 CI 运行器，要看仓库有没有接上 Depot 或 Buildkite。工作流文件已经放在 `.github/workflows/ci.yml` 和 `.depot/workflows/ci.yml`。

## 没有做

没有提交规划用的原始聊天记录。没有改 `Wike-CHI/music-agent`。没有部署网页或数据库。
