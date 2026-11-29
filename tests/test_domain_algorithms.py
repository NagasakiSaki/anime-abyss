from datetime import date
from types import SimpleNamespace

import pytest

from abyss.domain import (
    CohortReach, DEFAULT_WEIGHTS, GlobalReach, MIN_COHORT, RatingHistogram,
    ReachInput, bayesian_score, behavior_quality_score, behavioral_rates,
    brahmin_breakdown, classify_genres, classify_region, classify_source,
    craft_tag_score, genre_idf, hardcore_quality_score, iceberg_tier,
    independence_auteur_score, index_components, parse_bgm_infobox,
    parse_weights, pearson_affinity, percentile, reach_strength,
    watched_commitment_ratio, weighted_index,
)


def test_rating_histogram_mean_dispersion_polarization_and_entropy():
    # Equal 10s and 1s (n=20) -> mean=5.5, std=4.5, polarization=100.0, entropy=1.0 bit
    h = RatingHistogram((10, 0, 0, 0, 0, 0, 0, 0, 0, 10))
    assert h.total == 20
    assert h.mean == pytest.approx(5.5)
    assert h.standard_deviation == pytest.approx(4.5)
    assert h.polarization == pytest.approx(100.0)
    assert h.shannon_entropy == pytest.approx(1.0)

    # Flat mediocre spread (5s and 6s) -> polarization=0.0 (distinguished from true two-peak!)
    mid = RatingHistogram((0, 0, 0, 0, 10, 10, 0, 0, 0, 0))
    assert mid.polarization == pytest.approx(0.0)

    # Below MIN_RATINGS (19 votes) -> dispersion, polarization, entropy all None
    small = RatingHistogram((0, 0, 0, 0, 0, 0, 0, 10, 9, 0))
    assert small.total == 19
    assert small.standard_deviation is None
    assert small.polarization is None
    assert small.shannon_entropy is None

    # All zeros
    zero = RatingHistogram((0,) * 10)
    assert zero.total == 0
    assert zero.mean is None
    assert zero.standard_deviation is None


def test_bayesian_score_and_behavioral_rates():
    # 30 votes of 9.5 shrinks much harder than 10,000 votes of 9.0
    small_outlier = bayesian_score(9.5, 30, prior_mean=6.2, prior_m=100)
    classic_hit = bayesian_score(9.0, 10000, prior_mean=6.2, prior_m=100)
    assert classic_hit > small_outlier
    assert bayesian_score(None, 100) is None

    comp, drop, wish_r = behavioral_rates({"wish": 200, "done": 100, "doing": 20, "on_hold": 10, "dropped": 15})
    assert comp == pytest.approx(100 / 125)
    assert drop == pytest.approx(15 / 145)
    assert wish_r == pytest.approx(200 / 101)


def test_reach_strength_signals_and_double_zero():
    assert reach_strength(0, 0) is None
    assert reach_strength(None, None) is None
    s_both = reach_strength(100, 50)
    assert s_both is not None and s_both > 0
    s_col_only = reach_strength(100, None)
    assert s_col_only == pytest.approx(reach_strength(100, 100))


def test_percentile_ties_and_power_law_iceberg_boundaries():
    values = [1.0, 2.0, 2.0, 4.0]
    assert percentile(values, 2.0) == pytest.approx(50.0)
    # Power-law pyramid cutoffs: 97 / 85 / 65 / 35
    assert iceberg_tier(100.0) == 0
    assert iceberg_tier(97.0) == 0
    assert iceberg_tier(96.99) == 1
    assert iceberg_tier(85.0) == 1
    assert iceberg_tier(84.99) == 2
    assert iceberg_tier(65.0) == 2
    assert iceberg_tier(64.99) == 3
    assert iceberg_tier(35.0) == 3
    assert iceberg_tier(34.99) == 4
    assert iceberg_tier(0.0) == 4


def test_reach_strategy_polymorphism_and_cohort_threshold():
    rows = [ReachInput(i, float(i), True, True, 1, 1995) for i in range(1, 51)]
    g = GlobalReach(rows)
    c = CohortReach(rows)
    p_g, n_g = g.measure(rows[-1])
    assert n_g == 50 and p_g == pytest.approx(99.0)

    p_c, n_c = c.measure(rows[-1], minimum=MIN_COHORT)
    assert p_c is None and n_c == 50


