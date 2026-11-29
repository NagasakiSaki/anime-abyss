from tests.test_auth_and_isolation import login


def test_public_pages_and_api_data_consistency(client):
    # Home dashboard
    r_home = client.get("/")
    assert r_home.status_code == 200
    html = r_home.get_data(as_text=True)
    assert "模拟星际牛仔" in html

    # Discover with keyword + genre + region + source + bgm_rank sort
    r_disc = client.get("/discover?q=星际&genre=科幻&region=日本&source=原创&sort=bgm_rank")
    assert r_disc.status_code == 200
    assert "模拟星际牛仔" in r_disc.get_data(as_text=True)

    # Default bgm_rank sort places rank #4 (1001) before #20 (1003) before #95 (1002)
    r_rank = client.get("/analytics?order=bgm_rank")
    assert r_rank.status_code == 200
    rank_html = r_rank.get_data(as_text=True)
    assert rank_html.index("模拟星际牛仔") < rank_html.index("模拟命运之门") < rank_html.index("模拟吹响上低音号")

    # Region filter isolates Japanese entries cleanly
    r_cn = client.get("/discover?region=中国")
    assert r_cn.status_code == 200
    assert "模拟星际牛仔" not in r_cn.get_data(as_text=True)

    # One-click presets enforce strict rating_count entry thresholds (anti-pollution)
    # 1001 has rating_count=1000, reach=90, score=9.1 -> enters mainstream_gems
    r_mg = client.get("/discover?preset=mainstream_gems")
    assert r_mg.status_code == 200
    mg_html = r_mg.get_data(as_text=True)
    assert "大众佳作" in mg_html and "模拟星际牛仔" in mg_html
    assert "模拟深渊冷门杰作" not in mg_html  # only 35 votes -> blocked by >=1000 threshold

    # No anime in mock rows meets mainstream_flops (>=500 votes & <=5.8) -> 1005 (10 votes) never pollutes it
    r_mf = client.get("/discover?preset=mainstream_flops")
    assert r_mf.status_code == 200
    mf_html = r_mf.get_data(as_text=True)
    assert "大众粪作" in mf_html and "模拟极小众实验短片" not in mf_html

    # Niche gems requires >=80 votes -> 1004 (35 votes) and 1005 (10 votes) are blocked from polluting
    r_ng = client.get("/discover?preset=niche_gems")
    assert r_ng.status_code == 200
    ng_html = r_ng.get_data(as_text=True)
    assert "小众宝藏" in ng_html and "模拟极小众实验短片" not in ng_html

    # Detail page (including zero-signal and 404)
    assert client.get("/anime/1001").status_code == 200
    r_zero = client.get("/anime/1006")
    assert r_zero.status_code == 200
    assert "样本不足" in r_zero.get_data(as_text=True)
    assert client.get("/anime/999999").status_code == 404

    # Analytics page with cohort fallback and custom weights
    r_an = client.get("/analytics?mode=cohort&order=brahmin_desc&w_obscurity=60&w_score=40&w_age=0&w_dispersion=0")
    assert r_an.status_code == 200
    an_text = r_an.get_data(as_text=True)
    assert "已自动回退至全站基准" in an_text

    # Pure score weight (w_obscurity=0, w_score=100) must rank highest-scored mainstream anime #1 without truncation bias
    r_pure_score = client.get("/analytics?order=brahmin_desc&w_obscurity=0&w_score=100&w_age=0&w_dispersion=0")
    assert r_pure_score.status_code == 200
    pure_html = r_pure_score.get_data(as_text=True)
    assert pure_html.index("模拟星际牛仔") < pure_html.index("模拟深渊冷门杰作")

    # Invalid all-zero custom weights handled gracefully with alert
    r_bad_w = client.get("/analytics?w_obscurity=0&w_score=0&w_age=0&w_dispersion=0&w_hardcore=0")
    assert r_bad_w.status_code == 200
    assert "五项权重不能同时为 0" in r_bad_w.get_data(as_text=True)

    # Compare 2 anime
    r_cmp = client.get("/compare?ids=1001,1002")
    assert r_cmp.status_code == 200
    cmp_text = r_cmp.get_data(as_text=True)
    assert "模拟星际牛仔" in cmp_text and "模拟吹响上低音号" in cmp_text

    # Iceberg page + live API consistency
    assert client.get("/iceberg?tier=0").status_code == 200
    api_ice = client.get("/api/iceberg?tier=0").get_json()
    assert api_ice["total_all"] == 5  # 1001..1005 stratified (1006 zero, 1007 future)
    assert sum(layer["count"] for layer in api_ice["layers"]) == 5

    # Charts API & Search API & Offline Cover fallback
    api_charts = client.get("/api/analytics/charts").get_json()
    assert api_charts["total_filtered"] == 7
    api_search = client.get("/api/anime/search?q=深渊").get_json()
    assert len(api_search["items"]) == 1
    assert api_search["items"][0]["id"] == 1004
    r_cov = client.get("/cover/1001")
    assert r_cov.status_code == 200
    assert "image/svg+xml" in r_cov.content_type


def test_profile_report_and_transparent_recommender(client):
    login(client, "alice", "password123")

    # Empty state before adding any 'done' entries -> honest empty state + cold start recs
    r_empty = client.get("/profile/report")
    assert r_empty.status_code == 200
    empty_html = r_empty.get_data(as_text=True)
    assert "暂无「看过」作品" in empty_html
    assert "冷启动模式" in empty_html

    # Empty anime_id submission flashes friendly Chinese message instead of raw int() error
    r_missing = client.post(
        "/library/entries",
        data={"anime_id": "", "status": "done", "score": "", "notes": ""},
        follow_redirects=True,
    )
    assert "请先从下拉搜索结果中选择一部动画作品" in r_missing.get_data(as_text=True)

    # Add 3 done entries (sci-fi & suspense skewed) and inline-update notes
    client.post("/library/entries", data={"anime_id": "1001", "status": "done", "score": "10", "notes": "初版备注"})
    client.post("/library/entries", data={"anime_id": "1001", "status": "done", "score": "10", "notes": "修改后备注"})
    assert "修改后备注" in client.get("/library").get_data(as_text=True)
    client.post("/library/entries", data={"anime_id": "1004", "status": "done", "score": "9", "notes": ""})
    client.post("/library/entries", data={"anime_id": "1005", "status": "done", "score": "8", "notes": ""})

    # Report should now render radar, status chart, persona title, and personalized recommendation for 1003
    r_rep = client.get("/profile/report")
    assert r_rep.status_code == 200
    rep_html = r_rep.get_data(as_text=True)
    assert "二次元成分鉴定" in rep_html
    assert "题材匹配模式" in rep_html
    assert "模拟命运之门" in rep_html  # Recommended anime 1003
    assert "个人审美五维雷达图" in rep_html
    assert "profile-status-chart" in rep_html
