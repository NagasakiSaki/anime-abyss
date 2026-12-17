# Anime Abyss 面向对象需求分析与建模说明（阶段二）

> 对应《面向对象系统分析与设计》课程设计要求第二部分（需求分析）及答题纸「需求分析」章节
> 关联 PlantUML 源文件目录：[docs/uml/](uml)

---

## 一、系统备选架构（Candidate Architecture）

依据阶段一调研结论与课程轻量化约束，系统采用 **四层单体 Web 架构**，对应 UML 图 [03_candidate_architecture.puml](uml/03_candidate_architecture.puml)：

1. **边界层 / 表现层（Boundary / Views & Templates）**：由 Flask Blueprint 路由与 Jinja2/Tabler/ECharts 视图组成，负责 HTTP 参数清洗、CSRF 校验、会话鉴权与 HTML/JSON 渲染，不包含核心统计公式与数据库批处理逻辑。
2. **控制层 / 服务层（Control / Services）**：按业务域拆分为 `AuthService`、`CatalogService`、`AnalyticsService`、`LibraryService`、`ProfileService`、`RecommenderService`、`ImportService`，负责用例编排、权限隔离校验与事务边界控制。
3. **领域模型与实体层（Domain & Entities）**：包含持久化实体类（`User`/`RegisteredUser`/`Administrator`、`Anime`、`AnimeGenre`、`WatchEntry`、`ImportRun`）及纯领域算法对象（`RatingHistogram`、`ReachStrategy` 策略族、`ReachInput`、`GenreTaxonomy`）。
4. **数据持久与外部只读输入层（Persistence）**：SQLAlchemy 2.x 驱动本地 SQLite 3（启用 `WAL` 与外键约束），离线读取 `instance/incoming/dump-*.zip`。

---

## 二、迭代 1 分析类识别（BCE 模式）

基于第 1 迭代周期的 8 个核心用例（`UC02`、`UC03`、`UC05`、`UC07`、`UC08`、`UC09`、`UC12`、`UC15`），识别出以下边界类、控制类与实体/领域类：

### 2.1 边界类（Boundary Classes）
| 分析类名 | 对应代码模块（规划） | 主要职责 |
| --- | --- | --- |
| `LoginView` | `abyss/views/accounts.py` | 渲染登录表单、接收凭据、防御开放重定向并调用认证控制类 |
| `CatalogView` | `abyss/views/catalog.py` | 承接首页、发现检索、受众分析、动画冰山与图表 JSON 请求 |
| `LibraryView` | `abyss/views/library.py` | 承接个人观影记录表单提交与个人偏好画像报告页面展示 |
| `AdminImportView` | `abyss/views/admin.py` + `commands.py` | 承接管理员归档列表展示、发起导入请求及 CLI 导入入口 |

### 2.2 控制类（Control Classes）
| 分析类名 | 对应代码模块（规划） | 主要职责 |
| --- | --- | --- |
| `AuthController` | `abyss/services/accounts.py` | 用户名规范校验、账户注册、口令校验与会话状态管理 |
| `CatalogController` | `abyss/services/catalog.py` | 关键词归一化、多条件组合筛选、稳定分页与作品详情/对比组装 |
| `AnalyticsController` | `abyss/services/analytics.py` | 受众广度排行（全库/组内切换）、冰山分层查询、ECharts 聚合统计 |
| `LibraryController` | `abyss/services/library.py` | 按 `current_user.id` 隔离执行观影记录新增、幂等更新与校验 |
| `ProfileController` | `abyss/services/profile.py` | 聚合用户已看作品、计算个人婆罗门指数、归一化题材熵、雷达图与称号。推荐服务另按层轮取候选并排序 |
| `ImportController` | `abyss/services/importer.py` | 归档校验、流式解析、题材映射、策略重算与单事务快照发布/回滚 |

