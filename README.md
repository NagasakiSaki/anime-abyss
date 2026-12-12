# Anime Abyss（动画深渊）

> 基于 Bangumi 官方公开归档数据的动画作品受众广度与观众偏好可视化分析系统

## 从选片到追番

有本地片库时，双击 `start_anime_abyss.bat` 即可打开首页。新克隆的项目需要先安装下方依赖并导入快照。首次启动会建表，已有片单会自动补充进度字段。

1. 按 `/` 聚焦全站搜索。可用方向键选择联想词，按 Enter 进入作品，按 Esc 关闭。直接提交关键词即可进入发现页。
2. 在「发现动画」组合地区、类型、题材、年代、最低分和评分人数。登录后可隐藏已记录作品。「按条件随机选一部」从全部匹配项中抽取，不受分页影响。
3. 点击作品卡上的「对比」，跨页面选出 2–4 部作品。清单只保留在当前标签页，按访客和账号分开存储。对比结果可以复制地址分享。
4. 登录后点击「想看」，从片单点「+1 集」开始追番。首页显示最近更新的三部在看作品。总集数可留空，在看作品达到已填写的总集数时自动转为「看过」。
5. 「我的片单」支持按片名和备注搜索。导出 CSV 会包含当前账号的**全部记录和私人备注**，不受当前筛选影响。导出文件适用于 Excel，时间采用 UTC。

## 蜜桃海岸

首页的放映架支持拖动、触摸滑动、方向键和「平铺」。在海报上点「速览」即可阅读简介，左右翻看同一组作品。点首页插画会冒出气泡。顶部的暂停键可以关闭动效，偏好保存在本机。

[新版设计、交互与素材说明](docs/PEACH.md) · [选片和追番功能说明](docs/STUDIO.md)

## 项目特性

- **受众广度双信号与幂律五层光谱**：融合收藏总数 $C$ 与评分人数 $N$（$S = 0.6 \ln(1+C) + 0.4 \ln(1+N)$），提供「全站基准」与「同类同年代基准（$n \ge 100$）」切换，按幂律分布（Top 3% / 3–15% / 15–35% / 35–65% / Bottom 35%）以五组彩色海报卡片呈现当前快照中动画与动画电影的受众结构。
- **Bangumi 官方排名与严门槛一键筛选**：支持按 Bangumi 官方 `bgm_rank` 排序，提供按地区（日本/中国/欧美/韩国/其他）、载体（TV/剧场版/OVA/WEB）、原作来源（原创/漫画改/小说·轻改/游戏改）、题材与年代组合筛选，并内置 **6 项带严格评分人数门槛的一键精选**（大众佳作、大众粪作、小众宝藏、小众雷区、争议厨战、深渊考古），杜绝小样本污染。
- **全真数据 ECharts 交互图表与完整 Bangumi 详情**：6 类 ECharts 图表全真绑定 SQLite；作品详情页完整保留 Bangumi 官方 Infobox 详细信息与原始社区标签，提供醒目「前往 Bangumi 详情页」跳转按钮、按需抽样的 **Bangumi 评分用户注册资历透视（区分好评 vs 差评，本地稀疏缓存 7 天）** 以及高清原图封面（直连 `/pic/cover/l/` 有界 LRU 缓存，离线无缝回退 SVG）。
- **婆罗门指数 v3（五维自定义权重）**：融合小众程度 35% / 贝叶斯口碑 25% / 年代沉淀 15% / 两极争议 10% / 硬核含金量 15%（完播与实看沉淀、专业鉴赏标签、非大 IP 独立性与监督履历），支持五维实时滑块试算与缺失重归一。
- **个人观众偏好画像与透明推荐**：严格按当前登录用户隔离五态观影记录，自动生成个人婆罗门指数、五维审美雷达图、常看监督/动画制作公司、社区契合度（MAL Affinity）、规则化「二次元成分鉴定」报告以及 TF-IDF 余弦 + 贝叶斯口碑透明个性化推荐。

## 技术栈

