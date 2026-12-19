# Loop Engine

研发闭环的第一轮实现。设计见 `docs/LOOP_ENGINEERING.md`。

包含：

- PostgreSQL 任务存储和只追加事件
- V0.2 状态机、门禁和带租约的调度
- Coding Agent 适配器接口，以及能在独立工作区改代码的本地实现
- 自动 Test Runner
- Evidence Store
- 独立 Verification Gate

这不是产品里的 Music Agent，也不负责自动修三次或从 Checkpoint 恢复。那些是 Phase 2。
