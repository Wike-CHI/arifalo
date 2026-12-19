# LOOP-003 Scheduler

- 状态：completed
- 系列：Loop Engine Phase 1
- 依赖：LOOP-001、LOOP-002

## 验收

Worker 能领取 READY 任务。依赖未完成的任务不会被领走。同一任务不能被两个 Worker 同时领走。领取使用租约和版本号。
