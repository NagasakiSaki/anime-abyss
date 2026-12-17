from pathlib import Path

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from ..domain import DEFAULT_WEIGHTS, PLATFORMS, TIER_NAMES, TIERS, parse_weights
from ..services.analytics import analytics_charts, home_dashboard, iceberg_view_data, reach_ranking
from ..services.catalog import compare_animes, get_anime_detail, quick_search, search_anime
from ..services.covers import get_cover_asset
from ..services.library import continue_watching, entry_statuses
from ..services.live_sync import LiveSyncError, refresh_subject_live
from ..services.rater_insight import RaterInsightError, refresh_rater_insight

bp = Blueprint("catalog", __name__)


WEIGHT_KEYS = ("w_obscurity", "w_score", "w_age", "w_dispersion", "w_hardcore")


def _weight_params(weights):
    return dict(zip(WEIGHT_KEYS, map(int, weights))) if weights != DEFAULT_WEIGHTS else {}


def _detail_return(anime_id):
    weights, _ = _extract_weights_from_args()
    mode = "cohort" if request.args.get("mode") == "cohort" else None
    return redirect(url_for("catalog.detail", anime_id=anime_id, mode=mode, **_weight_params(weights)))


def _extract_weights_from_args():
    keys = WEIGHT_KEYS
    if not any(k in request.args for k in keys):
        return DEFAULT_WEIGHTS, None
    try:
        weights = parse_weights([request.args.get(k, d) for k, d in zip(keys, DEFAULT_WEIGHTS, strict=True)])
        return weights, None
    except ValueError as err:
        return DEFAULT_WEIGHTS, str(err)


@bp.get("/")
def home():
    data = home_dashboard()
    user_id = current_user.id if current_user.is_authenticated else None
    return render_template(
        "home.html", **data,
        watching=continue_watching(user_id) if user_id else [],
        recorded=entry_statuses(user_id, data["popular"] + data["hidden_gems"]),
    )


@bp.get("/discover")
def discover():
    q = request.args.get("q", "").strip()
    platform = request.args.get("platform", "").strip()
    decade = request.args.get("decade", "").strip()
    genre = request.args.get("genre", "").strip()
    region = request.args.get("region", "").strip()
    source_type = request.args.get("source", "").strip()
    tier = request.args.get("tier", "").strip()
    preset = request.args.get("preset", "").strip()
    sort = request.args.get("sort", "").strip()
    page = request.args.get("page", "1").strip()

    user_id = current_user.id if current_user.is_authenticated else None
    filters = dict(
        q=q, platform=platform, decade=decade, genre=genre, region=region,
        source_type=source_type, tier=tier, preset=preset, sort=sort, page=page,
        min_score=request.args.get("min_score", ""), min_votes=request.args.get("min_votes", ""),
        exclude_user=user_id if request.args.get("unseen") == "1" else None,
    )
    if request.args.get("pick") == "1":
        selected = search_anime(**filters, pick=True)
        if selected:
            return redirect(url_for("catalog.detail", anime_id=selected))
        flash("没有符合条件的作品，试试放宽筛选。", "info")
    result = search_anime(**filters)
    return render_template(
        "discover.html",
        recorded=entry_statuses(user_id, result["items"]),
        q=q,
        platform=platform,
        decade=decade,
        genre=genre,
        region=region,
        source_type=source_type,
        tier=tier,
        **result,
    )


@bp.get("/anime/<int:anime_id>")
def detail(anime_id):
    weights, weight_error = _extract_weights_from_args()
    user_id = current_user.id if current_user.is_authenticated else None
    data = get_anime_detail(anime_id, user_id=user_id, weights=weights, cohort=request.args.get("mode") == "cohort")
    if data is None:
        abort(404)
    return render_template("detail.html", weight_params=_weight_params(weights), weights=weights, weight_error=weight_error, **data)


@bp.get("/analytics")
def analytics():
    mode = request.args.get("mode", "global").strip()
    order = request.args.get("order", "bgm_rank").strip()
    platform = request.args.get("platform", "").strip()
    decade = request.args.get("decade", "").strip()
    genre = request.args.get("genre", "").strip()
    region = request.args.get("region", "").strip()
    source_type = request.args.get("source", "").strip()
    weights, weight_error = _extract_weights_from_args()

    ranking = reach_ranking(
        mode=mode, order=order, platform=platform, decade=decade, genre=genre,
        region=region, source_type=source_type, weights=weights, limit=30,
    )
    charts = analytics_charts(
        platform=platform, decade=decade, genre=genre, region=region, source_type=source_type,
    )
    return render_template(
        "analytics.html",
        ranking=ranking,
        weight_params=_weight_params(weights),
        charts=charts,
        platform=platform,
        decade=decade,
        genre=genre,
        region=region,
        source_type=source_type,
        weights=weights,
        weight_error=weight_error,
    )


