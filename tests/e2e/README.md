# 端到端测试

产品侧还没有浏览器或真实录音的端到端测试。MUSE-003 和 MUSE-008 才会补。

研发闭环的 Phase 1 验收在 `tests/e2e/test_loop_phase1.py`：正向任务可以完成，测试失败、非法转移、缺少证据和提交漂移都不能进入 `COMPLETED`。
