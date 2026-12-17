from abc import ABC, abstractmethod
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from math import isfinite, log, log1p, log2, sqrt
from unicodedata import normalize

PLATFORMS = {1: "TV", 3: "剧场版", 2: "OVA", 5: "WEB"}
ALLOWED_PLATFORMS = frozenset(PLATFORMS.keys())
EXCLUDED_META_TAGS = frozenset({"R18", "MV", "PV", "CM", "动态漫画", "广告", "宣传片", "MV・PV・CM"})
STATUSES = {"wish": "想看", "doing": "在看", "done": "看过", "on_hold": "搁置", "dropped": "弃坑"}

# Community Power-Law Iceberg Pyramid (matches real Bangumi long-tail distribution)
TIERS = ("破圈大众热门", "圈内主流", "小众进阶", "深度冷门", "深渊级冷门")
TIER_NAMES = ("SURFACE", "SHALLOWS", "TWILIGHT", "MIDNIGHT", "ABYSS")
TIER_RANGES = ("Top 3% [97, 100]", "Top 3–15% [85, 97)", "Top 15–35% [65, 85)", "Top 35–65% [35, 65)", "Bottom 35% [0, 35)")
TIER_CUTOFFS = (97.0, 85.0, 65.0, 35.0)

MIN_RATINGS = 20
MIN_COHORT = 100
BAYES_PRIOR_M = 100.0
BAYES_GEM_M = 30.0
DEFAULT_PRIOR_MEAN = 6.2

DIMENSIONS = ("小众程度", "贝叶斯口碑", "年代沉淀", "争议与两极", "作品特征深度")
DEFAULT_WEIGHTS = (35.0, 25.0, 15.0, 10.0, 15.0)

# Curated craft, artistic & core connoisseur tags (Bangumi verified)
CRAFT_TAG_WEIGHTS = {
    # Tier-A: high-craft production, auteur, experimental & connoisseur tags
    "作画": 1.0, "神作画": 1.0, "演出": 1.0, "神演出": 1.0, "分镜": 1.0,
    "实验动画": 1.0, "独立动画": 1.0, "意识流": 1.0, "赛璐璐": 1.0, "手绘": 1.0,
    "定格动画": 1.0, "粘土动画": 1.0, "艺术": 1.0, "美学": 1.0, "哲学": 1.0,
    "反乌托邦": 1.0, "赛博朋克": 1.0, "蒸汽朋克": 1.0, "电波": 1.0, "邪典": 1.0,
    "Cult": 1.0, "超现实": 1.0, "硬科幻": 1.0, "社会派": 1.0, "公路片": 1.0,
    "心理": 1.0, "默片": 1.0, "黑白": 1.0, "新浪潮": 1.0, "先锋": 1.0,
    # Tier-B: core format & depth tags
    "原创": 0.45, "OVA": 0.45, "短片": 0.45, "文艺": 0.45, "群像": 0.45,
    "复古": 0.45, "怀旧": 0.45, "时代剧": 0.45, "配乐": 0.45, "剧伴": 0.45,
    "致郁": 0.45, "猎奇": 0.45, "黑深残": 0.45, "成人向": 0.45, "非日常": 0.45,
}
CRAFT_TAG_LOOKUP = {k.casefold(): v for k, v in CRAFT_TAG_WEIGHTS.items()}

# Bangumi archive position & relation codes (empirically verified against official dump)
POS_DIRECTOR = 2
POS_STUDIO = 67
ANIME_FRANCHISE_RELATIONS = frozenset({2, 3, 4, 5, 6, 7, 8, 9, 10, 11})

