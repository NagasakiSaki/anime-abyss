from datetime import date
from math import ceil

from sqlalchemy import func, literal, select

from .. import db
from ..domain import (
    DEFAULT_PRIOR_MEAN, DEFAULT_WEIGHTS, DISCOVERY_PRESETS, GENRE_LIST, MIN_COHORT, PLATFORMS,
    REGIONS, SOURCES, RatingHistogram, TIER_NAMES, TIERS, behavioral_rates,
    brahmin_breakdown, normalized_text,
)
from ..models import Anime, AnimeGenre, WatchEntry, latest_import
from .rater_insight import get_cached_rater_insight


def snapshot_prior():
    snap = latest_import()
    return snap.prior_mean if snap and snap.prior_mean is not None else DEFAULT_PRIOR_MEAN


def snapshot_as_of():
    snap = latest_import()
    return snap.snapshot_date if snap else date.today()


def search_anime(
    q="",
    platform=None,
    decade=None,
    genre="",
    region="",
    source_type="",
    tier="",
    preset="",
    sort="",
    page=1,
    per_page=24,
    min_score="",
    min_votes="",
    exclude_user=None,
    pick=False,
):
    page = max(1, int(page) if str(page).isdecimal() and len(str(page)) <= 9 else 1)
    per_page = max(1, min(60, int(per_page)))
    stmt = select(Anime).where(Anime.active.is_(True))

    preset_clean = (preset or "").strip()
    active_preset = DISCOVERY_PRESETS.get(preset_clean)
    if active_preset is not None:
        if preset_clean == "mainstream_gems":
            stmt = stmt.where(
                Anime.rating_count >= 1000,
                Anime.reach.is_not(None), Anime.reach >= 85.0,
                Anime.score.is_not(None), Anime.score >= 7.8,
            )
        elif preset_clean == "mainstream_flops":
            stmt = stmt.where(
                Anime.rating_count >= 500,
                Anime.reach.is_not(None), Anime.reach >= 85.0,
                Anime.score.is_not(None), Anime.score <= 5.8,
            )
        elif preset_clean == "niche_gems":
            stmt = stmt.where(
                Anime.rating_count >= 80,
                Anime.reach.is_not(None), Anime.reach < 85.0,
                Anime.score.is_not(None), Anime.score >= 7.5,
            )
        elif preset_clean == "niche_flops":
            stmt = stmt.where(
                Anime.rating_count >= 80,
                Anime.reach.is_not(None), Anime.reach < 85.0,
                Anime.score.is_not(None), Anime.score <= 5.0,
            )
        elif preset_clean == "controversial":
            stmt = stmt.where(
                Anime.rating_count >= 300,
                Anime.polarization.is_not(None), Anime.polarization >= 18.0,
            )
        elif preset_clean == "abyss_classics":
            stmt = stmt.where(
                Anime.rating_count >= 50,
                Anime.year.is_not(None), Anime.year <= 2005,
                Anime.reach.is_not(None), Anime.reach < 80.0,
                Anime.score.is_not(None), Anime.score >= 7.3,
            )

    q_clean = (q or "").strip()
    if q_clean:
        needle = normalized_text(q_clean)
        stmt = stmt.where(Anime.search_text.contains(needle, autoescape=True))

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

    if tier is not None and str(tier).strip() != "":
        try:
            tier_int = int(tier)
            if 0 <= tier_int <= 4:
                stmt = stmt.where(Anime.tier == tier_int)
        except (TypeError, ValueError):
            pass

    score_floor = min_score if min_score in ("6", "7", "7.5", "8", "8.5", "9") else ""
    vote_floor = min_votes if min_votes in ("20", "100", "500", "1000", "5000") else ""
    if score_floor:
        stmt = stmt.where(Anime.score >= float(score_floor))
    if vote_floor:
        stmt = stmt.where(Anime.rating_count >= int(vote_floor))
    if exclude_user is not None:
        stmt = stmt.where(~Anime.id.in_(
            select(WatchEntry.anime_id).where(WatchEntry.user_id == exclude_user)
        ))

    matches = stmt.with_only_columns(Anime.id)
    if pick:
        # Sample the full filtered set, without loading every Anime or its genres.
        return db.session.scalar(matches.order_by(func.random()).limit(1))

    total = db.session.scalar(select(func.count()).select_from(matches.subquery())) or 0
    pages = max(1, ceil(total / per_page))
    page = min(page, pages)

    sort_map = {
        "bgm_rank": (Anime.bgm_rank.asc().nulls_last(), Anime.bayes_score.desc().nulls_last(), Anime.reach.desc().nulls_last(), Anime.id.asc()),
        "reach": (Anime.reach.desc().nulls_last(), Anime.id.asc()),
        "obscure": (Anime.reach.asc().nulls_last(), Anime.bayes_score.desc().nulls_last(), Anime.id.asc()),
        "score": (Anime.bayes_score.desc().nulls_last(), Anime.score.desc().nulls_last(), Anime.rating_count.desc().nulls_last(), Anime.id.asc()),
        "score_asc": (Anime.score.asc().nulls_last(), Anime.rating_count.desc().nulls_last(), Anime.id.asc()),
        "polarization": (Anime.polarization.desc().nulls_last(), Anime.rating_count.desc().nulls_last(), Anime.id.asc()),
        "hardcore": (Anime.hardcore_score.desc().nulls_last(), Anime.bayes_score.desc().nulls_last(), Anime.id.asc()),
        "ratings": (Anime.rating_count.desc().nulls_last(), Anime.id.asc()),
        "collections": (Anime.collection_count.desc().nulls_last(), Anime.id.asc()),
        "newest": (Anime.date.desc().nulls_last(), Anime.id.asc()),
        "oldest": (Anime.date.asc().nulls_last(), Anime.id.asc()),
    }
    effective_sort = sort if sort in sort_map else (active_preset["default_sort"] if active_preset else "bgm_rank")
    order_cols = sort_map[effective_sort]
    items = db.session.scalars(
        stmt.order_by(*order_cols).offset((page - 1) * per_page).limit(per_page)
    ).all()

    return {
        "items": items,
        "total": total,
        "page": page,
        "pages": pages,
        "per_page": per_page,
        "sort": effective_sort,
        "preset": preset_clean if active_preset else "",
        "active_preset": active_preset,
        "min_score": score_floor,
        "min_votes": vote_floor,
        "unseen": exclude_user is not None,
    }


