from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..services.library import delete_entry, list_user_entries, upsert_entry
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
    data = list_user_entries(current_user.id, status=status or None, sort=sort)
    return render_template("library.html", **data)


@bp.post("/library/entries")
@login_required
def save_entry():
    anime_raw = request.form.get("anime_id", "").strip()
    status = request.form.get("status", "").strip()
    score = request.form.get("score", "").strip()
    notes = request.form.get("notes", "")
    if not anime_raw.isdecimal():
        flash("请先从下拉搜索结果中选择一部动画作品。", "error")
        return redirect(_safe_redirect("library.my_library"))
    try:
        anime_id = int(anime_raw)
        _, created = upsert_entry(current_user.id, anime_id, status, score or None, notes)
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


@bp.get("/profile/report")
@login_required
def profile_report():
    report = build_profile_report(current_user.id)
    recommendations = recommend_for_user(current_user.id, limit=12)
    return render_template("report.html", report=report, recommendations=recommendations)
