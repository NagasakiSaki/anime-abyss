# Anime Abyss 核心分析与推荐算法说明书（v3 硬核含金量增强版）

> 代码实现位置：[abyss/domain.py](file:///d:/University_G3/code/animeabassy/abyss/domain.py)、[abyss/services/profile.py](file:///d:/University_G3/code/animeabassy/abyss/services/profile.py)、[abyss/services/recommender.py](file:///d:/University_G3/code/animeabassy/abyss/services/recommender.py)  
> 单元测试位置：[tests/test_domain_algorithms.py](file:///d:/University_G3/code/animeabassy/tests/test_domain_algorithms.py)

---

## 1. 贝叶斯加权评分（Empirical Bayes Shrinkage）

借鉴 Bangumi 官方排名与 IMDb / MAL 社区标准，避免小样本刷分或未播续作虚高占据榜单：

$$R_{\text{Bayes}} = \frac{N}{N + m} \cdot R + \frac{m}{N + m} \cdot C$$

其中 $R$ 为作品均分，$N$ 为有效评分数，$C$ 为当前快照全库均分先验，全站榜单与推荐采用 $m = 100$，作品婆罗门指数采用较温和的 $m = 30$ 以兼顾真冷门佳作。

---

## 2. 受众广度与幂律金字塔动画冰山

- **受众强度**：$S = 0.6 \ln(1 + C_{\text{fav}}) + 0.4 \ln(1 + N)$（双零排除；收藏与评分人群存在重叠，表征相对参与强度）。
- **双基准百分位（Strategy 多态）**：`GlobalReach`（全站基准）与 `CohortReach`（同载体同十年分组基准，$n \ge 100$）。
- **幂律金字塔五层冰山**（贴合 Bangumi 真实长尾分布与社区冰山尖小底大结构）：

| 层级 | 代号 | 中文名称 | 百分位区间（实测覆盖） |
| :---: | --- | --- | --- |
| 0 | `SURFACE` | 破圈大众热门 | Top 3% $[97, 100]$ |
| 1 | `SHALLOWS` | 圈内主流 | Top 3–15% $[85, 97)$ |
| 2 | `TWILIGHT` | 小众进阶 | Top 15–35% $[65, 85)$ |
| 3 | `MIDNIGHT` | 深度冷门 | Top 35–65% $[35, 65)$ |
| 4 | `ABYSS` | 深渊级冷门 | Bottom 35% $[0, 35)$ |

---

## 3. 两极分化度、香农熵与五态收藏行为质量

在 $N \ge 20$ 条件下，从 1–10 评分直方图区分「真正厨战两极分化」与「平庸分散」：
- **总体标准差**：$\sigma = \sqrt{\sum n_i(i-\mu)^2 / N}$
- **两极分化度（Polarization）**：$P = \min\left(100,\; 200\sqrt{p_{\ge 9} \cdot p_{\le 4}}\right)$，仅当高分铁粉与低分差评并存时显著升高。
- **香农熵**：$H = -\sum_{i=1}^{10} p_i \log_2 p_i$。
- **五态收藏行为指标**：
  - 完播率：$\text{done} / (\text{done} + \text{on\_hold} + \text{dropped})$；
  - 弃番率：$\text{dropped} / (\text{done} + \text{doing} + \text{on\_hold} + \text{dropped})$；
  - 愿景比：$\text{wish} / (\text{done} + 1)$。

---

## 4. 动画婆罗门指数（v3 五维趣味模型）

在原四维基础上新增第 5 维 **「硬核含金量（Hardcore Quality）」**，从官方归档已有的行为数据、社区打标权重与关联/主创图谱中提取三项辅助信号，补足「受众老宅浓度与评分含金量」：

- **默认权重**：`小众程度 35% / 贝叶斯口碑(m=30) 25% / 年代沉淀 15% / 综合争议(0.5·σ归一 + 0.5·两极度) 10% / 硬核含金量 15%`，支持五维自定义权重与缺失维度自动重归一化。
- **第 5 维「硬核含金量」由三项 0–100 子信号加权合成（40% / 35% / 25%，缺失自动重归一）**：
  1. **观众行为含金量（40%）**：当 $\text{done}+\text{on\_hold}+\text{dropped} \ge 20$ 时，融合完播率 $r_{\text{comp}} = \frac{\text{done}}{\text{done}+\text{on\_hold}+\text{dropped}}$、实看沉淀率 $r_{\text{watched}} = \frac{\text{done}}{\text{done}+\text{wish}}$（抑制“只加想看、跟风云吹”的虚高）与评分参与度 $r_{\text{engage}} = \min\left(1, \frac{N}{\text{done}+1}\right)$：
     $$S_{\text{beh}} = 100 \cdot (0.45\, r_{\text{comp}} + 0.35\, r_{\text{watched}} + 0.20\, r_{\text{engage}})$$
  2. **资深鉴赏标签浓度（35%）**：基于 `subject.jsonlines` 中社区 `tags` 的真实打标人数，对「作画、演出、分镜、实验动画、独立动画、意识流、赛璐璐、美学、哲学、赛博朋克、电波、邪典、原创、OVA」等分级核心鉴赏词表计算加权得票占比与覆盖度。
  3. **作品独立性与主创作者性（25%）**：流式解析官方归档内 `subject-relations.jsonlines` 与 `subject-persons.jsonlines` + `person.jsonlines`：
     - **非大 IP 独立性**：统计同为有效动画的续集/前传/总集篇/衍生关联数 $k$，计算 $S_{\text{standalone}} = \frac{100}{1 + 0.35\,k}$；
     - **主创作者性**：对执导过 $\ge 2$ 部评分动画的监督计算贝叶斯作品履历均分，映射为 $S_{\text{auteur}} \in [0, 100]$，并以 $0.65\,S_{\text{standalone}} + 0.35\,S_{\text{auteur}}$ 合成（同时支持个人偏好画像展示常看监督与动画公司）。

---

## 5. 个人审美画像（MAL Affinity）与 TF-IDF 余弦透明推荐

- **社区契合度（MAL Affinity）**：当用户已看并打分作品 $\ge 3$ 部且有分差时，计算个人评分与 Bangumi 均分的皮尔逊相关系数 $r \in [-1, 1]$，判定「高度共识派 / 温和同频派 / 独立审美派 / 硬核逆反派」。
- **TF-IDF 加权余弦推荐**：计算 30 类受控题材的逆文档频率 $\text{IDF}_g = \ln((N_{\text{all}}+1)/(df_g+1)) + 1$，结合用户 `done` 样本构建加权题材向量，在 $N \ge 20$ 且排除个人列表的候选池中计算：

$$\text{RecScore}(a) = 0.55 \cdot \cos_{\text{TF-IDF}}(u, a) + 0.30 \cdot \frac{R_{\text{Bayes}}(a)-1}{9} + 0.15 \cdot \left(1 - \frac{|G_a - \overline{G}_u|}{100}\right)$$

---

## 6. Bangumi 公开评分用户资历透视（按需抽样 + 7 天稀疏缓存）

为在零爬虫、极低资源占用下实现「按外部评论者注册资历区分好评（8–10 分）与差评（1–5 分）」（[rater_insight.py](file:///d:/University_G3/code/animeabassy/abyss/services/rater_insight.py)）：

1. **按需低频抽样**：仅当用户在作品详情页主动点击「透视评分用户资历」时，向官方只读 JSON 接口 `next.bgm.tv/p1/subjects/{id}/comments` 发送最多 2 次分页请求（近期 50 条 + 历史中段 50 条，去重后最多 100 条），直接读取评论者 `rate` 与精确注册时间戳 `user.joinedAt`；仅将 ~250 字节汇总结果存入稀疏表 `AnimeRaterInsight`，本地缓存 7 天并设 60 秒冷却。
2. **注册资历权重**：$w(y) = 0.50 + 1.50 \cdot \min\!\left(1,\ \frac{\ln(1+y)}{\ln 9}\right) \in [0.50,\ 2.00]$（$y$ 为账号注册年数，新号约 `0.50x`，3 年老号 `1.45x`，8 年+ 骨灰用户 `2.00x`）。
3. **好差评资历剪刀差与修正**：
   - 计算资历加权均分与抽样原始均分的偏移 $\Delta_{\text{vet}} = \bar{R}_w - \bar{R}_{\text{raw}}$；
   - 分别统计好评用户（8–10 分）与差评用户（1–5 分）的平均注册年限与老号（$\ge 3$ 年）占比，导出剪刀差 $g = \bar{y}_{\text{pos}} - \bar{y}_{\text{neg}}$；
   - 结合置信度 $\frac{n}{n+25}$ 给出可解释判定（「老用户力挺 / 老号差评预警 / 新老一致高口碑 / 新老评价趋同」）及作品婆罗门参考修正值 $\Delta I_{\text{bgm}} \in [-8, +8]$。
