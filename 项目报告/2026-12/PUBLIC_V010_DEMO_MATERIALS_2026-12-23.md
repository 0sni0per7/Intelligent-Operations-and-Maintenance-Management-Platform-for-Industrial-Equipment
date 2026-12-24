# 公开版 v0.1.0 演示材料验收记录

> 日期：2026-12-23（Asia/Shanghai）
>
> 目的：为公开 README 提供来自真实本地运行结果的截图、演示视频、架构图和设备生命周期图。

## 1. 产出

### 1.1 页面截图

| 文件 | 内容 | 尺寸 |
|---|---|---|
| [login.png](../../docs/assets/images/login.png) | 本地登录页 | 1440×900 |
| [device-list.png](../../docs/assets/images/device-list.png) | 合成汽车产业设备、状态和分类 | 1440×1084 |
| [device-create-dialog.png](../../docs/assets/images/device-create-dialog.png) | 新建设备表单 | 1440×1084 |
| [device-status-dialog.png](../../docs/assets/images/device-status-dialog.png) | 受控状态转换与原因 | 1440×1084 |
| [device-recycle-bin.png](../../docs/assets/images/device-recycle-bin.png) | 回收站、删除原因和保留到期时间 | 1347×720 |

截图来自全新克隆启动后的真实浏览器页面，不是界面效果图或模板截图。

### 1.2 演示视频

- 文件：[device-lifecycle-demo.webm](../../docs/assets/demo/device-lifecycle-demo.webm)
- 分辨率：1280×720；
- 帧率：25 fps；
- 时长：64.44 秒；
- 编码：VP9/WebM；
- 大小：6,182,586 字节。

视频展示创建设备、转换为运行状态、软删除、进入回收站和恢复。视频复用已完成登录的浏览器状态，不录制管理员密码输入。

### 1.3 架构图与生命周期图

- [系统架构](../../docs/ARCHITECTURE.md)：浏览器、React、OpenAPI 客户端、FastAPI、生命周期模块和 PostgreSQL；
- [设备生命周期](../../docs/DEVICE_LIFECYCLE.md)：状态转换矩阵、软删除与恢复、设备编号、版本和幂等规则。

两张图使用 Mermaid 保存为可审阅文本，GitHub 可以直接渲染。

## 2. 演示数据

使用 `demo-data/automotive_industry_demo_devices.json`：

- 7 个设备分类；
- 14 个设备编号互不重复的合成设备；
- 所有名称、制造商、地点和日期均为自行生成的演示内容；
- 未使用网络调研或真实企业、设备、人员、生产数据；
- 文件未发现邮箱、密码或密钥字段。

按 D3-A，仓库继续只提供数据、映射和人工操作说明，没有增加自动导入工具。

## 3. 隐私与安全检查

- 对 6 个公开材料文件执行二进制扫描，没有发现临时 `.env` 中的 `SECRET_KEY`、管理员密码、数据库密码或本机用户名；
- 人工查看设备列表、状态对话框和回收站截图，画面仅包含合成设备与 `admin@example.com` 示例管理员邮箱；
- 截图和视频不含真实公司、人员、生产记录、凭据或在线部署地址；
- 视频没有录制登录输入过程。

## 4. 品牌收口

M6 已将界面 Logo、页面标题、页脚、GitHub 仓库链接和社交预览替换为项目身份。截图和视频已在品牌替换后重新生成，不再显示 FastAPI 模板名称。上游 MIT 许可和来源说明继续保留在 README 与 LICENSE 中。

## 5. 完成标志

- README 已直接展示设备列表、状态对话框和回收站；
- 视频链接和文件存在且时长为 64.44 秒；
- 架构和设备生命周期说明可从文档索引访问；
- 演示数据与材料已完成基础敏感信息检查；
- 所有材料均可从仓库内 Markdown 直接定位。
