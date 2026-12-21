# 归档子系统设计阶段记录 D112-D131

> 批次范围：D112-D131，共 20 项设计决策
>
> 当前状态：已完成 20/20，已同步到最终批次总结和项目总记忆
>
> 开始日期：2026-11-27
>
> 文档性质：D112-D131 阶段唯一决策记录，不创建逐项决策文件

## 1. 批次归档规则

1. D112-D131 期间只维护本阶段记录和工作台账。
2. 每次设计确认后不创建独立决策文件。
3. 不逐项修改项目总记忆。
4. 达到 D131 后统一生成最终批次总结并更新项目总记忆。
5. 批次内发现冲突时，在后续决策中显式修订。

## 2. 批次目标

本批次优先完成归档数据模型收口：

- 数据库完整性、唯一约束和外键删除策略。
- 部分索引、查询索引和并发约束。
- 归档实体完整 ER 模型。
- 13 个归档设计板块的遗漏检查。
- 文件接收、API、权限、灾备、测试和验收的前置设计。

## 3. 当前完成情况

| 编号 | 决策主题 | 状态 | 关键结果 |
|---|---|---|---|
| D112 | 归档数据库完整性与删除策略 | 已确认 | 内部外键、禁止级联、跨模块标识解耦 |
| D113 | `current_version_id` 循环引用与同档案约束 | 已确认 | 可延迟复合外键、同事务版本头更新 |
| D114 | `Archive` 与 `ArchiveVersion` 核心唯一和检查约束 | 已确认 | 唯一键、状态枚举、时间一致性 |
| D115 | 分类维度、分类项和父节点数据库约束 | 已确认 | 编码唯一、数量检查、同维度复合外键 |
| D116 | 分类层级循环检测与并发移动规则 | 已确认 | 维度级串行锁、递归环检测、原子批量 |
| D117 | 版本分类关联唯一性与同维度约束 | 已确认 | 唯一键、同维度复合外键、锁版聚合校验 |
| D118 | 元数据 schema、版本和字段定义数据库约束 | 已确认 | 编码唯一、状态受控、发布后不可变 |
| D119 | 元数据值复合外键、互斥值列和索引约束 | 已确认 | 绑定 schema、字段归属、单值列匹配 |
| D120 | 来源、设备和业务记录关联的唯一性与索引 | 已确认 | 组合唯一、单主设备、反向查询索引 |
| D121 | `ArchiveTask` 与任务事件数据库约束 | 已确认 | 单活动任务、租约一致性、追加事件 |
| D122 | 审批流程定义、节点、边和条件表达式数据库约束 | 已确认 | 同版本引用、DAG 发布校验、默认分支唯一 |
| D123 | 审批实例、节点实例和审批记录约束 | 已确认 | 单未结束审批、节点唯一实例、只追加记录 |
| D124 | 归档域完整 ER 基线 | 已确认 | 版本证据聚合根、实体基数、无孤儿证据 |
| D125 | 只追加表、受控更新表和数据库权限 | 已确认 | 追加表禁改删、受控更新、角色分离 |
| D126 | 13 个归档设计板块完成状态与剩余范围 | 已确认 | 三板块主体完成、多板块部分完成、三类未完成 |
| D127 | 文件上传会话、断点续传和临时文件 | 已确认 | 会话隔离、分片续传、完成校验后转证据 |
| D128 | 病毒扫描、隔离和归档放行规则 | 已确认 | 强制扫描、隔离证据、仅通过后放行 |
| D129 | 归档 API 边界、幂等和错误模型 | 已确认 | 版本化资源、幂等命令、ETag、稳定错误 |
| D130 | 归档业务权限矩阵 | 已确认 | 八类角色、数据范围、职责分离 |
| D131 | RPO/RTO 目标 | 已确认 | 正式归档 RPO=0，单区域读取/验证 RTO<=30 分钟 |

## 4. 已确认决策

### D112 归档数据库完整性与删除策略

归档域采用严格数据库完整性策略：

- 归档域内部实体关系必须建立数据库外键。
- 历史档案相关外键统一使用 `RESTRICT` 或 `NO ACTION`，禁止 `CASCADE`。
- 删除归档实体只能通过明确的保留与销毁流程，不能由父表删除隐式触发。
- 设备、外部业务记录和外部来源使用不透明稳定标识，不建立跨模块级联外键。
- 可简单表达的完整性规则必须同时落到数据库约束。
- 多表一致性、状态转换和并发竞态由数据库事务锁、条件更新和服务校验共同保证。
- 所有 `ON DELETE` 行为必须显式声明，默认不得依赖隐式级联。
- 已有业务域中的 `CASCADE` 用法不得直接复制到归档域。

