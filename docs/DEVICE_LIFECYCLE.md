# 设备生命周期说明

设备状态表示设备当前处于什么业务阶段。软删除表示设备暂时进入回收站，两者不是同一个概念。

## 1. 状态转换图

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> in_service
    idle --> maintenance
    idle --> out_of_service
    idle --> retired
    in_service --> idle
    in_service --> maintenance
    in_service --> out_of_service
    in_service --> retired
    maintenance --> idle
    maintenance --> in_service
    maintenance --> out_of_service
    maintenance --> retired
    out_of_service --> idle
    out_of_service --> in_service
    out_of_service --> maintenance
    out_of_service --> retired
    retired --> out_of_service
    retired --> scrapped
    scrapped --> [*]
```

状态含义：

| 状态 | 含义 |
|---|---|
| `idle` | 新建设备的默认状态，表示尚未投入运行 |
| `in_service` | 设备正在投入使用 |
| `maintenance` | 设备处于维护中 |
| `out_of_service` | 设备暂停使用或停用待检 |
| `retired` | 设备退出运行，但尚未报废 |
| `scrapped` | 已报废永久终态，不能再转换到其他状态 |

## 2. 转换规则

- 只允许图中已有的转换；
- 目标不是 `idle` 时必须填写原因；
- 从 `retired` 进入 `scrapped` 是不可逆报废；
- `scrapped` 不再提供任何后续状态；
- 回收站中的设备不能转换状态，必须先恢复；
- 每次转换都使用最新 `expected_version` 和唯一幂等键；
- 冲突、非法转换或重复载荷不会被静默接受。

## 3. 删除、回收站与恢复

```mermaid
flowchart LR
    A[当前设备列表中的设备] -->|软删除并记录原因| B[回收站]
    B -->|恢复| A
    B -.保留期与后续硬删除不在 v0.1.0.-> C[未来高级删除能力]
```

软删除不会立即物理删除数据库记录。设备进入回收站后会保留删除时间、原因和保留到期时间，并可通过恢复命令回到当前设备列表。`v0.1.0` 不实现到期自动物理删除、WORM 或永久档案。

## 4. 设备编号和版本

- 设备编号只清理首尾空白，不折叠大小写；`EQ-abc` 与 `EQ-ABC` 是两个不同编号；
- 每次修改都会增加设备版本；
- 请求携带的 `expected_version` 与数据库版本不一致时，返回冲突；
- 批量操作逐项报告结果，不会因为一个项目失败就把成功项伪装成成功，也不会把失败项改报成功。

## 5. 生命周期历史

设备创建和每次成功修改都会在同一事务中追加不可变历史修订。修订保存完整规范化快照、字段变化、操作主体、时间、版本和必要的领域事件关联。

历史查询使用独立只读 API 和设备页侧边抽屉，并以不透明游标分页。迁移时建立真实基线，旧事件只作为证据展示，不根据当前值倒推历史。完整快照在读取时校验 SHA-256。

历史页面不提供编辑、删除或回滚。详细契约见 [设备历史快照设计](../项目报告/2026-12/DEVICE_HISTORY_SNAPSHOT_DESIGN_2026-12-25.md)。