def get_anime_detail(anime_id, user_id=None, weights=DEFAULT_WEIGHTS, *, cohort=False):
    if not 0 < anime_id < 2**63:
        return None
    anime = db.session.get(Anime, anime_id)
    if anime is None:
        return None
    as_of = snapshot_as_of()
    cohort = cohort and anime.cohort_reach is not None
    breakdown = brahmin_breakdown(anime, as_of, weights, snapshot_prior(), cohort=cohort)
    entry = None
    if user_id is not None:
        entry = db.session.scalar(
            select(WatchEntry).where(WatchEntry.user_id == user_id, WatchEntry.anime_id == anime_id)
        )
    ratings_series = [
        int((anime.ratings or {}).get(str(score), 0)) for score in range(1, 11)
    ]
    favorites = anime.favorites or {}
    hist = RatingHistogram(tuple(ratings_series))
    completion_rate, drop_rate, wish_ratio = behavioral_rates(favorites)
    cohort_note = None
    if anime.cohort_reach is None:
        if not anime.platform:
            cohort_note = "作品载体暂不参与同类同年代分组，已回退至全库基准。"
        elif anime.year is None:
            cohort_note = "发行日期未知，暂不参与同类同年代分组，已回退至全库基准。"
        elif anime.reach is None:
            cohort_note = "尚无有效受众样本或尚未发行，暂不参与分层。"
        else:
            cohort_note = f"同类同年代分组有效样本为 {anime.cohort_n or 0} 条（低于阈值 {MIN_COHORT}），已回退至全库基准。"

    rater_insight = get_cached_rater_insight(anime_id)
    adjusted_brahmin = None
    if breakdown["score"] is not None and rater_insight and rater_insight["eligible"]:
        delta = rater_insight["brahmin_delta"]
        adjusted_brahmin = round(max(0.0, min(100.0, breakdown["score"] + delta)), 2)

    return {
        "anime": anime,
        "as_of": as_of,
        "cohort": cohort,
        "breakdown": breakdown,
        "rater_insight": rater_insight,
        "adjusted_brahmin": adjusted_brahmin,
        "entry": entry,
        "ratings_series": ratings_series,
        "favorites": favorites,
        "entropy": round(hist.shannon_entropy, 2) if hist.shannon_entropy is not None else None,
        "completion_pct": round(completion_rate * 100.0, 1) if completion_rate is not None else None,
        "drop_pct": round(drop_rate * 100.0, 1) if drop_rate is not None else None,
        "wish_ratio": round(wish_ratio, 2) if wish_ratio is not None else None,
        "cohort_note": cohort_note,
    }


