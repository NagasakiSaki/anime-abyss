import csv
from io import StringIO

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.dialects.sqlite import insert

from .. import db
from ..domain import STATUSES, WatchProgress, normalized_text
from ..models import Anime, WatchEntry, now_utc


def upsert_entry(user_id, anime_id, status, score=None, notes="", *,
                 watched=None, total=None, create_only=False):
    if status not in STATUSES:
        raise ValueError("观影状态无效。")

    if not 0 < anime_id < 2**63 or db.session.get(Anime, anime_id) is None:
        raise ValueError("目标动画作品不存在。")

    parsed_score = None
    if score is not None and str(score).strip() != "":
        try:
            parsed_score = int(score)
        except (TypeError, ValueError) as exc:
            raise ValueError("个人评分须为 1–10 的整数。") from exc
        if not 1 <= parsed_score <= 10:
            raise ValueError("个人评分须为 1–10 的整数。")

    clean_notes = (notes or "").strip()
    if len(clean_notes) > 1000:
        raise ValueError("个人备注不能超过 1000 字。")

    entry = db.session.scalar(
        select(WatchEntry).where(
            WatchEntry.user_id == user_id,
            WatchEntry.anime_id == anime_id,
        )
    )
    created = entry is None
    if created:
        entry = WatchEntry(user_id=user_id, anime_id=anime_id)
    elif create_only:
        raise ValueError("这部作品已在片单中，请直接编辑原记录。")

    progress = WatchProgress.parse(
        entry.episodes_watched if watched is None else watched,
        entry.episode_total if total is None else total,
    )
    entry.episodes_watched = progress.watched
    entry.episode_total = progress.total
    entry.status = progress.status_after_save(status)
    entry.score = parsed_score
    entry.notes = clean_notes
    entry.updated_at = now_utc()
    db.session.add(entry)
    db.session.commit()
    return entry, created


def add_wish(user_id, anime_id):
    """Saving a card never replaces an existing score, status or note."""
    if not 0 < anime_id < 2**63 or not db.session.scalar(
        select(Anime.id).where(Anime.id == anime_id, Anime.active.is_(True))
    ):
        raise ValueError("该作品当前不可添加。")
    result = db.session.execute(
        insert(WatchEntry).values(user_id=user_id, anime_id=anime_id, status="wish")
        .on_conflict_do_nothing(index_elements=["user_id", "anime_id"])
    )
    db.session.commit()
    return result.rowcount == 1


def advance_episode(user_id, anime_id, previous):
    """Compare-and-set protects progress from double clicks and stale tabs."""
    if previous is None or not 0 <= previous < 99999 or not 0 < anime_id < 2**63:
        raise ValueError("进度无效，请手动编辑集数。")
    next_count = previous + 1
    result = db.session.execute(
        update(WatchEntry)
        .where(
            WatchEntry.user_id == user_id, WatchEntry.anime_id == anime_id,
            WatchEntry.status.in_(("doing", "wish")),
            WatchEntry.episodes_watched == previous,
            or_(WatchEntry.episode_total.is_(None), WatchEntry.episode_total >= next_count),
        )
        .values(
            episodes_watched=next_count, updated_at=now_utc(),
            status=case((WatchEntry.episode_total == next_count, "done"), else_="doing"),
        )
        .execution_options(synchronize_session=False)
    )
    db.session.commit()
    if not result.rowcount:
        raise ValueError("记录已变化或无法继续追番，请刷新后查看。")


def entry_progress(user_id, anime_id):
    return db.session.execute(
        select(WatchEntry.status, WatchEntry.episodes_watched, WatchEntry.episode_total)
        .where(WatchEntry.user_id == user_id, WatchEntry.anime_id == anime_id)
    ).one_or_none()


def entry_statuses(user_id, items):
    if not user_id or not items:
        return {}
    return dict(db.session.execute(
        select(WatchEntry.anime_id, WatchEntry.status).where(
            WatchEntry.user_id == user_id, WatchEntry.anime_id.in_([a.id for a in items])
        )
    ).all())


def continue_watching(user_id):
    return db.session.scalars(
        select(WatchEntry).where(WatchEntry.user_id == user_id, WatchEntry.status == "doing")
        .order_by(WatchEntry.updated_at.desc(), WatchEntry.id.desc()).limit(3)
    ).all()


def library_csv(user_id):
    def safe_cell(value):
        if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
            return "'" + value
        return value

    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["Bangumi ID", "作品", "状态", "已看集数", "总集数", "个人评分", "备注", "更新时间 (UTC)"])
    rows = db.session.execute(
        select(WatchEntry.anime_id, Anime.name_cn, Anime.name, WatchEntry.status,
               WatchEntry.episodes_watched, WatchEntry.episode_total, WatchEntry.score,
               WatchEntry.notes, WatchEntry.updated_at)
        .join(Anime).where(WatchEntry.user_id == user_id).order_by(WatchEntry.id)
    )
    for aid, cn, name, status, seen, total, score, notes, timestamp in rows:
        writer.writerow([aid, safe_cell(cn or name), STATUSES[status], seen, total, score,
                         safe_cell(notes), timestamp.isoformat(timespec="seconds")])
    return stream.getvalue().encode("utf-8-sig")


def delete_entry(user_id, anime_id):
    entry = db.session.scalar(
        select(WatchEntry).where(
            WatchEntry.user_id == user_id,
            WatchEntry.anime_id == anime_id,
        )
    )
    if entry is None:
        return False
    db.session.delete(entry)
    db.session.commit()
    return True


def list_user_entries(user_id, status=None, sort="updated", keyword=""):
    stmt = select(WatchEntry).where(WatchEntry.user_id == user_id)
    if status and status in STATUSES:
        stmt = stmt.where(WatchEntry.status == status)

    if keyword:
        stmt = stmt.where(or_(
            WatchEntry.notes.contains(keyword, autoescape=True),
            WatchEntry.anime.has(Anime.search_text.contains(normalized_text(keyword), autoescape=True)),
        ))
    if sort == "score":
        stmt = stmt.order_by(WatchEntry.score.desc().nulls_last(), WatchEntry.updated_at.desc())
    elif sort == "anime_score":
        stmt = stmt.join(Anime).order_by(Anime.score.desc().nulls_last(), WatchEntry.updated_at.desc())
    else:
        stmt = stmt.order_by(WatchEntry.updated_at.desc(), WatchEntry.id.desc())

    entries = db.session.scalars(stmt).all()

    count_rows = db.session.execute(
        select(WatchEntry.status, func.count(WatchEntry.id))
        .where(WatchEntry.user_id == user_id)
        .group_by(WatchEntry.status)
    ).all()
    counts = {key: 0 for key in STATUSES}
    for st, cnt in count_rows:
        if st in counts:
            counts[st] = int(cnt)

    return {
        "entries": entries,
        "keyword": keyword,
        "counts": counts,
        "total": sum(counts.values()),
        "active_status": status if status in STATUSES else "",
        "sort": sort,
    }