# Controlled genre taxonomy verified on Bangumi Archive (30 orthogonal genres)
GENRE_ALIASES = {
    "科幻": "科幻", "SF": "科幻", "赛博朋克": "科幻", "时间旅行": "科幻", "太空歌剧": "科幻", "末世": "科幻", "废土": "科幻",
    "机战": "机战", "机甲": "机战", "萝卜": "机战", "机器人": "机战", "超级系": "机战", "真实系": "机战",
    "奇幻": "奇幻", "魔法": "奇幻", "魔幻": "奇幻", "神魔": "奇幻", "妖魔": "奇幻", "妖怪": "奇幻", "魔法少女": "奇幻", "架空": "奇幻",
    "玄幻": "玄幻", "仙侠": "玄幻", "修仙": "玄幻", "武侠": "武侠", "功夫": "武侠", "江湖": "武侠",
    "异世界": "异世界", "穿越": "异世界", "转生": "异世界",
    "冒险": "冒险", "公路片": "冒险", "公路": "冒险", "探索": "冒险",
    "战斗": "战斗", "热血": "战斗", "动作": "战斗", "格斗": "战斗", "打斗": "战斗", "超能力": "战斗", "特摄": "战斗",
    "悬疑": "悬疑", "推理": "悬疑", "侦探": "悬疑", "犯罪": "悬疑", "智斗": "悬疑", "心理": "悬疑",
    "恐怖": "恐怖", "惊悚": "恐怖", "猎奇": "恐怖", "黑暗": "恐怖", "黑深残": "恐怖", "血腥": "恐怖", "灵异": "恐怖", "鬼怪": "恐怖",
    "剧情": "剧情", "群像": "剧情", "致郁": "剧情", "催泪": "剧情", "现实": "剧情", "社会": "剧情", "伦理": "剧情", "人性": "剧情", "励志": "剧情", "反乌托邦": "剧情",
    "日常": "日常", "生活": "日常", "空气系": "日常", "悠闲": "日常", "萌系": "日常", "萌": "日常", "芳文社": "日常",
    "治愈": "治愈", "温馨": "治愈", "温情": "治愈",
    "喜剧": "喜剧", "搞笑": "喜剧", "幽默": "喜剧", "沙雕": "喜剧", "吐槽": "喜剧", "恶搞": "喜剧", "玩梗": "喜剧", "讽刺": "喜剧",
    "校园": "校园", "社团": "校园", "学园": "校园",
    "青春": "青春", "成长": "青春",
    "恋爱": "恋爱", "爱情": "恋爱", "纯爱": "恋爱", "党争": "恋爱", "乙女": "恋爱", "言情": "恋爱", "胃痛": "恋爱",
    "后宫": "后宫", "逆后宫": "后宫", "卖肉": "后宫", "福利": "后宫",
    "百合": "百合", "轻百合": "百合", "GL": "百合", "贴贴": "百合",
    "BL": "BL", "耽美": "BL", "基": "BL",
    "音乐": "音乐", "乐队": "音乐", "古典音乐": "音乐", "歌舞": "音乐",
    "偶像": "偶像", "虚拟偶像": "偶像",
    "运动": "运动", "体育": "运动", "竞技": "运动", "篮球": "运动", "足球": "运动", "棒球": "运动", "排球": "运动", "赛车": "运动", "网球": "运动", "乒乓球": "运动", "棋牌": "运动", "麻将": "运动", "电竞": "运动",
    "美食": "美食", "料理": "美食", "烹饪": "美食",
    "职场": "职场", "工作": "职场", "业界": "职场", "医疗": "职场", "商业": "职场",
    "家庭": "家庭", "亲情": "家庭", "亲子": "家庭", "育儿": "家庭",
    "儿童": "儿童", "少儿": "儿童", "子供向": "儿童", "童年": "儿童", "童话": "儿童", "寓言": "儿童", "教育": "儿童", "益智": "儿童", "动物": "儿童",
    "历史": "历史", "时代剧": "历史", "古装": "历史", "古风": "历史", "神话": "历史", "三国": "历史", "幕末": "历史", "战国": "历史",
    "战争": "战争", "军事": "战争", "军武": "战争", "兵器": "战争", "反战": "战争",
    "短片": "短片/泡面", "泡面番": "短片/泡面", "泡面": "短片/泡面", "Short": "短片/泡面", "实验动画": "短片/泡面", "独立动画": "短片/泡面", "定格动画": "短片/泡面", "粘土动画": "短片/泡面",
}

GENRE_LIST = tuple(sorted(set(GENRE_ALIASES.values())))
DECADES = (2020, 2010, 2000, 1990, 1980, 1970, 1960, 1950)

# Controlled region & source taxonomy (verified against Bangumi Archive tags)
REGIONS = ("日本", "中国", "欧美", "韩国", "其他")
REGION_ALIASES = {
    "日本": "日本", "日本动画": "日本", "日漫": "日本", "日番": "日本",
    "中国": "中国", "国产": "中国", "国创": "中国", "国漫": "中国", "国产动画": "中国",
    "中国大陆": "中国", "中国台湾": "中国", "中国香港": "中国", "台湾": "中国", "香港": "中国", "港漫": "中国", "大陆": "中国",
    "欧美": "欧美", "美国": "欧美", "美漫": "欧美", "法国": "欧美", "英国": "欧美", "加拿大": "欧美",
    "德国": "欧美", "俄罗斯": "欧美", "苏联": "欧美", "捷克": "欧美", "西班牙": "欧美", "意大利": "欧美",
    "波兰": "欧美", "比利时": "欧美", "丹麦": "欧美", "瑞典": "欧美", "爱尔兰": "欧美", "荷兰": "欧美",
    "澳大利亚": "欧美", "瑞士": "欧美", "奥地利": "欧美", "芬兰": "欧美", "挪威": "欧美", "匈牙利": "欧美",
    "乌克兰": "欧美", "巴西": "欧美", "墨西哥": "欧美", "阿根廷": "欧美", "迪士尼": "欧美", "皮克斯": "欧美", "梦工厂": "欧美",
    "韩国": "韩国", "韩漫": "韩国", "韩国动画": "韩国",
    "印度": "其他", "泰国": "其他", "马来西亚": "其他", "新加坡": "其他", "越南": "其他", "印尼": "其他",
    "朝鲜": "其他", "伊朗": "其他", "以色列": "其他", "南非": "其他", "新西兰": "其他", "菲律宾": "其他",
}

