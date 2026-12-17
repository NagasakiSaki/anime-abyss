from collections import Counter
from math import ceil

from sqlalchemy import case, func, select

from .. import db
from ..domain import (
    DEFAULT_WEIGHTS, GENRE_LIST, MIN_COHORT, MIN_RATINGS, PLATFORMS, REGIONS,
    SOURCES, TIER_NAMES, TIER_RANGES, TIERS, brahmin_breakdown,
)
from ..models import Anime, AnimeGenre
from .catalog import snapshot_as_of, snapshot_prior


def _apply_common_filters(stmt, platform=None, decade=None, genre="", region="", source_type=""):
    if platform is not None and platform != "":
        try:
            plat_int = int(platform)
            if plat_int in PLATFORMS:
                stmt = stmt.where(Anime.platform == plat_int)
        except (TypeError, ValueError):
            pass

    if decade == "unknown":
        stmt = stmt.where(Anime.year.is_(None))
    elif decade == "pre1960":
        stmt = stmt.where(Anime.year.is_not(None), Anime.year < 1960)
    elif decade is not None and decade != "":
        try:
            dec_int = int(decade)
            if 1890 <= dec_int <= 2030:
                stmt = stmt.where(Anime.year >= dec_int, Anime.year < dec_int + 10)
        except (TypeError, ValueError):
            pass

    genre_clean = (genre or "").strip()
    if genre_clean and genre_clean in GENRE_LIST:
        stmt = stmt.where(
            Anime.id.in_(select(AnimeGenre.anime_id).where(AnimeGenre.label == genre_clean))
        )

    region_clean = (region or "").strip()
    if region_clean == "unknown":
        stmt = stmt.where(Anime.region.is_(None))
    elif region_clean and region_clean in REGIONS:
        stmt = stmt.where(Anime.region == region_clean)

    source_clean = (source_type or "").strip()
    if source_clean and source_clean in SOURCES:
        stmt = stmt.where(Anime.source_type == source_clean)
    return stmt


def home_dashboard():
    total_active = db.session.scalar(
        select(func.count(Anime.id)).where(Anime.active.is_(True))
    ) or 0
    stratified = db.session.scalar(
        select(func.count(Anime.id)).where(Anime.active.is_(True), Anime.tier.is_not(None))
    ) or 0
    scored_count, avg_score = db.session.execute(
        select(func.count(Anime.id), func.avg(Anime.score)).where(
            Anime.active.is_(True), Anime.score.is_not(None)
        )
    ).one()
    qualified_count = db.session.scalar(
        select(func.count(Anime.id)).where(
            Anime.active.is_(True), Anime.rating_count >= MIN_RATINGS
        )
    ) or 0

    popular = db.session.scalars(
        select(Anime)
        .where(Anime.active.is_(True), Anime.reach.is_not(None))
        .order_by(Anime.reach.desc(), Anime.id.asc())
        .limit(12)
    ).all()

    gem_ids = (
        select(Anime.id)
        .where(
            Anime.active.is_(True),
            Anime.reach.is_not(None),
            Anime.reach < 88.0,
            Anime.rating_count >= 50,
            Anime.bayes_score.is_not(None),
        )
        .order_by(Anime.bayes_score.desc(), Anime.reach.asc(), Anime.id.asc())
        .limit(6)
    )
    hidden_gems = db.session.scalars(
        select(Anime).where(Anime.id.in_(gem_ids))
        .order_by(Anime.bayes_score.desc(), Anime.reach.asc(), Anime.id.asc())
    ).all()
    if not hidden_gems:
        hidden_gems = db.session.scalars(
            select(Anime)
            .where(
                Anime.active.is_(True),
                Anime.reach.is_not(None),
                Anime.reach < 90.0,
                Anime.score.is_not(None),
            )
            .order_by(Anime.bayes_score.desc().nulls_last(), Anime.score.desc(), Anime.reach.asc(), Anime.id.asc())
            .limit(6)
        ).all()

    tier_rows = db.session.execute(
        select(Anime.tier, func.count(Anime.id))
        .where(Anime.active.is_(True), Anime.tier.is_not(None))
        .group_by(Anime.tier)
    ).all()
    tier_counts = {tier: cnt for tier, cnt in tier_rows}
    iceberg_summary = [
        {
            "tier": idx,
            "label": TIERS[idx],
            "code": TIER_NAMES[idx],
            "range": TIER_RANGES[idx],
            "count": tier_counts.get(idx, 0),
        }
        for idx in range(5)
    ]

    charts = analytics_charts(overview=True)
    return {
        "total_active": total_active,
        "stratified": stratified,
        "scored_count": scored_count or 0,
        "avg_score": round(float(avg_score), 2) if avg_score is not None else None,
        "qualified_count": qualified_count,
        "popular": popular,
        "hidden_gems": hidden_gems,
        "iceberg_summary": iceberg_summary,
        "charts": charts,
    }


