"""Desktop interactions use the same session, CSRF protection and business rules as HTML forms."""
from tests.test_auth_and_isolation import login

JSON_HEADERS = {"Accept": "application/json"}


def test_filter_links_remove_only_one_condition(client):
    html = client.get("/discover?genre=科幻&min_score=8&sort=newest&page=9").text
    assert 'aria-label="移除条件 科幻"' in html
    assert 'aria-label="移除条件 ≥ 8 分"' in html
    chips = html.split('<nav class="active-filters"', 1)[1].split("</nav>", 1)[0]
    assert chips.count("sort=newest") == 2
    assert chips.count("min_score=8") == 1
    assert "page=" not in chips


def test_inline_updates_and_duplicate_draft_do_not_overwrite_entries(client, seeded_app):
    login(client, "alice", "password123")
    path = "/library/entries/1001/"
    result = client.post(path + "wish", headers=JSON_HEADERS)
    assert result.json["status"] == "wish"
    assert result.json["entry_url"] == "/library#entry-1001"
    entry = dict(anime_id=1001, status="doing", watched=2, total=3, notes="模拟个人备注")
    client.post("/library/entries", data=entry)
    duplicate = client.post("/library/entries", headers=JSON_HEADERS,
                            data=dict(entry, create_only="1", notes="第二份备注"))
    assert duplicate.status_code == 409 and "已在片单" in duplicate.json["message"]
    saved = client.post(path + "advance", headers=JSON_HEADERS, data={"previous": 2})
    assert saved.json["watched"] == saved.json["total"] == 3
    assert saved.json["status"] == "done"
    assert "模拟个人备注" not in saved.text
    repeated = client.post(path + "advance", headers=JSON_HEADERS, data={"previous": 2})
    assert repeated.status_code == 409
    assert client.post(path + "wish", headers=JSON_HEADERS).json["label"] == "看过"
    assert "模拟个人备注" in client.get("/library").text
    other = seeded_app.test_client()
    login(other, "bob", "password123")
    assert other.post(path + "wish", headers=JSON_HEADERS).json["watched"] == 0
    assert "模拟个人备注" not in other.get("/library").text


def test_quick_action_rejects_invalid_selection_and_keeps_form_fallback(client):
    login(client, "alice", "password123")
    response = client.post("/library/entries", headers=JSON_HEADERS, data={"anime_id": ""})
    assert response.status_code == 409
    assert "选择" in response.json["message"]
    fallback = client.post("/library/entries/1001/wish", data={"next": "/discover?page=2"})
    assert fallback.status_code == 302 and fallback.location == "/discover?page=2"


def test_inline_actions_still_require_csrf(csrf_app):
    assert csrf_app.test_client().post("/library/entries/1001/wish", headers=JSON_HEADERS).status_code == 400


def test_stale_editor_cannot_undo_progress_or_recreate_deleted_record(client):
    login(client, "alice", "password123")
    url = "/library/entries"
    data = dict(anime_id=1001, status="doing", watched=3, total=12, notes="模拟备注")
    original = client.post(url, data=data, headers=JSON_HEADERS).json["version"]
    for path in ("/anime/1001", "/library"):
        assert f'name="version" value="{original}"' in client.get(path).text
    advanced = client.post(url + "/1001/advance", data=dict(previous=3, version=original),
                           headers=JSON_HEADERS).json
    assert advanced["watched"] == 4 and advanced["version"] != original
    old_page = dict(data, next="/anime/1001")
    assert client.post(url, data=old_page, headers=JSON_HEADERS).status_code == 409
    stale = dict(data, version=original, notes="模拟过期修改")
    for suffix in ("", "/1001/delete"):
        assert client.post(url + suffix, data=stale, headers=JSON_HEADERS).status_code == 409
    assert "已看 4 / 12 集" in client.get("/library").text
    fresh = dict(data, version=advanced["version"], watched=4)
    client.post(url + "/1001/delete", data=fresh)
    assert client.post(url, data=fresh, headers=JSON_HEADERS).status_code == 409
    assert "entry-1001" not in client.get("/library").text


def test_progress_rules_and_filtered_counts(client):
    login(client, "alice", "password123")
    url = "/library/entries"
    for status in ("wish", "done"):
        data = dict(anime_id=1001, status=status, watched=3, total=12)
        assert client.post(url, data=data, headers=JSON_HEADERS).status_code == 409
    assert client.post(url, data=dict(data, total=""), headers=JSON_HEADERS).json["status"] == "done"
    client.post(url + "/1002/wish")
    html = client.get("/library?keyword=模拟不存在的片名").text
    assert "共 2 部" in html and 'id="match-count">0<' in html
    assert 'id="clear-library" href="/library"' in html
    assert 'id="match-count">1<' in client.get("/library?status=wish").text


def test_home_uses_scenery_and_keeps_interactive_layers(client):
    html = client.get("/").text
    assert "img/coast.svg" in html and "peach-coast.webp" not in html
    assert 'id="sea-bubbles"' in html and "reel-posters" in html
    assert client.get("/static/img/coast.svg").status_code == 200