SOURCES = ("原创", "漫画改", "小说/轻改", "游戏改")
SOURCE_ALIASES = {
    "原创": "原创", "原创动画": "原创",
    "漫画改": "漫画改", "漫改": "漫画改",
    "轻小说改": "小说/轻改", "轻改": "小说/轻改", "小说改": "小说/轻改",
    "游戏改": "游戏改", "游改": "游戏改", "GAL改": "游戏改", "Galgame改": "游戏改", "视觉小说改": "游戏改",
}

# One-click discovery presets with strict minimum rating_count entry thresholds (anti-pollution)
DISCOVERY_PRESETS = {
    "mainstream_gems": {
        "key": "mainstream_gems",
        "label": "大众佳作",
        "icon": "trophy",
        "tone": "cyan",
        "default_sort": "bgm_rank",
        "min_ratings": 1000,
        "rule_text": "评分人数 ≥ 1,000 · 广度 ≥ 85 · 评分 ≥ 7.8",
    },
    "mainstream_flops": {
        "key": "mainstream_flops",
        "label": "热门低分",
        "icon": "skull",
        "tone": "rose",
        "default_sort": "score_asc",
        "min_ratings": 500,
        "rule_text": "评分人数 ≥ 500 · 广度 ≥ 85 · 评分 ≤ 5.8",
    },
    "niche_gems": {
        "key": "niche_gems",
        "label": "小众宝藏",
        "icon": "gem",
        "tone": "emerald",
        "default_sort": "score",
        "min_ratings": 80,
        "rule_text": "评分人数 ≥ 80 · 广度 < 85 · 评分 ≥ 7.5",
    },
    "niche_flops": {
        "key": "niche_flops",
        "label": "小众低分",
        "icon": "alert-triangle",
        "tone": "amber",
        "default_sort": "score_asc",
        "min_ratings": 80,
        "rule_text": "评分人数 ≥ 80 · 广度 < 85 · 评分 ≤ 5.0",
    },
    "controversial": {
        "key": "controversial",
        "label": "评价两极",
        "icon": "flame",
        "tone": "pink",
        "default_sort": "polarization",
        "min_ratings": 300,
        "rule_text": "评分人数 ≥ 300 · 两极分化度 ≥ 18",
    },
    "abyss_classics": {
        "key": "abyss_classics",
        "label": "深渊考古",
        "icon": "compass",
        "tone": "violet",
        "default_sort": "score",
        "min_ratings": 50,
        "rule_text": "评分人数 ≥ 50 · 2005年及以前 · 广度 < 80 · 评分 ≥ 7.3",
    },
}


def classify_region(meta_tags, source_tags):
    """Map Bangumi meta_tags + source_tags to canonical region (meta_tags take priority)."""
    for bucket in (meta_tags or (), source_tags or ()):
        for tag in bucket:
            if isinstance(tag, str):
                region = REGION_ALIASES.get(tag.strip())
                if region:
                    return region
    return None


def classify_source(meta_tags, source_tags):
    """Map Bangumi meta_tags + source_tags to canonical source type (原创/漫画改/小说/轻改/游戏改)."""
    for bucket in (meta_tags or (), source_tags or ()):
        for tag in bucket:
            if isinstance(tag, str):
                src = SOURCE_ALIASES.get(tag.strip())
                if src:
                    return src
    return None


INFOBOX_PRIORITY_KEYS = (
    "中文名", "别名", "话数", "放送开始", "放送结束", "放送星期",
    "上映年度", "片长", "发售日", "官方网站", "播放电视台", "其他电视台",
    "在线播放平台", "原作", "总导演", "导演", "副导演", "系列构成",
    "脚本", "人物设定", "总作画监督", "机械设定", "美术监督", "色彩设计",
    "音乐", "音响监督", "动画制作", "製作", "制作", "Copyright",
)
_INFOBOX_ORDER = {k: i for i, k in enumerate(INFOBOX_PRIORITY_KEYS)}


