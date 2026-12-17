from collections import Counter, defaultdict
from math import log

from sqlalchemy import select

from .. import db
from ..domain import DEFAULT_WEIGHTS, GENRE_LIST, STATUSES, TIERS, brahmin_breakdown, decade_of, pearson_affinity
from ..models import WatchEntry
from .catalog import snapshot_as_of, snapshot_prior


def genre_diversity(counts):
    total = sum(counts.values())
    if not total:
        return None
    entropy = -sum((n / total) * log(n / total) for n in counts.values() if n)
    return round(max(0.0, entropy * 100 / log(len(GENRE_LIST))), 1)


def _assign_persona_title(done_count, personal_brahmin, niche_ratio, abyss_ratio, top_genre, top_decade, mean_delta):
    if done_count < 3:
        return {
            "title": "深海初探见习生",
            "badge": "浅层潜航",
            "summary": f"你目前标记了 {done_count} 部「看过」作品，样本尚在积累中。继续记录更多动画，即可解锁更精准的二次元成分鉴定与深渊潜航称号。",
        }

    if (personal_brahmin or 0) >= 65 or abyss_ratio >= 0.45:
        title = "深渊原教旨婆罗门"
        badge = "深渊级审片官"
    elif (personal_brahmin or 0) >= 52 or niche_ratio >= 0.55:
        title = "冷门佳作掘金者"
        badge = "暮光潜航员"
    elif top_decade and top_decade <= 1990:
        title = "黄金年代考古学家"
        badge = "赛璐璐守望者"
    elif mean_delta is not None and mean_delta <= -0.8:
        title = "冷面毒舌鉴赏家"
        badge = "严苛评分派"
    elif mean_delta is not None and mean_delta >= 0.8:
        title = "温暖宽容追番党"
        badge = "高甜共鸣派"
    elif (personal_brahmin or 0) <= 35:
        title = "主流殿堂巡礼者"
        badge = "大众热门向"
    else:
        title = f"{top_genre}宇宙漫游者" if top_genre else "全频段动画观察员"
        badge = "均衡探索派"

    parts = []
    if top_genre:
        parts.append(f"最常看的题材是「{top_genre}」")
    if top_decade:
        parts.append(f"作品年代重心落在 {top_decade} 年代")
    if personal_brahmin is not None:
        parts.append(f"个人加权动画婆罗门指数达到 {personal_brahmin:.1f}")
    if mean_delta is not None:
        if mean_delta <= -0.5:
            parts.append(f"个人打分平均比 Bangumi 社区低 {abs(mean_delta):.2f} 分")
        elif mean_delta >= 0.5:
            parts.append(f"个人打分平均比 Bangumi 社区高 {mean_delta:.2f} 分")
        else:
            parts.append("个人与社区的平均分差小于 0.5 分")

    summary = "，".join(parts) + "。" if parts else "你的观影偏好分布均衡，横跨多个题材与年代。"
    return {"title": title, "badge": badge, "summary": summary}


