"""Resource-bounded LRU + TTL official Bangumi cover cache.

Goals:
- Save disk & bandwidth: only fetch covers on demand (`loading="lazy"`), prefer
  Bangumi's lightweight static CDN `/pic/cover/c/` (~15 KB/image), and enforce
  strict `COVER_CACHE_MAX_FILES` & `COVER_CACHE_MAX_MB` LRU eviction caps.
- Stay fresh automatically: cached covers expire after `COVER_CACHE_TTL_DAYS`
  (default 14 days) using stale-while-revalidate background refresh; `.none`
  negative-cache markers expire after 24 hours so newly added covers appear.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import threading
import time
import urllib.error
import urllib.request

from flask import current_app

from .. import db
from ..models import Anime

USER_AGENT = "AnimeAbyss/1.0 (https://github.com/bangumi/Archive; OOAD Course Project)"
CONTENT_TYPE_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
EXT_MIME = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
MAX_COVER_BYTES = 4 * 1024 * 1024
NEGATIVE_TTL_SECONDS = 24 * 3600
_FETCH_SEMAPHORE = threading.BoundedSemaphore(6)
_INFLIGHT_LOCKS: dict[int, threading.Lock] = {}
_DICT_LOCK = threading.Lock()
_PRUNE_LOCK = threading.Lock()
_REVALIDATE_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="cover-swr")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        return None


_NO_REDIR_OPENER = urllib.request.build_opener(_NoRedirect)


def _lock_for(anime_id: int) -> threading.Lock:
    with _DICT_LOCK:
        lock = _INFLIGHT_LOCKS.get(anime_id)
        if lock is None:
            lock = threading.Lock()
            _INFLIGHT_LOCKS[anime_id] = lock
        return lock


def _is_expired(path: Path, ttl_seconds: float) -> bool:
    try:
        return (time.time() - path.stat().st_mtime) > ttl_seconds
    except OSError:
        return True


def _touch_lru(path: Path):
    try:
        now = time.time()
        os.utime(path, (now, now))
    except OSError:
        pass


def prune_cover_cache(cache_dir: Path, max_files: int = 1500, max_mb: int = 64):
    """Enforce bounded disk footprint via LRU (oldest mtime evicted first down to 85% cap)."""
    if not cache_dir.is_dir():
        return 0
    if not _PRUNE_LOCK.acquire(blocking=False):
        return 0
    try:
        entries = []
        total_bytes = 0
        for p in cache_dir.iterdir():
            if p.is_file() and p.suffix in (*EXT_MIME.keys(), ".none"):
                try:
                    st = p.stat()
                    entries.append((st.st_mtime, st.st_size, p))
                    total_bytes += st.st_size
                except OSError:
                    continue
        max_bytes = max(1, int(max_mb)) * 1024 * 1024
        max_files = max(1, int(max_files))
        if len(entries) <= max_files and total_bytes <= max_bytes:
            return 0

        entries.sort(key=lambda item: item[0])  # oldest first
        target_files = max(1, int(max_files * 0.85))
        target_bytes = max(1, int(max_bytes * 0.85))
        removed = 0
        count = len(entries)
        for _, size, path in entries:
            if count <= target_files and total_bytes <= target_bytes:
                break
            try:
                path.unlink(missing_ok=True)
                count -= 1
                total_bytes -= size
                removed += 1
            except OSError:
                continue
        return removed
    finally:
        _PRUNE_LOCK.release()


def cover_cache_stats(cache_dir: Path | None = None, max_files: int | None = None, max_mb: int | None = None, ttl_days: int | None = None):
    cache_dir = Path(cache_dir or current_app.config["COVER_CACHE_DIR"])
    max_files = max_files if max_files is not None else int(current_app.config.get("COVER_CACHE_MAX_FILES", 1500))
    max_mb = max_mb if max_mb is not None else int(current_app.config.get("COVER_CACHE_MAX_MB", 64))
    ttl_days = ttl_days if ttl_days is not None else int(current_app.config.get("COVER_CACHE_TTL_DAYS", 14))

    image_count = 0
    none_count = 0
    expired_count = 0
    total_bytes = 0
    ttl_sec = ttl_days * 86400
    if cache_dir.is_dir():
        for p in cache_dir.iterdir():
            if not p.is_file():
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            if p.suffix in EXT_MIME:
                image_count += 1
                total_bytes += st.st_size
                if (time.time() - st.st_mtime) > ttl_sec:
                    expired_count += 1
            elif p.suffix == ".none":
                none_count += 1
                if (time.time() - st.st_mtime) > NEGATIVE_TTL_SECONDS:
                    expired_count += 1

    return {
        "image_count": image_count,
        "none_count": none_count,
        "expired_count": expired_count,
        "size_mb": round(total_bytes / (1024 * 1024), 2),
        "max_files": max_files,
        "max_mb": max_mb,
        "ttl_days": ttl_days,
    }


def clear_cover_cache(cache_dir: Path | None = None, expired_only: bool = False, ttl_days: int | None = None):
    cache_dir = Path(cache_dir or current_app.config["COVER_CACHE_DIR"])
    ttl_days = ttl_days if ttl_days is not None else int(current_app.config.get("COVER_CACHE_TTL_DAYS", 14))
    ttl_sec = ttl_days * 86400
    removed = 0
    if not cache_dir.is_dir():
        return 0
    for p in list(cache_dir.iterdir()):
        if not p.is_file() or p.suffix not in (*EXT_MIME.keys(), ".none", ".tmp"):
            continue
        if expired_only:
            limit = NEGATIVE_TTL_SECONDS if p.suffix == ".none" else ttl_sec
            if not _is_expired(p, limit):
                continue
        try:
            p.unlink(missing_ok=True)
            removed += 1
        except OSError:
            continue
    return removed


def find_cached_cover(cache_dir: Path, anime_id: int, ttl_days: int = 14):
    """Return (Path|None, mime|'missing'|None, stale_bool)."""
    ttl_sec = ttl_days * 86400
    for ext, mime in EXT_MIME.items():
        candidate = cache_dir / f"{anime_id}{ext}"
        if candidate.is_file():
            return candidate, mime, _is_expired(candidate, ttl_sec)
    neg = cache_dir / f"{anime_id}.none"
    if neg.is_file():
        if _is_expired(neg, NEGATIVE_TTL_SECONDS):
            try:
                neg.unlink(missing_ok=True)
            except OSError:
                pass
            return None, None, False
        return None, "missing", False
    return None, None, False


def save_cover_from_url(cache_dir: Path, anime_id: int, img_url: str, timeout: int = 8, max_files: int = 1500, max_mb: int = 192):
    """Download a crisp HD Bangumi CDN cover URL directly into the bounded LRU cache."""
    if not img_url or "no_icon_subject" in img_url:
        (cache_dir / f"{anime_id}.none").write_text("no_icon", encoding="ascii")
        return None, None

    # Prefer direct high-resolution static CDN `/pic/cover/l/` (sharp & avoids dynamic resizer stalls)
    candidates = []
    if "/r/400/pic/cover/l/" in img_url:
        candidates.append(img_url.replace("/r/400/pic/cover/l/", "/pic/cover/l/"))
        candidates.append(img_url.replace("/r/400/pic/cover/l/", "/r/800/pic/cover/l/"))
    elif "/r/200/pic/cover/l/" in img_url:
        candidates.append(img_url.replace("/r/200/pic/cover/l/", "/pic/cover/l/"))
    elif "/pic/cover/c/" in img_url:
        candidates.append(img_url.replace("/pic/cover/c/", "/pic/cover/l/"))
    candidates.append(img_url)
    candidates = list(dict.fromkeys(candidates))

    headers = {"User-Agent": USER_AGENT}
    for url in candidates:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as resp:
                ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                ext = CONTENT_TYPE_EXT.get(ctype)
                if not ext:
                    continue
                data = resp.read(MAX_COVER_BYTES + 1)
                if not data or len(data) > MAX_COVER_BYTES:
                    continue
                # Clean old extensions & negative marker if any
                for old_ext in (*EXT_MIME.keys(), ".none"):
                    if old_ext != ext:
                        (cache_dir / f"{anime_id}{old_ext}").unlink(missing_ok=True)
                tmp = cache_dir / f"{anime_id}.{threading.get_ident()}.tmp"
                target = cache_dir / f"{anime_id}{ext}"
                tmp.write_bytes(data)
                tmp.replace(target)
                prune_cover_cache(cache_dir, max_files=max_files, max_mb=max_mb)
                return target, EXT_MIME[ext]
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
    return None, None


def _download_one(cache_dir: Path, anime_id: int, retries: int = 2, timeout: int = 8, max_files: int = 1500, max_mb: int = 192):
    api_url = f"https://api.bgm.tv/v0/subjects/{anime_id}/image?type=large"
    headers = {"User-Agent": USER_AGENT}

    for attempt in range(retries + 1):
        try:
            with _FETCH_SEMAPHORE:
                location = None
                try:
                    _NO_REDIR_OPENER.open(urllib.request.Request(api_url, headers=headers), timeout=timeout)
                except urllib.error.HTTPError as err:
                    if err.code in (301, 302, 303, 307, 308):
                        location = err.headers.get("Location")
                    elif err.code == 404:
                        (cache_dir / f"{anime_id}.none").write_text("404", encoding="ascii")
                        return None, None
                    else:
                        raise
                if not location:
                    continue
                path, mime = save_cover_from_url(cache_dir, anime_id, location, timeout=timeout, max_files=max_files, max_mb=max_mb)
                if path is not None or "no_icon_subject" in location:
                    return path, mime
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt < retries:
                time.sleep(0.25 * (attempt + 1))
    return None, None


def _revalidate_async(cache_dir: Path, anime_id: int, max_files: int, max_mb: int):
    lock = _lock_for(anime_id)
    if not lock.acquire(blocking=False):
        return
    try:
        _download_one(cache_dir, anime_id, retries=1, timeout=6, max_files=max_files, max_mb=max_mb)
    finally:
        lock.release()


def get_cover_asset(anime_id: int):
    """Return (Path, mimetype) using bounded LRU + stale-while-revalidate TTL cache."""
    cache_dir = Path(current_app.config["COVER_CACHE_DIR"])
    cache_dir.mkdir(parents=True, exist_ok=True)
    ttl_days = int(current_app.config.get("COVER_CACHE_TTL_DAYS", 14))
    max_files = int(current_app.config.get("COVER_CACHE_MAX_FILES", 1500))
    max_mb = int(current_app.config.get("COVER_CACHE_MAX_MB", 64))
    remote_enabled = bool(current_app.config.get("ENABLE_REMOTE_COVERS", True))

    path, status, stale = find_cached_cover(cache_dir, anime_id, ttl_days=ttl_days)
    if path is not None:
        if stale and remote_enabled:
            # Stale-while-revalidate: serve immediately (<1 ms) and refresh in background
            _REVALIDATE_POOL.submit(_revalidate_async, cache_dir, anime_id, max_files, max_mb)
        else:
            _touch_lru(path)
        return path, status
    if status == "missing":
        return None, None

    if not remote_enabled:
        return None, None

    if db.session.get(Anime, anime_id) is None:
        return None, None

    lock = _lock_for(anime_id)
    with lock:
        path, status, _ = find_cached_cover(cache_dir, anime_id, ttl_days=ttl_days)
        if path is not None:
            return path, status
        if status == "missing":
            return None, None
        return _download_one(cache_dir, anime_id, retries=2, timeout=6, max_files=max_files, max_mb=max_mb)


def prefetch_covers(anime_ids, workers: int = 6):
    cache_dir = Path(current_app.config["COVER_CACHE_DIR"])
    cache_dir.mkdir(parents=True, exist_ok=True)
    ttl_days = int(current_app.config.get("COVER_CACHE_TTL_DAYS", 14))
    max_files = int(current_app.config.get("COVER_CACHE_MAX_FILES", 1500))
    max_mb = int(current_app.config.get("COVER_CACHE_MAX_MB", 64))
    unique_ids = list(dict.fromkeys(int(aid) for aid in anime_ids))

    def _task(aid):
        path, status, stale = find_cached_cover(cache_dir, aid, ttl_days=ttl_days)
        if path is not None and not stale:
            return True
        if status == "missing":
            return False
        res_path, _ = _download_one(cache_dir, aid, retries=3, timeout=8, max_files=max_files, max_mb=max_mb)
        return res_path is not None

    ok = 0
    with ThreadPoolExecutor(max_workers=max(1, min(8, workers))) as pool:
        futures = [pool.submit(_task, aid) for aid in unique_ids]
        for fut in as_completed(futures):
            if fut.result():
                ok += 1
    return ok