### D113 Archive.current_version_id 循环引用

- `ArchiveVersion` 建立唯一约束 `(archive_id, id)`。
- `Archive.current_version_id` 可空。
- `Archive(id, current_version_id)` 使用复合外键引用 `ArchiveVersion(archive_id, id)`。
- 外键设为 `DEFERRABLE INITIALLY DEFERRED`。
- 删除行为使用 `RESTRICT` 或 `NO ACTION`，不得级联。
- 当前版本指针非空时，数据库必须保证目标版本属于同一档案。
- 首次创建和原子创建版本时，必须在同一事务中创建版本并更新指针。
- 新版本号在档案锁下生成，并在同一事务更新 `current_version_id`。
- “当前版本必须是最新版本头”由事务锁和服务校验保证，普通外键无法表达最大版本号关系。
- 任何直接写库操作也不能把当前版本指向其他档案的版本。

### D114 Archive 与 ArchiveVersion 核心约束

`Archive`：

- `archive_code` 非空且全局唯一。
- `archive_code` 规范化后必须非空，统一使用大写。
- `current_version_id` 允许为空。
- 主键和档案编号永久不变。

`ArchiveVersion`：

- 唯一约束 `(archive_id, version_number)`。
- `version_number > 0`。
- `status` 仅允许 `draft`、`pending_approval`、`rejected`、`pending_archive`、`archived`、`abnormal`。
- `title` 去除首尾空白后不得为空。
- `version_number > 1` 时，`revision_reason` 必须非空。
- `updated_at >= created_at`。

状态与时间约束：

- `draft` 的锁定、提交和归档时间必须为空。
- `pending_approval`、`rejected`、`pending_archive`、`abnormal` 必须已有锁定和提交时间，归档时间为空。
- `archived` 必须已有锁定、提交和归档时间。
- 时间顺序必须满足创建不晚于锁定、锁定不晚于提交、提交不晚于归档。
- 状态枚举和字段一致性使用数据库检查约束，复杂转换仍由服务状态机保证。

### D115 分类字典数据库约束

`ArchiveCategoryDimension`：

- `code` 非空并规范化为大写。
- `code` 全局唯一且大小写不敏感。
- `name` 去除首尾空白后不得为空。
- `min_selections >= 0`。
- `max_selections` 可空；非空时必须大于 0 且不得小于 `min_selections`。
- `sort_order >= 0`。

`ArchiveCategoryTerm`：

- 唯一约束 `(dimension_id, code)`。
- `code` 非空并规范化为大写。
- `name` 去除首尾空白后不得为空。
- `name` 不建立唯一约束。
- 同一维度允许多个根节点。
- `parent_term_id` 不得等于自身。
- `(dimension_id, parent_term_id)` 使用复合外键引用同一表的 `(dimension_id, id)`。
- `(dimension_id, superseded_by_term_id)` 使用同维度复合外键。
- 父节点和合并目标为空时允许通过，非空时必须属于同一维度。
- 被历史和分类关联引用的分类项删除策略为 `RESTRICT`。

递归循环检测由事务中的递归祖先校验和并发锁保证，具体规则见 D116。

### D116 分类层级循环检测与并发移动

- 分类项新增、移动父节点、批量移动和合并前，锁定对应分类维度行或取得同等的维度级事务锁。
- 在同一事务内使用递归查询读取拟调整节点的祖先和后代。
- 新父节点不能是自身或当前节点的后代。
- 合并目标不能是来源项自身，并必须处于启用状态。
- 合并目标不得形成新的替代关系环。
- 单次和批量结构修改都必须在提交前完成全量循环检查。
- 批量移动采用全量预校验、原子应用、任一失败全部回滚。
- 递归循环由事务锁、递归查询和服务校验保证。
- 同维度和自引用继续由 D115 的数据库约束兜底。
- 并发结构修改发生锁冲突时必须等待或明确失败，不得绕过校验。

### D117 版本分类关联约束

`ArchiveVersionClassification`：

