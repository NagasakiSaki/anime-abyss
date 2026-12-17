"""Real-time Bangumi official OpenAPI v0 subject sync & official Archive update checker.

1. Subject-level live refresh (`refresh_subject_live`):
   - Fetches `GET https://api.bgm.tv/v0/subjects/{anime_id}` on demand (with 60s cooldown)
   - Updates live score, rank, 1-10 ratings histogram, dispersion, 5-status collections,
     name_cn, summary, synced_at, and refreshes the local cover cache directly from
     the official `images.common` URL.
   - Keeps snapshot percentile (`reach` / `cohort_reach` / `tier`) stable so cross-anime
     rankings remain benchmark-consistent until the next full archive snapshot.

2. Snapshot-level live update (`check_latest_archive` & `sync_latest_archive`):
   - Queries Bangumi Archive's official `aux/latest.json` metadata.
   - Verifies SHA-256 and atomically hot-publishes newer weekly snapshots via `import_archive()`.
"""
from datetime import timedelta
import json
from math import isfinite
from pathlib import Path
import urllib.error
import urllib.request

from flask import current_app

from .. import db
from ..domain import (
    BAYES_PRIOR_M, DEFAULT_PRIOR_MEAN, RatingHistogram, bayesian_score,
    behavior_quality_score, behavioral_rates, hardcore_quality_score,
    normalized_text, parse_bgm_infobox, watched_commitment_ratio,
)
from ..models import Anime, latest_import, now_utc
from .catalog import snapshot_prior
from .covers import USER_AGENT, save_cover_from_url
from .importer import ARCHIVE_NAME, ArchiveImportError, import_archive

LATEST_ARCHIVE_META_URL = "https://raw.githubusercontent.com/bangumi/Archive/master/aux/latest.json"
SUBJECT_COOLDOWN_SECONDS = 60


class LiveSyncError(ValueError):
    pass


def parse_live_subject_payload(raw: dict, prior_mean=DEFAULT_PRIOR_MEAN) -> dict:
    """Validate and map official Bangumi OpenAPI v0 /v0/subjects/{id} JSON to Anime columns."""
    if not isinstance(raw, dict) or raw.get("type") != 2:
        raise LiveSyncError("Bangumi API 返回的数据不是有效动画条目。")

    rating_obj = raw.get("rating") if isinstance(raw.get("rating"), dict) else {}
    count_obj = rating_obj.get("count") if isinstance(rating_obj.get("count"), dict) else None
    ratings = None
    rating_count = None
    dispersion = None
    polarization = None
    if count_obj is not None:
        try:
            ratings = {str(i): max(0, int(count_obj.get(str(i), 0))) for i in range(1, 11)}
            hist = RatingHistogram(tuple(ratings.values()))
            rating_count = hist.total
            dispersion = hist.standard_deviation
            polarization = hist.polarization
        except (TypeError, ValueError):
            ratings = None

    raw_score = rating_obj.get("score")
    score = (
        float(raw_score)
        if rating_count and isinstance(raw_score, (int, float)) and 1 <= raw_score <= 10 and isfinite(raw_score)
        else None
    )
    bayes = bayesian_score(score, rating_count, prior_mean=prior_mean, prior_m=BAYES_PRIOR_M)
    raw_rank = rating_obj.get("rank")
    bgm_rank = int(raw_rank) if isinstance(raw_rank, int) and raw_rank > 0 else None

    coll_obj = raw.get("collection") if isinstance(raw.get("collection"), dict) else None
    favorites = None
    collection_count = None
    completion_rate = None
    drop_rate = None
    if coll_obj is not None:
        try:
            # Official API v0 uses `collect` for "看过" (done in Archive dump)
            favorites = {
                "wish": max(0, int(coll_obj.get("wish", 0))),
                "done": max(0, int(coll_obj.get("collect", coll_obj.get("done", 0)))),
                "doing": max(0, int(coll_obj.get("doing", 0))),
                "on_hold": max(0, int(coll_obj.get("on_hold", 0))),
                "dropped": max(0, int(coll_obj.get("dropped", 0))),
            }
            collection_count = sum(favorites.values())
            completion_rate, drop_rate, _ = behavioral_rates(favorites)
        except (TypeError, ValueError):
            favorites = None

    images = raw.get("images") if isinstance(raw.get("images"), dict) else {}
    cover_url = images.get("large") or images.get("medium") or images.get("common")
    infobox = parse_bgm_infobox(raw.get("infobox")) if raw.get("infobox") else None

    name = (raw.get("name") or "").strip()[:500]
    name_cn = (raw.get("name_cn") or "").strip()[:500]
    summary = (raw.get("summary") or "").strip()[:30_000]

    return {
        "name": name,
        "name_cn": name_cn,
        "summary": summary,
        "infobox": infobox,
        "score": score,
        "bayes_score": bayes,
        "bgm_rank": bgm_rank,
        "ratings": ratings,
        "rating_count": rating_count,
        "dispersion": dispersion,
        "polarization": polarization,
        "favorites": favorites,
        "collection_count": collection_count,
        "completion_rate": completion_rate,
        "drop_rate": drop_rate,
        "cover_url": cover_url,
    }