### 2.3 实体类与领域对象（Entity & Domain Classes）
| 分析类名 | 类型 | 关键属性与方法职责 |
| --- | --- | --- |
| `User` | 抽象/基类实体 | `id, username, password_hash, is_admin, created_at`；`set_password()`, `verify_password()` |
| `RegisteredUser` | 实体子类（泛化自 `User`） | 拥有 0..* 条 `WatchEntry`，可发起个人偏好报告与推荐 |
| `Administrator` | 实体子类（泛化自 `User`） | 具备管理员标识，可触发 `ImportRun` 快照发布 |
| `Anime` | 核心实体 | 外部主键 `id`、中/原名、日期、载体、评分、收藏与评分 JSON、预计算指标（`reach`, `cohort_reach`, `tier`, `dispersion`, `active`） |
| `AnimeGenre` | 实体 / 标签关联 | `(anime_id, label)` 受控题材标签，按作品去重 |
| `WatchEntry` | **关联类（Association Class）** | 连接 `RegisteredUser` 与 `Anime`，承载 `status, score, notes, updated_at`，联合唯一 `(user_id, anime_id)` |
| `ImportRun` | 审计实体 | `filename, snapshot_date, sha256, status, rows_read, anime_count, skipped, diagnostics, imported_at` |
| `RatingHistogram` | 值对象（领域封装） | 封装 1–10 评分计数元组，提供 `total` 与 `standard_deviation`（$N < 20$ 返回 `None`） |
| `ReachStrategy` | 抽象策略类 | 定义统一受众百分位计算契约 `group(row)` 与 `measure(row, minimum)` |
| `GlobalReach` | 策略子类 | 按输入信号完整度分组计算全库受众广度百分位 |
| `CohortReach` | 策略子类 | 按「信号完整度 + 载体 + 发行十年」分组计算同类同年代百分位（$n \ge 100$） |

---

## 三、面向对象核心特性在架构中的体现

为满足《课程设计考核标准》中「封装、继承、多态、关联类、泛化关系数据库映射」的核心评分项，系统在分析模型与代码实现中保持以下显式设计：

1. **封装（Encapsulation）**：`RatingHistogram` 将直方图合法性、总评分数、总体均值与标准差及最小样本阈值（`MIN_RATINGS=20`）封装为不可变值对象；`User` 封装加盐哈希逻辑，外部模块不直接接触明文或底层摘要算法。
2. **继承与多态（Inheritance & Polymorphism）**：
   - **行为多态**：`ReachStrategy` 定义受众广度百分位计算模板方法 `measure()`，由 `GlobalReach` 与 `CohortReach` 覆写 `group()` 分组键；`ImportController` 与 `AnalyticsController` 面向抽象策略编程，无需条件分支硬编码。
   - **角色泛化**：`User` → `RegisteredUser` / `Administrator` 在分析层表达清晰的权限继承，并在阶段三物理数据库设计中演示「泛化关系 → 单表继承（Single Table Inheritance）」的标准映射。
3. **关联类（Association Class）**：`RegisteredUser` 与 `Anime` 的多对多观影关系本身带有状态、个人评分与备注属性，因此建模为标准 UML 关联类 `WatchEntry`，在数据库层映射为带 `UNIQUE(user_id, anime_id)` 与外键约束的独立表。

---

## 四、迭代 1 用例实现与参与类汇总（VOPC 矩阵）

对应关系图见 [04_use_case_realization.puml](uml/04_use_case_realization.puml)，核心时序图与 VOPC 见 [06_seq_uc15_import.puml](uml/06_seq_uc15_import.puml)、[07_seq_uc12_profile.puml](uml/07_seq_uc12_profile.puml)、[08_seq_uc08_iceberg.puml](uml/08_seq_uc08_iceberg.puml) 与 [09_vopc_core.puml](uml/09_vopc_core.puml)。