- **后端**：Python 3.13 + Flask 3.1 + SQLAlchemy 2.1 + Flask-SQLAlchemy + Flask-Login + Flask-WTF + SQLite 3（WAL + 外键约束）
- **前端**：Jinja2 + 本地 Tabler v1.7.5 (MIT) + 本地 Apache ECharts 5.6.0 (Apache-2.0) + 本地 Lucide Icons v0.468.0 (MIT) + 原生 JavaScript + CSS 3D 海报、WebGL 气泡与 SVG 海浪
- **测试与建模**：Pytest + PlantUML（`docs/uml/`）

## 本地快速运行指南

### 1. 准备虚拟环境与依赖
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

### 2. 初始化数据库并导入 Bangumi 官方归档
联网时可直接运行以下命令，等待官方周更快照下载并校验完成。默认数据库和归档都保存在本机 `instance/` 下，无需管理员账号即可使用命令行。

```powershell
.\.venv\Scripts\python.exe -m flask --app abyss sync-latest-archive
```

如需手动导入，从 [Bangumi Archive Releases](https://github.com/bangumi/Archive/releases) 下载最新周更快照 `dump-*.zip`，放入 `instance/incoming/` 目录后执行：

```powershell
# 初始化 SQLite 表结构（生成 instance/abyss.sqlite3）
flask --app abyss init-db

# 流式清洗并原子发布归档快照（约 15–30 秒）
flask --app abyss import-bangumi instance/incoming/dump-2026-11-24.210413Z.zip

# 可选，创建管理员账户（按提示输入密码，长度 8–128 字符）
flask --app abyss create-admin admin
```

### 3. 启动 Web 服务
开发模式：
```powershell
flask --app abyss run --host 127.0.0.1 --port 5000
```
或使用内置 WSGI 服务器（Waitress）：
```powershell
waitress-serve --host=127.0.0.1 --port=5055 --threads=8 --call abyss:create_app
```
Windows 用户也可直接双击根目录的 `start_anime_abyss.bat` 一键启动并自动打开浏览器访问 `http://127.0.0.1:5055`。

> 生产部署时请设置环境变量 `ABYSS_ENV=production` 与强随机 `ABYSS_SECRET_KEY`。

## 运行自动化测试

测试夹具均位于 `tests/conftest.py`，明确标注为**模拟合成测试数据**，使用临时 SQLite 数据库，绝不污染 `instance/` 下的真实生产数据：

```powershell
pytest -v
```

## 项目结构与设计文档

- 根目录治理文档：`PROJECT_SPEC.md`、`ARCHITECTURE.md`、`DECISIONS.md`、`TASKS.md`、`TECH_RESEARCH.md`、`AGENTS.md`
- 课程与设计文档：
  - `docs/REQUIREMENTS_AND_USE_CASES.md`：需求规格、参与者、术语表与 UC01–UC15 用例文档
  - `docs/OOAD_ANALYSIS.md`：迭代 1 BCE 分析类、OO 三大特性映射、VOPC 汇总与 EA 建包指南
  - `docs/DATABASE_AND_CONTRACTS.md`：类→表映射、数据字典、30 类受控题材表与路由契约
  - `docs/ALGORITHM_SPEC.md`：核心指标与推荐算法公式规范
  - `docs/TEST_REPORT.md`：自动化测试、真实归档导入与浏览器实测报告
  - `docs/uml/` 与 `docs/ea/diagrams/`：11 份标准 PlantUML 源文件与高清架构/用例/类图/时序图/ER 图

## 开源协议与第三方许可

- **本项目源码**：采用 [MIT License](LICENSE) 开源。
- **动画条目数据**：源自 [Bangumi 番组计划官方归档](https://github.com/bangumi/Archive/releases)，条目信息遵循 [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/deed.zh) 协议，所有作品详情页均保留原条目署名链接。
- **Tabler v1.7.5**：MIT License，许可文件随项目保存在 `abyss/static/vendor/TABLER-LICENSE.txt`。
- **Apache ECharts 5.6.0**：Apache License 2.0，许可与声明文件保存在 `abyss/static/vendor/ECHARTS-LICENSE.txt` 与 `abyss/static/vendor/ECHARTS-NOTICE.txt`。
- **Lucide Icons v0.468.0**：ISC / MIT License，许可文件随项目保存在 `abyss/static/vendor/LUCIDE-LICENSE.txt`。
