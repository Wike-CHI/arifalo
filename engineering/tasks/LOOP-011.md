# LOOP-011 Worker Lease

- 状态：pending
- 系列：Loop Engine Phase 2
- 依赖：LOOP-003、LOOP-010

## 要做

Worker 崩溃且租约过期后，任务可以按检查点恢复。不能把所有过期任务一律重跑。