| 迭代 1 用例 | 用例实现协作 | 参与边界类 | 参与控制类 | 参与实体 / 领域类 |
| --- | --- | --- | --- | --- |
| [UC02](ea/diagrams/Seq_UC02.png) · [参与类](ea/diagrams/VOPC_UC02.png) 登录系统 | `LoginRealization` | `LoginView` | `AuthController` | `User` (`RegisteredUser` / `Administrator`) |
| [UC03](ea/diagrams/Seq_UC03.png) · [参与类](ea/diagrams/VOPC_UC03.png) 搜索与筛选动画 | `SearchAnimeRealization` | `CatalogView` | `CatalogController` | `Anime`, `AnimeGenre`, `ImportRun` |
| [UC05](ea/diagrams/Seq_UC05.png) · [参与类](ea/diagrams/VOPC_UC05.png) 查看受众广度排行 | `ReachRankingRealization` | `CatalogView` | `AnalyticsController` | `Anime`, `ReachStrategy`, `ImportRun` |
| [UC07](ea/diagrams/Seq_UC07.png) · [参与类](ea/diagrams/VOPC_UC07.png) 查看动画数据图表 | `ChartVisualizationRealization` | `CatalogView` | `AnalyticsController` | `Anime`, `AnimeGenre`, `ImportRun` |
| [UC08](ea/diagrams/08_Seq_UC08_StratumSpectrum.png) · [参与类](ea/diagrams/VOPC_UC08.png) 探索动画冰山 | `IcebergExplorationRealization` | `CatalogView` | `AnalyticsController` | `Anime`, `AnimeGenre`, `ImportRun` |
| [UC09](ea/diagrams/Seq_UC09.png) · [参与类](ea/diagrams/VOPC_UC09.png) 添加观影记录 | `AddWatchEntryRealization` | `LibraryView` | `LibraryController` | `RegisteredUser`, `Anime`, `WatchEntry` |
| [UC12](ea/diagrams/07_Seq_UC12_ProfileReport.png) · [参与类](ea/diagrams/VOPC_UC12.png) 生成个人偏好报告 | `ProfileReportRealization` | `LibraryView` | `ProfileController` | `RegisteredUser`, `WatchEntry`, `Anime`, `AnimeGenre` |
| [UC15](ea/diagrams/06_Seq_UC15_ArchiveImport.png) · [参与类](ea/diagrams/VOPC_UC15.png) 导入与更新数据集 | `ArchiveImportRealization` | `AdminImportView` | `ImportController` | `Administrator`, `Anime`, `AnimeGenre`, `ImportRun`, `RatingHistogram`, `GlobalReach`, `CohortReach` |

---

## 五、Enterprise Architect（EA）项目建模落地指南

本地 EA 工程副本 `docs/ea/AnimeAbyss-metrics.eap` 已补充追番进度、集数校验、快照先验及 8 个用例的独立 VOPC 图。工程文件不随 Git 分发。可查阅 [EA 分析类图](ea/diagrams/05_Analysis_Classes_Iter1.png) 和 [EA 数据库图](ea/diagrams/10_ER_Data_Model.png)。下列为包结构与 PlantUML 源码的对应关系。

```text
AnimeAbyss-metrics.eap
├── 01_Use_Case_Model
│   ├── Full_Use_Case_Diagram           <- 对照 01_use_case_full.puml
│   └── Iteration1_Use_Case_Diagram     <- 对照 02_use_case_iter1.puml
├── 02_Architecture
│   └── Candidate_Architecture          <- 对照 03_candidate_architecture.puml
├── 03_Analysis_Model
│   ├── Use_Case_Realizations           <- 对照 04_use_case_realization.puml
│   ├── Analysis_Classes_Iter1          <- 对照 05_analysis_class_iter1.puml
│   ├── Sequence_Diagrams (UC02/03/05/07/08/09/12/15)
│   ├── VOPC_UC02/03/05/07/08/09/12/15  <- 各用例独立参与类图
│   └── VOPC_Core_Collaborations         <- 综合参与类视图
└── 04_Data_Model                       <- 阶段三产出 ER 与物理表模型
```
