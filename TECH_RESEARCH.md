# Anime Abyss 阶段一技术调研与验证报告（Gemini 独立复核版）

> 复核日期：2026 年 11 月 28 日 · 对应《面向对象系统分析与设计》课程选题第 25 题  
> 说明：本报告基于 Gemini 对 9 个参考开源仓库的**源码与许可证一手核验**、对本地 Bangumi 官方归档的**全量脚本实测**，以及对工作区环境与遗留代码的**独立审计**整理而成。

---

## 一、核心结论与推荐方案

以 **Bangumi 官方周更归档 + Python/Flask + SQLite/SQLAlchemy + Jinja2 + 本地 Tabler v1.7.5 + 本地 Apache ECharts** 实现单体 Web 应用。

- **数据源结论**：单份官方归档 `dump-2026-11-24.210413Z.zip` 的 `subject.jsonlines` 即可完整支撑首版全部核心与辅助功能（实测含 31,431 条动画、28,986 条非 NSFW 动画、28,560 条有效分层样本）。归档不含封面 URL，首版采用精致本地 SVG 占位封面 + 原条目署名外链，满足完全离线运行且无爬虫合规风险。
- **架构结论**：不引入 React/Vue、MySQL、Redis、Docker、复杂机器学习或付费 LLM API，将精力集中在受众广度模型、动画冰山交互、个人画像体验以及高质量 OOAD/EA 课程交付上。
- **关键风险前置发现**：
  1. 现有半成品 `abyss/domain.py` 的题材映射词典仅覆盖 **43.6%** 的公开动画，且 `nsfw=false` 中仍混有 **54 条** `meta_tags="R18"` 条目，必须在阶段三/四修正；
  2. 本机尚未安装 Enterprise Architect（EA），需尽早准备以满足 2027-01-08 提交要求。

---

## 二、开源参考项目源码与许可证核查（一手核验）

所有项目均直接检查了仓库目录树、关键源码文件及 `LICENSE` 文本（非仅阅读 README）：