def analytics_charts(platform=None, decade=None, genre="", region="", source_type="", *, overview=False):
    base = _apply_common_filters(
        select(Anime).where(Anime.active.is_(True)),
        platform=platform, decade=decade, genre=genre, region=region, source_type=source_type,
    )
    sub = base.subquery()

    total_filtered = db.session.scalar(select(func.count()).select_from(sub)) or 0

    # Decade trend (count & avg score) aggregated directly in SQLite
    decade_expr = case(
        (sub.c.year.is_(None), "未知"),
        (sub.c.year < 1960, "<1960s"),
        else_=(sub.c.year - sub.c.year % 10),
    )
    decade_rows = db.session.execute(
        select(
            decade_expr.label("dec"),
            func.count(sub.c.id),
            func.avg(sub.c.score),
        ).group_by("dec")
    ).all()
    dec_counts = {}
    dec_avgs = {}
    unknown_date_count = 0
    for dec_key, cnt, avg_sc in decade_rows:
        if dec_key == "未知":
            unknown_date_count = int(cnt)
            continue
        label = dec_key if isinstance(dec_key, str) else f"{int(dec_key)}s"
        dec_counts[label] = int(cnt)
        dec_avgs[label] = round(float(avg_sc), 2) if avg_sc is not None else None

    present_decades = sorted(dec_counts, key=lambda d: 0 if d == "<1960s" else int(d[:-1]))
    decade_trend = {
        "labels": present_decades,
        "counts": [dec_counts[d] for d in present_decades],
        "avg_scores": [dec_avgs[d] for d in present_decades],
        "unknown_count": unknown_date_count,
    }

    # Genre distribution (top 15) + unmapped count
    genre_rows = db.session.execute(
        select(AnimeGenre.label, func.count(AnimeGenre.anime_id), func.avg(sub.c.score))
        .join(sub, AnimeGenre.anime_id == sub.c.id)
        .group_by(AnimeGenre.label)
        .order_by(func.count(AnimeGenre.anime_id).desc(), AnimeGenre.label.asc())
        .limit(15)
    ).all()
    mapped_anime_count = db.session.scalar(
        select(func.count(func.distinct(AnimeGenre.anime_id)))
        .join(sub, AnimeGenre.anime_id == sub.c.id)
    ) or 0
    unmapped_count = max(0, total_filtered - mapped_anime_count)
    genre_dist = {
        "labels": [r[0] for r in genre_rows],
        "counts": [int(r[1]) for r in genre_rows],
        "avg_scores": [round(float(r[2]), 2) if r[2] is not None else None for r in genre_rows],
        "mapped_count": mapped_anime_count,
        "unmapped_count": unmapped_count,
        "unmapped_pct": round(unmapped_count / total_filtered * 100.0, 1) if total_filtered else 0.0,
    }

    if overview:
        return {"decade_trend": decade_trend, "genre_dist": genre_dist}

    # Score distribution bins: 1..10 integer buckets (1-2, 2-3, ..., 9-10)
    score_bucket = case(
        (sub.c.score < 2, "1-2"),
        (sub.c.score < 3, "2-3"),
        (sub.c.score < 4, "3-4"),
        (sub.c.score < 5, "4-5"),
        (sub.c.score < 6, "5-6"),
        (sub.c.score < 7, "6-7"),
        (sub.c.score < 8, "7-8"),
        (sub.c.score < 9, "8-9"),
        else_="9-10",
    )
    score_rows = db.session.execute(
        select(score_bucket.label("bin"), func.count(sub.c.id))
        .where(sub.c.score.is_not(None))
        .group_by("bin")
    ).all()
    score_map = {b: cnt for b, cnt in score_rows}
    score_labels = ["1-2", "2-3", "3-4", "4-5", "5-6", "6-7", "7-8", "8-9", "9-10"]
    score_dist = {
        "labels": score_labels,
        "counts": [score_map.get(lbl, 0) for lbl in score_labels],
        "scored_total": sum(score_map.values()),
    }

    # Popularity vs Score scatter (stratified across 5 tiers, up to 350 points for smooth rendering)
    scatter_points = []
    per_tier_cap = 70
    for t in range(5):
        pts = db.session.execute(
            select(
                sub.c.id, sub.c.name_cn, sub.c.name, sub.c.collection_count,
                sub.c.score, sub.c.rating_count, sub.c.reach, sub.c.tier,
            )
            .where(
                sub.c.tier == t,
                sub.c.score.is_not(None),
                sub.c.rating_count >= MIN_RATINGS,
                sub.c.collection_count.is_not(None),
            )
            .order_by(sub.c.score.desc(), sub.c.rating_count.desc(), sub.c.id.asc())
            .limit(per_tier_cap)
        ).all()
        for r in pts:
            scatter_points.append({
                "id": r[0],
                "title": r[1] or r[2],
                "collections": r[3],
                "score": round(float(r[4]), 2),
                "ratings": r[5],
                "reach": round(float(r[6]), 2) if r[6] is not None else 0,
                "tier": r[7],
                "tier_label": TIERS[r[7]],
            })

    # Top 12 Rating Count vs Collection Count ranking chart
    top_rows = db.session.execute(
        select(
            sub.c.id, sub.c.name_cn, sub.c.name,
            sub.c.collection_count, sub.c.rating_count, sub.c.reach,
        )
        .where(sub.c.reach.is_not(None))
        .order_by(sub.c.rating_count.desc().nulls_last(), sub.c.id.asc())
        .limit(12)
    ).all()
    top_bar = {
        "ids": [r[0] for r in top_rows],
        "labels": [r[1] or r[2] for r in top_rows],
        "collections": [r[3] or 0 for r in top_rows],
        "ratings": [r[4] or 0 for r in top_rows],
        "reaches": [round(float(r[5]), 2) for r in top_rows],
    }

    return {
        "total_filtered": total_filtered,
        "score_dist": score_dist,
        "decade_trend": decade_trend,
        "genre_dist": genre_dist,
        "scatter": scatter_points,
        "top_bar": top_bar,
    }


