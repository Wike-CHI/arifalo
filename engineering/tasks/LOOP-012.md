# LOOP-012 Idempotency

- 状态：pending
- 系列：Loop Engine Phase 2
- 依赖：LOOP-011

## 要做

外部副作用使用幂等键。超时后先查询再决定是否重试。