| 参考项目 | 核验的源码文件 | 技术栈与核心实现 | 许可证（实测） | 对 Anime Abyss 的取舍 |
| --- | --- | --- | --- | --- |
| **AnimePick** (`sateriajiaying/anime-pick`) | `LICENSE`, `LICENSE-DATA`, `pipeline/scripts/extract_dump.py` | 原生 HTML/JS + Chart.js 静态站；Python 流式读取 `dump.zip` 内 `subject*.jsonlines`，过滤 `type==2` 且非 `nsfw`，以 `rating_count + favorite_count` 线性求和做热度。 | **0BSD**（代码）+ **CC0-1.0**（自研派生数据，保留 Bangumi 版权） | **可合法借鉴流式过滤思路与视觉信息层级**。算法升级为双信号对数压缩 + 百分位分层，避免头部极端值碾压。 |
| **Bangumi Rating Data Analysis Visualization** (`Elainaee/...`) | `STA213-Project/` 目录树及 Notebook 结构 | Jupyter Notebook + Plotly/Pandas/SciPy/Matplotlib 静态分析，无运行时数据库；含评分与争议度、样本校正等统计探索。 | **无许可证（All Rights Reserved）** | **严禁复制源码**。仅借鉴「口碑与争议度并列展示、设置最小样本阈值」的统计学思路。 |
| **Bilibilibs** (`Sixlool/Bilibilibs`) | `init_db.sql`, `services/analysis_service.py`, `app/` | Flask + SQLAlchemy + MySQL 8 + Pandas/NumPy + ECharts；`AnalysisService` 将全表读入 DataFrame 做聚合（请求级开销偏高）。 | **无许可证（All Rights Reserved）** | **严禁复制源码**。参考 Flask 服务分层与 ECharts 仪表盘布局；改用导入时预计算指标 + SQLite 索引查询，避免每次请求构造大 DataFrame。 |
| **Anime Stats Tracker** (`zyhe16/anime-stats-tracker`) | `LICENSE`, `fetch_bangumi.py` | 静态 HTML/JS + Chart.js；`fetch_bangumi.py` 用 BeautifulSoup 实时抓取 `bgm.tv/anime/browser/日本/tv/airtime/...`（仅限日本 TV）。 | **MIT** | **弃用抓取脚本**（违反不爬网原则且缺失 OVA/剧场版/WEB/国产）。仅参考发现页年代/标签组合筛选与排序交互。 |
| **Bangumi Analysis** (`Kasumi-Ichigaya/bangumi-analysis`) | `LICENSE`, `bangumi_auto.py` | Python Requests + Pandas + Plotly；凭 `BGM_TOKEN` 调 API 拉个人收藏，`calc_mean_std` 用 1–10 分桶计数求均值与总体标准差。 | **Apache-2.0** | **独立实现标准差数学公式**。采用站内 SQLite 管理个人观影记录，不依赖外部 Token 与静态导出脚本。 |
| **BGM-AniTier** (`ikemenrourou/BGM-AniTier`) | `LICENSE`, `src/lib/tierLogic.ts`, `package.json` | React + TS + Vite + Tailwind + Express + IndexedDB + AI Prompt 报告，工程偏重且依赖外部大模型 API。 | **MIT** | **不采用前端重框架与 AI API**。借鉴按作品去重的标签偏好统计与趣味称号报告体验，用 Flask + Jinja2 规则模板实现。 |
| **Bangumi Data** (`nz3u/bangumi-data`) | `LICENSE`, `internal/db/schema.go` | Go + SQLite + Svelte；裸表装载 → 建索引 → FTS；使用归一化 `search_norm` 字段提升检索效率。 | **AGPL-3.0** | **严禁复制或移植代码**（强传染性 Copyleft）。仅汲取通用 SQLite 批量导入与归一化检索字段的数据库工程思想。 |
| **Tabler & Tabler Icons** (`tabler/tabler`, `tabler/tabler-icons`) | `LICENSE`, 本地 `tabler.min.{css,js}` 文件头 | 成熟企业级响应式 CSS/JS 组件库与图标集（本地已下载 v1.7.5）。 | **MIT** | **直接作为前端 UI 基础**。固定发布版静态引入，外层叠加 Anime Abyss 深海暗色主题样式；**需补齐 MIT 许可文本**。 |
| **Apache ECharts** (`apache/echarts`) | `LICENSE`, `NOTICE` | 标准交互式可视化库，完整支持柱状、散点、折线、堆积、雷达图及 `click`/`dataZoom` 事件。 | **Apache-2.0** | **直接作为全站图表引擎**。静态引入固定发行版并随库保留 `LICENSE` 与 `NOTICE`。 |

---

## 三、Bangumi 官方归档本地实测报告

### 3.1 文件完整性与扫描性能
- **实测归档**：`instance/incoming/dump-2026-11-24.210413Z.zip`（461,612,891 字节，对应北京时间 2026-11-25 05:04 快照）
- **实测 SHA-256**：`e42c5d06186db4f793f3aab098400772310eed16add70f2191b407af75255d3f`（与官方校验一致，计算耗时 0.27s）
- **ZIP 成员**：共 9 个 JSON Lines 文件，本项目仅需流式读取 `subject.jsonlines`（解压后 1,028,090,720 字节 ≈ 1.03 GB）
- **全量流式扫描性能**：717,526 行耗时 **11.52 秒**（Python 标准库 `zipfile` + `json`，无需 Pandas 大内存装载）

### 3.2 动画条目字段完备性（`type=2` 共 31,431 条，无重复 ID）