def reach_ranking(
    mode="global",
    order="bgm_rank",
    platform=None,
    decade=None,
    genre="",
    region="",
    source_type="",
    weights=DEFAULT_WEIGHTS,
    limit=30,
):
    as_of = snapshot_as_of()
    stmt = _apply_common_filters(
        select(Anime).where(Anime.active.is_(True), Anime.reach.is_not(None)),
        platform=platform, decade=decade, genre=genre, region=region, source_type=source_type,
    )

    fallback_reason = None
    effective_mode = mode if mode in ("global", "cohort") else "global"
    prior = snapshot_prior()
    if order == "bgm_rank":
        stmt = stmt.where(Anime.bgm_rank.is_not(None))
    elif order in ("obscure_gems", "score_desc", "dispersion_desc", "polarization_desc", "brahmin_desc"):
        stmt = stmt.where(Anime.rating_count >= MIN_RATINGS, Anime.score.is_not(None))
    elif order == "completion_desc":
        stmt = stmt.where(Anime.rating_count >= 100, Anime.completion_rate.is_not(None))

    if effective_mode == "cohort":
        cohort_avail = db.session.scalar(
            select(func.count()).select_from(
                stmt.where(Anime.cohort_reach.is_not(None)).subquery()
            )
        ) or 0
        if cohort_avail == 0:
            effective_mode = "global"
            fallback_reason = f"当前筛选范围内无满足同类同年代样本量 ≥ {MIN_COHORT} 的分组，已自动回退至全库基准。"
        else:
            stmt = stmt.where(Anime.cohort_reach.is_not(None))

    cohort = effective_mode == "cohort"
    reach_col = Anime.cohort_reach if cohort else Anime.reach
    if order == "obscure_gems":
        stmt = stmt.where(reach_col < 88.0)

    if order == "brahmin_desc":
        # Score ALL qualified candidates via lightweight scalar projection (no truncation bias)
        from types import SimpleNamespace
        from ..domain import index_components, weighted_index

        qual_sub = stmt.subquery()
        scalar_rows = db.session.execute(
            select(
                qual_sub.c.id, (qual_sub.c.cohort_reach if cohort else qual_sub.c.reach), qual_sub.c.score, qual_sub.c.rating_count,
                qual_sub.c.bayes_score, qual_sub.c.year, qual_sub.c.date,
                qual_sub.c.dispersion, qual_sub.c.polarization, qual_sub.c.hardcore_score,
            )
        ).all()
        scored_ids = []
        for aid, r_val, sc_val, rc_val, bs_val, yr_val, dt_val, disp_val, pol_val, hc_val in scalar_rows:
            proxy = SimpleNamespace(
                reach=r_val, score=sc_val, rating_count=rc_val, bayes_score=bs_val,
                year=yr_val, date=dt_val, dispersion=disp_val, polarization=pol_val,
                hardcore_score=hc_val,
            )
            idx_val = weighted_index(index_components(proxy, as_of, prior), weights)
            if idx_val is not None:
                scored_ids.append((idx_val, aid))
        total_pool = len(scored_ids)
        scored_ids.sort(key=lambda item: (-item[0], item[1]))
        top_ids = [aid for _, aid in scored_ids[:limit]]
        by_id = {
            a.id: a
            for a in db.session.scalars(select(Anime).where(Anime.id.in_(top_ids))).all()
        } if top_ids else {}
        rows = [
            {
                "anime": by_id[aid],
                "breakdown": brahmin_breakdown(by_id[aid], as_of, weights, prior, cohort=cohort),
                "display_reach": by_id[aid].cohort_reach if effective_mode == "cohort" else by_id[aid].reach,
            }
            for aid in top_ids if aid in by_id
        ]
    else:
        total_pool = db.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        order_map = {
            "bgm_rank": (Anime.bgm_rank.asc(), Anime.id.asc()),
            "reach_desc": (reach_col.desc(), Anime.id.asc()),
            "obscure_gems": (Anime.bayes_score.desc().nulls_last(), Anime.score.desc(), reach_col.asc(), Anime.id.asc()),
            "ratings_desc": (Anime.rating_count.desc().nulls_last(), Anime.id.asc()),
            "score_desc": (Anime.bayes_score.desc().nulls_last(), Anime.score.desc(), Anime.rating_count.desc(), Anime.id.asc()),
            "dispersion_desc": (Anime.dispersion.desc().nulls_last(), Anime.id.asc()),
            "polarization_desc": (Anime.polarization.desc().nulls_last(), Anime.dispersion.desc().nulls_last(), Anime.id.asc()),
            "completion_desc": (Anime.completion_rate.desc().nulls_last(), Anime.bayes_score.desc().nulls_last(), Anime.id.asc()),
        }
        order_cols = order_map.get(order, order_map["bgm_rank"])
        animes = db.session.scalars(stmt.order_by(*order_cols).limit(limit)).all()
        rows = [
            {
                "anime": a,
                "breakdown": brahmin_breakdown(a, as_of, weights, prior, cohort=cohort),
                "display_reach": a.cohort_reach if effective_mode == "cohort" else a.reach,
            }
            for a in animes
        ]

    return {
        "rows": rows,
        "mode": effective_mode,
        "requested_mode": mode,
        "order": order,
        "total_pool": total_pool,
        "fallback_reason": fallback_reason,
        "as_of": as_of,
    }


