"""Pytest fixtures using EXPLICITLY LABELED SIMULATED / MOCK DATA.

All anime records generated in this module are synthetic test fixtures created
strictly for automated verification and are completely isolated from production
Bangumi snapshots stored under `instance/`.
"""
from datetime import date
import json
from pathlib import Path
import zipfile

import pytest

from abyss import create_app, db
from abyss.services.accounts import register
from abyss.services.importer import import_archive

MOCK_DATA_DISCLAIMER = "SYNTHETIC_MOCK_TEST_DATA_ONLY"


def make_score_details(counts_map):
    return {str(i): int(counts_map.get(i, 0)) for i in range(1, 11)}


def build_mock_archive(
    directory: Path,
    filename: str,
    rows: list[dict],
    relations: list[dict] | None = None,
    persons: list[dict] | None = None,
    subject_persons: list[dict] | None = None,
) -> Path:
    archive_path = directory / filename
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        payload = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
        zf.writestr("subject.jsonlines", payload.encode("utf-8"))
        if relations is not None:
            zf.writestr(
                "subject-relations.jsonlines",
                "\n".join(json.dumps(r, ensure_ascii=False) for r in relations).encode("utf-8"),
            )
        if persons is not None:
            zf.writestr(
                "person.jsonlines",
                "\n".join(json.dumps(p, ensure_ascii=False) for p in persons).encode("utf-8"),
            )
        if subject_persons is not None:
            zf.writestr(
                "subject-persons.jsonlines",
                "\n".join(json.dumps(sp, ensure_ascii=False) for sp in subject_persons).encode("utf-8"),
            )
    return archive_path