def refresh_subject_live(anime_id: int, force: bool = False) -> dict:
    """Sync a single anime's live stats & cover from Bangumi OpenAPI v0."""
    if not current_app.config.get("ENABLE_LIVE_REFRESH", True):
        raise LiveSyncError("当前处于离线模式，已禁用在线实时同步。")

    anime = db.session.get(Anime, anime_id)
    if anime is None:
        raise LiveSyncError("作品不存在。")

    now = now_utc()
    if not force and anime.synced_at and (now - anime.synced_at) < timedelta(seconds=SUBJECT_COOLDOWN_SECONDS):
        remain = int(SUBJECT_COOLDOWN_SECONDS - (now - anime.synced_at).total_seconds())
        return {
            "updated": False,
            "throttled": True,
            "message": f"该作品刚刚同步过，请在 {max(1, remain)} 秒后再试。",
            "synced_at": anime.synced_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
            "score": anime.score,
            "bgm_rank": anime.bgm_rank,
            "rating_count": anime.rating_count,
            "collection_count": anime.collection_count,
            "dispersion": round(anime.dispersion, 3) if anime.dispersion is not None else None,
        }

    url = f"https://api.bgm.tv/v0/subjects/{anime_id}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raise LiveSyncError(f"Bangumi 官方接口返回状态码 {err.code}。") from err
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as err:
        raise LiveSyncError("无法连接 Bangumi 官方接口，请稍后重试或检查网络。") from err

    parsed = parse_live_subject_payload(raw, snapshot_prior())
    if parsed["name"]:
        anime.name = parsed["name"]
    anime.name_cn = parsed["name_cn"]
    anime.search_text = normalized_text(anime.name + "\n" + anime.name_cn)
    if parsed["summary"]:
        anime.summary = parsed["summary"]
    if parsed.get("infobox"):
        anime.infobox = parsed["infobox"]
    anime.score = parsed["score"]
    anime.bayes_score = parsed["bayes_score"]
    anime.bgm_rank = parsed["bgm_rank"]
    if parsed["ratings"] is not None:
        anime.ratings = parsed["ratings"]
        anime.rating_count = parsed["rating_count"]
        anime.dispersion = parsed["dispersion"]
        anime.polarization = parsed["polarization"]
    if parsed["favorites"] is not None:
        anime.favorites = parsed["favorites"]
        anime.collection_count = parsed["collection_count"]
        anime.completion_rate = parsed["completion_rate"]
        anime.drop_rate = parsed["drop_rate"]
        anime.watched_ratio = watched_commitment_ratio(parsed["favorites"])
        beh = behavior_quality_score(parsed["favorites"], anime.rating_count)
        anime.hardcore_score = hardcore_quality_score(beh, anime.craft_score, anime.independence_score)
    anime.synced_at = now
    db.session.commit()

    # Refresh bounded local cover cache using the exact URL returned by the API
    cover_refreshed = False
    if parsed["cover_url"] and current_app.config.get("ENABLE_REMOTE_COVERS", True):
        cache_dir = Path(current_app.config["COVER_CACHE_DIR"])
        cache_dir.mkdir(parents=True, exist_ok=True)
        path, _ = save_cover_from_url(
            cache_dir,
            anime_id,
            parsed["cover_url"],
            timeout=6,
            max_files=int(current_app.config.get("COVER_CACHE_MAX_FILES", 1500)),
            max_mb=int(current_app.config.get("COVER_CACHE_MAX_MB", 64)),
        )
        cover_refreshed = path is not None

    return {
        "updated": True,
        "throttled": False,
        "message": "已从 Bangumi 官方接口同步最新评分、收藏数据与封面。",
        "synced_at": anime.synced_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "score": anime.score,
        "bgm_rank": anime.bgm_rank,
        "rating_count": anime.rating_count,
        "collection_count": anime.collection_count,
        "dispersion": round(anime.dispersion, 3) if anime.dispersion is not None else None,
        "cover_refreshed": cover_refreshed,
    }


