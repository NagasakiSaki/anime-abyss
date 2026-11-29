# Anime Abyss 关键决策记录（DECISIONS / ADR）

## ADR-001：恢复 Gemini 主导 + Codex 执行的协作模式
- **日期**：2026-11-28
- **状态**：已生效
- **背景**：先前一度采用 Codex 全栈自主开发，导致成本控制失衡且在阶段一确认前已提前生成不完整的半成品代码。
- **决策**：全面恢复 Gemini 主导项目架构、调研、规划、文档与验收，Codex 仅按边界清晰的六要素任务指令执行具体代码与测试任务；高难任务用 GPT-6.2 Sol xhigh，常规任务用 Gemini Neon。
- **影响**：更新 `AGENTS.md`，冻结现有半成品代码，完成阶段一复核并经用户确认后再按 8 个阶段有序推进。

## ADR-002：以 Bangumi 官方归档为核心数据源，并辅以官方 API v0 同源本地封面缓存
- **日期**：2026-11-28（更新）
- **状态**：已采纳并实现
- **背景**：本地实测 `dump-2026-11-24.210413Z.zip` 的 `subject.jsonlines` 包含 31,431 条动画完整统计数据，但不含封面 URL；同时内置浏览器与离线场景要求封面必须同源稳定加载。
- **决策**：核心检索与分析 100% 依赖本地官方归档；新增同源 `/cover/<anime_id>` 封面缓存路由，通过 Bangumi 官方 OpenAPI v0（`https://api.bgm.tv/v0/subjects/{id}/image?type=common` 解析后优先拉取静态 CDN `/pic/cover/c/`，内置并发限流与重试）将真实官方封面持久化缓存在 Git 忽略目录 `instance/covers/` 中同源返回；对无图条目（`no_icon_subject`）、断网或 `ABYSS_OFFLINE=1` 模式返回 `Cache-Control: no-store` 的本地深海 SVG 占位图（绝不污染浏览器缓存）；并提供 `flask --app abyss prefetch-covers` 一键预缓存热门封面。

## ADR-003：最简单体技术栈（Flask + SQLite + Jinja2 + Tabler + ECharts）
- **日期**：2026-11-28
- **状态**：已采纳（阶段一架构决策确认）
- **背景**：对比 BGM-AniTier（React+Vite+Express）、Bangumi Data（Go+Svelte）和 Bilibilibs（Flask+MySQL+Redis），前后端分离与额外中间件会大幅拉高本课程项目复杂度。
- **决策**：采用 Flask 应用工厂 + SQLAlchemy/SQLite + Jinja2 + 本地静态 Tabler v1.7.5 + 本地 Apache ECharts + 原生 JS，不引入 React/Vue/Redis/Docker/复杂 ML。

## ADR-004：受众广度双信号对数百分位、五层冰山与四维婆罗门指数口径
- **日期**：2026-11-28
- **状态**：已采纳（阶段一架构决策确认）
- **背景**：Bangumi 归档中收藏数 `C` 与评分数 `N` 存在头部数量级差异且人群重叠，不可直接当作独立观众数。
- **决策**：
  - 受众强度 `S = 0.6 × log1p(C) + 0.4 × log1p(N)`（双零排除出分层）；
  - 全站百分位 `G` 与同类同年代百分位（组内 `n ≥ 100`，否则回退全站并标注原因）；
  - 小众程度 `= 100 - G`；
  - 五层冰山按 `G` 等宽 20 分位切分（`[80,100]` 至 `[0,20)`）；
  - 婆罗门指数默认权重 `小众 40% / 口碑 30% / 年代沉淀 20% / 分歧 10%`，评分分歧要求 `N ≥ 20`，支持自定义非负权重与缺失项权重重归一化，并明确标注娱乐性口径。