def parse_bgm_infobox(raw_infobox):
    """Parse Bangumi wiki infobox text or OpenAPI v0 infobox JSON into clean [{"key", "values"}]."""
    entries = []
    if isinstance(raw_infobox, list):
        for item in raw_infobox:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "").strip()[:60]
            val = item.get("value")
            if not key or val is None:
                continue
            vals = []
            if isinstance(val, str):
                cleaned = val.strip()[:400]
                if cleaned:
                    vals.append(cleaned)
            elif isinstance(val, list):
                for sub in val:
                    if isinstance(sub, dict):
                        k_sub = str(sub.get("k") or "").strip()
                        v_sub = str(sub.get("v") or "").strip()
                        if v_sub:
                            vals.append(f"{k_sub}: {v_sub}"[:200] if k_sub else v_sub[:200])
                    elif isinstance(sub, str) and sub.strip():
                        vals.append(sub.strip()[:200])
            if vals:
                entries.append({"key": key, "values": vals[:12]})
    elif isinstance(raw_infobox, str) and raw_infobox.strip():
        lines = raw_infobox.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        current_key = None
        current_vals = []
        in_block = False

        def flush():
            nonlocal current_key, current_vals
            if current_key and current_vals:
                entries.append({"key": current_key, "values": current_vals[:12]})
            current_key = None
            current_vals = []

        for line in lines:
            s = line.strip()
            if not s or s.startswith("{{") or s == "}}":
                if s == "}}":
                    flush()
                    in_block = False
                continue
            if in_block:
                if s == "}":
                    flush()
                    in_block = False
                    continue
                if s.startswith("[") and s.endswith("]"):
                    inner = s[1:-1].strip()
                    if "|" in inner:
                        lbl, val = inner.split("|", 1)
                        lbl, val = lbl.strip(), val.strip()
                        if val:
                            current_vals.append(f"{lbl}: {val}"[:200] if lbl else val[:200])
                    elif inner:
                        current_vals.append(inner[:200])
                continue
            if s.startswith("|") and "=" in s:
                flush()
                k_part, v_part = s[1:].split("=", 1)
                key = k_part.strip()[:60]
                val = v_part.strip()
                if not key:
                    continue
                if val == "{":
                    current_key = key
                    current_vals = []
                    in_block = True
                elif val:
                    entries.append({"key": key, "values": [val[:400]]})
        flush()

    # Deduplicate keys preserving first occurrence & sort priority fields first
    dedup = {}
    for item in entries:
        k = item["key"]
        if k not in dedup:
            dedup[k] = item["values"]
    ordered = sorted(
        [{"key": k, "values": v} for k, v in dedup.items()],
        key=lambda x: (_INFOBOX_ORDER.get(x["key"], 999), x["key"]),
    )
    return ordered[:36]


def normalized_text(value):
    return normalize("NFKC", value).strip().casefold()


def classify_genres(meta_tags, source_tags):
    labels = set()
    for tag in (*meta_tags, *source_tags):
        if isinstance(tag, str):
            label = GENRE_ALIASES.get(tag.strip())
            if label:
                labels.add(label)
    return sorted(labels)


