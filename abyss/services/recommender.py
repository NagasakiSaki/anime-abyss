"""Transparent IDF-Weighted Cosine + Bayesian Reputation + Reach-Zone Affinity Recommender.

Zero black-box ML:
1. Computes IDF weight log((N+1)/(df+1)) + 1 for every controlled genre across active anime,
   so specific genres (机战/悬疑/百合) carry stronger signal than broad genres (奇幻/喜剧).
2. Builds the user's weighted TF-IDF genre preference vector from `done` entries.
3. Scores qualified candidates (`rating_count >= 20`, excluding all user-listed anime) with:
       0.55 * cosine_tfidf + 0.30 * bayes_reputation + 0.15 * reach_zone_affinity
4. Falls back transparently to top Bayesian-reputation works on cold start.
"""
from collections import Counter
from math import sqrt

from sqlalchemy import func, select

from .. import db
from ..domain import BAYES_PRIOR_M, DEFAULT_PRIOR_MEAN, MIN_RATINGS, TIERS, bayesian_score, genre_idf
from ..models import Anime, AnimeGenre, WatchEntry


def recommend_for_user(user_id, limit=12):
    entries = db.session.scalars(
        select(WatchEntry).where(WatchEntry.user_id == user_id)
    ).all()
    excluded_ids = {e.anime_id for e in entries}

    # Build genre document frequencies for IDF weighting
    total_active = db.session.scalar(
        select(func.count(Anime.id)).where(Anime.active.is_(True))
    ) or 1
    df_rows = db.session.execute(
        select(AnimeGenre.label, func.count(AnimeGenre.anime_id))
        .join(Anime, AnimeGenre.anime_id == Anime.id)
        .where(Anime.active.is_(True))
        .group_by(AnimeGenre.label)
    ).all()
    idf_map = {label: genre_idf(int(cnt), total_active) for label, cnt in df_rows}

    # Build user TF-IDF vector & target reach preference from `done` entries
    genre_tf = Counter()
    reach_samples = []
    done_entries = [e for e in entries if e.status == "done" and e.anime is not None]
    for e in done_entries:
        w = 1.6 if (e.score is not None and e.score >= 8) else (0.4 if (e.score is not None and e.score <= 4) else 1.0)
        for g in set(e.anime.genre_labels):
            genre_tf[g] += w
        if e.anime.reach is not None:
            reach_samples.append(e.anime.reach)

    if not genre_tf:
        stmt = (
            select(Anime)
            .where(
                Anime.active.is_(True),
                Anime.rating_count >= MIN_RATINGS,
                Anime.score.is_not(None),
            )
            .order_by(Anime.bayes_score.desc().nulls_last(), Anime.score.desc(), Anime.rating_count.desc(), Anime.id.asc())
            .limit(limit + len(excluded_ids))
        )
        cold = [a for a in db.session.scalars(stmt).all() if a.id not in excluded_ids][:limit]
        return {
            "mode": "cold_start",
            "reason": "你尚未标记带题材标签的「看过」作品，以下为全库贝叶斯口碑最高的佳作（冷启动推荐）。",
            "user_top_genres": [],
            "items": [
                {
                    "anime": a,
                    "rec_score": round((((a.bayes_score or a.score) - 1.0) / 9.0) * 100.0, 1),
                    "similarity": None,
                    "matched_genres": a.genre_labels[:3],
                    "tier_label": TIERS[a.tier] if a.tier is not None else "未分层",
                }
                for a in cold
            ],
        }

    user_vec = {g: tf * idf_map.get(g, 1.0) for g, tf in genre_tf.items()}
    user_norm = sqrt(sum(v * v for v in user_vec.values())) or 1.0
    top_genres = [g for g, _ in sorted(user_vec.items(), key=lambda x: -x[1])[:6]]
    user_avg_reach = sum(reach_samples) / len(reach_samples) if reach_samples else 85.0

    candidate_ids = select(AnimeGenre.anime_id).where(AnimeGenre.label.in_(top_genres)).distinct()
    candidates = db.session.scalars(
        select(Anime)
        .where(
            Anime.active.is_(True),
            Anime.rating_count >= MIN_RATINGS,
            Anime.score.is_not(None),
            Anime.id.in_(candidate_ids),
        )
        .order_by(Anime.bayes_score.desc().nulls_last(), Anime.score.desc(), Anime.id.asc())
        .limit(800)
    ).all()

    scored = []
    for a in candidates:
        if a.id in excluded_ids:
            continue
        a_genres = set(a.genre_labels)
        if not a_genres:
            continue
        matched = sorted(g for g in a_genres if g in user_vec)
        if not matched:
            continue

        a_vec = {g: idf_map.get(g, 1.0) for g in a_genres}
        a_norm = sqrt(sum(v * v for v in a_vec.values())) or 1.0
        dot = sum(user_vec[g] * a_vec[g] for g in matched)
        cosine = dot / (user_norm * a_norm)

        eff_score = a.bayes_score if a.bayes_score is not None else bayesian_score(a.score, a.rating_count, DEFAULT_PRIOR_MEAN, BAYES_PRIOR_M)
        reputation = max(0.0, min(1.0, ((eff_score or a.score) - 1.0) / 9.0))
        reach_aff = 1.0 - abs((a.reach if a.reach is not None else 75.0) - user_avg_reach) / 100.0
        reach_aff = max(0.0, min(1.0, reach_aff))

        final_score = 0.55 * cosine + 0.30 * reputation + 0.15 * reach_aff
        scored.append((final_score, cosine, matched, a))

    scored.sort(key=lambda item: (-item[0], -(item[3].bayes_score or item[3].score or 0), item[3].id))
    return {
        "mode": "personalized",
        "reason": f"基于你的高频核心题材（{'、'.join(top_genres)}），结合 55% 题材 IDF 余弦相似度 + 30% 贝叶斯口碑 + 15% 受众广度亲和度透明生成。",
        "user_top_genres": top_genres,
        "items": [
            {
                "anime": a,
                "rec_score": round(score * 100.0, 1),
                "similarity": round(cos * 100.0, 1),
                "matched_genres": matched[:3],
                "tier_label": TIERS[a.tier] if a.tier is not None else "未分层",
            }
            for score, cos, matched, a in scored[:limit]
        ],
    }