- `archive_version_id` 外键引用 `ArchiveVersion`，删除行为 `RESTRICT`。
- `(dimension_id, category_term_id)` 使用复合外键引用 `ArchiveCategoryTerm(dimension_id, id)`。
- 唯一约束 `(archive_version_id, category_term_id)`。
- 建立索引 `(archive_version_id, dimension_id)`。
- 分类项、分类维度和档案版本外键均不得级联删除。
- 同一版本不得重复关联同一分类项。
- 分类项只能通过其真实所属维度进入关联。

事务规则：

- 修改版本分类关联前锁定档案版本行。
- 只有 `draft` 版本可以增删改分类关联。
- 提交或锁定时按维度汇总直接关联数量，并校验选择数量约束。
- 同时锁定版本和分类关联，避免并发请求绕过最大数量检查。
- 锁定时写入维度编码、名称、分类项编码、名称和路径快照。
- 锁定后关联和快照不可原地修改，修订必须创建新版本。
- 数据库负责重复、跨维度引用、无效外键和级联删除；服务负责数量、启用项、继承和锁定原子校验。

### D118 元数据 schema 与字段定义约束

`ArchiveMetadataSchemaFamily`：

- `code` 非空、规范化大写且全局唯一。
- `name` 去除首尾空白后不得为空。

`ArchiveMetadataSchemaVersion`：

- 唯一约束 `(schema_family_id, version_number)`。
- `version_number >= 1`。
- 状态仅允许 `draft`、`published`、`retired`。
- `published` 或 `retired` 状态必须记录发布时间。
- 已发布版本不得修改、删除或恢复为草稿。

`ArchiveMetadataFieldDefinition`：

- 唯一约束 `(schema_version_id, field_code)`。
- `field_code` 非空并规范化大写。
- 类型只能使用 D101 的封闭类型集合。
- 基数和数量限制必须满足最小不超过最大。
- 单值字段最多允许一个值。
- `decimal` 必须具有合法精度和小数位。
- `enum` 选项编码必须在字段内唯一且非空。
- 已发布 schema 版本下的字段定义不得修改或删除。
- 被值或版本引用的字段定义删除策略为 `RESTRICT`。

建议在数据库层使用状态约束或触发器阻止已发布 schema 和字段定义被原地修改，防止绕过服务层。

### D119 元数据值数据库约束

`ArchiveMetadataValue` 保存：

- `archive_version_id`
- `metadata_schema_version_id`
- `field_definition_id`
- `ordinal`
- `value_type`
- 各类型对应的值列

约束：

- `ArchiveVersion` 唯一键 `(id, metadata_schema_version_id)`。
- 字段定义唯一键 `(schema_version_id, id)`。
- `(archive_version_id, metadata_schema_version_id)` 使用复合外键，保证值所属版本绑定了该 schema 版本。
- `(metadata_schema_version_id, field_definition_id)` 使用复合外键，保证字段定义属于该 schema 版本。
- 唯一约束 `(archive_version_id, field_definition_id, ordinal)`。
- `ordinal >= 1`。
- `value_type` 必须是受控类型。
- 每行只能有一个类型化值列非空。
- `value_type` 必须与该非空值列匹配。
- 通过数据库触发器或等价机制保证 `value_type` 与字段定义类型一致。
- 可选字段未填写时保存为零行。
- 被引用版本、schema 和字段定义的删除策略为 `RESTRICT`。
- 建立按版本、schema 和字段读取计数的索引。

数据库负责字段归属、单值列和类型结构；版本状态、基数和必填规则由锁定事务和服务校验。

### D120 三类关联唯一性与索引

`ArchiveVersionSource`：

- 唯一约束 `(archive_version_id, source_system_code, record_type, record_id, relation_type)`。
- 关系类型限制为 `created_from`、`derived_from`、`corrects`、`supplements`。
- 建立 `(archive_version_id)` 和 `(source_system_code, record_type, record_id)` 索引。
- 来源系统、记录类型和记录标识不得为空。

`ArchiveVersionEquipment`：

- 唯一约束 `(archive_version_id, device_uuid)`。
- 关系类型限制为 `primary`、`related`。
- 部分唯一索引 `(archive_version_id) WHERE relation_type = 'primary'`，保证每版本最多一个主设备。
- 建立 `(device_uuid, archive_version_id)` 索引。
- 设备 UUID 和快照字段不得为空。

`ArchiveVersionBusinessRecord`：

