# MuseAgent Loop Engineering V0.2

当前正式设计。V0.1 只定义了四层循环和一套小写状态名。V0.2 把循环工程收成独立模块 **MuseAgent Loop Engine**：状态进数据库，验收看证据，循环有预算和停止条件。

V0.1 的小写状态机仍留在 `muse_contracts.task_machine`，只为兼容已经写下的测试。新任务一律使用本文的大写状态。

研发循环和用户创作循环分开。用户哼唱失败不一定是软件缺陷；测试通过也不代表作品达到用户预期。两套系统不共用同一个执行状态机。

## 一、要解决的问题

Loop Engineering 不是一个停不下来的写代码循环。它要让系统持续接收任务、理解项目状态、实施修改、独立验证、分析失败、修复问题，并根据真实用户反馈决定下一轮方向。每一步都要有证据、预算和权限边界。

采用证据驱动的闭环工程。研发循环、质量循环、产品反馈循环和商业验证循环共用任务、事件和证据模型，但触发条件和决策权限不同。

三个概念不要混用：

- **Agent Loop**：模型思考、调用工具、获取结果、继续执行。
- **Engineering Loop**：研发任务从提出到实现、测试、验收、交付。
- **Product Loop**：真实用户使用产品，反馈再变成需求和研发任务。

## 二、控制平面

| 层 | 名称 | 内容 |
|---|---|---|
| L4 | Business Loop | 市场需求、付费、留存、产品战略。最终由人决定继续、转向或停止 |
| L3 | Product Loop | 用户行为、反馈、需求、产品迭代 |
| L2 | Quality Loop | 测试、独立验收、缺陷分析、修复验证 |
| L1 | Execution Loop | 读取任务、规划、编码、测试、提交证据 |

共享状态层：Task Store、Event Store、Checkpoint。  
控制层：Scheduler、Policy、Budget、Approval。  
证据层：测试报告、日志、产物。  
观测层：指标、追踪、成本。

L1 可以自主修复普通测试失败。L3 可以根据用户反馈提出新需求。L4 不能因为某个 Agent 判断市场有机会，就自动加预算或启动大规模开发。

## 三、十个模块

| 模块 | 职责 |
|---|---|
| Task Intake | 接收研发任务和用户反馈 |
| Task Planner | 拆解任务、建立依赖 |
| Scheduler | 决定执行顺序和并发 |
| Execution Runtime | 调度 Coding Agent |
| Verification Engine | 独立验收 |
| Failure Analyzer | 分析失败原因 |
| Recovery Manager | 控制重试和恢复 |
| Feedback Processor | 处理用户反馈和行为数据 |
| Evidence Store | 保存执行证据 |
| Policy & Budget Controller | 权限、成本和停止条件 |

模块通过明确接口通信，不靠一个大提示词包办全部流程。

### 任务入口

任务来源只有四种：人工需求、CI 缺陷、用户反馈、监控异常。用户反馈不能直接变成改代码指令。要先形成 Feedback Record，经过分类、复现和优先级评估，才能变成正式研发任务。

### 任务拆解

Planner 输出任务图：依赖、输入输出、修改范围、验收条件、预计成本和失败处理。拆解必须有边界，不能让 Agent 无限拆分。

### 调度

第一版用 SQLite 做任务持久化和领取，Worker 执行，`lease` 防止两个 Worker 同时领走同一任务，失败任务可以重新入队。暂时不引入 Redis、Kafka、Temporal。循环引擎使用本地 SQLite 文件，不需要单独安装或启动数据库服务。

## 四、任务状态机

状态必须持久化。不能靠聊天上下文记住任务做到哪一步。

| 状态 | 含义 | 允许的下一步 |
|---|---|---|
| `BACKLOG` | 等待排期 | READY、CANCELLED |
| `READY` | 满足执行条件 | PLANNING、CANCELLED |
| `PLANNING` | 正在制定计划 | EXECUTING、BLOCKED |
| `EXECUTING` | Coding Agent 正在工作 | TESTING、FAILED、BLOCKED |
| `TESTING` | 自动化测试执行中 | VERIFYING、REPAIRING、FAILED |
| `VERIFYING` | 独立验收中 | COMPLETED、REPAIRING、BLOCKED |
| `REPAIRING` | 正在处理失败 | TESTING、BLOCKED、FAILED |
| `BLOCKED` | 需要外部决策或依赖 | READY、PLANNING、CANCELLED |
| `COMPLETED` | 验收完成 | CLOSED |
| `FAILED` | 达到失败终止条件 | READY（人工重开） |
| `CANCELLED` | 已取消 | 终态 |
| `CLOSED` | 完成后归档 | 终态 |

每一次转移都由状态机校验。另外还要检查角色、任务版本、租约和前置条件：

- 没有测试结果，不能进入 `VERIFYING`。
- 没有独立验收通过证据，不能进入 `COMPLETED`。
- 预算耗尽，不能进入 `EXECUTING`。
- `BLOCKED` 不能由普通 Coding Agent 擅自解除。
- `COMPLETED` 不能因为新反馈直接改回去，应新建任务或正式归档。
- 验收绑定 `verifiedCommitSha`。代码在验收后又被改动，旧验收作废。

Coding Agent 和 Verification Agent 使用独立上下文。验证者不能继承开发者对自己实现的判断。

## 五、执行循环

每个任务走有限的八步：Discover、Plan、Implement、Test、Verify、Review、Record、Next。达标就退出，不继续扩范围。

Coding Agent 通过统一适配器接入：

- `execute`：输入任务、工作区、上下文和预算，返回运行编号、状态、改动文件、产物和用量。
- `cancel`：取消一次运行。
- `getStatus`：查询运行状态。

