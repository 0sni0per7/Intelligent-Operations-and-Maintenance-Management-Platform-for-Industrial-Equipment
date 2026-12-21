# 汽车相关产业演示数据

> 数据性质：完全合成的演示数据，不是生产数据。
>
> 数据文件：[automotive_industry_demo_devices.json](automotive_industry_demo_devices.json)

## 数据来源

本数据集由项目助手自行生成，未联网检索，也未引用真实汽车企业、供应商、工厂、设备、人员或生产记录。所有企业名称均使用“示例制造商”，所有设备编号均以 `DEMO-AUTO-` 开头。

## 主题范围

- 汽车冲压设备；
- 汽车焊装设备；
- 汽车涂装设备；
- 汽车总装设备；
- 动力总成与动力电池设备；
- 汽车质量检测设备；
- 厂内物流与 AGV 设备。

## 与当前数据模型的映射

设备字段与当前 `DeviceCreate` 模型保持一致：

```text
device_code
name
model
manufacturer
location
purchase_date
commissioned_at
notes
category_ids
```

演示文件中的辅助字段不直接提交给设备创建接口：

- `category_keys`：先创建设备分类，再把分类 key 映射为返回的 UUID，填入 `category_ids`。
- `desired_status`：演示目标状态，不是 `DeviceCreate` 字段。
- `transition_plan`：创建后按状态转换接口执行的步骤。

设备创建后的默认状态是 `idle`。状态转换必须满足受控状态矩阵；非 `idle` 目标必须填写原因，报废只能从 `retired` 进入 `scrapped`。每次转换应生成独立的幂等键并使用最新 `expected_version`。

## 当前状态

当前仓库提供数据文件和字段映射，不提供自动导入脚本。自动导入作为后续更新项，在实施前需要单独的脚本、幂等和测试设计。

## 使用限制

- 仅用于本地演示、测试和截图。
- 不可作为真实设备台账、维护计划或生产决策依据。
- 不应把任何演示文件中的值改为真实凭据或生产地址。