def decade_of(year):
    return (year // 10) * 10 if year is not None else None


@dataclass(frozen=True)
class RatingHistogram:
    counts: tuple[int, ...]

    @property
    def total(self):
        return sum(self.counts)

    @property
    def mean(self):
        n = self.total
        if not n:
            return None
        return sum(score * count for score, count in enumerate(self.counts, 1)) / n

    @property
    def standard_deviation(self):
        n = self.total
        if n < MIN_RATINGS:
            return None
        mean = self.mean
        return sqrt(sum(count * (score - mean) ** 2 for score, count in enumerate(self.counts, 1)) / n)

    @property
    def polarization(self):
        """True two-peak polarization in [0, 100]: high ONLY when both 9-10 fans and 1-4 detractors exist."""
        n = self.total
        if n < MIN_RATINGS or len(self.counts) != 10:
            return None
        p_low = sum(self.counts[:4]) / n     # 1..4
        p_high = sum(self.counts[8:]) / n    # 9..10
        return min(100.0, 200.0 * sqrt(p_high * p_low))

    @property
    def shannon_entropy(self):
        """Shannon entropy in bits (max log2(10) ≈ 3.322)."""
        n = self.total
        if n < MIN_RATINGS:
            return None
        return -sum((c / n) * log2(c / n) for c in self.counts if c > 0)


def bayesian_score(score, rating_count, prior_mean=DEFAULT_PRIOR_MEAN, prior_m=BAYES_PRIOR_M):
    """Empirical Bayes weighted rating (Bangumi/IMDb standard) to suppress small-sample outliers."""
    if score is None or not rating_count or rating_count <= 0:
        return None
    n = float(rating_count)
    return (n / (n + prior_m)) * float(score) + (prior_m / (n + prior_m)) * float(prior_mean)


def behavioral_rates(favorites):
    """Derive completion_rate, drop_rate, and wish_ratio from Bangumi 5-state collection counts."""
    if not isinstance(favorites, dict):
        return None, None, None
    wish = max(0, int(favorites.get("wish", 0)))
    done = max(0, int(favorites.get("done", 0)))
    doing = max(0, int(favorites.get("doing", 0)))
    on_hold = max(0, int(favorites.get("on_hold", 0)))
    dropped = max(0, int(favorites.get("dropped", 0)))

    ended_denom = done + on_hold + dropped
    active_denom = done + doing + on_hold + dropped
    completion_rate = (done / ended_denom) if ended_denom >= MIN_RATINGS else None
    drop_rate = (dropped / active_denom) if active_denom >= MIN_RATINGS else None
    wish_ratio = (wish / (done + 1.0)) if (wish + done) >= MIN_RATINGS else None
    return completion_rate, drop_rate, wish_ratio


def watched_commitment_ratio(favorites):
    """Real watched share done / (done + wish) in [0, 1]; suppresses 'wish-only cloud hype'."""
    if not isinstance(favorites, dict):
        return None
    wish = max(0, int(favorites.get("wish", 0)))
    done = max(0, int(favorites.get("done", 0)))
    if (wish + done) < MIN_RATINGS:
        return None
    return done / (done + wish)


def behavior_quality_score(favorites, rating_count):
    """Auxiliary signal 1 (0-100): completion + watched commitment + rating participation."""
    if not isinstance(favorites, dict):
        return None
    wish = max(0, int(favorites.get("wish", 0)))
    done = max(0, int(favorites.get("done", 0)))
    on_hold = max(0, int(favorites.get("on_hold", 0)))
    dropped = max(0, int(favorites.get("dropped", 0)))
    ended = done + on_hold + dropped
    if ended < MIN_RATINGS:
        return None
    comp = done / ended
    watched = done / (done + wish) if (done + wish) > 0 else 0.0
    engage = min(1.0, max(0, int(rating_count or 0)) / (done + 1.0))
    return round(100.0 * (0.45 * comp + 0.35 * watched + 0.20 * engage), 2)


def craft_tag_score(meta_tags=None, raw_tags=None):
    """Auxiliary signal 2 (0-100): production craft & connoisseur tag density."""
    vote_map = {}
    total_votes = 0
    for item in (raw_tags or ()):
        if isinstance(item, dict):
            name = (item.get("name") or "").strip()
            cnt = item.get("count")
            cnt = max(0, int(cnt)) if isinstance(cnt, int) else 0
            if name:
                key = name.casefold()
                vote_map[key] = max(vote_map.get(key, 0), cnt)
                total_votes += cnt
        elif isinstance(item, str) and item.strip():
            vote_map.setdefault(item.strip().casefold(), 0)

    for tag in (meta_tags or ()):
        if isinstance(tag, str) and tag.strip():
            vote_map.setdefault(tag.strip().casefold(), 0)

    if not vote_map:
        return None

    matched_weight = 0.0
    craft_votes = 0.0
    for key, cnt in vote_map.items():
        w = CRAFT_TAG_LOOKUP.get(key)
        if w is not None:
            matched_weight += w
            craft_votes += cnt * w

    if total_votes > 0:
        share = craft_votes / total_votes
        score = 100.0 * (0.60 * min(1.0, share / 0.28) + 0.40 * min(1.0, matched_weight / 3.0))
    else:
        score = 100.0 * min(1.0, matched_weight / 3.5)
    return round(min(100.0, score), 2)


def independence_auteur_score(franchise_count, director_bayes=None):
    """Auxiliary signal 3 (0-100): standalone originality (non-mega-IP) + auteur director track record."""
    if franchise_count is None and director_bayes is None:
        return None
    standalone = (100.0 / (1.0 + 0.35 * max(0, int(franchise_count)))) if franchise_count is not None else None
    auteur = (
        max(0.0, min(100.0, (float(director_bayes) - 5.0) * 100.0 / 3.5))
        if director_bayes is not None else None
    )
    if standalone is not None and auteur is not None:
        return round(0.65 * standalone + 0.35 * auteur, 2)
    return round(standalone if standalone is not None else auteur, 2)


def hardcore_quality_score(behavior_val, craft_val, independence_val):
    """Synthesize the 3 auxiliary hardcore signals (40% behavior, 35% craft tags, 25% independence/auteur)."""
    parts = (
        (behavior_val, 0.40),
        (craft_val, 0.35),
        (independence_val, 0.25),
    )
    avail = sum(w for v, w in parts if v is not None)
    if avail <= 0:
        return None
    return round(sum(float(v) * (w / avail) for v, w in parts if v is not None), 2)


def reach_strength(collections, ratings):
    parts = [(value, weight) for value, weight in ((collections, 0.6), (ratings, 0.4))
             if value is not None]
    if not any(value for value, _ in parts):
        return None
    return sum(log1p(value) * weight for value, weight in parts) / sum(weight for _, weight in parts)


def percentile(sorted_values, value):
    return 50 * (bisect_left(sorted_values, value) + bisect_right(sorted_values, value)) / len(sorted_values)


def iceberg_tier(value):
    """Power-law iceberg pyramid: Top 3% / 3-15% / 15-35% / 35-65% / Bottom 35%."""
    for idx, cutoff in enumerate(TIER_CUTOFFS):
        if value >= cutoff:
            return idx
    return 4


@dataclass(frozen=True)
class ReachInput:
    anime_id: int
    strength: float
    has_collections: bool
    has_ratings: bool
    platform: int
    year: int | None

    @property
    def signal(self):
        return (self.has_collections, self.has_ratings)


class ReachStrategy(ABC):
    def __init__(self, rows):
        groups = defaultdict(list)
        for row in rows:
            groups[self.group(row)].append(row.strength)
        self.groups = {key: sorted(values) for key, values in groups.items()}

    @abstractmethod
    def group(self, row):
        raise NotImplementedError

    def measure(self, row, minimum=1):
        values = self.groups[self.group(row)]
        return (percentile(values, row.strength) if len(values) >= minimum else None, len(values))


class GlobalReach(ReachStrategy):
    def group(self, row):
        return row.signal


class CohortReach(ReachStrategy):
    def group(self, row):
        decade = row.year // 10 if row.year is not None else None
        return row.signal, row.platform, decade


def parse_weights(raw_weights, default=DEFAULT_WEIGHTS):
    if raw_weights is None:
        return tuple(float(w) for w in default)
    if len(raw_weights) != len(default):
        raise ValueError(f"权重必须包含 {len(default)} 个维度。")
    parsed = []
    for item in raw_weights:
        try:
            value = float(item)
        except (TypeError, ValueError) as exc:
            raise ValueError("权重必须为有限非负数字。") from exc
        if not isfinite(value) or value < 0 or value > 100 or value % 5:
            raise ValueError("权重必须为 0 到 100 之间的 5 的倍数。")
        parsed.append(value)
    if sum(parsed) <= 0:
        raise ValueError("五项权重不能同时为 0。")
    return tuple(parsed)


def index_components(anime, as_of, prior_mean=DEFAULT_PRIOR_MEAN, *, cohort=False):
    """v3 5-dimension components: Obscurity, Bayesian Reputation (m=30), Vintage Age, Controversy, Hardcore Quality."""
    age = None
    if anime.year is not None and anime.date and anime.date <= as_of:
        age = max(0, as_of.year - anime.year)

    # Use mild Bayesian shrinkage (m=30) so genuine niche gems shine while 5-vote outliers cannot cheat
    rating_count = getattr(anime, "rating_count", None)
    if anime.score is not None and rating_count:
        rep_score = bayesian_score(anime.score, rating_count, prior_mean=prior_mean, prior_m=BAYES_GEM_M)
    elif getattr(anime, "bayes_score", None) is not None:
        rep_score = anime.bayes_score
    else:
        rep_score = anime.score
    comp_reputation = (rep_score - 1.0) * 100.0 / 9.0 if rep_score is not None else None

    # Blend normalized std dispersion and true two-peak polarization
    disp = getattr(anime, "dispersion", None)
    pol = getattr(anime, "polarization", None)
    if disp is not None and pol is not None:
        comp_controversy = 0.5 * min(100.0, disp * 100.0 / 4.5) + 0.5 * min(100.0, pol)
    elif disp is not None:
        comp_controversy = min(100.0, disp * 100.0 / 4.5)
    else:
        comp_controversy = None

    # 5th dimension: Hardcore Quality (audience behavior + craft tags + standalone/auteur)
    comp_hardcore = getattr(anime, "hardcore_score", None)
    if comp_hardcore is None:
        beh = behavior_quality_score(getattr(anime, "favorites", None), rating_count)
        craft = getattr(anime, "craft_score", None)
        indep = getattr(anime, "independence_score", None)
        comp_hardcore = hardcore_quality_score(beh, craft, indep)

    reach = anime.cohort_reach if cohort else anime.reach
    return (
        100.0 - reach if reach is not None else None,
        comp_reputation,
        min(age, 30) * 100.0 / 30.0 if age is not None else None,
        comp_controversy,
        comp_hardcore,
    )


def weighted_index(components, weights=DEFAULT_WEIGHTS):
    total = sum(weight for value, weight in zip(components, weights, strict=True) if value is not None)
    if total <= 0:
        return None
    return sum(value * (weight / total) for value, weight in zip(components, weights, strict=True)
               if value is not None)


def brahmin_breakdown(anime, as_of, weights=DEFAULT_WEIGHTS, prior_mean=DEFAULT_PRIOR_MEAN, *, cohort=False):
    components = index_components(anime, as_of, prior_mean, cohort=cohort)
    available_weight = sum(w for v, w in zip(components, weights, strict=True) if v is not None)
    missing_reasons = (
        "无有效受众广度样本",
        "Bangumi 暂无有效评分",
        "发行日期未知或尚未发行",
        f"评分人数不足 {MIN_RATINGS} 人",
        "暂无足够行为/标签/关联样本",
    )
    items = []
    for name, val, raw_w, reason in zip(DIMENSIONS, components, weights, missing_reasons, strict=True):
        eff_w = (raw_w / available_weight * 100.0) if (val is not None and available_weight > 0) else 0.0
        items.append({
            "name": name,
            "value": round(val, 2) if val is not None else None,
            "raw_value": val,
            "raw_weight": raw_w,
            "effective_weight": round(eff_w, 1),
            "missing_reason": None if val is not None else reason,
        })
    score = weighted_index(components, weights)
    beh_score = behavior_quality_score(getattr(anime, "favorites", None), getattr(anime, "rating_count", None))
    watched_r = getattr(anime, "watched_ratio", None)
    if watched_r is None:
        watched_r = watched_commitment_ratio(getattr(anime, "favorites", None))
    return {
        "score": round(score, 2) if score is not None else None,
        "components": items,
        "available_count": sum(1 for v in components if v is not None),
        "hardcore_details": {
            "behavior_score": beh_score,
            "craft_score": getattr(anime, "craft_score", None),
            "independence_score": getattr(anime, "independence_score", None),
            "franchise_count": getattr(anime, "franchise_count", None),
            "watched_pct": round(watched_r * 100.0, 1) if watched_r is not None else None,
        },
    }


def pearson_affinity(pairs):
    """MAL-style Pearson correlation r in [-1, 1] between user ratings and community scores."""
    if len(pairs) < 3:
        return None
    xs = [float(u) for u, _ in pairs]
    ys = [float(c) for _, c in pairs]
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    dx = sqrt(sum((x - mx) ** 2 for x in xs))
    dy = sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return None
    return max(-1.0, min(1.0, num / (dx * dy)))


def genre_idf(doc_freq, total_docs):
    if total_docs <= 0 or doc_freq <= 0:
        return 1.0
    return log((total_docs + 1.0) / (doc_freq + 1.0)) + 1.0


VETERAN_YEARS = 3.0
NEWBIE_YEARS = 1.0


def bgm_seniority_weight(account_age_years):
    """Map Bangumi rater account age (years) to smooth authority weight in [0.50, 2.00]."""
    years = max(0.0, float(account_age_years or 0.0))
    return round(0.50 + 1.50 * min(1.0, log1p(years) / log1p(8.0)), 4)


def rater_verdict(n, veterans, newcomers, veteran_mean, newbie_mean):
    """Descriptive group comparisons only. These cutoffs are not significance tests."""
    if n < 10:
        return "样本不足，仅展示统计", "neu", False
    if n < 30:
        return "初步观察，样本有限", "neu", False
    if min(veterans, newcomers) < 5 or veteran_mean is None or newbie_mean is None:
        return "分组样本不足，暂不比较", "neu", False
    gap = veteran_mean - newbie_mean
    if gap >= 0.5:
        return "注册满三年组均分较高", "pos", True
    if gap <= -0.5:
        return "注册满三年组均分较低", "neg", True
    if min(veteran_mean, newbie_mean) >= 8:
        return "两组均分均达 8 分", "pos", True
    return "两组均分差小于 0.5 分", "neu", True


def analyze_bgm_rater_sample(comments, now_ts):
    """Analyze sampled public Bangumi commenters by registration seniority and positive/negative split.

    Each comment dict is expected to provide `rate` (1..10), `joinedAt` (unix seconds),
    and optional `uid` for deduplication.
    """
    seen_uids = set()
    rows = []
    for item in comments or ():
        if not isinstance(item, dict):
            continue
        rate = item.get("rate")
        joined = item.get("joinedAt")
        uid = item.get("uid")
        if uid is not None:
            if uid in seen_uids:
                continue
        if not isinstance(rate, (int, float)) or not (1 <= rate <= 10) or int(rate) != rate:
            continue
        if not isinstance(joined, (int, float)) or not (0 < joined <= now_ts + 86400):
            continue
        if uid is not None:
            seen_uids.add(uid)
        age_years = max(0.0, (float(now_ts) - float(joined)) / (365.25 * 86400.0))
        w = bgm_seniority_weight(age_years)
        rows.append((int(rate), age_years, w))

    n = len(rows)
    if n == 0:
        return None

    raw_mean = sum(r for r, _, _ in rows) / n
    w_sum = sum(w for _, _, w in rows)
    weighted_mean = sum(r * w for r, _, w in rows) / w_sum
    veteran_shift = weighted_mean - raw_mean

    vet_rows = [r for r, age, _ in rows if age >= VETERAN_YEARS]
    new_rows = [r for r, age, _ in rows if age < NEWBIE_YEARS]
    veteran_mean = (sum(vet_rows) / len(vet_rows)) if vet_rows else None
    newbie_mean = (sum(new_rows) / len(new_rows)) if new_rows else None

    pos_rows = [(r, age, w) for r, age, w in rows if r >= 8]
    neg_rows = [(r, age, w) for r, age, w in rows if r <= 5]

    pos_avg_years = (sum(age for _, age, _ in pos_rows) / len(pos_rows)) if pos_rows else None
    neg_avg_years = (sum(age for _, age, _ in neg_rows) / len(neg_rows)) if neg_rows else None
    pos_veteran_pct = (sum(1 for _, age, _ in pos_rows if age >= VETERAN_YEARS) / len(pos_rows) * 100.0) if pos_rows else None
    neg_veteran_pct = (sum(1 for _, age, _ in neg_rows if age >= VETERAN_YEARS) / len(neg_rows) * 100.0) if neg_rows else None

    pos_neg_age_gap = (
        (pos_avg_years - neg_avg_years)
        if (pos_avg_years is not None and neg_avg_years is not None)
        else None
    )
    both_groups_stable = len(pos_rows) >= 5 and len(neg_rows) >= 5

    verdict_label, verdict_tone, eligible = rater_verdict(
        n, len(vet_rows), len(new_rows), veteran_mean, newbie_mean
    )
    confidence = n / (n + 25.0)
    shift_term = max(-1.0, min(1.0, veteran_shift / 0.8))
    if pos_neg_age_gap is not None and both_groups_stable:
        gap_term = max(-1.0, min(1.0, pos_neg_age_gap / 3.0))
    else:
        gap_term = max(-1.0, min(1.0, (weighted_mean - 6.5) / 2.5))
    brahmin_delta = round(8.0 * confidence * (0.60 * shift_term + 0.40 * gap_term), 2) if eligible else 0.0

    return {
        "sample_size": n,
        "raw_mean": round(raw_mean, 2),
        "weighted_mean": round(weighted_mean, 2),
        "veteran_shift": round(veteran_shift, 2),
        "veteran_count": len(vet_rows),
        "veteran_mean": round(veteran_mean, 2) if veteran_mean is not None else None,
        "newbie_count": len(new_rows),
        "newbie_mean": round(newbie_mean, 2) if newbie_mean is not None else None,
        "pos_count": len(pos_rows),
        "pos_avg_years": round(pos_avg_years, 2) if pos_avg_years is not None else None,
        "pos_veteran_pct": round(pos_veteran_pct, 1) if pos_veteran_pct is not None else None,
        "neg_count": len(neg_rows),
        "neg_avg_years": round(neg_avg_years, 2) if neg_avg_years is not None else None,
        "neg_veteran_pct": round(neg_veteran_pct, 1) if neg_veteran_pct is not None else None,
        "pos_neg_age_gap": round(pos_neg_age_gap, 2) if pos_neg_age_gap is not None else None,
        "verdict_label": verdict_label,
        "verdict_tone": verdict_tone,
        "brahmin_delta": brahmin_delta,
    }


@dataclass(frozen=True)
class WatchProgress:
    """A user-supplied episode count with an optional upper bound."""
    watched: int
    total: int | None

    @classmethod
    def parse(cls, watched, total):
        def count(value):
            raw = str(value).strip()
            if not raw.isdecimal() or len(raw) > 5:
                raise ValueError("集数须为 0–99999 之间的整数。")
            return int(raw)

        seen = count(watched or 0)
        limit = None if total in (None, "") else count(total)
        if limit == 0 or (limit is not None and seen > limit):
            raise ValueError("总集数必须为正数，且不能小于已看集数。")
        return cls(seen, limit)

    def status_after_save(self, status):
        if status == "wish" and self.watched:
            raise ValueError("想看的已看集数应为 0，已开始观看请改为在看。")
        if status == "done" and self.total is not None and self.watched != self.total:
            raise ValueError("标记看过时，已看集数应等于总集数。")
        if status == "doing" and self.watched == self.total:
            return "done"
        return status