以后可以接 Codex、Kimi Code 或其他可程序化调用的 Coding Agent。适配器只统一接口，每个供应商仍要单独做能力验收。

每个任务使用独立工作区。合并前必须经过单元测试、集成测试、独立验收、冲突检查和评审。生产部署、破坏性迁移和支付配置必须人工审批。

## 六、质量循环

验证分四层：静态检查、单元测试、集成测试、验收测试。Mock 通过不等于真实功能通过。

独立验收读取需求、验收标准、当前提交和测试证据，输出 `PASS` / `FAIL` / `BLOCKED`，并写上 `verifiedCommitSha`。

失败先分类，再决定自动修复、查环境、停下来或交回需求负责人。同一失败不能无限重试。建议最多三次，三次仍失败进入 `BLOCKED`。每次修复都要有新证据或新假设。

硬性规则，必须由执行策略拦住，不能只写在提示词里：

1. 不允许 Coding Agent 修改验收标准来使测试通过。
2. 不允许把失败测试删除后宣称问题解决。
3. 不允许把 Mock 结果标记成真实环境验收。
4. 不允许将模型自行生成的测试报告当作独立测试证据。
5. 不允许在代码发生变化后沿用旧提交的验收结果。
6. 不允许在没有证据时将任务标记为完成。

## 七、恢复、反馈和商业循环

Checkpoint 只保存可执行状态、已完成操作、证据和下一步，不保存完整思维链。外部副作用要有幂等键。Worker 崩溃后不能把过期任务一律重跑，因为先前可能已经做完外部操作。

用户反馈先入库、去重、分类，再进入产品待办，由人审核优先级。优先级评分只辅助排序。发布后要比较识别拒绝率、旋律修改率、创作完成率和成本，不能只看功能是否上线。

商业循环每周看激活、完成率、留存、付费和毛利，结论只能是继续、转向或停止，并且必须由人做最终决定。

## 八、数据库

首版任务、事件、证据、反馈和预算放在同一个 SQLite 文件里。当前状态用关系表快速查询，历史用只追加事件日志。不做完整 Event Sourcing 框架。

核心表：

- `engineering_tasks`
- `task_dependencies`
- `agent_runs`
- `task_checkpoints`
- `task_events`
- `verification_reports`
- `failure_records`
- `evidence_artifacts`
- `feedback_records`
- `product_metrics`
- `budget_ledger`
- `approval_requests`

任务编号在本仓库使用文本，例如 `LOOP-001`，与任务记录一致。`task_events` 禁止更新和删除。

领取任务时使用租约和版本号。V0.2 示例曾把 `READY` 直接改成 `EXECUTING`。本仓库按完整状态机领取：先加上租约，再从 `READY` 进入 `PLANNING`。

## 九、分阶段实现

### Phase 1：基础闭环

| 任务 | 内容 | 验收 |
|---|---|---|
| LOOP-001 | Task Store | 任务状态可以持久化 |
| LOOP-002 | State Machine | 非法状态转移被拒绝 |
| LOOP-003 | Scheduler | Worker 能领取任务 |
| LOOP-004 | Coding Adapter | 能执行一次代码任务 |
| LOOP-005 | Test Runner | 能自动运行测试 |
| LOOP-006 | Evidence Store | 能保存测试及执行证据 |
| LOOP-007 | Verification Gate | 未验收任务不能完成 |

阶段验收：创建一个简单功能任务，改代码，测试通过，独立验收，留下证据，状态变为 `COMPLETED`。再故意让测试失败，确认系统阻止错误完成。

### Phase 2：自动修复与恢复

LOOP-008 到 LOOP-014：失败分类、最多三次修复、Checkpoint、Worker 租约恢复、幂等、预算、工作区隔离。

### Phase 3：产品反馈与商业循环

LOOP-015 到 LOOP-021：反馈采集与分类、优先级、产品指标、回归评估、经营报告、人工决策门。

## 十、第一轮已经落地的范围

代码在 `packages/loop-engine`。

已经实现：

- SQLite 表结构和持久化
- V0.2 状态机、门禁、依赖检查、租约和乐观锁
- Coding Agent 适配器接口和本地工作区实现
- 自动 Test Runner
- Evidence Store
- 独立 Verification Gate
- Phase 1 正向和负向验收测试

还没有实现：自动修复循环、Checkpoint 恢复、用户反馈管道、商业报告、真实 Codex / Kimi Code 接入。本地适配器能在独立工作区执行代码修改，用来验证闭环，不是外部 Coding Agent 产品。

## 十一、衡量是否有效

不要只统计 Agent 完成了多少任务。要看完成率、独立验收通过率、首轮通过率、修复成功率、恢复成功率、重复执行率和证据完整率。自动完成率升高如果伴随绕过人工审批，就是缺陷。

另外看每个验收通过任务的成本、修复成本占比，以及无需人工介入的完成比例。

## 十二、建议技术栈

API 用 FastAPI，循环引擎的任务库用 SQLite，调度用 Python Worker，工作流先用自建有限状态机。音频和证据文件以后放到兼容 S3 的存储。观测以后接 OpenTelemetry。任务变多、补偿变复杂之后，再评估 Temporal。产品作品库是否使用 PostgreSQL，仍留给 MUSE-002。

## 十三、第一版边界

必须有：状态机、调度、适配器、测试、独立验收、失败分析、有限修复、Checkpoint、证据、预算。

暂不实现：完全自主的产品战略、无限递归拆任务、多 Agent 自由协商、自动改生产库、自动部署生产、自我修改 Harness 权限、无限制模型调用。

三条原则：

1. 状态必须持久化。
2. 验证必须独立，完成必须绑定具体代码版本。
3. 循环必须有预算、重试次数、超时和人工接管。
