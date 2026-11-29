from sqlalchemy import func, select

from .. import db
from ..domain import STATUSES
from ..models import Anime, WatchEntry, now_utc


def upsert_entry(user_id, anime_id, status, score=None, notes=""):
    if status not in STATUSES:
        raise ValueError("观影状态无效。")

    anime = db.session.get(Anime, anime_id)
    if anime is None:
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
        entry = WatchEntry(
            user_id=user_id,
            anime_id=anime_id,
            status=status,
            score=parsed_score,
            notes=clean_notes,
            updated_at=now_utc(),
        )
        db.session.add(entry)
    else:
        entry.status = status
        entry.score = parsed_score
        entry.notes = clean_notes
        entry.updated_at = now_utc()

    db.session.commit()
    return entry, created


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


def list_user_entries(user_id, status=None, sort="updated"):
    stmt = select(WatchEntry).where(WatchEntry.user_id == user_id)
    if status and status in STATUSES:
        stmt = stmt.where(WatchEntry.status == status)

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
        "counts": counts,
        "total": sum(counts.values()),
        "active_status": status if status in STATUSES else "",
        "sort": sort,
    }
