# Anime Abyss 系统架构设计（ARCHITECTURE）

> 状态：阶段一推荐的最简开发架构草案，待用户确认后进入阶段二（UML）与阶段三（数据库细化）。

## 1. 总体架构风格

采用 **单体四层 MVC / 分层 Web 架构**，以最少依赖实现全部功能并与 OOAD 课程模型一一对应：

```text
+-------------------------------------------------------------------+
|  表现层（Presentation）                                            |
|  Jinja2 服务端模板 + 本地 Tabler v1.7.5 + 本地 Apache ECharts      |
|  少量原生 JS（图表初始化、冰山联动、权重试算、多作品对比交互）      |
+-------------------------------------------------------------------+
                                 | HTTP / JSON / HTML Form (CSRF)
+-------------------------------------------------------------------+
|  控制层 / 边界层（Views / Flask Blueprints + CLI）                 |
|  catalog (首页/发现/详情/分析/冰山/对比)                           |
|  accounts (注册/登录/登出/改密)                                    |
|  library (观影记录 CRUD / 偏好画像报告 / 推荐)                     |
|  admin (本地归档导入与批次历史)  +  commands (CLI 运维命令)        |
+-------------------------------------------------------------------+
                                 | 业务调用
+-------------------------------------------------------------------+
|  业务逻辑层（Services + Domain）                                   |
|  services/: importer, catalog, analytics, library, profile,       |
|             recommender, accounts                                 |
|  domain.py: RatingHistogram, ReachStrategy (Global/Cohort),       |
|             iceberg_tier, weighted_index, genre_taxonomy          |
+-------------------------------------------------------------------+
                                 | SQLAlchemy 2.x ORM / Core
+-------------------------------------------------------------------+
|  数据持久层（Persistence）                                         |
|  SQLite 3 (WAL + Foreign Keys) -> instance/abyss.sqlite3          |
|  本地只读数据源 -> instance/incoming/dump-*.zip                    |
+-------------------------------------------------------------------+
```

## 2. 目录与模块规划

```text
animeabassy/
├── abyss/
│   ├── __init__.py            # Flask 应用工厂 create_app、SQLite PRAGMA、CSRF、全局模板过滤器
│   ├── models.py              # SQLAlchemy 实体模型（User, Anime, AnimeGenre, WatchEntry, ImportRun）
│   ├── domain.py              # 纯领域对象与无副作用算法（RatingHistogram, ReachStrategy, 婆罗门指数, 冰山, 题材映射）
│   ├── commands.py            # Flask CLI: init-db, import-bangumi, create-admin
│   ├── services/
│   │   ├── accounts.py        # 账户注册、密码校验与权限辅助
│   │   ├── importer.py        # ZIP 流式解析、数据清洗、分批入库、指标发布与事务回滚
│   │   ├── catalog.py         # 作品检索、多条件组合筛选、排序、分页、作品详情与对比数据
│   │   ├── analytics.py       # 首页概览、广度排行、冰山分层、ECharts 图表聚合查询
│   │   ├── library.py         # 个人观影记录增删改查（严格按 user_id 隔离）
│   │   ├── profile.py         # 个人偏好统计、雷达图、二次元成分鉴定与模板报告
│   │   └── recommender.py     # 标签 Jaccard + 口碑加权推荐与冷启动回退
│   ├── views/
│   │   ├── catalog.py         # 访客公共页面与图表数据接口
│   │   ├── accounts.py        # 登录/注册/登出/账户管理
│   │   ├── library.py         # 个人空间、观影记录表单、偏好报告与推荐页
│   │   └── admin.py           # 管理员归档导入控制台
│   ├── templates/             # Jinja2 模板（base.html 及 7 大核心页面）
│   └── static/
│       ├── css/abyss.css      # 深海蓝/冰蓝/紫暗色主题与玻璃态样式覆盖
│       ├── js/                # ECharts 渲染、冰山交互、权重滑块与对比逻辑
│       ├── img/               # 本地 SVG 动画占位封面
│       └── vendor/            # 固定版本 Tabler、ECharts 及对应 LICENSE/NOTICE
├── docs/
│   └── uml/                   # PlantUML 源文件（用例图、类图、时序图、活动图、ER 图）
├── tests/                     # Pytest 单元测试、导入测试、权限隔离测试与视图测试
├── instance/                  # （Git 忽略）SQLite 运行库、本地密钥、incoming/dump-*.zip
├── requirements.txt
└── requirements-dev.txt
```

