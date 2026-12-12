"""Studio regressions. All test records are synthetic and stored in temporary databases."""
import csv
from io import StringIO
import sqlite3

from sqlalchemy import select

from abyss import create_app, db
from abyss.models import WatchEntry
from tests.test_auth_and_isolation import login


def get_record(app):
    with app.app_context():
        e = db.session.scalars(select(WatchEntry)).one()
        return e.status, e.episodes_watched, e.episode_total, e.score, e.notes


def test_first_run_and_upgrade_without_replacing_rows(tmp_path):
    path = tmp_path / "old.sqlite3"
    cfg = {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{path.as_posix()}", "TESTING": True,
           "SECRET_KEY": "only-for-test", "ENABLE_REMOTE_COVERS": False}
    first = create_app(cfg)
    assert "首次运行" in first.test_client().get("/").text
    with first.app_context():
        db.engine.dispose()

    # Reproduce the old two-key watch table in this temporary database only.
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            DROP TABLE watch_entry;
            CREATE TABLE watch_entry (id INTEGER PRIMARY KEY, user_id INTEGER, anime_id INTEGER,
                status TEXT, score INTEGER, notes TEXT, updated_at DATETIME, UNIQUE(user_id, anime_id));
            INSERT INTO watch_entry VALUES (1,1,1001,'doing',9,'模拟旧记录',CURRENT_TIMESTAMP);
        """)
    for _ in range(2):
        migrated = create_app(cfg)
        assert get_record(migrated) == ("doing", 0, None, 9, "模拟旧记录")
        with migrated.app_context():
            db.engine.dispose()


def test_decade_counts_all_years_not_just_round_years(client):
    chart = client.get("/api/analytics/charts").json["decade_trend"]
    assert dict(zip(chart["labels"], chart["counts"])) == {
        "1990s": 2, "2000s": 1, "2010s": 2, "2020s": 2,
    }
    assert chart["avg_scores"][0] == 8.85
    assert sum(chart["counts"]) + chart["unknown_count"] == 7


def test_combined_filters_and_random_pick(client):
    url = "/discover?genre=科幻&min_votes=500&min_score=8.5"
    page = client.get(url).text
    assert "模拟星际牛仔" in page and "模拟命运之门" not in page
    assert client.get(url + "&pick=1&page=999").location.endswith("/anime/1001")
    no_matches = client.get(url + "&pick=1&q=无匹配")
    assert no_matches.status_code == 200 and "没有符合条件" in no_matches.text
    assert not client.get("/api/anime/search?q=%25").json["items"]


def test_quick_wish_only_hides_own_record_and_preserves_metadata(client, seeded_app):
    login(client, "alice", "password123")
    url = "/library/entries/1001/wish"
    client.post(url)
    assert get_record(seeded_app) == ("wish", 0, None, None, "")
    client.post("/library/entries", data=dict(anime_id=1001, status="done", score=9, notes="模拟备注"))
    client.post(url)
    client.post("/library/entries", data=dict(anime_id=1001, status="wish", create_only="1"))
    assert get_record(seeded_app) == ("done", 0, None, 9, "模拟备注")
    assert "模拟星际牛仔" not in client.get("/discover?unseen=1").text
    assert "没有符合条件" in client.get("/discover?unseen=1&pick=1&q=星际").text
    other = seeded_app.test_client()
    login(other, "bob", "password123")
    assert "模拟星际牛仔" in other.get("/discover?unseen=1").text


def test_one_click_progress_rejects_replay_and_finishes(client, seeded_app):
    login(client, "alice", "password123")
    client.post("/library/entries", data=dict(anime_id=1001, status="wish", watched=0, total=2,
                                              score=9, notes="模拟进度"))
    url = "/library/entries/1001/advance"
    client.post(url, data={"previous": 0})
    assert "<h2>继续追番</h2>" in client.get("/").text
    client.post(url, data={"previous": 0})
    other = seeded_app.test_client()
    login(other, "bob", "password123")
    other.post(url, data={"previous": 1})
    assert get_record(seeded_app) == ("doing", 1, 2, 9, "模拟进度")
    client.post(url, data={"previous": 1})
    client.post(url, data={"previous": 2})
    assert get_record(seeded_app) == ("done", 2, 2, 9, "模拟进度")
    assert "<h2>继续追番</h2>" not in client.get("/").text


def test_progress_validation_and_legacy_save(client, seeded_app):
    login(client, "alice", "password123")
    data = dict(anime_id=1001, status="doing", score=8, notes="测试")
    client.post("/library/entries", data=dict(data, watched=4))
    client.post("/library/entries", data=data)
    for seen, total in [(-1, 1), (4, 3), (100000, ""), (1, 0), (1.5, 10), (1, "abc")]:
        client.post("/library/entries", data=dict(data, watched=seen, total=total, notes="无效"))
    assert get_record(seeded_app) == ("doing", 4, None, 8, "测试")
    client.post("/library/entries", data=dict(data, watched=4, total=4))
    assert get_record(seeded_app) == ("done", 4, 4, 8, "测试")


def test_search_and_export_private_data(client, seeded_app):
    login(client, "alice", "password123")
    client.post("/library/entries", data=dict(anime_id=1001, status="doing", watched=7, total=8,
                                              notes='=1+2,模拟\n第二行'))
    client.post("/library/entries/1002/wish")
    page = client.get("/library?keyword=第二行&sort=anime_score").text
    assert "模拟星际牛仔" in page and "模拟吹响" not in page
    assert "模拟吹响" in client.get("/library?keyword=吹响&status=wish").text
    result = client.get("/library/export.csv")
    assert "no-store" in result.headers["Cache-Control"]
    rows = list(csv.reader(StringIO(result.data.decode("utf-8-sig"))))
    assert len(rows) == 3
    assert rows[1][:5] == ["1001", "模拟星际牛仔", "在看", "7", "8"]
    assert rows[1][6] == "'=1+2,模拟\n第二行"
    other = seeded_app.test_client()
    login(other, "bob", "password123")
    assert "第二行" not in other.get("/library/export.csv").text


def test_guest_protections(client):
    assert client.get("/library/export.csv").status_code == 302
    for action in ("wish", "advance"):
        url = "/library/entries/1001/" + action
        assert client.post(url).status_code == 302
        assert client.get(url).status_code == 405


def test_csrf_protections(csrf_app):
    for action in ("wish", "advance"):
        assert csrf_app.test_client().post(f"/library/entries/1001/{action}").status_code == 400


def test_next_preserved_on_login_and_registration(client):
    target = "/anime/1001"
    failed = client.post("/login", data={"username": "alice", "password": "bad", "next": target})
    assert 'name="next" value="/anime/1001"' in failed.text
    assert "/register?next=/anime/1001" in failed.text
    registered = client.post("/register", data=dict(
        username="test_new", password="password123", confirmation="password123", next=target))
    assert registered.location == target


def test_exact_title_precedes_matching_sequel(client, seeded_app):
    from abyss.models import Anime

    with seeded_app.app_context():
        db.session.get(Anime, 1001).search_text = "mock gate sequel\n模拟命运之门 续集"
        db.session.commit()
    rows = client.get("/api/anime/search?q=MOCK%20GATE").json["items"]
    assert [item["id"] for item in rows] == [1003, 1001]
