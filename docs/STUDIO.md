# 选片与追番改进记录

## 业务规则

- 想看须为 0 集。已知总集数时，看过须满集。片单标签显示全账户数量，筛选结果单独计数。
- 详情和片单表单以 updated_at 的 ISO 时间作为 version，保存、追番、删除前核对版本。冲突时保留较新记录，提示刷新。

- 首页「随机佳作」要求社区评分至少 7 分、评分人数至少 100 人。登录时会排除片单中的五种状态。发现页的随机按钮沿用用户自己填写的条件，空结果不会放宽门槛。
- 「想看」只在片单没有该作品时插入记录。详情页和片单都可以编辑集数。旧表升级时将已看集数设为 0，总集数留空，不猜测老记录的进度，也不改变原有状态。
- 从「想看」或「在看」点「+1 集」会将状态设为「在看」，达到总集数时设为「看过」。服务端按用户、作品、状态、原集数和上限执行条件更新。重复提交旧进度会被拒绝。总集数未知时，用户可自行标记「看过」。
- 编辑表单用不可变值对象 `WatchProgress` 解析集数并判断完播，`WatchEntry` 负责持久化。个人片单的查询、导出、更新和删除均由服务端使用当前会话用户 ID 限定。导出时会为可能被电子表格识别成公式的片名和备注添加单引号前缀。
- 受众分析按发行年份向下取整至十年。1960 年前和日期未知各自统计。首页只取使用到的两组图表数据。归档发布后运行 SQLite 的 `ANALYZE anime`，帮助查询规划器选择索引。

数据库和路由见 [接口文档](DATABASE_AND_CONTRACTS.md)。本分支的进度字段与对象协作以 [分析类图源码](uml/05_analysis_class_iter1.puml) 和 [数据库图源码](uml/11_er_database.puml) 为准。EA 工程副本及对应的分析类图和数据库图已同步追番字段。新版 [分析类图](uml/05_analysis_class_iter1.png) 和 [数据库图](uml/11_er_database.png) 由 PlantUML 生成。

## 本机验证

2026-12-12 使用 Python 3.13 和官方归档 `dump-2026-12-08.210335Z.zip`。归档 SHA-256 为 `14ab1b09d039aa5c5d2274c6ace8c94c4c6f51b210e76d8ae863c7a7cb5d5eb0`。共 24,037 部活跃作品，其中 23,589 部可分层，11,345 部至少有 20 人评分。年代分组数量加上 3,258 部日期未知作品与活跃作品总数相等。

- 37 项 pytest 测试通过，含旧表迁移、跨用户隔离、筛选与随机抽取、重复提交、CSV、登录回跳和年代统计。测试使用独立的合成数据。
- 在 jsdom 中检查首页、发现、详情、片单和对比页的键盘操作、清单持久化、数量上限、删除确认与菜单控制。未进行真实浏览器视觉验收。
- 使用回环地址上的 Waitress 测试 10 个页面请求、两个 JSON 接口以及本地静态资源。下表记录同一份数据上各一次请求的端到端耗时，单位为毫秒，未包括浏览器渲染和外部封面下载。磁盘缓存和机器负载可能影响结果。

| 请求 | 查询优化前 | 查询优化后 |
| --- | ---: | ---: |
| 首页 | 2260 | 283 |
| 默认发现页 | 569 | 59 |
| 默认分析页 | 2030 | 215 |
| 中文联想搜索「星际牛仔」 | 347 | 23 |

如 Windows 的系统临时目录拒绝访问，可以在仓库根目录使用新的测试专用目录。

```powershell
New-Item -ItemType Directory -Force -Path instance | Out-Null
.\.venv\Scripts\python.exe -m pytest -q --basetemp="instance/test-$([guid]::NewGuid())"
```

## 首页插画

[蓝调时刻](../abyss/static/img/blue-hour.webp) 使用内置 imagegen 生成，打包为 WebP，画面文字由 HTML 单独排版。生成提示词如下。

> Use case: illustration-story. Original panoramic 3:1 anime key visual for the Anime Abyss website, no text. A vivid hand-painted Japanese animation film still: an enormous luminous blue humpback whale with starlight freckles and glowing fin edges floats weightlessly across a twilight sky, above a densely detailed hillside Japanese seaside town, tiny amber window lights reflected in the bay, distant islands, a narrow peach-pink horizon, swirling cobalt summer clouds and scattered shooting stars. On the far right a lone traveler in an ivory jacket with a small orange backpack, viewed from behind on a dark rooftop by a wire fence gazing at the whale. Breathtaking sense of scale, crisp graphic silhouettes, delicate line art, rich ultramarine and turquoise, cinematic rim light, serene and adventurous. Composition for a wide web banner: place the ENTIRE whale swimming left on the RIGHT half, head at 55% width, tail 90%, center vertically. Keep left third of frame calm, dark indigo sky, unobtrusive shadowy scenery for later HTML overlay. Keep visual focal points in the middle vertical 55 percent for responsive cropping. Full bleed landscape artwork only, no UI, no lettering, no watermark.