- 唯一约束 `(archive_version_id, module_code, record_type, record_id, relation_type)`。
- 关系类型限制为 `subject`、`related`。
- 建立 `(archive_version_id)` 和 `(module_code, record_type, record_id)` 索引。
- 模块、记录类型、记录标识和快照字段不得为空。

三类关联均对 `ArchiveVersion` 使用 `RESTRICT` 外键，不建立指向设备或外部业务表的级联外键，锁定后不可增删改。

### D121 ArchiveTask 与任务事件约束

`ArchiveTask`：

- 任务类型限制为已确认的后台任务类型。
- 状态限制为 D108 的七种状态。
- 部分唯一索引保证同一 `archive_version_id` 在 `queued`、`running`、`cancel_requested` 状态中最多一条。
- 唯一约束 `(archive_version_id, task_type, idempotency_key)`。
- `max_attempts >= 1`。
- `attempt_count >= 0` 且不得超过 `max_attempts`。
- `running` 或 `cancel_requested` 时必须具有租约执行者、过期时间和 fencing 版本，fencing 版本至少为 1。
- 非活动状态不得保留有效租约。
- 建立 `(status, scheduled_at)`、`(lease_expires_at)` 和 `(archive_version_id, created_at)` 索引。
- 对 `ArchiveVersion` 使用 `RESTRICT` 外键。

`ArchiveTaskEvent`：

- 对 `ArchiveTask` 使用 `RESTRICT` 外键。
- 唯一约束 `(archive_task_id, sequence_number)`。
- `sequence_number >= 1`。
- 记录原状态、新状态、操作者类型、操作者标识、原因和时间。
- 任务事件只允许追加，不允许更新或删除。
- 追加式约束通过数据库触发器或数据库权限实现。

### D122 审批流程定义数据库约束

- 流程族使用稳定唯一编码。
- 流程定义版本唯一约束 `(flow_family_id, version_number)`。
- 版本号大于 0，状态限定为 `draft`、`published`、`retired`。
- 已发布版本及其节点、边、条件表达式不可修改、删除或恢复为草稿。
- 节点唯一约束 `(approval_flow_version_id, node_code)`。
- 节点类型限定为人工审批、自动处理和终止节点。
- 边必须引用同一流程版本中的源节点和目标节点。
- 边禁止自引用。
- 边类型、`AND/OR`、单分支/多分支、优先级和配置顺序使用检查约束。
- 每个源节点最多配置一个默认分支，使用部分唯一索引。
- 条件表达式保存 schema 版本和规范化 AST 摘要。
- 流程定义发布事务必须验证 DAG 无环、节点引用完整、默认分支不超过一个，以及条件 AST 和字段白名单合法。
- 发布后节点、边和表达式只读；新配置必须发布新流程版本。
- 流程定义内部外键使用 `RESTRICT`，不得级联删除已发布定义。

### D123 审批实例、节点实例和审批记录约束

`Approval`：

- `archive_version_id` 和 `flow_version_id` 使用 `RESTRICT` 外键。
- 状态限定为 `active`、`manual_review`、`approved`、`rejected`、`cancelled`。
- 部分唯一索引保证同一档案版本最多一个未结束审批：
  `archive_version_id WHERE status IN ('active','manual_review')`。
- `started_at` 非空。
- 终态必须写入 `completed_at`；活动或人工处理状态不得有完成时间。

`ApprovalNodeInstance`：

- 必须属于一个 `Approval`。
- 必须引用同一流程定义版本中的节点。
- 唯一约束 `(approval_id, node_definition_id)`。
- 状态限定为 `pending`、`active`、`approved`、`rejected`、`skipped`、`cancelled`、`manual_review`。
- 状态与开始、完成时间必须一致。

`ApprovalRecord`：

- 对节点实例使用 `RESTRICT` 外键。
- 唯一约束 `(approval_node_instance_id, sequence_number)`。
- `sequence_number >= 1`。
- 记录审批动作、操作者、操作者快照、意见和时间。
- 只允许追加，不允许更新或删除。

`ApprovalNodeEvent`：

- 记录节点状态变化、条件和操作者信息。
- 唯一约束 `(approval_node_instance_id, sequence_number)`。
- 使用追加式约束和数据库权限，不允许更新或删除。

### D124 归档域 ER 基线

`ArchiveVersion` 是版本业务证据聚合根。