| 字段 | 实测情况（全量 31,431 条动画） | 系统清洗与展示口径 |
| --- | --- | --- |
| `id` / `type` | 100% 存在，ID 无重复 | `id` 作主键；仅导入 `type=2` |
| `nsfw` | `false`: 28,986 条；`true`: 2,445 条；缺失: 0 条 | 公共分析默认排除 `nsfw=true`；**另实测 `nsfw=false` 中有 54 条带 `meta_tags="R18"`，建议一并过滤** |
| `platform` | 1(TV): 9,806 · 3(剧场版): 6,708 · 0(其他): 5,725 · 5(WEB): 4,783 · 2(OVA): 4,233 · 2006(动态漫画): 176 | 映射为 6 类标准动画载体，用于发现页与同类同年代组内对比 |
| `name` / `name_cn` | `name` 100% 有值；`name_cn` 8,288 条为空 | 展示优先 `name_cn or name`，归一化拼接进 `search_text` 支持双语检索 |
| `date` | 5,082 条为空；其余全部为合法 ISO 日期（0 条格式错误）；101 条晚于快照日（未发行） | 缺日期标「未知」；已知未发行作品可检索但不参与已发行趋势与冰山分层 |
| `score` / `rank` | `score > 0`: 25,635 条（5,796 为 0）；`rank > 0`: 10,457 条（20,974 为 0） | 分别命名「Bangumi 评分」「Bangumi 排名」，0 值显示「未评分 / 未排名」 |
| `score_details` | 100% 存在键 `"1"`～`"10"`；总票数 `> 0` 共 25,635 条，`≥ 20` 共 **13,490 条** | 存原始 JSON 与派生总票数 `rating_count`；评分分歧与高分推荐采用 `N ≥ 20` 阈值 |
| `favorite` | 100% 存在 `wish/done/doing/on_hold/dropped`；总和 `> 0` 共 31,090 条（341 条为 0） | 五项求和记为「Bangumi 收藏记录数」，单独展示「看过(`done`)」人数 |
| `tags` / `meta_tags` | `tags` 空 532 条；`meta_tags` 空 3,467 条 | **实测发现**：`meta_tags` 混杂了载体（TV/剧场版）、地区（日本/中国/欧美）、来源（漫改/原创）与题材（奇幻/战斗/科幻）。须建立受控题材映射表并按作品去重 |
| `summary` / `infobox` | `summary` 空 4,638 条；`infobox` 为 Wiki 原文 | 详情页展示自动转义纯文本 `summary`；首版不解析复杂 `infobox` |
| 封面字段 | `images` / `image` / `cover` 全部 **0 条** | 默认本地深海风格 SVG 占位封面 + Bangumi 原条目链接（合规且 100% 离线可用） |

### 3.3 实测样例与分层试算
- **分层有效样本**：排除 `nsfw=true`、未来发行与双零信号后，共 **28,560 条** 参与五层冰山分层；
- **五层分布（由浅至深）**：大众热门 **5,712** · 主流作品 **5,713** · 小众入门 **5,717** · 深度冷门 **5,648** · 深渊级冷门 **5,770**（均衡且符合 20% 百分位预期）；
- **标杆作品核验**：
  - `253`《星际牛仔》（1998 TV）：评分 9.1、票数 19,889、收藏 46,671；全站广度百分位 **99.80**，分歧 σ ≈ **1.15**；
  - `115908`《吹响吧！上低音号》（2015 TV）：评分 8.3、票数 22,773（高于 253）、收藏 44,289（低于 253）——直观证明双信号互补价值；
  - `544697`《虚境重构》（2022 WEB）：评分 0、票数 0、收藏 0——验证双零样本自动排除出榜单并在详情页标注「样本不足」。

### 3.4 关键审计发现：受控题材覆盖率分析
Gemini 对当前 `abyss/domain.py` 中的 `GENRE_ALIASES`（40 个别名）进行全量覆盖测试，结果显示：
- 仅 `meta_tags` 匹配覆盖 **5,903 / 28,986（20.4%）**；
- `meta_tags + tags` 联合匹配覆盖 **12,634 / 28,986（43.6%）**；
- 经统计高频未映射词，扩充 `玄幻`、`后宫`、`子供向/童年`、`剧情`、`穿越`、`武侠`、`萌系`、`短片/泡面番`、`萝卜`、`动作`、`励志`、`致郁/催泪`、`乙女/女性向`、`犯罪` 等受控题材后，可显著提升题材筛选、个人偏好雷达图与标签推荐的有效命中率，同时保持与载体/地区/来源正交分离。

---

## 四、核心指标与功能实现捷径

