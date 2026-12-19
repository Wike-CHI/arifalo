# 循环引擎改用 SQLite 的证据

- 日期：2026-12-19
- 范围：把 Loop Engine 的任务持久化从 PostgreSQL 换成 SQLite
- 起点：`main` 提交 `e1e18a1ca6237b8a1eda554296b6315b3a82ee17`
- 决定：负责人要求循环引擎改用 SQLite，本地和 CI 都不再依赖单独的 PostgreSQL 服务

## 做了什么

- 12 张核心表改成 SQLite 表结构，表名和用途保持不变
- 读写代码从 `psycopg` 换成 Python 标准库 `sqlite3`
- `task_events` 继续用触发器禁止更新和删除
- 领取任务继续使用租约、版本号和 `BEGIN IMMEDIATE` 写锁
- 测试改为每个用例使用独立的 SQLite 文件
- `scripts/ci.sh`、GitHub Actions 和 Depot 不再安装或启动 PostgreSQL

没有修改 `Wike-CHI/music-agent`。没有使用付费服务。ADR 仍是 Proposed。

## 和原来 PostgreSQL 行为的差别

这些差别不改变任务持久化、只追加事件、状态机、调度、租约、证据和独立验收的规则：

- JSON 从 `JSONB` 改成文本。读出时再解析成原来的列表和对象。
- UUID 从 PostgreSQL UUID 类型改成文本。应用层仍生成 UUID 字符串。
- 时间戳从 `TIMESTAMPTZ` 改成 UTC ISO-8601 文本。租约过期比较使用同一格式的字符串。
- `BOOLEAN` 改成 `0/1` 整数。当前读写路径没有依赖这些列。
- `NUMERIC` 金额改成文本，避免浮点误差。当前 Phase 1 代码还没有写预算总账。
- PostgreSQL 的 `NOW()`、`INTERVAL` 和 `id = ANY(...)` 分别改成应用层 UTC 时间、Python 计算租约到期时间，以及 `IN (...)`。
- 只追加日志仍由数据库触发器拦住。SQLite 不能在一条触发器里同时监听 UPDATE 和 DELETE，所以拆成两条触发器，拒绝时的中文错误信息保持不变。
- 测试清库不能再用 `TRUNCATE ... CASCADE`。测试专用重置会先去掉事件触发器，再按依赖顺序删除各表数据，然后把触发器装回去。业务路径仍然不能改事件。
- 并发写由 SQLite 的库级写锁串行化，并用 WAL 和忙等待处理短暂锁冲突。这和 PostgreSQL 的行级锁不同，但两个 Worker 同时领取同一任务时仍然只有一个成功。
- 原来的集成测试会连真实 PostgreSQL 服务。现在连真实 SQLite 文件，不是内存假存储，也不是 mock。

产品作品库是否使用 PostgreSQL，仍留给 MUSE-002。这次只改循环引擎。

## 本次运行记录

命令：

```bash
scripts/ci.sh
```

结果：

- `scripts/ci.sh` 退出码 0
- pytest：收集 64 项，64 passed
- 其中存储集成测试 5 项，端到端闭环 6 项，其余为原有单元测试和音频冒烟测试
- 哼唱可行性脚本仍按原结论重跑，没有改写真实人声尚未验证这一点

这不是独立验收结论。Coding Agent 的自我报告不能代替验收。

## 怎么重跑

```bash
scripts/ci.sh
python -m pytest tests/e2e/test_loop_phase1.py tests/integration/test_sqlite_store.py -v
```

## 剩余风险

- SQLite 适合单机研发闭环。如果以后要多机同时写同一个任务库，需要重新评估存储。
- 已有 PostgreSQL 里的任务数据不会自动迁到 SQLite。当前仓库没有生产库。
- GitHub Actions 是否变绿，要以这次拉取请求上的检查结果为准。