def test_brahmin_weights_and_missing_renormalization():
    with pytest.raises(ValueError):
        parse_weights([0, 0, 0, 0, 0])
    with pytest.raises(ValueError):
        parse_weights([-10, 35, 25, 15, 15])
    with pytest.raises(ValueError):
        parse_weights([float("nan"), 35, 25, 15, 15])
    with pytest.raises(ValueError):
        parse_weights([40, 30, 20, 10])

    assert parse_weights([50, 50, 0, 0, 0]) == (50.0, 50.0, 0.0, 0.0, 0.0)

    anime = SimpleNamespace(
        reach=20.0, score=10.0, rating_count=None, bayes_score=None,
        year=2027, date=date(2027, 1, 1), dispersion=None, polarization=None,
        hardcore_score=None, favorites=None, craft_score=None, independence_score=None,
    )
    comps = index_components(anime, as_of=date(2026, 11, 25))
    assert comps == (80.0, 100.0, None, None, None)
    # Effective weights: 35 / (35 + 25) and 25 / (35 + 25)
    assert weighted_index(comps, DEFAULT_WEIGHTS) == pytest.approx((80.0 * 35.0 + 100.0 * 25.0) / 60.0)

    bd = brahmin_breakdown(anime, as_of=date(2026, 11, 25), weights=DEFAULT_WEIGHTS)
    assert bd["available_count"] == 2
    assert bd["components"][2]["missing_reason"] is not None
    assert bd["components"][3]["missing_reason"] is not None
    assert bd["components"][4]["missing_reason"] is not None
    assert weighted_index((None, None, None, None, None), DEFAULT_WEIGHTS) is None


def test_brahmin_v3_hardcore_auxiliary_signals():
    # 1. Behavior quality: high completion & watched commitment vs cloud-hype wish-heavy
    solid_fav = {"wish": 50, "done": 450, "doing": 20, "on_hold": 10, "dropped": 15}
    cloud_fav = {"wish": 2000, "done": 50, "doing": 10, "on_hold": 15, "dropped": 25}
    assert watched_commitment_ratio(solid_fav) == pytest.approx(0.9)
    assert behavior_quality_score(solid_fav, 360) > behavior_quality_score(cloud_fav, 15)
    assert behavior_quality_score({"wish": 5, "done": 5, "doing": 0, "on_hold": 0, "dropped": 0}, 5) is None

    # 2. Craft & connoisseur tag density
    art_score = craft_tag_score(["原创", "OVA"], [{"name": "作画", "count": 40}, {"name": "意识流", "count": 30}, {"name": "实验动画", "count": 20}, {"name": "科幻", "count": 10}])
    generic_score = craft_tag_score(["TV"], [{"name": "校园", "count": 80}, {"name": "恋爱", "count": 60}])
    assert art_score > 75.0
    assert generic_score == 0.0

    # 3. Independence & auteur director track record
    standalone = independence_auteur_score(0, director_bayes=8.2)
    mega_franchise = independence_auteur_score(8, director_bayes=6.0)
    assert standalone > mega_franchise
    assert hardcore_quality_score(80.0, 60.0, 90.0) == pytest.approx(80.0 * 0.4 + 60.0 * 0.35 + 90.0 * 0.25)
    assert hardcore_quality_score(80.0, None, None) == pytest.approx(80.0)


def test_pearson_affinity_and_genre_idf():
    assert pearson_affinity([(10, 9.0), (8, 8.0), (6, 7.0)]) == pytest.approx(1.0)
    assert pearson_affinity([(6, 9.0), (8, 8.0), (10, 7.0)]) == pytest.approx(-1.0)
    assert pearson_affinity([(9, 8.5), (8, 8.0)]) is None  # <3 pairs
    # Rare genre gets higher IDF than ubiquitous genre
    assert genre_idf(100, 20000) > genre_idf(5000, 20000)


def test_classify_genres_deduplication_and_expansion():
    labels = classify_genres(["科幻", "TV", "日本", "后宫"], ["SF", "萝卜", "泡面番", "科幻"])
    assert labels == ["后宫", "机战", "短片/泡面", "科幻"]


def test_classify_region_and_source():
    assert classify_region(["日本", "TV", "原创"], []) == "日本"
    assert classify_region(["国产", "WEB"], ["中国"]) == "中国"
    assert classify_region(["美国", "剧场版"], ["皮克斯"]) == "欧美"
    assert classify_region([], ["韩漫", "韩国动画"]) == "韩国"
    assert classify_region(["科幻"], []) is None
    assert classify_source(["原创", "TV"], ["漫画改"]) == "原创"
    assert classify_source([], ["轻小说改"]) == "小说/轻改"
    assert classify_source([], ["GAL改"]) == "游戏改"


def test_parse_bgm_infobox_wiki_and_api():
    wiki = """{{Infobox animanga/TVAnime
|中文名= 飞出个未来 第1季
|别名={
[Futurama Season 1]
[别名2|乃出个未来]
}
|话数= 13
|播放电视台= Comedy Central
|官方网站= http://example.com
|导演=
}}"""
    parsed = parse_bgm_infobox(wiki)
    by_key = {row["key"]: row["values"] for row in parsed}
    assert by_key["话数"] == ["13"]
    assert by_key["播放电视台"] == ["Comedy Central"]
    assert "Futurama Season 1" in by_key["别名"]
    assert "导演" not in by_key  # empty skipped

    api_box = [
        {"key": "话数", "value": "26"},
        {"key": "别名", "value": [{"v": "EVA"}, {"k": "英文", "v": "Evangelion"}]},
    ]
    parsed_api = parse_bgm_infobox(api_box)
    api_map = {row["key"]: row["values"] for row in parsed_api}
    assert api_map["话数"] == ["26"]
    assert api_map["别名"] == ["EVA", "英文: Evangelion"]
