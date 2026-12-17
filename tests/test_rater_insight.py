"""Tests for on-demand cached Bangumi public commenter registration-seniority & polarity analysis."""
from datetime import UTC, datetime

import pytest

from abyss import db
from abyss.domain import analyze_bgm_rater_sample, bgm_seniority_weight
from abyss.models import AnimeRaterInsight
from abyss.services import rater_insight as ri_service


def test_bgm_seniority_weight_monotonic_and_bounded():
    w0 = bgm_seniority_weight(0.0)
    w1 = bgm_seniority_weight(1.0)
    w3 = bgm_seniority_weight(3.0)
    w10 = bgm_seniority_weight(10.0)
    assert w0 == pytest.approx(0.50)
    assert w0 < w1 < w3 < w10
    assert w10 == pytest.approx(2.00)


def test_analyze_bgm_rater_sample_distinguishes_veteran_backed_vs_veteran_rejected():
    now_ts = datetime(2026, 11, 29, tzinfo=UTC).timestamp()
    year_sec = 365.25 * 86400

    # Case A: Veterans (5-8 yrs) give 9-10, newbies (<0.5 yr) give 3-4 -> veteran_shift > 0, positive age gap, positive delta
    veteran_backed = [
        {"uid": 1, "rate": 10, "joinedAt": now_ts - 8 * year_sec},
        {"uid": 2, "rate": 9, "joinedAt": now_ts - 6 * year_sec},
        {"uid": 3, "rate": 9, "joinedAt": now_ts - 5 * year_sec},
        {"uid": 4, "rate": 4, "joinedAt": now_ts - 0.2 * year_sec},
        {"uid": 5, "rate": 3, "joinedAt": now_ts - 0.1 * year_sec},
        # Duplicate uid must be deduplicated
        {"uid": 5, "rate": 1, "joinedAt": now_ts - 0.1 * year_sec},
        # Missing rate (0) ignored
        {"uid": 6, "rate": 0, "joinedAt": now_ts - 4 * year_sec},
    ]
    res_a = analyze_bgm_rater_sample(veteran_backed, now_ts)
    assert res_a is not None
    assert res_a["sample_size"] == 5
    assert res_a["weighted_mean"] > res_a["raw_mean"]
    assert res_a["veteran_shift"] > 0.5
    assert res_a["pos_avg_years"] > 5.0
    assert res_a["neg_avg_years"] < 0.5
    assert res_a["pos_neg_age_gap"] > 5.0
    assert res_a["pos_veteran_pct"] == pytest.approx(100.0)
    assert res_a["neg_veteran_pct"] == pytest.approx(0.0)
    assert res_a["verdict_label"] == "样本不足，仅展示统计"
    assert res_a["brahmin_delta"] == 0

    # Case B: Newbies spam 10s, veterans give 2-3 -> veteran_shift < 0, negative age gap, negative delta
    veteran_rejected = [
        {"uid": 11, "rate": 10, "joinedAt": now_ts - 0.1 * year_sec},
        {"uid": 12, "rate": 10, "joinedAt": now_ts - 0.2 * year_sec},
        {"uid": 13, "rate": 10, "joinedAt": now_ts - 0.3 * year_sec},
        {"uid": 14, "rate": 3, "joinedAt": now_ts - 6 * year_sec},
        {"uid": 15, "rate": 2, "joinedAt": now_ts - 7 * year_sec},
    ]
    res_b = analyze_bgm_rater_sample(veteran_rejected, now_ts)
    assert res_b is not None
    assert res_b["weighted_mean"] < res_b["raw_mean"]
    assert res_b["veteran_shift"] < -0.5
    assert res_b["pos_neg_age_gap"] < -5.0
    assert res_b["verdict_label"] == "样本不足，仅展示统计"
    assert res_b["brahmin_delta"] == 0


def test_refresh_rater_insight_caching_cooldown_and_route(seeded_app, monkeypatch):
    now_ts = datetime(2026, 11, 29, tzinfo=UTC).timestamp()
    year_sec = 365.25 * 86400
    calls = []

    def fake_fetch(anime_id, limit=50, offset=0):
        calls.append((anime_id, limit, offset))
        return 120, [
            {"uid": 100 + offset, "rate": 9, "joinedAt": now_ts - 6 * year_sec, "type": 2},
            {"uid": 101 + offset, "rate": 8, "joinedAt": now_ts - 4 * year_sec, "type": 2},
            {"uid": 102 + offset, "rate": 4, "joinedAt": now_ts - 0.3 * year_sec, "type": 2},
        ]

    monkeypatch.setattr(ri_service, "_fetch_comments_page", fake_fetch)

    # Offline mode refuses external call
    with seeded_app.app_context():
        with pytest.raises(ri_service.RaterInsightError):
            ri_service.refresh_rater_insight(1001)

    seeded_app.config["ENABLE_LIVE_REFRESH"] = True
    with seeded_app.app_context():
        r1 = ri_service.refresh_rater_insight(1001)
        assert r1["updated"] is True
        assert r1["insight"]["sample_size"] == 6
        assert len(calls) == 2  # recent + mid-history page
        assert db.session.get(AnimeRaterInsight, 1001) is not None

        # Immediate second call hits 60s cooldown with 0 external calls
        r2 = ri_service.refresh_rater_insight(1001)
        assert r2["throttled"] is True
        assert len(calls) == 2

    # Detail page renders cached insight cleanly
    client = seeded_app.test_client()
    html = client.get("/anime/1001").get_data(as_text=True)
    assert "公开评论用户注册年限分析" in html
    assert "样本不足，仅展示统计" in html and "不修正指数" in html
    assert "好评用户（8–10 分）" in html
    assert "差评用户（1–5 分）" in html