@bp.get("/iceberg")
def iceberg():
    tier = request.args.get("tier", "0").strip()
    platform = request.args.get("platform", "").strip()
    genre = request.args.get("genre", "").strip()
    region = request.args.get("region", "").strip()
    source_type = request.args.get("source", "").strip()
    sort = request.args.get("sort", "bgm_rank").strip()
    page = request.args.get("page", "1").strip()

    data = iceberg_view_data(
        tier=tier, platform=platform, genre=genre,
        region=region, source_type=source_type, sort=sort, page=page,
    )
    return render_template(
        "iceberg.html",
        platform=platform,
        genre=genre,
        region=region,
        source_type=source_type,
        **data,
    )


@bp.get("/compare")
def compare():
    raw = request.args.get("ids", "")
    ids = [part.strip() for part in raw.split(",") if part.strip()] if raw else request.args.getlist("id")
    weights, weight_error = _extract_weights_from_args()
    data = compare_animes(ids, weights=weights)
    return render_template("compare.html", weights=weights, weight_error=weight_error, **data)


@bp.get("/api/iceberg")
def api_iceberg():
    tier = request.args.get("tier", "0").strip()
    platform = request.args.get("platform", "").strip()
    genre = request.args.get("genre", "").strip()
    region = request.args.get("region", "").strip()
    source_type = request.args.get("source", "").strip()
    sort = request.args.get("sort", "bgm_rank").strip()
    page = request.args.get("page", "1").strip()

    data = iceberg_view_data(
        tier=tier, platform=platform, genre=genre,
        region=region, source_type=source_type, sort=sort, page=page,
    )
    return jsonify({
        "layers": data["layers"],
        "selected_tier": data["selected_tier"],
        "selected_layer": data["selected_layer"],
        "total": data["total"],
        "total_all": data["total_all"],
        "page": data["page"],
        "pages": data["pages"],
        "sort": data["sort"],
        "items": [
            {
                "id": a.id,
                "title": a.title,
                "name": a.name,
                "year": a.year,
                "platform": PLATFORMS.get(a.platform, "其他"),
                "region": a.region,
                "source_type": a.source_type,
                "bgm_rank": a.bgm_rank,
                "score": a.score,
                "reach": round(a.reach, 2) if a.reach is not None else None,
                "rating_count": a.rating_count,
                "collection_count": a.collection_count,
                "tier": a.tier,
                "tier_label": TIERS[a.tier] if a.tier is not None else "未分层",
                "tier_code": TIER_NAMES[a.tier] if a.tier is not None else "UNRANKED",
                "genres": a.genre_labels[:4],
            }
            for a in data["items"]
        ],
    })


@bp.get("/api/analytics/charts")
def api_analytics_charts():
    platform = request.args.get("platform", "").strip()
    decade = request.args.get("decade", "").strip()
    genre = request.args.get("genre", "").strip()
    region = request.args.get("region", "").strip()
    source_type = request.args.get("source", "").strip()
    return jsonify(
        analytics_charts(
            platform=platform, decade=decade, genre=genre, region=region, source_type=source_type,
        )
    )


@bp.get("/api/anime/search")
def api_anime_search():
    q = request.args.get("q", "").strip()
    return jsonify({"items": quick_search(q)})


@bp.get("/cover/<int:anime_id>")
def cover_image(anime_id):
    path, mime = get_cover_asset(anime_id)
    if path is not None and mime is not None:
        return send_file(path, mimetype=mime, max_age=86400)
    placeholder = Path(current_app.static_folder) / "img" / "cover-placeholder.svg"
    resp = send_file(placeholder, mimetype="image/svg+xml", max_age=0)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.post("/anime/<int:anime_id>/refresh")
def refresh_anime(anime_id):
    wants_json = request.accept_mimetypes.best == "application/json"
    try:
        result = refresh_subject_live(anime_id)
    except LiveSyncError as err:
        if wants_json:
            return jsonify({"ok": False, "error": str(err)}), 400
        flash(str(err), "error")
        return _detail_return(anime_id)

    if wants_json:
        return jsonify({"ok": True, **result})
    flash(result["message"], "info" if result.get("throttled") else "success")
    return _detail_return(anime_id)


@bp.post("/anime/<int:anime_id>/rater-insight")
def analyze_raters(anime_id):
    wants_json = request.accept_mimetypes.best == "application/json"
    try:
        result = refresh_rater_insight(anime_id)
    except RaterInsightError as err:
        if wants_json:
            return jsonify({"ok": False, "error": str(err)}), 400
        flash(str(err), "error")
        return _detail_return(anime_id)

    if wants_json:
        return jsonify({"ok": True, **result})
    flash(result["message"], "info" if result.get("throttled") else "success")
    return _detail_return(anime_id)
