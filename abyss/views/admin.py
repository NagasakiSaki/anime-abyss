from pathlib import Path

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .. import db
from ..models import ImportRun
from ..services.covers import clear_cover_cache, cover_cache_stats
from ..services.importer import ARCHIVE_NAME, ArchiveImportError, import_archive
from ..services.live_sync import LiveSyncError, check_latest_archive, sync_latest_archive

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/", methods=("GET", "POST"))
@login_required
def imports():
    if not current_user.is_admin:
        abort(403)
    folder = Path(current_app.config["ARCHIVE_DIRECTORY"]).resolve()
    archives = {
        path.name: path for path in folder.glob("*.zip")
        if path.is_file() and path.resolve().parent == folder and ARCHIVE_NAME.fullmatch(path.name)
    }
    latest_meta = None
    if request.method == "POST":
        action = request.form.get("action", "import_local")
        if action == "import_local":
            chosen = archives.get(request.form.get("archive", ""))
            if chosen is None:
                abort(400)
            db.session.remove()
            try:
                _, changed = import_archive(chosen)
                flash("快照已成功发布。" if changed else "该归档已发布。", "success")
            except ArchiveImportError as error:
                flash(str(error), "error")
            return redirect(url_for("admin.imports"))

        if action == "check_latest":
            try:
                latest_meta = check_latest_archive()
                if latest_meta["up_to_date"]:
                    flash(f"当前快照已是 Bangumi 最新官方版本（{latest_meta['name']}）。", "success")
                else:
                    flash(f"检测到更新的 Bangumi 官方归档：{latest_meta['name']}（约 {latest_meta['size_mb']} MB），可一键热更新。", "info")
            except LiveSyncError as error:
                flash(str(error), "error")

        elif action == "sync_latest":
            db.session.remove()
            try:
                info, _, changed = sync_latest_archive()
                flash(
                    f"已成功下载并热发布最新快照：{info['name']}。" if changed else f"当前已是最新版本（{info['name']}），无需重复导入。",
                    "success",
                )
            except LiveSyncError as error:
                flash(str(error), "error")
            return redirect(url_for("admin.imports"))

        elif action == "prune_expired_covers":
            removed = clear_cover_cache(expired_only=True)
            flash(f"已清理 {removed} 个过期封面缓存文件。", "success")
            return redirect(url_for("admin.imports"))

        elif action == "clear_all_covers":
            removed = clear_cover_cache(expired_only=False)
            flash(f"已清空全部 {removed} 个本地封面缓存，后续访问将自动按需拉取最新封面。", "info")
            return redirect(url_for("admin.imports"))

        else:
            abort(400)

    history = db.session.scalars(
        db.select(ImportRun).order_by(ImportRun.id.desc()).limit(25)
    ).all()
    cache_stats = cover_cache_stats()
    return render_template(
        "admin.html",
        archives=sorted(archives, reverse=True),
        history=history,
        cache_stats=cache_stats,
        latest_meta=latest_meta,
    )