```text
Archive
  -> current_version_id (0..1)
  -> ArchiveVersion (1..N)

ArchiveVersion
  -> ArchiveVersionClassification (1..N)
  -> ArchiveMetadataValue (1..N)
  -> ArchiveVersionSource (1..N)
  -> ArchiveVersionEquipment (1..N)
  -> ArchiveVersionBusinessRecord (1..N)
  -> ArchiveFile (1..N)
  -> ArchiveVersionEvent (1..N)
  -> IntegrityCheck (1..N, version scope)
  -> DigitalSignature (1..N)
  -> Approval (1..N history)
  -> ArchiveTask (1..N history)

ArchiveCategoryDimension
  -> ArchiveCategoryTerm (1..N)
       -> parent_term_id (0..1, same dimension)

ArchiveMetadataSchemaFamily
  -> ArchiveMetadataSchemaVersion (1..N)
       -> ArchiveMetadataFieldDefinition (1..N)
       -> ArchiveMetadataValue (1..N)

ArchiveFile
  -> StorageObject (N..1)
       -> StorageReplica (1..N)

DigitalSignature
  -> SignatureVerification (1..N)

Approval
  -> ApprovalFlowDefinitionVersion (N..1)
  -> ApprovalNodeInstance (1..N)
       -> ApprovalRecord (1..N, append-only)
       -> ApprovalNodeEvent (1..N, append-only)

ApprovalFlowFamily
  -> ApprovalFlowDefinitionVersion (1..N)
       -> ApprovalNode (1..N)
       -> ApprovalFlowEdge (1..N)
       -> ApprovalConditionExpression (1..N)

ArchiveTask
  -> ArchiveTaskEvent (1..N, append-only)
```

规则：

- `ArchiveVersion` 锁定前必须绑定元数据 schema 版本。
- 版本证据行必须属于唯一版本，不得成为孤儿。
- 多版本只允许通过 `StorageObject` 做物理去重，不得共享版本业务证据。
- 设备、业务记录和来源使用不透明外部标识，不形成跨模块数据库外键。
- 完整性检查只允许版本、存储对象、存储副本三种明确范围之一。

### D125 只追加表、受控更新表和数据库权限

只追加表：

- `ArchiveVersionEvent`
- `IntegrityCheck`
- `DigitalSignature`
- `SignatureVerification`
- `ApprovalRecord`
- `ApprovalNodeEvent`
- `ArchiveTaskEvent`

只追加规则：

- 应用角色只允许 `SELECT` 和 `INSERT`。
- 不允许 `UPDATE`、`DELETE`。
- 更正必须追加新记录，并引用原记录和更正原因。
- 通过数据库权限和触发器双重保护。

受控更新表：

- `ArchiveVersion` 的业务状态和时间字段。
- 草稿阶段的分类关联、元数据值、文件清单、来源、设备和业务记录关系。
- `ArchiveTask` 的状态、尝试次数、租约和 fencing 字段。
- `StorageReplica` 的状态和验证时间。
- 分类字典和元数据 schema 的草稿状态内容。

受控更新规则：

- 进入锁定状态后，版本业务内容不得更新或删除。
- 状态字段只允许符合状态机或发布规则的更新。
- 存储副本和任务记录禁止物理删除，只能通过状态变更保留历史。

数据库角色：

- 应用运行角色使用最小读写权限，无 DDL、无历史表删除权。
- 后台任务角色仅访问任务、存储、完整性和验证所需表。
- 迁移角色只用于迁移，不用于运行时。
- 保留销毁角色只通过受控存储过程执行销毁，并检查保留期和法律保全。

### D126 13 个归档设计板块状态矩阵

| 板块 | 当前状态 | 结论 |
|---|---|---|
| 生命周期与业务流程 | 主体完成 | 状态、审批、任务边界已确认 |
| 档案数据模型 | 主体完成 | D71-D125 已形成 ER、约束和证据模型 |
| 文件接收与归档处理 | 未完成 | 上传会话、断点续传和临时文件待设计 |
| 存储架构与副本管理 | 部分完成 | 三层存储和副本规则已确认，修复与恢复流程待设计 |
| 完整性验证与数字证据 | 部分完成 | 校验、签名和验证模型已确认，失败处置待设计 |
| 权限与身份安全 | 部分完成 | 数据库角色已确认，业务权限矩阵待设计 |
| 审计日志与追溯 | 部分完成 | 追加式事件已确认，审计查询与保留待设计 |
| 灾备与故障恢复 | 部分完成 | 目标、备份、切换和恢复验证尚未确认 |
| 迁移、保留与销毁 | 部分完成 | 保留规则方向已有，`MigrationTask` 和销毁流程未完成 |
| API 与外部业务系统集成 | 未完成 | 契约、幂等和错误模型待设计 |
| 后台任务与并发控制 | 主体完成 | 状态机、租约、幂等和索引已确认，编排补偿待完成 |
| 管理后台与用户操作界面 | 部分完成 | 通用前端基础存在，归档管理界面未设计 |
| 非功能要求、测试与验收 | 未完成 | 性能、容量、安全和验收标准待设计 |

