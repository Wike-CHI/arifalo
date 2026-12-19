# Loop Engine Phase 1 证据

- 日期：2026-12-19
- 范围：LOOP-001 到 LOOP-007
- 设计：`docs/LOOP_ENGINEERING.md` V0.2

## 做了什么

把循环工程 V0.2 收成当前正式设计，并实现最小可运行闭环：

- PostgreSQL 任务存储、依赖、运行记录、只追加事件、验收报告和证据表
- V0.2 状态机和门禁
- 带租约和版本号的调度领取
- Coding Agent 适配器接口，以及能在独立 Git 工作区改代码并提交的本地实现
- 自动 Test Runner
- Evidence Store
- 独立 Verification Gate

ADR-0001 到 ADR-0009 仍是 Proposed。没有修改 `Wike-CHI/music-agent`。没有使用付费服务。

## PostgreSQL

本环境安装并启动了 PostgreSQL 16.16。集成测试和端到端验收都连真实数据库 `muse_loop`，不是内存存储，也不是 mock。

已验证：

- 12 张核心表可以迁移出来
- 任务写入后换连接仍能读回
- `task_events` 更新和删除会被数据库拒绝
- 两个 Worker 同时领取同一任务时只有一个成功
- 正向闭环的证据和验收报告落在这些表里

这不是生产库验收。生产迁移仍要单独批准。

## 怎么重跑

```bash
scripts/ci.sh
```

本地结果以该命令退出码为准。Phase 1 专项测试：

```bash
python -m pytest tests/e2e/test_loop_phase1.py tests/integration/test_postgres_store.py -v
```

## 阶段验收

正向：创建任务，调度领取，本地适配器补上 `add`，pytest 通过，独立验收 PASS，证据落库，状态变为 `COMPLETED`。

负向：

- 故意写错实现，测试失败，任务进入 `FAILED`，不能变成 `COMPLETED`
- `BACKLOG` 直接跳到 `COMPLETED` 被拒绝
- 没有测试证据时不能进入 `VERIFYING`
- 验收通过后再改代码并更新提交，不能进入 `COMPLETED`
- Coding Agent 不能解除 `BLOCKED`

## 边界

- 本地适配器用于验证闭环，还没有接入 Codex 或 Kimi Code
- Phase 1 在测试失败后停止，不做三次自动修复
- 没有 Checkpoint 恢复，也没有用户反馈循环
- 演示任务是独立工作区里的小函数，不是 MuseAgent 产品功能本身

## 本次运行记录

- `scripts/ci.sh` 退出码 0
- pytest：64 passed
- 其中原有测试继续通过，新增 Loop Engine 测试覆盖存储、状态机、门禁、适配器、测试执行、验收和端到端正负向场景
- 哼唱可行性脚本仍按原结论重跑，没有改写真实人声尚未验证这一点