def iceberg_view_data(tier=0, platform=None, genre="", region="", source_type="", sort="bgm_rank", page=1, per_page=20):
    try:
        tier_int = int(tier)
    except (TypeError, ValueError):
        tier_int = 0
    tier_int = max(0, min(4, tier_int))
    page = max(1, int(page) if str(page).isdecimal() and len(str(page)) <= 9 else 1)

    base = _apply_common_filters(
        select(Anime).where(Anime.active.is_(True), Anime.tier.is_not(None)),
        platform=platform, decade=None, genre=genre, region=region, source_type=source_type,
    )
    sub = base.subquery()

    counts_rows = db.session.execute(
        select(sub.c.tier, func.count(sub.c.id)).group_by(sub.c.tier)
    ).all()
    counts_map = {t: int(c) for t, c in counts_rows}

    # Fetch 3 representative preview anime per tier (for visual stratum preview thumbnails)
    tier_previews = {}
    for idx in range(5):
        preview_order = (
            (Anime.bgm_rank.asc().nulls_last(), Anime.reach.desc(), Anime.id.asc()) if idx == 0
            else (Anime.bgm_rank.asc().nulls_last(), Anime.bayes_score.desc().nulls_last(), Anime.score.desc().nulls_last(), Anime.id.asc())
        )
        prev_rows = db.session.scalars(
            base.where(Anime.tier == idx).order_by(*preview_order).limit(3)
        ).all()
        tier_previews[idx] = [
            {"id": a.id, "title": a.title, "score": a.score} for a in prev_rows
        ]

    depths = ("0m", "-200m", "-1,000m", "-4,000m", "-11,000m")
    layers = [
        {
            "tier": idx,
            "label": TIERS[idx],
            "code": TIER_NAMES[idx],
            "range": TIER_RANGES[idx],
            "depth": depths[idx],
            "count": counts_map.get(idx, 0),
            "previews": tier_previews[idx],
        }
        for idx in range(5)
    ]

    layer_stmt = base.where(Anime.tier == tier_int)
    total = counts_map.get(tier_int, 0)
    pages = max(1, ceil(total / per_page))
    page = min(page, pages)

    if sort == "bgm_rank":
        order_cols = (Anime.bgm_rank.asc().nulls_last(), Anime.bayes_score.desc().nulls_last(), Anime.reach.desc(), Anime.id.asc())
    elif sort == "score":
        order_cols = (Anime.bayes_score.desc().nulls_last(), Anime.score.desc().nulls_last(), Anime.rating_count.desc().nulls_last(), Anime.id.asc())
    elif sort == "obscure":
        order_cols = (Anime.reach.asc(), Anime.id.asc())
    else:
        order_cols = (Anime.reach.desc(), Anime.id.asc())

    items = db.session.scalars(
        layer_stmt.order_by(*order_cols).offset((page - 1) * per_page).limit(per_page)
    ).all()

    return {
        "layers": layers,
        "selected_tier": tier_int,
        "selected_layer": layers[tier_int],
        "items": items,
        "total": total,
        "total_all": sum(counts_map.values()),
        "page": page,
        "pages": pages,
        "sort": sort,
    }
