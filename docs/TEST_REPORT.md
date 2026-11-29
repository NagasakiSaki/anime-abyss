# Anime Abyss 系统测试与验收报告（v3 终版）

> 测试日期：2026 年 11 月 29 日 · 执行环境：Windows 11 / Python 3.13.2 / SQLite 3.45.3 / Flask 3.1.3 / Waitress 3.0.2  
> 测试隔离声明：所有自动化测试（`tests/`）均使用**明确标注的模拟合成数据夹具**与临时 SQLite 数据库，绝不污染 `instance/abyss.sqlite3` 真实数据。

---

## 一、自动化测试结果（Pytest）

执行命令：`pytest -v`  
测试结果：**26 / 26 全部通过（0 失败，耗时 ~4.5 秒）**

| 测试模块 | 用例数量 | 核心验证点 | 结果 |
| --- | :---: | --- | :---: |
| `test_domain_algorithms.py` | 11 | 评分直方图/标准差/双峰极化/香农熵、经验贝叶斯评分、五态完播/弃坑率、双信号广度、幂律五层边界、多态 `ReachStrategy`、婆罗门 v3 五维调权与重归一、硬核含金量三项子信号、MAL Affinity 皮尔逊相关性、30 类受控题材、地区/来源映射与 Bangumi Infobox 双格式解析 | PASS |
| `test_importer.py` | 3 | 纯动画/动画电影精准过滤（剔除非动画/NSFW/R18/MV/PV/动态漫画）、重复 SHA-256 幂等、`subject-relations`/`subject-persons`/`person` 关联与主创解析、损坏 ZIP 事务回滚与软下线外键保护 | PASS |
| `test_auth_and_isolation.py` | 4 | 注册/登录/防开放重定向、普通用户 `/admin/` 403 与管理员 200 RBAC、跨用户 `WatchEntry` 严格隔离、Flask-WTF CSRF 强制拦截 | PASS |
| `test_live_sync_and_cache.py` | 3 | 高清封面有界 LRU 淘汰与 TTL 过期、Bangumi OpenAPI v0 `collect -> done` 映射、`aux/latest.json` 归档元信息校验 | PASS |
| `test_rater_insight.py` | 3 | Bangumi 公开评分者注册资历权重单调性、老用户力挺 vs 老号差评预警（含小样本保护）、7 天稀疏缓存 + 60 秒冷却 + 离线拦截与详情页渲染 | PASS |
| `test_views_profile_recommender.py` | 2 | 公开页 200/404、Bangumi 官方 `bgm_rank` 排序、地区/来源组合筛选、6 项严门槛一键精选防低票污染、空态与冷启动推荐、偏好画像雷达图与 TF-IDF 推荐 | PASS |

---

## 二、Bangumi 官方真实归档端到端导入与数据核验

使用官方快照 `instance/incoming/dump-2026-11-24.210413Z.zip`（461 MB，SHA-256 校验通过）：
- **全量发布**：流式解析 `subject` + `subject-relations` + `subject-persons` + `person`，**24.1 秒**原子发布 **23,879 部**纯动画与动画电影（`TV` / `剧场版` / `OVA` / `WEB`），额外 7.7 秒全量回填 23,879 部完整 Bangumi Infobox；
- **幂律五层真实分布（有效分层 23,515 部）**：
  - 破圈大众热门（Top 3%）：**705 部** · 圈内主流（Top 3–15%）：**2,822 部** · 小众进阶（Top 15–35%）：**4,703 部** · 深度冷门（Top 35–65%）：**7,056 部** · 深渊级冷门（Bottom 35%）：**8,229 部**；
- **地区与来源覆盖**：日本 9,784 / 中国 4,763 / 欧美 4,674 / 韩国 322 / 其他 23；原创 5,649 / 漫画改 5,140 / 小说·轻改 2,357 / 游戏改 1,255；带官方 `bgm_rank` 排名 8,907 部。
- **精简 6 表物理结构**：`user`、`anime`、`anime_genre`、`watch_entry`、`import_run`、`anime_rater_insight`。

---

## 三、端到端实时浏览器实测结果

在 `http://127.0.0.1:5055`（desktop `1440×900` 与 mobile `390×844`）完成多轮实测，**全程 0 JS 控制台报错、0 HTTP 404/500 错误**：
1. **首页 Dashboard (`/`)**：展示选题核心「动画受众广度与观众偏好可视化分析」、4 色 KPI、五层受众光谱入口、年代趋势与热门题材 ECharts 图表及热门/小众海报墙。
2. **受众分层图谱 (`/iceberg`)**：5 张彩色液态玻璃卡片展示 15 张高清代表作封面，切换分层与地区/来源筛选无刷新联动更新；顶栏「暂停动效 / 开启动效」开关正常。
3. **动画发现 (`/discover`)**：默认按 Bangumi 官方 `bgm_rank`（`#1 → #2 → #3 → #4`）排序，地区胶囊（中国/日本/欧美/韩国）与 6 项严门槛一键精选（大众佳作/大众粪作/小众宝藏/小众雷区/争议厨战/深渊考古）均精准生效且无低票噪音。
4. **作品详情页 (`/anime/28065`, `/anime/265`)**：高清原图封面（如 `28065` 实测 `2000×3000`）、醒目「前往 Bangumi 详情页」外链按钮、完整 Infobox 信息卡片、婆罗门 v3 五维滑块实时重算、以及按需抽样 Bangumi 公开评分用户资历（EVA 实测抽样 95 位评论者，本地缓存 7 天）。
5. **受众分析与个人偏好画像 (`/analytics`, `/profile/report`)**：5 类 ECharts 图表、Bangumi 排名与婆罗门 v3 榜单、个人审美五维雷达图、常看监督/动画公司标签与 TF-IDF 透明推荐均渲染准确。