## ADR-005：开源代码复用与许可证红线
- **日期**：2026-11-28
- **状态**：已核实生效
- **决策**：
  - **可静态分发复用（保留许可）**：Tabler v1.7.5（MIT）、Tabler Icons（MIT）、Apache ECharts（Apache-2.0，必须保留 `LICENSE` 与 `NOTICE`）。
  - **可参考思路/公式并独立实现**：AnimePick（0BSD / CC0-DATA）、Bangumi Analysis（Apache-2.0）、Anime Stats Tracker（MIT）、BGM-AniTier（MIT）。
  - **禁止复制源码**：`Elainaee/Bangumi-Rating-Data-Analysis-Visualization`（无许可）、`Sixlool/Bilibilibs`（无许可）、`nz3u/bangumi-data`（AGPL-3.0 强传染性 Copyleft）。

## ADR-006：纯动画与动画电影范围收紧、题材受控映射与内容分级清洗策略
- **日期**：2026-11-28（更新）
- **状态**：已采纳并落地
- **背景**：阶段一及实测发现：其一，`platform=0（其他）`（4,866 条）与 `platform=2006（动态漫画）`（176 条）混入大量 MV、游戏宣传片、广告短片与动态漫画；其二，部分条目仍带有 `MV/PV/CM/广告/宣传片/R18` 元标签；其三，早期 40 词题材映射仅覆盖 43.6%。
- **决策**：
  1. 严格收紧入库范围为纯正「动画与动画电影」，仅保留 `TV (1)`、`剧场版/动画电影 (3)`、`OVA (2)`、`WEB (5)` 四类载体，全面剔除 `platform=0/2006` 以及 `meta_tags` 含 `MV/PV/CM/动态漫画/广告/宣传片/R18` 与 `nsfw=true` 的条目（全库清洗后保留 **23,879 部** 纯净动画与动画电影）；
  2. 扩充为 30 类正交受控题材映射表，同步在界面透明展示未映射比例。

## ADR-007：现有 `abyss/` 半成品代码处置决策
- **日期**：2026-11-28
- **状态**：已采纳（保留合理骨架，阶段四交 Codex 定向修复与补齐）
- **背景**：切换回协作模式前，Codex 已在 `abyss/` 下创建了部分基础模块（`__init__.py`、`models.py`、`domain.py`、`commands.py`、`services/accounts.py`、`services/importer.py`、`views/accounts.py`、`views/admin.py`、`static/vendor/tabler.min.{css,js}`），但缺少 `views/catalog.py`、`views/library.py`、模板、ECharts、第三方 LICENSE 及测试，当前无法运行。
- **审查发现的问题**：
  1. `abyss/services/importer.py` 定义 `class ImportError(ValueError)` 遮蔽了 Python 内置 `ImportError`，需重命名为 `ArchiveImportError`；
  2. `abyss/domain.py` 题材映射覆盖率仅 43.6%，需按 ADR-006 扩容；
  3. `abyss/static/vendor/` 缺少 Tabler MIT 许可文本以及 ECharts 发行包与 LICENSE/NOTICE；
  4. 工作区尚未执行 `git init`，不利于后续分阶段回滚与审查。
- **决策**：现阶段**不修改任何 `abyss/` 业务代码**；待用户确认方案并在阶段二/三完成 UML 与数据模型定稿后，于阶段四通过 Codex 定向审查修复并补齐剩余后端模块（保留其合理的 `models.py`/`importer.py` 事务设计，避免无谓推倒重来）。

## ADR-008：EA 模型与 PlantUML 协同策略
- **日期**：2026-11-28
- **状态**：已采纳（阶段二已产出 10 份 PlantUML 与 EA 建包指南，后续在 EA 环境同步落地 `.qea`）
- **背景**：课程要求最终提交可打开的 Enterprise Architect（EA）项目模型文件（`.qea`/`.eapx`）。经本机环境检测，当前已安装 Java 25、Node 24、Git 2.47、Python 3.13，但未在默认路径检测到 `EA.exe`、`plantuml` 或 Graphviz `dot`。
- **决策**：使用 PlantUML 在 `docs/uml/` 维护与代码同步的可审阅源码，并提醒用户在阶段二尽早安装或确认可访问的 EA 环境（可通过 EA 手动建包或 XMI 导入），避免期末集中返工。
