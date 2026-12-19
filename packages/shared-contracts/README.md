# 共享契约

`ToolResult` 是音乐工具的返回结构。成功必须带证据，置信度必须在 0 到 1 之间。

`TaskState` 是 V0.1 研发任务状态机，状态名是小写。非法跳转会失败，状态可以写成 JSON。V0.2 的大写状态机、调度和 PostgreSQL 持久化在 `packages/loop-engine`。