def parse_latest_archive_meta(meta: dict) -> dict:
    name = (meta.get("name") or "").strip()
    download_url = (meta.get("browser_download_url") or "").strip()
    digest_raw = (meta.get("digest") or "").strip()
    sha256 = digest_raw.split(":", 1)[1].lower() if digest_raw.lower().startswith("sha256:") else ""
    size = int(meta.get("size") or 0)
    if not ARCHIVE_NAME.fullmatch(name) or not download_url.startswith("https://github.com/bangumi/Archive/"):
        raise LiveSyncError("官方归档元数据格式异常或来源不受信任。")

    current = latest_import()
    up_to_date = bool(current and sha256 and current.sha256 == sha256)
    return {
        "name": name,
        "download_url": download_url,
        "sha256": sha256,
        "size_mb": round(size / (1024 * 1024), 1) if size else None,
        "updated_at": meta.get("updated_at") or meta.get("created_at") or "",
        "up_to_date": up_to_date,
        "current_filename": current.filename if current else None,
        "current_date": str(current.snapshot_date) if current else None,
    }


def check_latest_archive() -> dict:
    """Check Bangumi's official Archive latest.json without downloading the 460MB archive."""
    if not current_app.config.get("ENABLE_LIVE_REFRESH", True):
        raise LiveSyncError("当前处于离线模式，无法在线检查最新官方归档。")
    req = urllib.request.Request(LATEST_ARCHIVE_META_URL, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as err:
        raise LiveSyncError("无法连接 GitHub 获取 Bangumi 最新归档信息，请检查网络。") from err
    return parse_latest_archive_meta(meta)


def sync_latest_archive() -> tuple[dict, int | None, bool]:
    """Download newer official Bangumi weekly archive (if available), verify SHA-256, and hot-publish."""
    info = check_latest_archive()
    if info["up_to_date"]:
        return info, None, False

    incoming = Path(current_app.config["ARCHIVE_DIRECTORY"]).resolve()
    incoming.mkdir(parents=True, exist_ok=True)
    target = incoming / info["name"]
    part = incoming / f"{info['name']}.part"

    if not target.is_file():
        req = urllib.request.Request(info["download_url"], headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp, part.open("wb") as out:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            part.replace(target)
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            part.unlink(missing_ok=True)
            raise LiveSyncError("下载最新官方归档失败，旧快照不受影响。") from err

    try:
        run_id, changed = import_archive(target, expected_hash=info["sha256"] or None)
    except ArchiveImportError as err:
        raise LiveSyncError(str(err)) from err
    return info, run_id, changed
