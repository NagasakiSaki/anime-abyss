# Anime Abyss 数据库设计与系统接口契约（阶段三）

> 对应课程答题纸「系统设计（数据库设计）」章节与后端开发契约  
> 关联 ER 图：[11_er_database.puml](file:///d:/University_G3/code/animeabassy/docs/uml/11_er_database.puml) · 对应 ORM 模型：[models.py](file:///d:/University_G3/code/animeabassy/abyss/models.py)

---

## 一、从面向对象分析模型到关系数据库的映射过程

本节严格对照课程要求，说明所有持久化实体类、类间关系、关联类及泛化关系到 SQLite 物理表的映射规则：

### 1.1 类与数据表的映射（1:1 物理合并优化）
| 分析类 | 物理表 | 映射说明 |
| --- | --- | --- |
| `User` / `RegisteredUser` / `Administrator` | `user` | **泛化关系 → 单表继承（Single Table Inheritance）**。两类角色属性高度一致，仅权限存在差异，通过布尔鉴别列 `is_admin`（0=注册用户，1=管理员）区分，避免多表 JOIN 并简化 Flask-Login 加载。 |
| `Anime` +（逻辑指标 `AnimeMetrics`） | `anime` | **1:1 关联物理合并**。作品元数据与预计算的受众广度指标（`reach`, `cohort_reach`, `tier`, `dispersion`）具有严格 1:1 生命周期，合并至同一宽表可消除每次分页/排序/筛选的 1:1 连接开销，并支持单表复合索引。 |
| `AnimeGenre` | `anime_genre` | 受控题材多值属性规范化为独立关联表，采用 `(anime_id, label)` 联合主键保证同一作品在同一题材中最多计一次，并对 `label` 建索引加速按题材筛选与聚合。 |
| `WatchEntry` | `watch_entry` | **关联类（Association Class）映射**。`RegisteredUser` 与 `Anime` 的多对多观影关系携带 `status`、`score`、`episodes_watched`、`episode_total`、`notes`、`updated_at` 业务属性，映射为独立表，设置 `UNIQUE(user_id, anime_id)` 保证语义唯一性，配合 `CHECK` 约束保障五态枚举与 1–10 分区间合法。 |
| `ImportRun` | `import_run` | 快照版本与导入诊断审计实体，直接映射为独立表，记录每次成功发布与失败回滚的完整元信息。 |
| `AnimeRaterInsight` | `anime_rater_insight` | **按需稀疏缓存表（1:0..1）**。仅对用户点击「透视评分用户资历」的作品保存 ~250 字节抽样聚合统计（7 天 TTL），零全库空间膨胀。 |

### 1.2 外键与快照更新完整性设计
- `anime_genre.anime_id -> anime.id (ON DELETE CASCADE)`；
- `anime_rater_insight.anime_id -> anime.id (ON DELETE CASCADE)`；
- `watch_entry.user_id -> user.id (ON DELETE CASCADE)`；
- `watch_entry.anime_id -> anime.id`（**不级联删除**）：归档更新时若某旧条目不再出现在新快照中，`ImportController` 仅将其置 `anime.active = False` 而不物理删除行，从而永久保护用户历史观影记录不因数据更新而损坏。
- SQLite 连接钩子强制开启 `PRAGMA foreign_keys=ON`、`PRAGMA journal_mode=WAL` 与 `PRAGMA busy_timeout=15000`。

---

## 二、物理表数据字典

### 2.1 `user`（用户与管理员表）
| 字段名 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | INTEGER | PK, AUTO | 用户内部主键 |
| `username` | VARCHAR(32) | NOT NULL, UNIQUE (NOCASE) | 用户名（大小写不敏感唯一） |
| `password_hash` | VARCHAR(255) | NOT NULL | Werkzeug 加盐口令哈希 |
| `is_admin` | BOOLEAN | NOT NULL, DEFAULT 0 | 单表继承鉴别列（0=普通用户，1=管理员） |
| `created_at` | DATETIME | NOT NULL | UTC 创建时间 |

### 2.2 `anime`（动画作品与快照指标表）
| 字段名 | 类型 | 约束 / 索引 | 说明 |
| --- | --- | --- | --- |
| `id` | INTEGER | PK (非自增) | Bangumi 官方条目 ID |
| `name` / `name_cn` | VARCHAR(500) | NOT NULL | 原名 / 中文名（空字符串表示缺失） |
| `search_text` | TEXT | NOT NULL | NFKC 归一化+小写折叠检索串 |
| `summary` | TEXT | NOT NULL | 纯文本简介（渲染自动转义） |
| `date` / `year` | DATE / INTEGER | 可空, `ix_anime_release` | ISO 发行日期 / 派生年份 |
| `platform` | INTEGER | NOT NULL, `ix_anime_release` | 纯动画与动画电影载体代码（1 TV / 2 OVA / 3 剧场版 / 5 WEB） |
| `region` / `source_type` | VARCHAR(16) | 可空, `ix_anime_region` | 地区（日本/中国/欧美/韩国/其他）与原作来源（原创/漫画改/小说·轻改/游戏改） |
| `score` / `bayes_score` / `bgm_rank` | FLOAT / FLOAT / INTEGER | 可空, `ix_anime_bayes`, `ix_anime_bgm_rank` | Bangumi 原始评分 / 贝叶斯加权口碑 / 官方排名（>0） |
| `ratings` / `favorites` | JSON | 可空 | 原始 1–10 评分桶 / 五态收藏计数 JSON |
| `source_tags` / `directors` / `studios` / `infobox` | JSON | NOT NULL | 原始标签、监督、动画制作公司与完整 Bangumi Infobox 字段 |
| `rating_count` / `collection_count` | INTEGER | 可空 | 派生总评分人数 $N$ / 五态收藏总数 $C$ |
| `dispersion` / `polarization` | FLOAT | 可空 | 评分总体标准差 $\sigma$ / 双峰两极分化度 $P$（仅 $N \ge 20$ 计算） |
| `completion_rate` / `drop_rate` / `hardcore_score` | FLOAT | 可空, `ix_anime_hardcore` | 完播率、弃坑率与硬核含金量综合分（v3 第 5 维） |
| `active` | BOOLEAN | NOT NULL, 复合索引前导列 | 是否属于当前已发布快照 |
| `reach` / `reach_n` | FLOAT / INTEGER | 可空, `ix_anime_reach` | 全站广度百分位 $G$ / 全站有效样本量 |
| `cohort_reach` / `cohort_n` | FLOAT / INTEGER | 可空 | 同类同年代组内百分位 / 组内样本量（不足 100 时 `cohort_reach` 为空） |
| `tier` | INTEGER | 可空, `ix_anime_tier` | 百分位五层受众层级（0 破圈大众热门 ～ 4 深渊级冷门） |
| `synced_at` | DATETIME | 可空 | 单条目最近一次实时同步时间 |

### 2.3 `anime_genre`（受控题材关联表）
| 字段名 | 类型 | 约束 / 索引 | 说明 |
| --- | --- | --- | --- |
| `anime_id` | INTEGER | PK, FK(`anime.id`, CASCADE) | 动画 ID |
| `label` | VARCHAR(32) | PK, INDEX | 受控标准题材名（30 类，经实测覆盖 72.8% 公开作品） |

### 2.4 `watch_entry`（个人观影记录表 / 关联类）
| 字段名 | 类型 | 约束 / 索引 | 说明 |
| --- | --- | --- | --- |
| `id` | INTEGER | PK, AUTO | 记录主键 |
| `user_id` | INTEGER | NOT NULL, FK(`user.id`, CASCADE), INDEX | 所属用户（隔离键） |
| `anime_id` | INTEGER | NOT NULL, FK(`anime.id`) | 关联动画 |
| `status` | VARCHAR(12) | NOT NULL, CHECK(`wish/doing/done/on_hold/dropped`) | 五态观影状态 |
| `score` | INTEGER | 可空, CHECK(`1..10`) | 个人 1–10 整数评分 |
| `episodes_watched` | INTEGER | NOT NULL, DEFAULT 0, CHECK(0..99999) | 已看集数 |
| `episode_total` | INTEGER | 可空, CHECK(1..99999 且不小于已看集数) | 用户填写的总集数，空值代表未知 |
| `notes` | VARCHAR(1000) | NOT NULL, DEFAULT `""` | 个人备注 |
| `updated_at` | DATETIME | NOT NULL | 最后更新时间 |
| — | 复合唯一 | `UNIQUE(user_id, anime_id)` | 每位用户对每部作品仅保留一条记录 |

### 2.5 `import_run`（快照导入审计表）
| 字段名 | 类型 | 约束 / 索引 | 说明 |
| --- | --- | --- | --- |
| `id` | INTEGER | PK, AUTO | 批次号 |
| `filename` | VARCHAR(250) | NOT NULL | 归档文件名 |
| `snapshot_date` | DATE | NOT NULL | 快照日期 |
| `prior_mean` | REAL | 可空 | 成功发布时有评分作品的算术平均分。批量与单条口碑、五维评分共用。失败批次不作为基准。 |
| `sha256` | VARCHAR(64) | NOT NULL, INDEX | 文件 SHA-256（幂等判重） |
| `status` | VARCHAR(12) | NOT NULL | `published` 或 `failed` |
| `rows_read` / `anime_count` / `skipped` | INTEGER | NOT NULL | 扫描总行数 / 发布动画数 / 跳过数 |
| `diagnostics` | JSON | NOT NULL | 最多 40 条清洗与错误诊断消息 |
| `imported_at` | DATETIME | NOT NULL | 导入时间戳 |

### 2.6 `anime_rater_insight`（Bangumi 评分用户资历稀疏缓存表）
| 字段名 | 类型 | 约束 / 索引 | 说明 |
| --- | --- | --- | --- |
| `anime_id` | INTEGER | PK, FK(`anime.id`, CASCADE) | 关联动画 ID（仅在按需抽样后创建行） |
| `sample_size` / `total_comments` | INTEGER | NOT NULL | 去重后有效抽样评分人数 / 总公开评论数 |
| `raw_mean` / `weighted_mean` / `veteran_shift` | FLOAT | 可空 | 抽样原始均分 / 注册资历加权均分 / 资历偏移 |
| `veteran_mean` / `newbie_mean` | FLOAT | 可空 | 老号（≥3年）均分 / 新号（<1年）均分 |
| `pos_count` / `pos_avg_years` / `neg_count` / `neg_avg_years` | INTEGER / FLOAT | 可空 | 好评（8–10）与差评（1–5）人数及平均注册年数 |
| `verdict_label` / `brahmin_delta` | VARCHAR(32) / FLOAT | NOT NULL | 透明结论标签与婆罗门参考修正值 |
| `fetched_at` | DATETIME | NOT NULL | 抽样缓存时间（7 天 TTL） |

---

## 三、受控题材映射表（实测覆盖率 72.8%）

经本地全量验证（`dump-2026-11-24.210413Z.zip`，剔除 `nsfw=true` 与 54 条 `R18` 边缘条目后共 28,932 条公开动画），30 个标准题材覆盖 **21,075 部（72.8%）** 作品，且与载体、地区、原作来源严格正交：

> 科幻、机战、奇幻、玄幻、武侠、异世界、冒险、战斗、悬疑、恐怖、剧情、日常、治愈、喜剧、校园、青春、恋爱、后宫、百合、BL、音乐、偶像、运动、美食、职场、家庭、儿童、历史、战争、短片/泡面。

---

## 四、Web 路由与 JSON API 契约

| Blueprint | 方法与路径 | 权限 | 用例 | 职责 |
| --- | --- | --- | --- | --- |
| `catalog` | `GET /` | 公开 | UC07 | 首页 Dashboard（宏观 KPI、热门与小众佳作、年代/题材真实 ECharts 图表） |
| `catalog` | `GET /discover` | 公开 | UC03 | 动画发现页（支持 `preset` 6 项严门槛一键精选、`region`/`source`/`platform`/`genre`/`decade`/`tier` 与 `bgm_rank` 排序）。可组合 `min_score`、`min_votes` 和登录后的 `unseen=1`。`pick=1` 将随机命中的作品重定向至详情页 |
| `catalog` | `GET /anime/<int:anime_id>` | 公开 | UC04/UC06 | 动画详情页（高清封面、Bangumi Infobox 详细信息、跳转原页、评分分布、评分者资历透视、婆罗门 v3 试算） |
| `catalog` | `GET /cover/<int:anime_id>` | 公开 | UC04 | 高清官方封面同源代理（按需拉取 + 本地有界 LRU/TTL 缓存，离线无缝回退 SVG） |
| `catalog` | `POST /anime/<int:anime_id>/refresh` | 公开+CSRF | UC04 | 单条目实时同步官方 OpenAPI v0 评分/收藏/Infobox/高清封面（60s 冷却） |
| `catalog` | `POST /anime/<int:anime_id>/rater-insight` | 公开+CSRF | UC04 | 按需抽样 Bangumi 评分用户注册资历并区分好差评（7 天稀疏缓存） |
| `catalog` | `GET /analytics` | 公开 | UC05/UC06/UC07 | 受众广度分析页（Bangumi 排名/广度/小众掘金/婆罗门 v3/两极争议/完播榜 + 5 类 ECharts） |
| `catalog` | `GET /iceberg` | 公开 | UC08 | 五层受众广度光谱交互页（彩色液态五层卡片 + 地区/载体/来源/题材无刷新联动） |
| `catalog` | `GET /compare` | 公开 | UC13 | 2–4 部动画多维度对比页（`?ids=253,115908`） |
| `catalog` | `GET /api/iceberg` | 公开 | UC08 | 冰山切换层级无刷新 JSON 数据接口 |
| `catalog` | `GET /api/analytics/charts` | 公开 | UC07 | 受众分析 ECharts 真实聚合数据接口（支持按载体/年代过滤） |
| `catalog` | `GET /api/anime/search` | 公开 | UC13/UC09 | 轻量级作品自动补全检索 JSON（供对比页与个人空间快速添加） |
| `accounts` | `GET/POST /login`, `/register`, `/account`; `POST /logout` | 公开/登录 | UC01/UC02 | 账户认证与改密 |
| `library` | `GET /library` | 登录 | UC09–UC11 | 个人观影空间（五态过滤、片名和备注关键词 `keyword`、列表管理、快速添加） |
| `library` | `POST /library/entries` | 登录+CSRF | UC09/UC10 | 新增或更新本人观影记录，新增表单使用 `create_only=1`，编辑表单提交 `version`（原 updated_at 的 ISO 时间）、`watched` 与 `total`。版本冲突时 JSON 返回 409，页面表单重定向并提示刷新 |
| `library` | `POST /library/entries/<int:anime_id>/wish` | 登录+CSRF | UC09 | 仅新增想看，已有记录不变 |
| `library` | `POST /library/entries/<int:anime_id>/advance` | 登录+CSRF | UC10 | 按旧值 `previous` 和页面版本 `version` 条件更新，增加一集并判断是否完播 |
| `library` | `GET /library/export.csv` | 登录 | UC10 | 下载本人全量记录，UTF-8 BOM，禁止缓存 |
| `library` | `POST /library/entries/<int:anime_id>/delete` | 登录+CSRF | UC11 | 核对页面版本 `version` 后删除本人观影记录 |
| `library` | `GET /profile/report` | 登录 | UC12/UC14 | 个人偏好画像报告页（婆罗门指数、审美雷达图、二次元成分鉴定、个性化推荐） |
| `admin` | `GET/POST /admin/` | 管理员+CSRF | UC15 | 管理员本地归档导入与历史诊断控制台 |
