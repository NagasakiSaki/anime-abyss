"""Synthetic fixtures only. No network or production database writes."""
from datetime import date
from types import SimpleNamespace

import pytest

from abyss import db
from abyss.domain import (
    GENRE_LIST, analyze_bgm_rater_sample, bayesian_score, index_components, parse_weights,
)
from abyss.models import Anime, AnimeRaterInsight, latest_import, now_utc
from abyss.services.analytics import reach_ranking
from abyss.services.catalog import get_anime_detail, snapshot_prior
from abyss.services.library import upsert_entry
from abyss.services.live_sync import parse_live_subject_payload
from abyss.services.profile import genre_diversity
from abyss.services.recommender import recommend_for_user


def test_cohort_filters_scores_and_detail_agree(seeded_app):
    with seeded_app.app_context():
        a, b = (db.session.get(Anime, k) for k in (1001, 1002))
        a.reach, a.cohort_reach, a.cohort_n = 95, 25, 120
        b.reach, b.cohort_reach, b.cohort_n = 25, 95, 120
        db.session.commit()
        weights = (100, 0, 0, 0, 0)
        rank = reach_ranking(mode="cohort", order="obscure_gems", weights=weights)
        assert [row["anime"].id for row in rank["rows"]] == [1001]
        detail = get_anime_detail(1001, weights=weights, cohort=True)
        assert rank["rows"][0]["breakdown"]["score"] == detail["breakdown"]["score"] == 75
        top = reach_ranking(mode="cohort", order="brahmin_desc", weights=weights)["rows"][0]
        assert top["anime"].id == a.id and top["display_reach"] == 25


@pytest.mark.parametrize("n,old,expected", [
    (1, 1, "样本不足"), (9, 5, "样本不足"), (10, 5, "初步观察"), (29, 10, "初步观察"),
    (30, 26, "分组样本不足"), (30, 4, "分组样本不足"), (30, 5, "注册满三年组均分较高"),
])
def test_comment_sample_boundaries(n, old, expected):
    now = 1800000000
    rows = [dict(uid=i, rate=9 if i < old else 4,
                 joinedAt=now - (5 if i < old else 0.3)*365.25*86400) for i in range(n)]
    result = analyze_bgm_rater_sample(rows, now)
    assert expected in result["verdict_label"]
    assert (result["brahmin_delta"] > 0) == (n >= 30 and min(old, n-old) >= 5)


def test_legacy_cached_verdict_is_reevaluated(seeded_app):
    with seeded_app.app_context():
        db.session.add(AnimeRaterInsight(anime_id=1001, fetched_at=now_utc(),
                       sample_size=1, veteran_count=1, veteran_mean=9, raw_mean=9,
                       weighted_mean=9, veteran_shift=0, total_comments=1,
                       verdict_label="新老一致高口碑", brahmin_delta=3))
        db.session.commit()
        data = get_anime_detail(1001)
        assert not data["rater_insight"]["eligible"]
        assert data["adjusted_brahmin"] is None


def test_common_snapshot_prior(seeded_app):
    with seeded_app.app_context():
        c = snapshot_prior()
        assert c == latest_import().prior_mean
        a = db.session.get(Anime, 1001)
        assert a.bayes_score == pytest.approx(bayesian_score(a.score, a.rating_count, c, 100))
        payload = {"type": 2, "rating": {"score": 9, "count": {"9": 30}}}
        live = parse_live_subject_payload(payload, c)
        assert live["bayes_score"] == pytest.approx(bayesian_score(9, 30, c, 100))
        item = SimpleNamespace(score=9, rating_count=30, year=None, reach=None)
        assert index_components(item, date.today(), c)[1] == pytest.approx(((9+c)/2-1)*100/9)


def test_genre_entropy_uses_distribution_and_fixed_taxonomy():
    assert genre_diversity({}) is None
    assert genre_diversity({"模拟": 10}) == 0
    assert genre_diversity({"a": 9, "b": 1}) < genre_diversity({"a": 5, "b": 5})
    assert genre_diversity(dict.fromkeys(GENRE_LIST, 1)) == 100


def test_negative_only_and_unseen_candidates(seeded_app):
    with seeded_app.app_context():
        from abyss.models import User
        user = db.session.scalar(db.select(User).where(User.username == "alice"))
        upsert_entry(user.id, 1001, "done", 2)
        upsert_entry(user.id, 1002, "wish")
        rec = recommend_for_user(user.id)
        assert rec["mode"] == "cold_start"
        assert not {1001, 1002}.intersection(a["anime"].id for a in rec["items"])


def test_slider_contract_and_navigation(client):
    for invalid in (101, 2, 0.5):
        with pytest.raises(ValueError):
            parse_weights((invalid, 0, 0, 0, 0))
    html = client.get("/analytics?w_age=35&order=reach_desc").text
    assert 'w_age=35' in html.split('order=brahmin_desc', 1)[1].split('"', 1)[0]
    assert 'w_age=35' in html.split('href="/anime/', 1)[1].split('"', 1)[0]


def test_interleaved_pool_includes_lower_ranked_tier(seeded_app):
    from abyss.models import AnimeGenre, User
    with seeded_app.app_context():
        user = db.session.scalar(db.select(User).where(User.username == "alice"))
        upsert_entry(user.id, 1001, "done", 9)
        genre = db.session.get(Anime, 1001).genre_labels[0]
        ids = range(3000, 3802)
        db.session.execute(Anime.__table__.insert(), [
            dict(id=i, name="Mock", name_cn="模拟分层", search_text="mock", summary="",
                 platform=1, source_tags=[], rating_count=100, score=8,
                 bayes_score=7 if i == 3801 else 8, tier=4 if i == 3801 else 0)
            for i in ids
        ])
        db.session.execute(AnimeGenre.__table__.insert(), [dict(anime_id=i, label=genre) for i in ids])
        db.session.commit()
        result = recommend_for_user(user.id, limit=800)
        assert len(result["items"]) == 800
        assert 3801 in [item["anime"].id for item in result["items"]]


def test_legacy_snapshot_prior_migration_is_idempotent(seeded_app):
    from abyss import create_app
    with seeded_app.app_context():
        expected = snapshot_prior()
        db.session.remove()
        with db.engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE import_run DROP COLUMN prior_mean")
            conn.exec_driver_sql("UPDATE anime SET synced_at=CURRENT_TIMESTAMP, bayes_score=1 WHERE id=1001")
        db.engine.dispose()
    for _ in range(2):
        app = create_app(dict(seeded_app.config))
        with app.app_context():
            assert snapshot_prior() == pytest.approx(expected)
            a = db.session.get(Anime, 1001)
            assert a.bayes_score == pytest.approx(bayesian_score(a.score, a.rating_count, expected))
            db.session.remove()
            db.engine.dispose()