## 3. 面向对象设计（OOAD）关键映射

为满足课程考核中「封装、继承、多态、关联类、泛化关系数据库映射」的要求，架构在代码中显式保留以下对象结构：

1. **封装（Encapsulation）**：
   - `RatingHistogram` 封装 1–10 分计数分布的校验、总评分数与总体标准差计算；
   - `User` 封装口令加盐哈希与校验方法（`set_password` / `verify_password`）。
2. **继承与多态（Inheritance & Polymorphism）**：
   - `ReachStrategy` 抽象基类定义统一接口 `group(row)` 与 `measure(row, minimum)`，由 `GlobalReach`（全站基准）与 `CohortReach`（同类同年代基准）分别实现，受众分析服务与导入发布服务通过统一策略接口调用。
   - 分析模型中的 `User`（基类）→ `RegisteredUser` / `Administrator`（子类）在物理数据库层通过**单表继承（Single Table Inheritance）**以 `is_admin` 鉴别列映射至 `user` 表。
3. **关联类（Association Class）**：
   - `WatchEntry` 作为 `User` 与 `Anime` 多对多关系的关联类，承载观影状态（`wish/doing/done/on_hold/dropped`）、个人评分（1–10 可空）、备注与更新时间，并通过数据库唯一约束 `UNIQUE(user_id, anime_id)` 保证语义一致。
4. **1:1 实体与指标物理合并**：
   - 分析模型中可将作品元数据（`Anime`）与受众指标（`AnimeMetrics`）逻辑分离；物理设计中为消除每次筛选排序的 1:1 JOIN 开销，合并存储于 `anime` 表，在课程数据库设计文档中完整说明该物理优化依据。

## 4. 核心数据表概览（SQLite）

| 表名 | 职责 | 关键字段与约束 |
| --- | --- | --- |
| `user` | 用户与管理员账户 | `id(PK)`, `username(UNIQUE, NOCASE)`, `password_hash`, `is_admin`, `created_at` |
| `anime` | 动画元数据与快照指标 | `id(PK, Bangumi ID)`, `name`, `name_cn`, `search_text`, `date`, `year`, `platform`, `score`, `bgm_rank`, `ratings(JSON)`, `favorites(JSON)`, `source_tags(JSON)`, `rating_count`, `collection_count`, `dispersion`, `active`, `reach`, `reach_n`, `cohort_reach`, `cohort_n`, `tier` |
| `anime_genre` | 受控题材标签关联表 | `(anime_id, label)` 复合主键，`anime_id` 外键级联删除，`label` 建索引 |
| `watch_entry` | 个人观影记录（关联类） | `id(PK)`, `user_id(FK)`, `anime_id(FK)`, `status(CHECK)`, `score(CHECK 1..10)`, `notes`, `updated_at`, `UNIQUE(user_id, anime_id)` |
| `import_run` | 快照导入审计与版本记录 | `id(PK)`, `filename`, `snapshot_date`, `sha256`, `status(published/failed)`, `rows_read`, `anime_count`, `skipped`, `diagnostics(JSON)`, `imported_at` |

## 5. 关键数据流与安全边界

- **快照更新事务流**：流式读取 ZIP → 过滤 `type=2` 且合规非成人条目 → 批量 Upsert `anime` 与重建 `anime_genre` → 将旧版本缺失条目置 `active=False`（不删除，保护用户历史 `watch_entry`）→ 全量重算 `GlobalReach` / `CohortReach` / `tier` → 写入 `import_run(status='published')` 单事务提交；任意异常回滚并独立记录 `failed` 审计行。
- **权限与安全边界**：全站 POST 表单启用 Flask-WTF CSRF；密码采用 Werkzeug 哈希；Cookie 启用 `HttpOnly` + `SameSite=Lax`；个人记录读写强制绑定 `current_user.id`；`/admin` 蓝图强制校验 `current_user.is_admin`，普通用户返回 403。