### 4.1 指标定义（透明可解释）
1. **受众强度**：$S = 0.6 \times \ln(1 + C) + 0.4 \times \ln(1 + N)$（双零排除；单信号缺损时按可用权重重归一化并仅在同口径组内比较）。
2. **受众广度百分位**：$G = 100 \times \frac{\text{低于 } S \text{ 的作品数} + 0.5 \times \text{等于 } S \text{ 的作品数}}{\text{有效样本量}}$；支持切换「全站基准」与「同类同年代基准（同载体+同十年，组内样本 $\ge 100$，不足时回退全站并明示原因）」。
3. **小众程度**：$100 - G$。
4. **动画冰山五层**：按 $G$ 划为 `[80,100]` 大众热门、`[60,80)` 主流作品、`[40,60)` 小众入门、`[20,40)` 深度冷门、`[0,20)` 深渊级冷门。
5. **动画婆罗门指数（趣味评价模型）**：默认权重小众 40% + 口碑 30% + 年代沉淀 20% + 评分分歧 10%，各分项归一化至 0–100（分歧仅在 $N \ge 20$ 时有效），支持用户自定义非负权重并对缺失分项重归一化；页面明确标注其娱乐属性。
6. **个人偏好画像与推荐**：默认以「看过」样本计算个人婆罗门指数（个人评分 $r$ 权重 $1 + (r-1)/9$，未评分权重 1），统计题材/年代/状态分布、ECharts 审美雷达图、规则化二次元成分鉴定称号与模板报告；个性化推荐采用 `0.7 × 标签 Jaccard + 0.3 × 口碑归一值`（$N \ge 20$，排除已在个人列表的作品，冷启动回退高分佳作）。

### 4.2 功能实现捷径矩阵
- **UI 框架与导航**：直接复用本地 Tabler v1.7.5 栅格、导航、表单、卡片与分页，叠加 `abyss.css` 深海主题；
- **6 类核心图表**：直接复用本地 ECharts 标准配置与 `click`/`dataZoom` 事件，后端提供统一聚合数据；
- **动画冰山图**：响应式五段 SVG + 原生 JS 联动分页列表（无需 3D 引擎）；
- **认证与安全**：Flask-Login + Werkzeug 哈希 + Flask-WTF CSRF，零自造安全轮子；
- **数据导入**：Python 标准库流式读取 ZIP + SQLAlchemy SQLite 批量 Upsert 单事务发布。

---

## 五、本机环境、遗留代码审计与风险清单

### 5.1 运行环境实测
- **已就绪**：Windows、Python 3.13.2（`.venv` 已含 Flask 3.1.3、Flask-Login 0.6.3、Flask-SQLAlchemy 3.1.1、SQLAlchemy 2.1.9、Flask-WTF 1.2.2、waitress 3.0.2、pytest）、SQLite 3.45.3、Node 24.15、Java 25、Git 2.47.1。
- **待补齐**：工作区尚未 `git init`；本机默认路径未检测到 Enterprise Architect（`EA.exe`）、`plantuml` 与 `dot`；`abyss/static/vendor/` 尚缺 ECharts 发行包及第三方 LICENSE/NOTICE 文件。

### 5.2 遗留半成品代码审计摘要
协作模式恢复前，工作区 `abyss/` 已存在 8 个 Python 文件（含模型、领域公式、导入服务、认证/管理路由），因缺少 `catalog`/`library` 视图与模板**目前无法启动**。经逐行审查，数据模型与事务发布思路整体合理，但在进入阶段四前需定向修正 3 项隐患：`importer.py` 中 `class ImportError` 遮蔽内置异常、`domain.py` 题材覆盖率偏低（43.6%）、未过滤 54 条 `R18` 边缘条目。

### 5.3 核心风险与对策
| 风险项 | 应对策略 |
| --- | --- |
| Bangumi 平台样本偏差与收藏/评分人群重叠 | 全站标注数据源与快照日期；不将 `S` 解释为独立观众数；展示分母与最小样本阈值 |
| 题材映射未覆盖部分条目 | 扩充受控题材映射表；界面展示映射覆盖比例与空状态提示 |
| 归档体积大、导入中途失败 | 流式分批写入 + SQLite 单事务发布 + 失败回滚与 `import_run` 审计日志；不删旧作品以防破坏用户观影外键 |
| 课程 EA 模型交付延期 | 阶段二即验证 EA 安装并建立 `.qea` 包结构，PlantUML 与代码迭代同步更新 |
| 第三方开源合规疏漏 | 随 `abyss/static/vendor/` 提交 Tabler MIT 与 ECharts Apache-2.0 `LICENSE` + `NOTICE`，并在页面页脚署名 Bangumi CC BY-SA 3.0 |