def default_mock_rows() -> list[dict]:
    """Synthetic Bangumi-shaped rows covering mainstream, niche, zero-signal, future, NSFW, and R18 edge cases."""
    return [
        # 1. Mainstream sci-fi classic (1998 TV)
        {
            "id": 1001, "type": 2, "nsfw": False, "platform": 1,
            "name": "Mock Bebop", "name_cn": "模拟星际牛仔",
            "date": "1998-10-23", "score": 9.1, "rank": 4,
            "score_details": make_score_details({10: 600, 9: 300, 8: 80, 7: 20}),
            "favorite": {"wish": 500, "done": 2500, "doing": 200, "on_hold": 50, "dropped": 10},
            "meta_tags": ["科幻", "TV", "日本", "原创"],
            "tags": [{"name": "科幻", "count": 400}, {"name": "冒险", "count": 180}],
            "summary": "模拟测试数据：经典太空爵士科幻动画。",
        },
        # 2. Mainstream school music (2015 TV)
        {
            "id": 1002, "type": 2, "nsfw": False, "platform": 1,
            "name": "Mock Euphonium", "name_cn": "模拟吹响上低音号",
            "date": "2015-04-07", "score": 8.4, "rank": 95,
            "score_details": make_score_details({10: 250, 9: 350, 8: 300, 7: 80, 6: 20}),
            "favorite": {"wish": 400, "done": 2000, "doing": 150, "on_hold": 40, "dropped": 15},
            "meta_tags": ["校园", "音乐", "TV", "日本"],
            "tags": [{"name": "青春", "count": 210}, {"name": "音乐", "count": 320}],
            "summary": "模拟测试数据：校园管乐青春物语。",
        },
        # 3. Mid-tier sci-fi suspense (2011 TV)
        {
            "id": 1003, "type": 2, "nsfw": False, "platform": 1,
            "name": "Mock Gate", "name_cn": "模拟命运之门",
            "date": "2011-04-06", "score": 8.8, "rank": 20,
            "score_details": make_score_details({10: 120, 9: 100, 8: 50, 7: 20, 5: 10}),
            "favorite": {"wish": 200, "done": 600, "doing": 30, "on_hold": 20, "dropped": 5},
            "meta_tags": ["科幻", "悬疑", "TV"],
            "tags": [{"name": "科幻", "count": 150}, {"name": "悬疑", "count": 140}],
            "summary": "模拟测试数据：时间旅行悬疑科幻。",
        },
        # 4. Niche high-score OVA (1995 OVA) - polarized ratings
        {
            "id": 1004, "type": 2, "nsfw": False, "platform": 2,
            "name": "Mock Abyss OVA", "name_cn": "模拟深渊冷门杰作",
            "date": "1995-07-01", "score": 8.6, "rank": 0,
            "score_details": make_score_details({10: 18, 9: 6, 8: 2, 3: 4, 1: 5}),
            "favorite": {"wish": 15, "done": 30, "doing": 2, "on_hold": 1, "dropped": 2},
            "meta_tags": ["科幻", "OVA"],
            "tags": [{"name": "赛博朋克", "count": 12}, {"name": "悬疑", "count": 8}],
            "summary": "模拟测试数据：小众高口碑且评分分歧较大的 90 年代 OVA。",
        },
        # 5. Deep abyss short (2004 WEB) - small sample (<20 ratings)
        {
            "id": 1005, "type": 2, "nsfw": False, "platform": 5,
            "name": "Mock Tiny Short", "name_cn": "模拟极小众实验短片",
            "date": "2004-03-10", "score": 7.5, "rank": 0,
            "score_details": make_score_details({8: 5, 7: 5}),
            "favorite": {"wish": 3, "done": 8, "doing": 0, "on_hold": 0, "dropped": 1},
            "meta_tags": ["短片", "WEB"],
            "tags": [{"name": "实验动画", "count": 4}],
            "summary": "模拟测试数据：评分人数不足 20 人的冷门短片。",
        },
        # 6. Double-zero activity record
        {
            "id": 1006, "type": 2, "nsfw": False, "platform": 5,
            "name": "Mock Zero", "name_cn": "模拟零信号作品",
            "date": "2022-10-15", "score": 0, "rank": 0,
            "score_details": make_score_details({}),
            "favorite": {"wish": 0, "done": 0, "doing": 0, "on_hold": 0, "dropped": 0},
            "meta_tags": ["科幻", "WEB"],
            "tags": [],
            "summary": "",
        },
        # 7. Future release (after snapshot 2026-11-25) -> searchable, excluded from reach stratification
        {
            "id": 1007, "type": 2, "nsfw": False, "platform": 1,
            "name": "Mock Future Anime", "name_cn": "模拟未发行新作",
            "date": "2027-04-01", "score": 0, "rank": 0,
            "score_details": make_score_details({}),
            "favorite": {"wish": 120, "done": 0, "doing": 0, "on_hold": 0, "dropped": 0},
            "meta_tags": ["奇幻", "TV"],
            "tags": [{"name": "奇幻", "count": 50}],
            "summary": "模拟测试数据：尚未发行的新番。",
        },
        # 8. Non-anime book (type=1) -> must be ignored
        {
            "id": 2001, "type": 1, "nsfw": False, "platform": 0,
            "name": "Mock Book", "name_cn": "模拟书籍条目",
            "date": "2020-01-01", "score": 8.0, "rank": 0,
            "score_details": make_score_details({8: 50}),
            "favorite": {"wish": 10, "done": 50, "doing": 0, "on_hold": 0, "dropped": 0},
            "meta_tags": [], "tags": [], "summary": "",
        },
        # 9. NSFW anime -> must be skipped
        {
            "id": 2002, "type": 2, "nsfw": True, "platform": 2,
            "name": "Mock NSFW", "name_cn": "模拟成人条目",
            "date": "2018-01-01", "score": 7.0, "rank": 0,
            "score_details": make_score_details({7: 30}),
            "favorite": {"wish": 10, "done": 30, "doing": 0, "on_hold": 0, "dropped": 0},
            "meta_tags": [], "tags": [], "summary": "",
        },
        # 10. nsfw=false but meta_tags contains R18 -> must be skipped per ADR-006
        {
            "id": 2003, "type": 2, "nsfw": False, "platform": 2,
            "name": "Mock R18 Edge", "name_cn": "模拟R18边缘条目",
            "date": "2019-01-01", "score": 6.5, "rank": 0,
            "score_details": make_score_details({7: 25}),
            "favorite": {"wish": 5, "done": 25, "doing": 0, "on_hold": 0, "dropped": 0},
            "meta_tags": ["R18", "OVA"], "tags": [], "summary": "",
        },
        # 11. platform=0 (其他/MV/游戏宣传片) -> must be skipped
        {
            "id": 2004, "type": 2, "nsfw": False, "platform": 0,
            "name": "Mock Game MV", "name_cn": "模拟游戏宣传MV",
            "date": "2024-01-01", "score": 7.2, "rank": 0,
            "score_details": make_score_details({7: 30}),
            "favorite": {"wish": 10, "done": 40, "doing": 0, "on_hold": 0, "dropped": 0},
            "meta_tags": ["MV", "短片"], "tags": [], "summary": "",
        },
        # 12. platform=2006 (动态漫画) -> must be skipped
        {
            "id": 2005, "type": 2, "nsfw": False, "platform": 2006,
            "name": "Mock Motion Comic", "name_cn": "模拟动态漫画",
            "date": "2025-01-01", "score": 4.5, "rank": 0,
            "score_details": make_score_details({5: 25}),
            "favorite": {"wish": 5, "done": 25, "doing": 0, "on_hold": 0, "dropped": 0},
            "meta_tags": ["动态漫画"], "tags": [], "summary": "",
        },
        # 13. WEB platform but meta_tags contains PV -> must be skipped
        {
            "id": 2006, "type": 2, "nsfw": False, "platform": 5,
            "name": "Mock Promo PV", "name_cn": "模拟宣传PV",
            "date": "2025-05-01", "score": 6.8, "rank": 0,
            "score_details": make_score_details({7: 25}),
            "favorite": {"wish": 5, "done": 25, "doing": 0, "on_hold": 0, "dropped": 0},
            "meta_tags": ["WEB", "PV"], "tags": [], "summary": "",
        },
    ]


@pytest.fixture()
def app(tmp_path):
    db_file = tmp_path / "test_abyss.sqlite3"
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret-key-not-for-prod",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
        "ARCHIVE_DIRECTORY": incoming,
        "COVER_CACHE_DIR": tmp_path / "covers",
        "ENABLE_REMOTE_COVERS": False,
        "ENABLE_LIVE_REFRESH": False,
        "WTF_CSRF_ENABLED": False,
    })
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture()
def csrf_app(tmp_path):
    db_file = tmp_path / "test_csrf.sqlite3"
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-csrf-secret",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
        "ARCHIVE_DIRECTORY": incoming,
        "WTF_CSRF_ENABLED": True,
    })
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture()
def seeded_app(app):
    incoming = Path(app.config["ARCHIVE_DIRECTORY"])
    archive = build_mock_archive(incoming, "dump-2026-11-24.210413Z.zip", default_mock_rows())
    with app.app_context():
        import_archive(archive)
        register("alice", "password123", admin=False)
        register("bob", "password123", admin=False)
        register("admin_user", "adminpass123", admin=True)
    return app


@pytest.fixture()
def client(seeded_app):
    return seeded_app.test_client()
