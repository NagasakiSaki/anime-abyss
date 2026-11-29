import os
import time

import pytest

from abyss.services.covers import (
    NEGATIVE_TTL_SECONDS, clear_cover_cache, cover_cache_stats,
    find_cached_cover, prune_cover_cache,
)
from abyss.services.live_sync import (
    LiveSyncError, parse_latest_archive_meta, parse_live_subject_payload,
)


def test_cover_cache_lru_pruning_and_ttl_expiry(tmp_path):
    cache_dir = tmp_path / "covers"
    cache_dir.mkdir()

    # Create 10 synthetic cached cover files with ascending mtimes
    base = time.time() - 1000
    for i in range(10):
        p = cache_dir / f"{i}.jpg"
        p.write_bytes(b"x" * 2048)
        os.utime(p, (base + i * 10, base + i * 10))

    # Enforce max_files=6 -> evicts oldest files down to floor(6 * 0.85) = 5
    removed = prune_cover_cache(cache_dir, max_files=6, max_mb=64)
    assert removed == 5
    remaining = sorted(p.name for p in cache_dir.glob("*.jpg"))
    assert remaining == ["5.jpg", "6.jpg", "7.jpg", "8.jpg", "9.jpg"]

    # Mark 5.jpg as 20 days old (expired under 14-day TTL)
    old_t = time.time() - 20 * 86400
    os.utime(cache_dir / "5.jpg", (old_t, old_t))
    path, mime, stale = find_cached_cover(cache_dir, 5, ttl_days=14)
    assert path is not None and mime == "image/jpeg" and stale is True

    # Negative cache expires after 24h so newly added covers can be picked up
    neg = cache_dir / "999.none"
    neg.write_text("no_icon", encoding="ascii")
    os.utime(neg, (time.time() - NEGATIVE_TTL_SECONDS - 60, time.time() - NEGATIVE_TTL_SECONDS - 60))
    n_path, n_status, _ = find_cached_cover(cache_dir, 999, ttl_days=14)
    assert n_path is None and n_status is None and not neg.exists()

    stats = cover_cache_stats(cache_dir, max_files=100, max_mb=10, ttl_days=14)
    assert stats["image_count"] == 5 and stats["expired_count"] == 1
    assert clear_cover_cache(cache_dir, expired_only=True, ttl_days=14) == 1
    assert clear_cover_cache(cache_dir, expired_only=False, ttl_days=14) == 4


def test_parse_live_subject_payload_maps_collect_to_done():
    raw = {
        "id": 253,
        "type": 2,
        "name": "Cowboy Bebop",
        "name_cn": "星际牛仔",
        "summary": "Live summary",
        "rating": {
            "score": 9.1,
            "rank": 4,
            "count": {"1": 10, "2": 0, "3": 0, "4": 0, "5": 0, "6": 0, "7": 0, "8": 0, "9": 0, "10": 10},
        },
        "collection": {"wish": 100, "collect": 500, "doing": 20, "on_hold": 5, "dropped": 2},
        "images": {"common": "https://lain.bgm.tv/r/400/pic/cover/l/c2/4c/253_jJJj9.jpg"},
    }
    parsed = parse_live_subject_payload(raw)
    assert parsed["favorites"]["done"] == 500
    assert parsed["collection_count"] == 627
    assert parsed["rating_count"] == 20
    assert parsed["dispersion"] == pytest.approx(4.5)
    assert parsed["cover_url"].endswith("253_jJJj9.jpg")

    with pytest.raises(LiveSyncError):
        parse_live_subject_payload({"id": 2827, "type": 1})


def test_parse_latest_archive_meta_validation(seeded_app):
    with seeded_app.app_context():
        meta = {
            "name": "dump-2026-12-01.000000Z.zip",
            "browser_download_url": "https://github.com/bangumi/Archive/releases/download/archive/dump-2026-12-01.000000Z.zip",
            "digest": "sha256:" + "a" * 64,
            "size": 500 * 1024 * 1024,
            "updated_at": "2026-12-01T00:00:00Z",
        }
        info = parse_latest_archive_meta(meta)
        assert info["up_to_date"] is False
        assert info["size_mb"] == 500.0

        with pytest.raises(LiveSyncError):
            parse_latest_archive_meta({**meta, "browser_download_url": "https://evil.example/dump.zip"})