本批次剩余 D127-D131 聚焦：

- 文件上传、断点续传和临时文件。
- 病毒扫描与隔离。
- API 边界、幂等和错误模型。
- 业务权限矩阵。
- RPO/RTO。

其他部分留到后续批次，不提前标记完成。

### D127 文件上传会话、断点续传和临时文件

采用受控上传会话：

- `ArchiveUploadSession` 属于草稿档案版本和提交主体。
- 会话包含上传意图、临时对象键、状态、过期时间、总大小和幂等键。
- 状态限定为 `initiated`、`uploading`、`verifying`、`completed`、`cancelled`、`expired`、`failed`。
- 服务端只返回短期签名上传描述，不暴露存储凭据和内部对象路径。
- 分片记录序号、字节范围、ETag、大小和校验状态。
- 断点续传令牌必须校验所有者、版本状态和有效期。
- 同一文件上传意图使用幂等键，重复初始化返回原会话。
- 完成上传必须满足分片完整、总大小匹配、服务端回读成功和 SHA-256 校验。
- 校验成功后才创建 `ArchiveFile`、`StorageObject` 和后续副本记录。
- 未完成会话和临时对象不得成为档案证据。
- 临时对象按 TTL 清理，清理前不得被正式版本引用。
- 已取消或过期会话不可恢复为完成状态，必须重新创建会话。
- 锁定版本不得新增或替换上传会话。

### D128 病毒扫描、隔离和归档放行

- 所有上传对象在转换前必须完成病毒扫描。
- 上传校验成功后，对象先进入隔离区，不直接成为正式档案文件。
- 扫描状态限定为 `pending`、`scanning`、`passed`、`infected`、`error`、`expired`。
- 只有 `passed` 对象才能创建正式 `ArchiveFile`、`StorageObject` 和持久化副本。
- 命中病毒时进入隔离，不生成可用副本，不进入 manifest，并触发安全事件。
- 扫描失败或扫描器异常时不得自动放行，必须重试或进入人工处理。
- 扫描器名称、版本、特征库版本、扫描时间、对象摘要和结果必须追加式记录。
- 扫描结果的更正必须新增记录，不得覆盖原结果。
- 隔离对象和临时对象使用不同保留及访问策略，安全人员可按权限获取证据。
- 隔离对象删除必须遵守安全事件保留期，不得按普通临时文件 TTL 自动清除。
- 正式归档后的完整性检查不能替代上传扫描，但可按策略执行定期重新扫描。

### D129 归档 API 边界、幂等和错误模型

- API 使用 `/api/v1/archive...` 版本前缀。
- 资源围绕档案、版本、上传会话、审批、任务、完整性检查和签名。
- 不暴露数据库表、内部 SQL 或存储路径。
- 所有创建、提交、上传、取消、重试、验证和审批动作必须携带 `Idempotency-Key`。
- 幂等键按调用主体、接口和请求摘要隔离，重复请求返回首次结果或当前任务状态。
- 可变草稿使用版本号或 ETag 条件更新，陈旧写入返回冲突。
- 长任务返回 `202 Accepted` 和任务资源，不同步阻塞完成。
- 错误使用稳定领域代码，例如 `ARCHIVE_VERSION_CONFLICT`、`ARCHIVE_LOCKED`、`UPLOAD_SESSION_EXPIRED`、`SCAN_FAILED`、`APPROVAL_CONDITION_ERROR`。
- 错误响应不得暴露堆栈、内部 SQL、存储键、密钥或未授权字段。
- 查询使用游标分页和确定性排序。
- 外部系统调用使用受信任系统身份和服务凭据，不接受伪造来源系统。
- 已锁定或已归档资源不得提供原地更新或删除接口，修订必须创建版本。

### D130 归档业务权限矩阵