def compare_animes(raw_ids, weights=DEFAULT_WEIGHTS):
    unique_ids = []
    for item in raw_ids:
        try:
            aid = int(item)
        except (TypeError, ValueError):
            continue
        if 0 < aid < 2**63 and aid not in unique_ids:
            unique_ids.append(aid)
        if len(unique_ids) >= 4:
            break

    if not unique_ids:
        return {"items": [], "as_of": snapshot_as_of(), "chart_payload": None}

    rows = db.session.scalars(select(Anime).where(Anime.id.in_(unique_ids))).all()
    by_id = {row.id: row for row in rows}
    ordered = [by_id[aid] for aid in unique_ids if aid in by_id]
    as_of = snapshot_as_of()

    prior = snapshot_prior()
    enriched = []
    for anime in ordered:
        bd = brahmin_breakdown(anime, as_of, weights, prior)
        counts = [int((anime.ratings or {}).get(str(i), 0)) for i in range(1, 11)]
        total_votes = sum(counts)
        pct_curve = [round(c / total_votes * 100.0, 2) if total_votes else 0.0 for c in counts]
        enriched.append({
            "anime": anime,
            "breakdown": bd,
            "tier_label": TIERS[anime.tier] if anime.tier is not None else "未分层",
            "tier_code": TIER_NAMES[anime.tier] if anime.tier is not None else "UNRANKED",
            "pct_curve": pct_curve,
        })

    chart_payload = {
        "names": [e["anime"].title for e in enriched],
        "scores": [e["anime"].score or 0 for e in enriched],
        "reaches": [round(e["anime"].reach, 2) if e["anime"].reach is not None else 0 for e in enriched],
        "brahmins": [e["breakdown"]["score"] or 0 for e in enriched],
        "collections": [e["anime"].collection_count or 0 for e in enriched],
        "ratings": [e["anime"].rating_count or 0 for e in enriched],
        "dispersions": [round(e["anime"].dispersion, 3) if e["anime"].dispersion is not None else 0 for e in enriched],
        "curves": [{"name": e["anime"].title, "data": e["pct_curve"]} for e in enriched],
    } if len(enriched) >= 2 else None

    return {"items": enriched, "as_of": as_of, "chart_payload": chart_payload}


def quick_search(q, limit=8):
    q_clean = (q or "").strip()
    if not q_clean:
        return []
    needle = normalized_text(q_clean)
    # Search text stores normalized original and translated titles on separate lines.
    exact = (literal("\n") + Anime.search_text + "\n").contains("\n" + needle + "\n", autoescape=True)
    ordering = (exact.desc(), Anime.reach.desc().nulls_last(), Anime.id.asc())
    hits = (
        select(Anime.id)
        .where(Anime.active.is_(True), Anime.search_text.contains(needle, autoescape=True))
        .order_by(*ordering)
        .limit(max(1, min(20, int(limit))))
    )
    rows = db.session.scalars(
        select(Anime).where(Anime.id.in_(hits)).order_by(*ordering)
    ).all()
    return [
        {
            "id": a.id,
            "title": a.title,
            "name": a.name,
            "year": a.year,
            "platform": PLATFORMS.get(a.platform, "其他"),
            "score": a.score,
            "reach": round(a.reach, 1) if a.reach is not None else None,
            "tier_label": TIERS[a.tier] if a.tier is not None else "未分层",
        }
        for a in rows
    ]
