from urllib.parse import urlsplit

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..services.library import (
    add_wish, advance_episode, delete_entry, library_csv, list_user_entries, upsert_entry,
)
from ..services.profile import build_profile_report
from ..services.recommender import recommend_for_user

bp = Blueprint("library", __name__)


def _safe_redirect(default_endpoint):
    target = request.form.get("next", "")
    if target.startswith("/") and not target.startswith(("//", "/\\")) and "\\" not in target:
        parts = urlsplit(target)
        if not parts.netloc and not parts.scheme:
            return target
    return url_for(default_endpoint)


@bp.get("/library")
@login_required
def my_library():
    status = request.args.get("status", "").strip()
    sort = request.args.get("sort", "updated").strip()
    data = list_user_entries(current_user.id, status=status or None, sort=sort,
                             keyword=request.args.get("keyword", "").strip()[:120])
    return render_template("library.html", **data)


@bp.post("/library/entries")
@login_required
def save_entry():
    anime_raw = request.form.get("anime_id", "").strip()
    status = request.form.get("status", "").strip()
    score = request.form.get("score", "").strip()
    notes = request.form.get("notes", "")
    if not anime_raw.isdecimal() or len(anime_raw) > 19:
        flash("请先从下拉搜索结果中选择一部动画作品。", "error")
        return redirect(_safe_redirect("library.my_library"))
    try:
        anime_id = int(anime_raw)
        _, created = upsert_entry(
            current_user.id, anime_id, status, score or None, notes,
            watched=request.form.get("watched"), total=request.form.get("total"),
            create_only=request.form.get("create_only") == "1",
        )
        flash("已添加到个人观影列表。" if created else "观影记录已更新。", "success")
    except ValueError as err:
        flash(str(err), "error")
    return redirect(_safe_redirect("library.my_library"))


@bp.post("/library/entries/<int:anime_id>/delete")
@login_required
def remove_entry(anime_id):
    deleted = delete_entry(current_user.id, anime_id)
    flash("观影记录已删除。" if deleted else "未找到该条观影记录。", "success" if deleted else "info")
    return redirect(_safe_redirect("library.my_library"))


@bp.post("/library/entries/<int:anime_id>/wish")
@login_required
def wish(anime_id):
    try:
        created = add_wish(current_user.id, anime_id)
        flash("已加入想看。" if created else "作品已在片单中，已保留原记录。", "success" if created else "info")
    except ValueError as err:
        flash(str(err), "error")
    return redirect(_safe_redirect("library.my_library"))


@bp.post("/library/entries/<int:anime_id>/advance")
@login_required
def advance(anime_id):
    try:
        advance_episode(current_user.id, anime_id, request.form.get("previous", type=int))
        flash("已记录一集。", "success")
    except ValueError as err:
        flash(str(err), "error")
    return redirect(_safe_redirect("library.my_library"))


@bp.get("/library/export.csv")
@login_required
def export_csv():
    return Response(library_csv(current_user.id), content_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=anime-abyss.csv",
                             "Cache-Control": "private, no-store"})


@bp.get("/profile/report")
@login_required
def profile_report():
    report = build_profile_report(current_user.id)
    recommendations = recommend_for_user(current_user.id, limit=12)
    return render_template("report.html", report=report, recommendations=recommendations)