| 能力 | 普通用户 | 审批人 | 归档操作员 | 审计人员 | 安全管理员 | 密钥管理员 | 灾备管理员 | 系统管理员 |
|---|---|---|---|---|---|---|---|---|
| 查看权限范围内档案 | 是 | 仅分配审批 | 是 | 是 | 是 | 否默认 | 否默认 | 否默认 |
| 创建/编辑草稿 | 本人创建 | 否 | 权限范围内 | 否 | 否 | 否 | 否 | 否 |
| 上传文件 | 本人草稿 | 否 | 权限范围内 | 否 | 否 | 否 | 否 | 否 |
| 提交归档 | 本人草稿 | 否 | 权限范围内 | 否 | 否 | 否 | 否 | 否 |
| 审批 | 否 | 仅分配节点 | 否 | 否 | 否 | 否 | 否 | 否 |
| 执行归档任务 | 否 | 否 | 是 | 否 | 否 | 否 | 否 | 否 |
| 预览/下载 | 单独授权 | 审批证据 | 是 | 审计需要 | 隔离证据 | 否 | 否 | 否 |
| 批量下载 | 额外授权 | 否 | 额外授权 | 审计导出 | 否 | 否 | 否 | 否 |
| 发起完整性验证 | 否 | 否 | 是 | 是 | 是 | 否 | 否 | 否 |
| 隔离处置 | 否 | 否 | 否 | 查看记录 | 是 | 否 | 否 | 否 |
| 审计查看 | 否 | 否 | 否 | 是 | 安全事件 | 密钥事件 | 灾备事件 | 配置审计 |
| 分类/元数据/流程配置 | 否 | 否 | 否 | 否 | 安全策略 | 否 | 否 | 是 |
| 保留与销毁 | 否 | 否 | 否 | 审核 | 安全审核 | 密钥材料 | 否 | 受控发起 |
| 密钥管理 | 否 | 否 | 否 | 否 | 否 | 是 | 否 | 否 |
| 灾备切换/恢复 | 否 | 否 | 否 | 审计 | 否 | 密钥协作 | 是 | 受控协调 |

强制规则：

- 所有权限同时受组织、设备和安全等级数据范围约束。
- 预览与下载分别授权，敏感档案下载增加水印。
- 提交人不得审批自己提交的档案。
- 安全管理员不得将已判定感染对象直接放行。
- 密钥管理员不得查看档案正文，仅管理密钥和证书。
- 系统超级管理员不自动获得档案正文权限。
- 紧急访问必须使用限时 break-glass、MFA、理由和审计告警。
- 高危操作遵循双人审批和职责分离。

### D131 RPO/RTO 目标

- 已确认进入 `archived` 的版本和永久证据：`RPO = 0 秒`。
- 归档成功确认后，不得因单区域、单存储后端或单副本故障丢失数据。
- 正式归档前必须满足至少 3 个可用副本、2 个故障域和 1 个异地副本，并完成回读及 SHA-256 验证。
- 正常读取、预览、验证和档案查询在单区域故障下的恢复目标为 `RTO <= 30 分钟`。
- 草稿、临时上传、隔离对象、进行中任务和失败任务不纳入 `RPO = 0`。
- 草稿和上传可以重试、续传或重新提交；失败任务可以重试或人工恢复。
- 灾难恢复目标不代表安全事件检测、法律调查或感染对象处置时限。
- 多区域同时灾难、恶意破坏和密钥永久丢失属于更高等级灾备场景，后续单独设计恢复目标。
- 必须通过定期演练和恢复后完整性与证据验证证明目标能力。

## 5. 批次收尾

D112-D131 共 20 项设计决策已全部由用户确认。

最终批次总结：

`项目报告/2026-12/DESIGN_BATCH_D112_D131_SUMMARY.md`

后续设计从 D132 开始；本批次不再新增逐项文件。

## 6. 归档检查点

本批次归档检查：

- [x] D112-D131 共 20 项均有用户确认记录。
- [x] 数据库约束与已确认业务不变量一致。
- [x] 外键删除策略不会破坏历史档案。
- [x] 部分唯一索引和并发约束覆盖关键竞态。
- [x] ER 模型与分类、元数据、任务和审批决策一致。
- [x] 13 个归档板块遗漏检查形成明确状态矩阵。
- [x] 最终总结将写入当前月度目录。
- [x] 项目总记忆只在 D131 后统一同步。
