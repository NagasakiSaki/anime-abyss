"""On-demand, resource-saving Bangumi public commenter seniority & polarity analyzer.

- Calls Bangumi's official read-only JSON endpoint `next.bgm.tv/p1/subjects/{id}/comments`
  at most 2 times per requested anime (recent 50 + mid-history 50 = up to 100 commenters)
  ONLY when a user explicitly requests analysis or triggers live refresh.
- Uses `user.joinedAt` (registration timestamp) and `rate` (1-10) returned directly in
  the comments JSON — zero HTML scraping, zero individual user-page crawling.
- Persists only a ~250-byte aggregated summary row in the sparse `AnimeRaterInsight` table
  with a 7-day TTL and 60-second manual-refresh cooldown.
"""
from datetime import UTC, datetime, timedelta
import json
import urllib.error
import urllib.request

from flask import current_app

from .. import db
from ..domain import analyze_bgm_rater_sample, rater_verdict
from ..models import Anime, AnimeRaterInsight, now_utc
from .covers import USER_AGENT

BGM_COMMENTS_API = "https://next.bgm.tv/p1/subjects/{anime_id}/comments?limit={limit}&offset={offset}"
INSIGHT_COOLDOWN_SECONDS = 60
INSIGHT_TTL_DAYS = 7


class RaterInsightError(ValueError):
    pass


def _fetch_comments_page(anime_id: int, limit: int = 50, offset: int = 0) -> tuple[int, list[dict]]:
    url = BGM_COMMENTS_API.format(anime_id=anime_id, limit=limit, offset=offset)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raise RaterInsightError(f"Bangumi 评论接口返回状态码 {err.code}。") from err
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as err:
        raise RaterInsightError("无法连接 Bangumi 评论接口，请稍后重试或检查网络。") from err

    if not isinstance(payload, dict):
        raise RaterInsightError("Bangumi 评论接口返回格式异常。")
    total = int(payload.get("total") or 0)
    raw_items = payload.get("data") if isinstance(payload.get("data"), list) else []
    normalized = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        user = item.get("user") if isinstance(item.get("user"), dict) else {}
        normalized.append({
            "uid": user.get("id"),
            "joinedAt": user.get("joinedAt"),
            "rate": item.get("rate"),
            "type": item.get("type"),
        })
    return total, normalized


def serialize_rater_insight(row: AnimeRaterInsight | None) -> dict | None:
    if row is None or not row.sample_size:
        return None
    label, tone, eligible = rater_verdict(
        row.sample_size, row.veteran_count, row.newbie_count, row.veteran_mean, row.newbie_mean
    )
    stale = (now_utc() - row.fetched_at) > timedelta(days=INSIGHT_TTL_DAYS) if row.fetched_at else True
    return {
        "sample_size": row.sample_size,
        "total_comments": row.total_comments,
        "raw_mean": row.raw_mean,
        "weighted_mean": row.weighted_mean,
        "veteran_shift": row.veteran_shift,
        "veteran_count": row.veteran_count,
        "veteran_mean": row.veteran_mean,
        "newbie_count": row.newbie_count,
        "newbie_mean": row.newbie_mean,
        "pos_count": row.pos_count,
        "pos_avg_years": row.pos_avg_years,
        "pos_veteran_pct": row.pos_veteran_pct,
        "neg_count": row.neg_count,
        "neg_avg_years": row.neg_avg_years,
        "neg_veteran_pct": row.neg_veteran_pct,
        "pos_neg_age_gap": row.pos_neg_age_gap,
        "verdict_label": label if not stale else "缓存已过期，请重新抽样",
        "eligible": eligible and not stale,
        "verdict_tone": tone if not stale else "neu",
        "brahmin_delta": row.brahmin_delta if eligible and not stale else 0.0,
        "fetched_at": row.fetched_at.strftime("%Y-%m-%d %H:%M") if row.fetched_at else None,
        "stale": stale,
    }


def get_cached_rater_insight(anime_id: int) -> dict | None:
    """O(1) sparse-table read of cached Bangumi public commenter seniority stats."""
    return serialize_rater_insight(db.session.get(AnimeRaterInsight, anime_id))


def refresh_rater_insight(anime_id: int, force: bool = False) -> dict:
    """Sample recent + mid-history Bangumi public commenters (<=2 JSON calls) and cache 7 days."""
    if not current_app.config.get("ENABLE_LIVE_REFRESH", True):
        raise RaterInsightError("当前处于离线模式，已禁用在线评论抽样。")

    anime = db.session.get(Anime, anime_id)
    if anime is None:
        raise RaterInsightError("作品不存在。")

    now = now_utc()
    existing = db.session.get(AnimeRaterInsight, anime_id)
    if (
        not force
        and existing is not None
        and existing.fetched_at
        and (now - existing.fetched_at) < timedelta(seconds=INSIGHT_COOLDOWN_SECONDS)
    ):
        remain = max(1, int(INSIGHT_COOLDOWN_SECONDS - (now - existing.fetched_at).total_seconds()))
        return {
            "updated": False,
            "throttled": True,
            "message": f"该作品刚刚完成公开评论抽样，请在 {remain} 秒后再试。",
            "insight": serialize_rater_insight(existing),
        }

    # Call 1: fetch recent 50 public commenters
    total, sample = _fetch_comments_page(anime_id, limit=50, offset=0)

    # Call 2 (only if > 80 total comments): fetch mid-history 50 commenters to reduce recency bias
    if total > 80:
        mid_offset = max(50, min(total - 50, total // 2))
        try:
            _, mid_sample = _fetch_comments_page(anime_id, limit=50, offset=mid_offset)
            sample.extend(mid_sample)
        except RaterInsightError:
            pass

    now_ts = datetime.now(UTC).timestamp()
    stats = analyze_bgm_rater_sample(sample, now_ts=now_ts)
    if stats is None:
        raise RaterInsightError("该作品暂无足够带评分的公开 Bangumi 评论样本可供资历分析。")

    if existing is None:
        existing = AnimeRaterInsight(anime_id=anime_id)
        db.session.add(existing)

    existing.sample_size = stats["sample_size"]
    existing.total_comments = total
    existing.raw_mean = stats["raw_mean"]
    existing.weighted_mean = stats["weighted_mean"]
    existing.veteran_shift = stats["veteran_shift"]
    existing.veteran_count = stats["veteran_count"]
    existing.veteran_mean = stats["veteran_mean"]
    existing.newbie_count = stats["newbie_count"]
    existing.newbie_mean = stats["newbie_mean"]
    existing.pos_count = stats["pos_count"]
    existing.pos_avg_years = stats["pos_avg_years"]
    existing.pos_veteran_pct = stats["pos_veteran_pct"]
    existing.neg_count = stats["neg_count"]
    existing.neg_avg_years = stats["neg_avg_years"]
    existing.neg_veteran_pct = stats["neg_veteran_pct"]
    existing.pos_neg_age_gap = stats["pos_neg_age_gap"]
    existing.verdict_label = stats["verdict_label"]
    existing.verdict_tone = stats["verdict_tone"]
    existing.brahmin_delta = stats["brahmin_delta"]
    existing.fetched_at = now
    db.session.commit()

    return {
        "updated": True,
        "throttled": False,
        "message": f"已抽样分析 {stats['sample_size']} 位有评分的公开评论用户（总评论 {total:,} 条），结果已本地缓存 7 天。",
        "insight": serialize_rater_insight(existing),
    }