def build_profile_report(user_id):
    entries = db.session.scalars(
        select(WatchEntry)
        .where(WatchEntry.user_id == user_id)
        .order_by(WatchEntry.updated_at.desc())
    ).all()

    status_counts = {k: 0 for k in STATUSES}
    for e in entries:
        if e.status in status_counts:
            status_counts[e.status] += 1

    done_entries = [e for e in entries if e.status == "done" and e.anime is not None]
    if not done_entries:
        return {
            "empty": True,
            "total_entries": len(entries),
            "done_count": 0,
            "status_counts": status_counts,
            "status_chart": {
                "labels": [STATUSES[k] for k in STATUSES],
                "counts": [status_counts[k] for k in STATUSES],
            },
        }

    as_of = snapshot_as_of()
    weighted_sum = 0.0
    weight_total = 0.0
    brahmin_sample_n = 0

    reach_vals = []
    age_vals = []
    disp_vals = []
    tier_counts = Counter()

    user_scores = []
    paired_deltas = []
    paired_scores = []

    genre_counts = Counter()
    genre_scores = defaultdict(list)
    director_counts = Counter()
    studio_counts = Counter()
    decade_counts = Counter()

    prior = snapshot_prior()
    notable_entries = []
    for e in done_entries:
        a = e.anime
        bd = brahmin_breakdown(a, as_of, DEFAULT_WEIGHTS, prior)
        w = 1.0 + (e.score - 1.0) / 9.0 if e.score is not None else 1.0
        if bd["score"] is not None:
            weighted_sum += bd["score"] * w
            weight_total += w
            brahmin_sample_n += 1

        if a.reach is not None:
            reach_vals.append(a.reach)
        if a.tier is not None:
            tier_counts[a.tier] += 1

        comp_age = bd["components"][2]["value"]
        if comp_age is not None:
            age_vals.append(comp_age)
        comp_disp = bd["components"][3]["value"]
        if comp_disp is not None:
            disp_vals.append(comp_disp)

        if e.score is not None:
            user_scores.append(e.score)
            if a.score is not None:
                paired_deltas.append(e.score - a.score)
                paired_scores.append((e.score, a.score))

        # Deduplicate genres, directors & studios per anime
        for g in sorted(set(a.genre_labels)):
            genre_counts[g] += 1
            if e.score is not None:
                genre_scores[g].append(e.score)
        for d_name in set(a.directors or ()):
            director_counts[d_name] += 1
        for s_name in set(a.studios or ()):
            studio_counts[s_name] += 1

        dec = decade_of(a.year)
        decade_counts[f"{dec}s" if dec else "未知"] += 1

        notable_entries.append({
            "anime": a,
            "entry": e,
            "brahmin": bd["score"],
            "tier_label": TIERS[a.tier] if a.tier is not None else "未分层",
        })

    personal_brahmin = round(weighted_sum / weight_total, 2) if weight_total > 0 else None
    avg_user_score = round(sum(user_scores) / len(user_scores), 2) if user_scores else None
    mean_delta = round(sum(paired_deltas) / len(paired_deltas), 2) if paired_deltas else None
    affinity_r = pearson_affinity(paired_scores)
    if affinity_r is None:
        affinity_label = "需至少 3 部双方均有评分的作品，且双方评分各有变化"
    elif affinity_r >= 0.55:
        affinity_label = "评分趋势较一致"
    elif affinity_r >= 0.15:
        affinity_label = "评分趋势正相关"
    elif affinity_r >= -0.2:
        affinity_label = "评分趋势相关较弱"
    else:
        affinity_label = "评分趋势负相关"

    reach_n = len(reach_vals)
    # Aligned with Power-Law Iceberg: tier >= 2 (reach < 85) is niche+, tier >= 3 (reach < 65) is deep/abyss
    niche_count = sum(1 for r in reach_vals if r < 85.0)
    abyss_count = sum(1 for r in reach_vals if r < 65.0)
    niche_ratio = niche_count / reach_n if reach_n else 0.0
    abyss_ratio = abyss_count / reach_n if reach_n else 0.0

    # Top genres & decades
    top_genres = [
        {
            "label": label,
            "count": cnt,
            "avg_score": round(sum(genre_scores[label]) / len(genre_scores[label]), 2) if genre_scores[label] else None,
        }
        for label, cnt in genre_counts.most_common(10)
    ]
    top_genre_name = top_genres[0]["label"] if top_genres else None

    dated_decades = [(int(k[:-1]), v) for k, v in decade_counts.items() if k != "未知"]
    dated_decades.sort(key=lambda x: (-x[1], x[0]))
    top_decade_val = dated_decades[0][0] if dated_decades else None

    # 5 transparent radar dimensions (0-100) with explicit denominators
    dim_obscurity = round(100.0 - sum(reach_vals) / reach_n, 1) if reach_n else None
    dim_vintage = round(sum(age_vals) / len(age_vals), 1) if age_vals else None
    dim_strictness = (
        round(max(0.0, min(100.0, 50.0 - mean_delta * 20.0)), 1)
        if mean_delta is not None else None
    )
    dim_controversy = round(sum(disp_vals) / len(disp_vals), 1) if disp_vals else None
    dim_breadth = genre_diversity(genre_counts)

    radar_dims = [
        {"name": "小众探索", "value": dim_obscurity, "denominator": f"{reach_n} 部有效分层作品"},
        {"name": "年代沉淀", "value": dim_vintage, "denominator": f"{len(age_vals)} 部已知发行日作品"},
        {"name": "评分严格程度", "value": dim_strictness, "denominator": f"{len(paired_deltas)} 部双端有评分作品"},
        {"name": "争议作品观看倾向", "value": dim_controversy, "denominator": f"{len(disp_vals)} 部评分 ≥20 人作品"},
        {"name": "题材多样性", "value": dim_breadth, "denominator": f"覆盖 {len(genre_counts)}/{len(GENRE_LIST)} 类，按题材频次计算归一化熵"},
    ]

    persona = _assign_persona_title(
        len(done_entries), personal_brahmin, niche_ratio, abyss_ratio,
        top_genre_name, top_decade_val, mean_delta,
    )

    # Top personal deepest/highest-brahmin picks
    deepest_picks = sorted(
        [n for n in notable_entries if n["brahmin"] is not None],
        key=lambda x: (-x["brahmin"], x["anime"].id),
    )[:5]

    decade_chart_order = sorted(
        [(k, v) for k, v in decade_counts.items() if k != "未知"],
        key=lambda x: int(x[0][:-1]),
    )
    if decade_counts.get("未知"):
        decade_chart_order.append(("未知", decade_counts["未知"]))

    return {
        "empty": False,
        "total_entries": len(entries),
        "done_count": len(done_entries),
        "rated_done_count": len(user_scores),
        "brahmin_sample_n": brahmin_sample_n,
        "personal_brahmin": personal_brahmin,
        "avg_user_score": avg_user_score,
        "mean_delta": mean_delta,
        "affinity_r": round(affinity_r, 2) if affinity_r is not None else None,
        "affinity_pct": round(affinity_r * 100.0, 0) if affinity_r is not None else None,
        "affinity_label": affinity_label,
        "niche_pct": round(niche_ratio * 100.0, 1),
        "abyss_pct": round(abyss_ratio * 100.0, 1),
        "reach_n": reach_n,
        "top_genres": top_genres,
        "top_directors": [{"name": k, "count": v} for k, v in director_counts.most_common(6)],
        "top_studios": [{"name": k, "count": v} for k, v in studio_counts.most_common(6)],
        "top_decade": f"{top_decade_val}s" if top_decade_val else "未知",
        "persona": persona,
        "radar_dims": radar_dims,
        "deepest_picks": deepest_picks,
        "status_counts": status_counts,
        "status_chart": {
            "labels": [STATUSES[k] for k in STATUSES],
            "counts": [status_counts[k] for k in STATUSES],
        },
        "genre_chart": {
            "labels": [g["label"] for g in top_genres[:8]],
            "counts": [g["count"] for g in top_genres[:8]],
        },
        "decade_chart": {
            "labels": [k for k, _ in decade_chart_order],
            "counts": [v for _, v in decade_chart_order],
        },
        "tier_distribution": [
            {"label": TIERS[i], "count": tier_counts.get(i, 0)} for i in range(5)
        ],
    }
